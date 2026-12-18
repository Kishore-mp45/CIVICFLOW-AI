"""Analytics, audit search, and GeoJSON map database queries."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Date,
    Select,
    String,
    cast,
    extract,
    false,
    func,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.core.permissions import Scope
from app.db.models import (
    AdministrativeArea,
    AgentRun,
    AuditLog,
    Category,
    Complaint,
    Department,
    ReviewTask,
    User,
    WorkflowRun,
    WorkOrder,
)
from app.db.models.constants import AGENT_NAMES
from app.repositories import complaints as complaints_repo
from app.repositories.pagination import DEFAULT_PAGE_SIZE, Page, escape_like, paginate
from app.repositories.scope import ScopeContext

# A "day" is an Indian calendar day. India has no daylight saving, so the offset is fixed.
LOCAL_TIMEZONE_NAME = "Asia/Kolkata"
LOCAL_TIME = timezone(timedelta(hours=5, minutes=30), "IST")

NON_BACKLOG_STATUSES = ("RESOLVED", "CLOSED", "REJECTED", "DUPLICATE", "WITHDRAWN")
_PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unassigned": 4}

_LOCATION_EDIT_KEYS = frozenset(
    {
        "location",
        "latitude",
        "longitude",
        "location_source",
        "location_accuracy_m",
        "address_text",
        "area_id",
        "primary_complaint_id",
    }
)
_PRIORITY_EDIT_KEYS = frozenset({"factor_ratings", "factors", "priority_level"})
_WORK_ORDER_EDIT_KEYS = frozenset(
    {
        "work_order_draft",
        "work_order",
        "title",
        "summary",
        "work_order_title",
        "work_order_summary",
        "recommended_actions",
        "notes",
        "target_date",
    }
)


@dataclass(frozen=True)
class DateBounds:
    start: datetime | None
    end: datetime | None
    end_inclusive: bool


@dataclass(frozen=True)
class ComplaintAggregates:
    total_complaints: int
    open_backlog: int
    by_status: list[tuple[str, int]]
    by_category: list[tuple[int | None, str, int]]
    by_priority: list[tuple[str, int]]
    daily_counts: list[tuple[str, int]]
    median_assignment_hours: float | None
    median_resolution_hours: float | None
    by_department: list[tuple[int | None, str, int]]


@dataclass(frozen=True)
class AiOversightAggregates:
    total_runs: int
    reviewed_runs: int
    overridden_complaints: int
    complaints_with_runs: int
    overrides_by_agent: list[tuple[str, int]]
    returned_work_orders: int


@dataclass(frozen=True)
class GeoComplaintRow:
    id: int
    reference: str
    status: str
    category_id: int | None
    category_name: str | None
    priority_level: str | None
    area_id: int | None
    area_name: str | None
    latitude: float
    longitude: float
    created_at: datetime


@dataclass(frozen=True)
class AuditLogRecord:
    entry: AuditLog
    actor_email: str | None


def _as_instant(value: datetime) -> datetime:
    """A time without a zone is Indian time."""
    local = value.replace(tzinfo=LOCAL_TIME) if value.tzinfo is None else value
    return local.astimezone(UTC)


def _start_of_day(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=LOCAL_TIME).astimezone(UTC)


def normalize_date_bounds(
    date_from: date | datetime | None,
    date_to: date | datetime | None,
) -> DateBounds:
    """Turn optional Indian dates (or times) into UTC bounds. A date includes the whole day."""
    start_dt: datetime | None = None
    if isinstance(date_from, datetime):
        start_dt = _as_instant(date_from)
    elif date_from is not None:
        start_dt = _start_of_day(date_from)

    end_dt: datetime | None = None
    end_inclusive = False
    if isinstance(date_to, datetime):
        end_dt = _as_instant(date_to)
        end_inclusive = True
    elif date_to is not None:
        end_dt = _start_of_day(date_to + timedelta(days=1))

    return DateBounds(start=start_dt, end=end_dt, end_inclusive=end_inclusive)


def _apply_date_bounds(
    query: Select[Any],
    column: Any,
    bounds: DateBounds,
) -> Select[Any]:
    if bounds.start is not None:
        query = query.where(column >= bounds.start)
    if bounds.end is not None:
        query = query.where(column <= bounds.end if bounds.end_inclusive else column < bounds.end)
    return query


def _work_order_scope_condition(context: ScopeContext) -> ColumnElement[bool]:
    match context.scope:
        case Scope.ALL:
            return WorkOrder.id.is_not(None)
        case Scope.DEPARTMENT:
            if context.department_id is None:
                return false()
            return WorkOrder.department_id == context.department_id
        case _:
            return false()


def _median_hours(session: Session, pairs: Select[Any]) -> float | None:
    """The median of the (start, end) pairs, worked out in the database."""
    found = pairs.subquery()
    start, end = found.c[0], found.c[1]
    hours = func.greatest(extract("epoch", end - start) / 3600.0, 0)
    median = session.scalar(select(func.percentile_cont(0.5).within_group(hours.asc())))
    return None if median is None else round(float(median), 2)


def fetch_complaint_aggregates(
    session: Session,
    context: ScopeContext,
    bounds: DateBounds,
) -> ComplaintAggregates:
    """Compute complaint KPIs, breakdowns, daily trend, and median timings within scope."""
    scoped_query = _apply_date_bounds(
        complaints_repo.visible(context), Complaint.created_at, bounds
    )
    scoped = scoped_query.subquery()

    total_complaints = session.scalar(select(func.count()).select_from(scoped)) or 0
    open_backlog = (
        session.scalar(
            select(func.count())
            .select_from(scoped)
            .where(scoped.c.status.notin_(NON_BACKLOG_STATUSES))
        )
        or 0
    )

    status_rows = session.execute(
        select(scoped.c.status, func.count())
        .group_by(scoped.c.status)
        .order_by(scoped.c.status.asc())
    ).all()
    by_status = [(str(row[0]), int(row[1])) for row in status_rows]

    category_rows = session.execute(
        select(scoped.c.category_id, Category.name, func.count())
        .outerjoin(Category, Category.id == scoped.c.category_id)
        .group_by(scoped.c.category_id, Category.name)
        .order_by(func.count().desc(), Category.name.asc())
    ).all()
    by_category = [
        (
            int(row[0]) if row[0] is not None else None,
            str(row[1]) if row[1] is not None else "Uncategorized",
            int(row[2]),
        )
        for row in category_rows
    ]

    priority_rows = session.execute(
        select(scoped.c.priority_level, func.count()).group_by(scoped.c.priority_level)
    ).all()
    by_priority = sorted(
        [
            (str(row[0]) if row[0] is not None else "unassigned", int(row[1]))
            for row in priority_rows
        ],
        key=lambda item: _PRIORITY_ORDER.get(item[0], 99),
    )

    day_expr = cast(func.timezone(LOCAL_TIMEZONE_NAME, scoped.c.created_at), Date)
    daily_rows = session.execute(
        select(day_expr, func.count()).group_by(day_expr).order_by(day_expr.asc())
    ).all()
    daily_counts = [(row[0].isoformat(), int(row[1])) for row in daily_rows if row[0] is not None]

    wo_scope = _work_order_scope_condition(context)
    first_assigned = (
        select(scoped.c.created_at, func.min(WorkOrder.created_at))
        .join(WorkOrder, WorkOrder.complaint_id == scoped.c.id)
        .where(wo_scope)
        .group_by(scoped.c.id, scoped.c.created_at)
    )
    last_completed = (
        select(scoped.c.created_at, func.max(WorkOrder.completed_at))
        .join(WorkOrder, WorkOrder.complaint_id == scoped.c.id)
        .where(wo_scope, WorkOrder.completed_at.is_not(None))
        .group_by(scoped.c.id, scoped.c.created_at)
    )

    # The department now holding each complaint: its latest work order that was not returned.
    latest = (
        select(func.max(WorkOrder.id))
        .where(wo_scope, WorkOrder.status != "CANCELLED")
        .group_by(WorkOrder.complaint_id)
    )
    current = (
        select(WorkOrder.complaint_id, WorkOrder.department_id)
        .where(WorkOrder.id.in_(latest))
        .subquery()
    )
    department_rows = session.execute(
        select(current.c.department_id, Department.name, func.count())
        .select_from(scoped)
        .outerjoin(current, current.c.complaint_id == scoped.c.id)
        .outerjoin(Department, Department.id == current.c.department_id)
        .group_by(current.c.department_id, Department.name)
        .order_by(func.count().desc(), Department.name.asc())
    ).all()
    by_department = [
        (row[0], row[1] or "Unassigned", int(row[2]))
        for row in department_rows
        # An officer sees only their own department's figures.
        if context.scope is Scope.ALL or row[0] is not None
    ]

    return ComplaintAggregates(
        total_complaints=int(total_complaints),
        open_backlog=int(open_backlog),
        by_status=by_status,
        by_category=by_category,
        by_priority=by_priority,
        daily_counts=daily_counts,
        median_assignment_hours=_median_hours(session, first_assigned),
        median_resolution_hours=_median_hours(session, last_completed),
        by_department=by_department,
    )


def _agents_from_review_task(task: ReviewTask) -> set[str]:
    edits = task.edits if isinstance(task.edits, dict) else {}
    non_null_keys = {key for key, value in edits.items() if value is not None}
    agents: set[str] = set()
    if "category_id" in non_null_keys:
        agents.add("complaint")
    if _LOCATION_EDIT_KEYS.intersection(non_null_keys):
        agents.add("verification")
    if _PRIORITY_EDIT_KEYS.intersection(non_null_keys):
        agents.add("prioritization")
    if "department_id" in non_null_keys:
        agents.add("department")
    if _WORK_ORDER_EDIT_KEYS.intersection(non_null_keys):
        agents.add("resolution")

    if not agents and task.decision == "assign_manually":
        agents.add("department")
    elif not agents and task.decision == "edit" and task.step in AGENT_NAMES:
        agents.add(task.step)
    return agents


def _agents_from_override(entry: AuditLog) -> set[str]:
    """Which AI results a direct staff override changed: only values that really differ."""
    before, after = entry.before or {}, entry.after or {}
    changed = {key for key, value in after.items() if before.get(key) != value}
    owners = {
        "category_id": "complaint",
        "priority_level": "prioritization",
        "department_id": "department",
    }
    return {agent for key, agent in owners.items() if key in changed}


def fetch_ai_oversight(
    session: Session,
    context: ScopeContext,
    bounds: DateBounds,
) -> AiOversightAggregates:
    """AI review rate, staff overrides by agent and returned work orders.

    Everything describes the complaints submitted in the date range, as the other figures do.
    """
    cohort = _apply_date_bounds(complaints_repo.visible(context), Complaint.created_at, bounds)
    ids = cohort.with_only_columns(Complaint.id)

    runs = session.execute(
        select(WorkflowRun.id, WorkflowRun.complaint_id).where(WorkflowRun.complaint_id.in_(ids))
    ).all()
    run_complaint = {int(run_id): int(complaint_id) for run_id, complaint_id in runs}
    reviewed_runs = session.scalar(
        select(func.count(ReviewTask.workflow_run_id.distinct())).where(
            ReviewTask.workflow_run_id.in_(select(WorkflowRun.id)),
            ReviewTask.complaint_id.in_(ids),
        )
    )

    # Staff can only override what an agent actually produced.
    produced: dict[int, set[str]] = {}
    for run_id, agent in session.execute(
        select(AgentRun.workflow_run_id, AgentRun.agent).where(
            AgentRun.outcome == "ok",
            AgentRun.output.is_not(None),
            AgentRun.workflow_run_id.in_(
                select(WorkflowRun.id).where(WorkflowRun.complaint_id.in_(ids))
            ),
        )
    ):
        produced.setdefault(run_complaint[int(run_id)], set()).add(str(agent))

    overridden: dict[str, set[int]] = {}

    def record(complaint_id: int, agents: set[str]) -> None:
        for agent in agents & produced.get(complaint_id, set()):
            overridden.setdefault(agent, set()).add(complaint_id)

    for task in session.scalars(
        select(ReviewTask).where(
            ReviewTask.complaint_id.in_(ids),
            ReviewTask.status == "decided",
            ReviewTask.decision.in_(("edit", "assign_manually")),
        )
    ):
        record(task.complaint_id, _agents_from_review_task(task))

    # A subquery, not a list: the database accepts at most 65,535 parameters.
    visible_ids = cohort.with_only_columns(cast(Complaint.id, String))
    for entry in session.scalars(
        select(AuditLog).where(
            AuditLog.action == "complaint.override",
            AuditLog.entity_type == "complaint",
            AuditLog.entity_id.in_(visible_ids),
        )
    ):
        record(int(str(entry.entity_id)), _agents_from_override(entry))

    returned = session.scalar(
        select(func.count())
        .select_from(WorkOrder)
        .where(
            _work_order_scope_condition(context),
            WorkOrder.complaint_id.in_(ids),
            WorkOrder.status == "CANCELLED",
            WorkOrder.return_reason.is_not(None),
        )
    )

    by_agent = sorted(
        ((agent, len(found)) for agent, found in overridden.items()),
        key=lambda item: (-item[1], item[0]),
    )
    return AiOversightAggregates(
        total_runs=len(run_complaint),
        reviewed_runs=int(reviewed_runs or 0),
        overridden_complaints=len(set().union(*overridden.values())) if overridden else 0,
        complaints_with_runs=len(set(run_complaint.values())),
        overrides_by_agent=by_agent,
        returned_work_orders=int(returned or 0),
    )


def list_geo_complaints(
    session: Session,
    context: ScopeContext,
    *,
    bbox: tuple[float, float, float, float] | None = None,
    status: str | None = None,
    category_id: int | None = None,
    priority_level: str | None = None,
    bounds: DateBounds | None = None,
    limit: int = 200,
) -> list[GeoComplaintRow]:
    """Fetch visible complaints with coordinates and safe non-PII attributes for the map."""
    lat_expr = func.ST_Y(Complaint.location)
    lon_expr = func.ST_X(Complaint.location)

    query = (
        select(
            Complaint.id,
            Complaint.reference,
            Complaint.status,
            Complaint.category_id,
            Category.name,
            Complaint.priority_level,
            Complaint.area_id,
            AdministrativeArea.name,
            lat_expr,
            lon_expr,
            Complaint.created_at,
        )
        .outerjoin(Category, Category.id == Complaint.category_id)
        .outerjoin(AdministrativeArea, AdministrativeArea.id == Complaint.area_id)
        .where(Complaint.id.in_(complaints_repo.visible(context).with_only_columns(Complaint.id)))
    )

    if bbox is not None:
        min_lat, min_lon, max_lat, max_lon = bbox
        query = query.where(
            func.ST_Intersects(
                Complaint.location,
                func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326),
            )
        )
    if bounds is not None:
        query = _apply_date_bounds(query, Complaint.created_at, bounds)
    if status is not None:
        query = query.where(Complaint.status == status)
    if category_id is not None:
        query = query.where(Complaint.category_id == category_id)
    if priority_level is not None:
        query = query.where(Complaint.priority_level == priority_level)

    query = query.order_by(Complaint.created_at.desc(), Complaint.id.desc()).limit(limit)
    rows = session.execute(query).all()
    return [
        GeoComplaintRow(
            id=int(row[0]),
            reference=str(row[1]),
            status=str(row[2]),
            category_id=int(row[3]) if row[3] is not None else None,
            category_name=str(row[4]) if row[4] is not None else None,
            priority_level=str(row[5]) if row[5] is not None else None,
            area_id=int(row[6]) if row[6] is not None else None,
            area_name=str(row[7]) if row[7] is not None else None,
            latitude=float(row[8]),
            longitude=float(row[9]),
            created_at=row[10],
        )
        for row in rows
    ]


def search_audit_logs(
    session: Session,
    *,
    complaint_id: int | None = None,
    actor_id: int | None = None,
    complaint_reference: str | None = None,
    actor_email: str | None = None,
    action: str | None = None,
    date_from: date | datetime | None = None,
    date_to: date | datetime | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> Page[AuditLogRecord]:
    """Search append-only audit logs with filters and pagination."""
    query = select(AuditLog)
    if complaint_reference:
        found = session.scalar(
            select(Complaint.id).where(
                func.upper(Complaint.reference) == complaint_reference.strip().upper()
            )
        )
        if found is None or (complaint_id is not None and complaint_id != found):
            query = query.where(false())
        complaint_id = found
    if actor_email:
        pattern = f"%{escape_like(actor_email.strip())}%"
        query = query.where(
            AuditLog.actor_id.in_(select(User.id).where(User.email.ilike(pattern, escape="\\")))
        )
    if complaint_id is not None:
        cid_text = str(complaint_id)
        query = query.where(
            or_(
                (AuditLog.entity_type == "complaint") & (AuditLog.entity_id == cid_text),
                AuditLog.after["complaint_id"].astext == cid_text,
                AuditLog.before["complaint_id"].astext == cid_text,
            )
        )
    if actor_id is not None:
        query = query.where(AuditLog.actor_id == actor_id)
    if action:
        pattern = f"%{escape_like(action.strip())}%"
        query = query.where(AuditLog.action.ilike(pattern, escape="\\"))

    bounds = normalize_date_bounds(date_from, date_to)
    query = _apply_date_bounds(query, AuditLog.created_at, bounds)
    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())

    paged: Page[AuditLog] = paginate(session, query, page=page, page_size=page_size)
    actor_ids = {entry.actor_id for entry in paged.items if entry.actor_id is not None}
    email_map: dict[int, str] = {}
    if actor_ids:
        user_rows = session.execute(select(User.id, User.email).where(User.id.in_(actor_ids))).all()
        email_map = {int(uid): str(email) for uid, email in user_rows}

    records = [
        AuditLogRecord(
            entry=entry,
            actor_email=email_map.get(entry.actor_id) if entry.actor_id is not None else None,
        )
        for entry in paged.items
    ]
    return Page(items=records, total=paged.total, page=paged.page, page_size=paged.page_size)
