"""Work order creation and Phase 10 lifecycle service (P9-T06, P10-T01..T08, FR-37..FR-41)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailedError,
)
from app.core.permissions import Permission, Scope, scope_for
from app.db.models import (
    AdministrativeArea,
    Category,
    Complaint,
    ComplaintEvent,
    ComplaintFile,
    ConfigVersion,
    Department,
    InformationRequest,
    Notification,
    PolicyChunk,
    PolicyDocument,
    PolicyVersion,
    PriorityAssessment,
    ReviewTask,
    User,
    WorkflowRun,
    WorkOrder,
    WorkOrderCitation,
    WorkOrderNote,
)
from app.db.models.constants import (
    ACTIVE_RUN_STATUSES,
    ACTIVE_WORK_ORDER_STATUSES,
    PRIORITY_LEVELS,
    VISIBILITIES,
    WORK_ORDER_STATUSES,
)
from app.repositories import complaints as complaints_repo
from app.repositories import work_orders as work_orders_repo
from app.repositories.pagination import Page, paginate
from app.repositories.scope import ScopeContext
from app.schemas.configuration import ScoringConfig
from app.services import audit, lifecycle, notification, scoring
from app.services.scoring import FactorRatingInput
from app.support.files.storage import FileStorage, new_storage_key, sha256_hex
from app.support.files.validation import CheckedFile, IncomingFile, UploadProblemError, check_files

_TITLE_MAX_LENGTH = 200


def _validate_work_order_fields(
    session: Session,
    *,
    department_id: int,
    title: str,
    summary: str,
    priority_level: str,
    category_id: int | None = None,
) -> tuple[str, str]:
    fields: dict[str, str] = {}
    clean_title = title.strip()
    clean_summary = summary.strip()

    if not clean_title:
        fields["title"] = "Enter a work order title."
    elif len(clean_title) > _TITLE_MAX_LENGTH:
        fields["title"] = f"Use no more than {_TITLE_MAX_LENGTH} characters."

    if not clean_summary:
        fields["summary"] = "Enter a work order summary."

    if priority_level not in PRIORITY_LEVELS:
        fields["priority_level"] = "Choose low, medium, high, or critical."

    department = session.get(Department, department_id)
    if department is None or not department.is_active:
        fields["department_id"] = "Choose an active department."

    if category_id is not None:
        category = session.get(Category, category_id)
        if category is None or not category.is_active:
            fields["category_id"] = "Choose an active category."

    if fields:
        raise ValidationFailedError(fields=fields)

    return clean_title, clean_summary


def _notify_officers(session: Session, work_order: WorkOrder, *, moved: bool = False) -> None:
    """Tell the department's officers about work that is now theirs (in the same transaction)."""
    officers = session.scalars(
        select(User.id).where(
            User.role == "officer",
            User.department_id == work_order.department_id,
            User.is_active.is_(True),
        )
    )
    for user_id in officers:
        notification.create_notification(
            session,
            user_id=user_id,
            complaint_id=work_order.complaint_id,
            event_type="work_order_assigned",
            message=f"Work order {work_order.reference} was assigned to your department.",
            # Work can move away and back again, and each move is news.
            dedupe_key=None if moved else f"wo:{work_order.id}:assigned:{user_id}",
        )


def create_work_order_from_run(
    session: Session,
    *,
    complaint_id: int,
    workflow_run_id: int,
    department_id: int,
    title: str,
    summary: str,
    recommended_actions: list[str],
    priority_level: str,
    priority_score: Decimal | None = None,
    category_id: int | None = None,
    cited_chunk_ids: list[int] | None = None,
    actor: User | None = None,
    commit: bool = True,
) -> WorkOrder | None:
    """Create a work order from a workflow run in one idempotent transaction (P9-T06).

    Returns ``None`` cleanly if the complaint has reached a terminal status (EC-22 withdrawal
    safety). Returns the existing ``WorkOrder`` if one already exists for ``workflow_run_id``
    or an active work order already exists for ``complaint_id``.
    """
    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")

    if complaint.status in lifecycle.TERMINAL:
        return None

    existing_for_run = session.scalars(
        select(WorkOrder).where(WorkOrder.workflow_run_id == workflow_run_id)
    ).first()
    if existing_for_run is not None:
        return existing_for_run

    existing_active = session.scalars(
        select(WorkOrder).where(
            WorkOrder.complaint_id == complaint_id,
            WorkOrder.status.in_(ACTIVE_WORK_ORDER_STATUSES),
        )
    ).first()
    if existing_active is not None:
        return existing_active

    clean_title, clean_summary = _validate_work_order_fields(
        session,
        department_id=department_id,
        title=title,
        summary=summary,
        priority_level=priority_level,
        category_id=category_id,
    )
    clean_actions = [item.strip() for item in recommended_actions if item and item.strip()]

    if category_id is not None:
        complaint.category_id = category_id
    complaint.priority_level = priority_level
    if priority_score is not None:
        complaint.priority_score = priority_score

    work_order = WorkOrder(
        complaint_id=complaint.id,
        workflow_run_id=workflow_run_id,
        department_id=department_id,
        status="OPEN",
        title=clean_title,
        summary=clean_summary,
        recommended_actions=clean_actions,
        priority_level=priority_level,
        created_by=actor.id if actor is not None else None,
    )
    session.add(work_order)
    session.flush()

    if cited_chunk_ids:
        unique_ids = list(dict.fromkeys(int(cid) for cid in cited_chunk_ids))
        valid_ids = set(
            session.scalars(
                select(PolicyChunk.id)
                .join(PolicyVersion, PolicyChunk.version_id == PolicyVersion.id)
                # A policy withdrawn while the complaint waited for review is not cited.
                .where(
                    PolicyChunk.id.in_(unique_ids),
                    PolicyVersion.is_active.is_(True),
                    PolicyVersion.status == "indexed",
                )
            ).all()
        )
        for chunk_id in unique_ids:
            if chunk_id in valid_ids:
                session.add(
                    WorkOrderCitation(
                        work_order_id=work_order.id,
                        policy_chunk_id=chunk_id,
                    )
                )

    transition_actor = None if complaint.status == "PROCESSING" else actor
    lifecycle.change_status(
        session,
        complaint_id=complaint.id,
        to_status="ASSIGNED",
        actor=transition_actor,
        commit=False,
    )

    session.flush()
    session.refresh(work_order)
    audit.record(
        session,
        action="work_order.create",
        entity_type="work_order",
        entity_id=work_order.id,
        actor=actor,
        after={
            "reference": work_order.reference,
            "complaint_id": complaint.id,
            "workflow_run_id": workflow_run_id,
            "department_id": department_id,
            "priority_level": priority_level,
            "status": work_order.status,
            "manual": False,
        },
    )
    _notify_officers(session, work_order)
    if commit:
        session.commit()
        session.refresh(work_order)
    return work_order


def create_manual_work_order(
    session: Session,
    *,
    complaint_id: int,
    department_id: int,
    title: str,
    summary: str,
    priority_level: str,
    actor: User,
    reason: str | None = None,
    category_id: int | None = None,
    commit: bool = True,
) -> WorkOrder:
    """Create a manual work order for staff assignment (T12) and close any active workflow run."""
    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")

    existing_active = session.scalars(
        select(WorkOrder).where(
            WorkOrder.complaint_id == complaint_id,
            WorkOrder.status.in_(ACTIVE_WORK_ORDER_STATUSES),
        )
    ).first()
    if existing_active is not None:
        raise ConflictError(
            "An active work order already exists for this complaint.",
            code="active_work_order_exists",
        )

    clean_title, clean_summary = _validate_work_order_fields(
        session,
        department_id=department_id,
        title=title,
        summary=summary,
        priority_level=priority_level,
        category_id=category_id,
    )

    if category_id is not None:
        complaint.category_id = category_id
    complaint.priority_level = priority_level

    work_order = WorkOrder(
        complaint_id=complaint.id,
        workflow_run_id=None,
        department_id=department_id,
        status="OPEN",
        title=clean_title,
        summary=clean_summary,
        recommended_actions=[],
        priority_level=priority_level,
        created_by=actor.id,
    )
    session.add(work_order)
    session.flush()

    clean_reason = reason.strip() if reason and reason.strip() else None
    lifecycle.change_status(
        session,
        complaint_id=complaint.id,
        to_status="ASSIGNED",
        actor=actor,
        reason=clean_reason,
        commit=False,
    )

    now = datetime.now(UTC)
    active_runs = list(
        session.scalars(
            select(WorkflowRun)
            .where(
                WorkflowRun.complaint_id == complaint.id,
                WorkflowRun.status.in_(ACTIVE_RUN_STATUSES),
            )
            .with_for_update()
        )
    )
    for run in active_runs:
        run.status = "cancelled"
        run.finished_at = now

    session.flush()
    session.refresh(work_order)
    audit.record(
        session,
        action="work_order.create",
        entity_type="work_order",
        entity_id=work_order.id,
        actor=actor,
        after={
            "reference": work_order.reference,
            "complaint_id": complaint.id,
            "department_id": department_id,
            "priority_level": priority_level,
            "status": work_order.status,
            "manual": True,
        },
        reason=clean_reason,
    )
    _notify_officers(session, work_order)
    if commit:
        session.commit()
        session.refresh(work_order)
    return work_order


_MAX_CITATION_EXCERPT_CHARS = 400
_VALID_WORK_ORDER_SORTS = frozenset({"newest", "oldest", "priority"})


def _serialize_work_order_summary(
    wo: WorkOrder,
    complaint: Complaint | None,
    category_names: dict[int, str],
    department_names: dict[int, str],
) -> dict[str, Any]:
    category_ref: dict[str, Any] | None = None
    if complaint is not None and complaint.category_id is not None:
        category_ref = {
            "id": complaint.category_id,
            "name": category_names.get(complaint.category_id, ""),
        }
    return {
        "id": wo.id,
        "reference": wo.reference,
        "complaint_id": wo.complaint_id,
        "complaint_reference": complaint.reference if complaint is not None else "",
        "complaint_status": complaint.status if complaint is not None else "",
        "category": category_ref,
        "department_id": wo.department_id,
        "department_name": department_names.get(wo.department_id, ""),
        "status": wo.status,
        "title": wo.title,
        "summary": wo.summary,
        "priority_level": wo.priority_level,
        "target_date": wo.target_date,
        "started_at": wo.started_at,
        "completed_at": wo.completed_at,
        "created_at": wo.created_at,
        "updated_at": wo.updated_at,
    }


def list_work_orders_scoped(
    session: Session,
    context: ScopeContext,
    *,
    statuses: Sequence[str] | None = None,
    department_id: int | None = None,
    complaint_id: int | None = None,
    priority_level: str | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 20,
) -> Page[dict[str, Any]]:
    """Return a scoped, filtered, sorted, enriched page of work orders (P10-T01)."""
    if statuses:
        invalid = [s for s in statuses if s not in WORK_ORDER_STATUSES]
        if invalid:
            raise ValidationFailedError(fields={"status": "Choose a valid work order status."})
    if priority_level is not None and priority_level not in PRIORITY_LEVELS:
        raise ValidationFailedError(
            fields={"priority_level": "Choose low, medium, high, or critical."}
        )
    if sort not in _VALID_WORK_ORDER_SORTS:
        raise ValidationFailedError(fields={"sort": "Choose newest, oldest, or priority."})

    if priority_level is None and sort == "newest":
        page_result = work_orders_repo.list_work_orders(
            session,
            context,
            statuses=statuses,
            department_id=department_id,
            complaint_id=complaint_id,
            page=page,
            page_size=page_size,
        )
    else:
        query = work_orders_repo.visible(context)
        if statuses:
            query = query.where(WorkOrder.status.in_(statuses))
        if department_id is not None:
            query = query.where(WorkOrder.department_id == department_id)
        if complaint_id is not None:
            query = query.where(WorkOrder.complaint_id == complaint_id)
        if priority_level is not None:
            query = query.where(WorkOrder.priority_level == priority_level)

        if sort == "oldest":
            query = query.order_by(WorkOrder.created_at.asc(), WorkOrder.id.asc())
        elif sort == "priority":
            prio_rank = case(
                (WorkOrder.priority_level == "critical", 0),
                (WorkOrder.priority_level == "high", 1),
                (WorkOrder.priority_level == "medium", 2),
                else_=3,
            )
            query = query.order_by(
                prio_rank.asc(), WorkOrder.created_at.desc(), WorkOrder.id.desc()
            )
        else:
            query = query.order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc())
        page_result = paginate(session, query, page=page, page_size=page_size)

    work_orders = page_result.items
    if not work_orders:
        return Page(
            items=[],
            total=page_result.total,
            page=page_result.page,
            page_size=page_result.page_size,
        )

    complaint_ids = list({wo.complaint_id for wo in work_orders})
    complaints_by_id = {
        c.id: c for c in session.scalars(select(Complaint).where(Complaint.id.in_(complaint_ids)))
    }
    category_ids = {c.category_id for c in complaints_by_id.values() if c.category_id is not None}
    category_names: dict[int, str] = {}
    if category_ids:
        category_names = {
            cat.id: cat.name
            for cat in session.scalars(select(Category).where(Category.id.in_(category_ids)))
        }

    department_ids = list({wo.department_id for wo in work_orders})
    department_names = {
        d.id: d.name
        for d in session.scalars(select(Department).where(Department.id.in_(department_ids)))
    }

    items = [
        _serialize_work_order_summary(
            wo,
            complaints_by_id.get(wo.complaint_id),
            category_names,
            department_names,
        )
        for wo in work_orders
    ]
    return Page(
        items=items,
        total=page_result.total,
        page=page_result.page,
        page_size=page_result.page_size,
    )


def get_work_order_detail(
    session: Session,
    context: ScopeContext,
    work_order_id: int,
) -> dict[str, Any]:
    """Return full work order detail with complaint, files, notes, citations, and scoring."""
    wo = work_orders_repo.get(session, context, work_order_id)
    if wo is None:
        raise NotFoundError("That work order does not exist.")

    complaint = session.get(Complaint, wo.complaint_id)
    if complaint is None:
        raise NotFoundError("That work order does not exist.")

    department = session.get(Department, wo.department_id)
    department_names = {wo.department_id: department.name if department is not None else ""}

    cat_ids = {
        cid for cid in (complaint.category_id, complaint.suggested_category_id) if cid is not None
    }
    category_names: dict[int, str] = {}
    if cat_ids:
        category_names = {
            cat.id: cat.name
            for cat in session.scalars(select(Category).where(Category.id.in_(cat_ids)))
        }

    area_name: str | None = None
    if complaint.area_id is not None:
        area = session.get(AdministrativeArea, complaint.area_id)
        if area is not None:
            area_name = area.name

    files = list(
        session.scalars(
            select(ComplaintFile)
            .where(ComplaintFile.complaint_id == complaint.id)
            .order_by(ComplaintFile.id.asc())
        )
    )

    notes_query = select(WorkOrderNote).where(WorkOrderNote.work_order_id == wo.id)
    if context.scope is Scope.OWN:
        notes_query = notes_query.where(WorkOrderNote.visibility == "public")
    notes = list(
        session.scalars(
            notes_query.order_by(WorkOrderNote.created_at.asc(), WorkOrderNote.id.asc())
        )
    )
    author_ids = list({n.author_id for n in notes})
    authors_by_id: dict[int, User] = {}
    if author_ids:
        authors_by_id = {
            u.id: u for u in session.scalars(select(User).where(User.id.in_(author_ids)))
        }

    citation_rows = session.execute(
        select(WorkOrderCitation, PolicyChunk, PolicyVersion, PolicyDocument)
        .join(PolicyChunk, WorkOrderCitation.policy_chunk_id == PolicyChunk.id)
        .join(PolicyVersion, PolicyChunk.version_id == PolicyVersion.id)
        .join(PolicyDocument, PolicyVersion.document_id == PolicyDocument.id)
        .where(WorkOrderCitation.work_order_id == wo.id)
        .order_by(WorkOrderCitation.id.asc())
    ).all()
    citations: list[dict[str, Any]] = []
    for _cit, chunk, version, document in citation_rows:
        text = chunk.text.strip()
        excerpt = (
            text[: _MAX_CITATION_EXCERPT_CHARS - 3].rstrip() + "..."
            if len(text) > _MAX_CITATION_EXCERPT_CHARS
            else text
        )
        citations.append(
            {
                "chunk_id": chunk.id,
                "document_id": document.id,
                "document_title": document.title,
                "version_id": version.id,
                "version_label": version.version_label,
                "section": chunk.section,
                "heading_path": chunk.heading_path,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "excerpt": excerpt,
            }
        )

    assessment = session.scalars(
        select(PriorityAssessment)
        .where(
            PriorityAssessment.complaint_id == complaint.id,
            PriorityAssessment.is_current.is_(True),
        )
        .order_by(PriorityAssessment.id.desc())
    ).first()
    if assessment is None and wo.workflow_run_id is not None:
        assessment = session.scalars(
            select(PriorityAssessment).where(
                PriorityAssessment.workflow_run_id == wo.workflow_run_id
            )
        ).first()

    available_departments: list[dict[str, Any]] = []
    if context.scope is Scope.ALL:
        available_departments = [
            {"id": d.id, "name": d.name}
            for d in session.scalars(
                select(Department).where(Department.is_active.is_(True)).order_by(Department.name)
            )
        ]

    def _cat_ref(cid: int | None) -> dict[str, Any] | None:
        if cid is None:
            return None
        return {"id": cid, "name": category_names.get(cid, "")}

    summary_payload = _serialize_work_order_summary(wo, complaint, category_names, department_names)
    return {
        **summary_payload,
        "available_departments": available_departments,
        "workflow_run_id": wo.workflow_run_id,
        "created_by": wo.created_by,
        "recommended_actions": list(wo.recommended_actions or []),
        "resolution_note": wo.resolution_note,
        "return_reason": wo.return_reason,
        "complaint": {
            "id": complaint.id,
            "reference": complaint.reference,
            "status": complaint.status,
            "description": complaint.description,
            "category": _cat_ref(complaint.category_id),
            "suggested_category": _cat_ref(complaint.suggested_category_id),
            "latitude": complaint.latitude,
            "longitude": complaint.longitude,
            "location_source": complaint.location_source,
            "location_accuracy_m": (
                float(complaint.location_accuracy_m)
                if complaint.location_accuracy_m is not None
                else None
            ),
            "address_text": complaint.address_text,
            "area_id": complaint.area_id,
            "area_name": area_name,
            "priority_level": complaint.priority_level,
            "priority_score": (
                float(complaint.priority_score) if complaint.priority_score is not None else None
            ),
            "created_at": complaint.created_at,
            "updated_at": complaint.updated_at,
        },
        "files": [
            {
                "id": f.id,
                "original_name": f.original_name,
                "content_type": f.content_type,
                "media_kind": f.media_kind,
                "size_bytes": f.size_bytes,
                "purpose": f.purpose,
                "work_order_id": f.work_order_id,
                "created_at": f.created_at,
            }
            for f in files
        ],
        "notes": [
            {
                "id": n.id,
                "work_order_id": n.work_order_id,
                "author_id": n.author_id,
                "author_email": authors_by_id[n.author_id].email
                if n.author_id in authors_by_id
                else None,
                "author_role": authors_by_id[n.author_id].role
                if n.author_id in authors_by_id
                else None,
                "body": n.body,
                "visibility": n.visibility,
                "created_at": n.created_at,
            }
            for n in notes
        ],
        "citations": citations,
        "priority_assessment": (
            {
                "id": assessment.id,
                "complaint_id": assessment.complaint_id,
                "workflow_run_id": assessment.workflow_run_id,
                "config_version_id": assessment.config_version_id,
                "factors": assessment.factors,
                "score": float(assessment.score),
                "level": assessment.level,
                "is_current": assessment.is_current,
                "override_level": assessment.override_level,
                "override_reason": assessment.override_reason,
                "overridden_by": assessment.overridden_by,
                "overridden_at": assessment.overridden_at,
                "created_at": assessment.created_at,
            }
            if assessment is not None
            else None
        ),
    }


def _lock_work_order(session: Session, context: ScopeContext, work_order_id: int) -> WorkOrder:
    """Lock a visible work order. The complaint is locked first, as staff actions do."""
    found = work_orders_repo.get(session, context, work_order_id)
    if found is None:
        raise NotFoundError("That work order does not exist.")
    session.execute(
        select(Complaint.id).where(Complaint.id == found.complaint_id).with_for_update()
    )
    # Read again under the lock: the order may have been returned or moved meanwhile.
    wo = session.scalars(
        work_orders_repo.visible(context)
        .where(WorkOrder.id == work_order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if wo is None:
        raise NotFoundError("That work order does not exist.")
    return wo


def start_work_order(
    session: Session,
    context: ScopeContext,
    *,
    work_order_id: int,
    actor: User,
) -> WorkOrder:
    """Move an OPEN work order to IN_PROGRESS and transition complaint ASSIGNED -> IN_PROGRESS."""
    wo = _lock_work_order(session, context, work_order_id)
    if wo.status != "OPEN":
        raise ConflictError(
            "Only an open work order can be started.",
            code="invalid_transition",
        )

    lifecycle.change_status(
        session,
        complaint_id=wo.complaint_id,
        to_status="IN_PROGRESS",
        actor=actor,
        commit=False,
    )
    wo.status = "IN_PROGRESS"
    wo.started_at = datetime.now(UTC)
    session.flush()
    audit.record(
        session,
        action="work_order.start",
        entity_type="work_order",
        entity_id=wo.id,
        actor=actor,
        before={"status": "OPEN"},
        after={"status": "IN_PROGRESS", "complaint_id": wo.complaint_id},
    )
    session.commit()
    session.refresh(wo)
    return wo


def record_site_inspection(
    session: Session,
    context: ScopeContext,
    *,
    work_order_id: int,
    actor: User,
    ratings: Mapping[str, str],
) -> WorkOrder:
    """The department records factors nobody knew, and Python recalculates the priority.

    Only unknown factors can be filled in. A staff override keeps the level (BR-13).
    """
    wo = _lock_work_order(session, context, work_order_id)
    if wo.status not in ("OPEN", "IN_PROGRESS"):
        raise ConflictError("This work order is already closed.", code="invalid_status")
    assessment = session.scalars(
        select(PriorityAssessment)
        .where(
            PriorityAssessment.complaint_id == wo.complaint_id,
            PriorityAssessment.is_current.is_(True),
        )
        .with_for_update()
    ).first()
    unknown = {
        name
        for name, data in (assessment.factors if assessment else {}).items()
        if data.get("missing")
    }
    version = session.get(ConfigVersion, assessment.config_version_id) if assessment else None
    if assessment is None or version is None or not unknown:
        raise ConflictError("Nothing is left to inspect.", code="nothing_to_inspect")
    config = ScoringConfig.model_validate(version.content)
    if not ratings or not set(ratings) <= unknown:
        raise ValidationFailedError(fields={"ratings": "Rate only the unknown factors."})
    if not set(ratings.values()) <= set(config.rating_scale):
        raise ValidationFailedError(fields={"ratings": "Choose a rating from the list."})

    inputs = {
        name: FactorRatingInput(
            rating=data.get("rating"),
            numeric_value=data.get("value"),
            reason=str(data.get("reason") or ""),
            unavailable=bool(data.get("unavailable")),
        )
        for name, data in assessment.factors.items()
    }
    for name, rating in ratings.items():
        inputs[name] = FactorRatingInput(rating=rating, reason="Recorded at site inspection.")
    result = scoring.calculate_priority(config, version.id, inputs)

    before = {"priority_level": wo.priority_level, "score": float(assessment.score)}
    assessment.factors = dict(result.factors)
    assessment.score = result.score
    assessment.level = result.level
    complaint = session.get(Complaint, wo.complaint_id)
    if complaint is not None and assessment.override_level is None:
        complaint.priority_score = result.score
        complaint.priority_level = result.level
        wo.priority_level = result.level
    audit.record(
        session,
        action="work_order.site_inspection",
        entity_type="work_order",
        entity_id=wo.id,
        actor=actor,
        before=before,
        after={
            "ratings": dict(ratings),
            "priority_level": wo.priority_level,
            "score": float(result.score),
        },
    )
    session.commit()
    return wo


def add_work_order_note(
    session: Session,
    context: ScopeContext,
    *,
    work_order_id: int,
    actor: User,
    body: str,
    visibility: str = "internal",
) -> WorkOrderNote:
    """Add an internal or public note to a visible work order and mirror it on the timeline."""
    clean_body = body.strip() if body else ""
    if not clean_body:
        raise ValidationFailedError(fields={"body": "Enter a note."})
    if visibility not in VISIBILITIES:
        raise ValidationFailedError(fields={"visibility": "Choose internal or public."})

    wo = work_orders_repo.get(session, context, work_order_id)
    if wo is None:
        raise NotFoundError("That work order does not exist.")

    note = WorkOrderNote(
        work_order_id=wo.id,
        author_id=actor.id,
        body=clean_body,
        visibility=visibility,
    )
    session.add(note)
    session.flush()
    session.add(
        ComplaintEvent(
            complaint_id=wo.complaint_id,
            event_type="note",
            actor_id=actor.id,
            message=clean_body,
            visibility=visibility,
        )
    )
    audit.record(
        session,
        action="work_order.note",
        entity_type="work_order",
        entity_id=wo.id,
        actor=actor,
        after={
            "note_id": note.id,
            "visibility": visibility,
            "complaint_id": wo.complaint_id,
        },
    )
    session.commit()
    session.refresh(note)
    return note


def complete_work_order(
    session: Session,
    context: ScopeContext,
    settings: Settings,
    storage: FileStorage,
    *,
    work_order_id: int,
    actor: User,
    resolution_note: str,
    photo_file: IncomingFile | None = None,
) -> WorkOrder:
    """Complete an IN_PROGRESS work order with mandatory note and optional completion photo."""
    clean_note = resolution_note.strip() if resolution_note else ""
    if not clean_note:
        raise ValidationFailedError(fields={"resolution_note": "Enter a resolution note."})

    checked_photo: CheckedFile | None = None
    if photo_file is not None:
        try:
            checked_list = check_files([photo_file], settings)
        except UploadProblemError as problem:
            raise ValidationFailedError(
                problem.message, code=problem.code, fields={"photo": problem.message}
            ) from problem
        checked_photo = checked_list[0]
        if checked_photo.type.media_kind != "image":
            raise ValidationFailedError(
                "Upload a JPEG, PNG, or WebP photo.",
                code="unsupported_type",
                fields={"photo": "Upload a JPEG, PNG, or WebP photo."},
            )

    wo = _lock_work_order(session, context, work_order_id)
    if wo.status != "IN_PROGRESS":
        raise ConflictError(
            "Only an in-progress work order can be completed.",
            code="invalid_transition",
        )

    stored_key: str | None = None
    if checked_photo is not None:
        stored_key = new_storage_key("work_orders", checked_photo.type.extension)
        storage.save(stored_key, checked_photo.data)

    try:
        # Transition complaint first while wo.status is still IN_PROGRESS (active)
        # so lifecycle.OFFICER_MOVES sees the active work order for actor's department.
        lifecycle.change_status(
            session,
            complaint_id=wo.complaint_id,
            to_status="RESOLVED",
            actor=actor,
            commit=False,
        )
        wo.status = "COMPLETED"
        wo.resolution_note = clean_note
        wo.completed_at = datetime.now(UTC)

        session.add(
            ComplaintEvent(
                complaint_id=wo.complaint_id,
                event_type="resolution",
                actor_id=actor.id,
                message=clean_note,
                visibility="public",
            )
        )

        completion_file: ComplaintFile | None = None
        if checked_photo is not None and stored_key is not None:
            completion_file = ComplaintFile(
                complaint_id=wo.complaint_id,
                work_order_id=wo.id,
                uploaded_by=actor.id,
                storage_key=stored_key,
                original_name=checked_photo.name,
                content_type=checked_photo.type.content_type,
                media_kind=checked_photo.type.media_kind,
                size_bytes=len(checked_photo.data),
                checksum_sha256=sha256_hex(checked_photo.data),
                purpose="completion_evidence",
            )
            session.add(completion_file)

        session.flush()
        after_audit: dict[str, Any] = {
            "status": "COMPLETED",
            "complaint_id": wo.complaint_id,
            "resolution_note": clean_note,
        }
        if completion_file is not None:
            after_audit["completion_file_id"] = completion_file.id
        audit.record(
            session,
            action="work_order.complete",
            entity_type="work_order",
            entity_id=wo.id,
            actor=actor,
            before={"status": "IN_PROGRESS"},
            after=after_audit,
        )
        session.commit()
    except Exception:
        session.rollback()
        if stored_key is not None:
            storage.delete(stored_key)
        raise

    session.refresh(wo)
    return wo


def return_work_order(
    session: Session,
    context: ScopeContext,
    *,
    work_order_id: int,
    actor: User,
    reason: str,
) -> WorkOrder:
    """Return an active work order with a reason, cancelling it and opening staff review."""
    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValidationFailedError(
            fields={"reason": "Enter a reason for returning this work order."}
        )

    wo = _lock_work_order(session, context, work_order_id)
    if wo.status not in ACTIVE_WORK_ORDER_STATUSES:
        raise ConflictError(
            "Only an open or in-progress work order can be returned.",
            code="invalid_transition",
        )

    before_status = wo.status
    # Transition complaint first while wo.status is still active so OFFICER_MOVES passes.
    lifecycle.change_status(
        session,
        complaint_id=wo.complaint_id,
        to_status="UNDER_REVIEW",
        actor=actor,
        reason=clean_reason,
        commit=False,
    )
    wo.status = "CANCELLED"
    wo.return_reason = clean_reason
    session.flush()

    from app.services import review as review_service

    review_task = review_service.open_review_task(
        session,
        complaint_id=wo.complaint_id,
        workflow_run_id=None,
        step="work_order_returned",
        reasons=["work_order_returned"],
        detail=clean_reason,
        dedupe_key=f"work_order_returned:{wo.id}",
        commit=False,
    )
    audit.record(
        session,
        action="work_order.return",
        entity_type="work_order",
        entity_id=wo.id,
        actor=actor,
        before={"status": before_status},
        after={
            "status": "CANCELLED",
            "complaint_id": wo.complaint_id,
            "review_task_id": review_task.id,
        },
        reason=clean_reason,
    )
    session.commit()
    session.refresh(wo)
    return wo


def close_complaint(
    session: Session,
    context: ScopeContext,
    *,
    complaint_id: int,
    actor: User,
    note: str | None = None,
) -> Complaint:
    """Close a RESOLVED complaint (citizen confirmation or staff/admin closure)."""
    visible = complaints_repo.get(session, context, complaint_id)
    if visible is None:
        raise NotFoundError("That complaint does not exist.")
    # Only finished work is closed here. A complaint under review is closed by declining a
    # reopen request (T19), which goes through the review.
    session.refresh(visible, with_for_update=True)
    if visible.status != "RESOLVED":
        raise ConflictError("Only a resolved complaint can be closed.", code="invalid_transition")

    clean_note = note.strip() if note and note.strip() else None
    complaint = lifecycle.change_status(
        session,
        complaint_id=complaint_id,
        to_status="CLOSED",
        actor=actor,
        reason=clean_note,
        commit=True,
    )
    session.refresh(complaint)
    return complaint


def reopen_complaint(
    session: Session,
    context: ScopeContext,
    *,
    complaint_id: int,
    citizen: User,
    reason: str,
) -> Complaint:
    """Citizen requests reopening of a RESOLVED complaint, opening a staff review task."""
    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValidationFailedError(
            fields={"reason": "Enter a reason for reopening this complaint."}
        )
    if complaints_repo.get(session, context, complaint_id) is None:
        raise NotFoundError("That complaint does not exist.")

    complaint = lifecycle.change_status(
        session,
        complaint_id=complaint_id,
        to_status="UNDER_REVIEW",
        actor=citizen,
        reason=clean_reason,
        commit=False,
    )

    from app.services import review as review_service

    review_service.open_review_task(
        session,
        complaint_id=complaint.id,
        workflow_run_id=None,
        step="reopen_request",
        reasons=["reopen_requested"],
        detail=clean_reason,
        dedupe_key=None,
        commit=False,
    )
    session.commit()
    session.refresh(complaint)
    return complaint


def override_complaint_fields(
    session: Session,
    *,
    complaint_id: int,
    actor: User,
    category_id: int | None = None,
    priority_level: str | None = None,
    department_id: int | None = None,
    reason: str,
) -> Complaint:
    """Staff/Admin override of category, priority_level, or active work order department."""
    if scope_for(actor.role, Permission.CHANGE_COMPLAINT_FIELDS) is Scope.NONE:
        raise PermissionDeniedError()

    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValidationFailedError(fields={"reason": "A reason is required."})

    if category_id is None and priority_level is None and department_id is None:
        raise ValidationFailedError(fields={"request": "Choose at least one field to override."})

    fields: dict[str, str] = {}
    if category_id is not None:
        cat = session.get(Category, category_id)
        if cat is None or not cat.is_active:
            fields["category_id"] = "Choose an active category."
    if priority_level is not None and priority_level not in PRIORITY_LEVELS:
        fields["priority_level"] = "Choose low, medium, high, or critical."
    if department_id is not None:
        dept = session.get(Department, department_id)
        if dept is None or not dept.is_active:
            fields["department_id"] = "Choose an active department."
    if fields:
        raise ValidationFailedError(fields=fields)

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    if complaint.status in lifecycle.TERMINAL:
        raise ConflictError(
            "Cannot override fields on a complaint in a final status.",
            code="invalid_transition",
        )

    active_wo = session.scalars(
        select(WorkOrder)
        .where(
            WorkOrder.complaint_id == complaint.id,
            WorkOrder.status.in_(ACTIVE_WORK_ORDER_STATUSES),
        )
        .with_for_update()
    ).first()

    if department_id is not None and active_wo is None:
        raise ConflictError(
            "There is no active work order to reassign to another department.",
            code="no_active_work_order",
        )

    paused_run = session.scalars(
        select(WorkflowRun.id).where(
            WorkflowRun.complaint_id == complaint.id,
            WorkflowRun.status.in_(ACTIVE_RUN_STATUSES),
        )
    ).first()
    if paused_run is not None and active_wo is None:
        # Approving the run would write the AI values over this change (BR-06).
        raise ConflictError(
            "This complaint is still being processed. Make the change in its review.",
            code="review_in_progress",
        )

    before: dict[str, Any] = {
        "category_id": complaint.category_id,
        "priority_level": complaint.priority_level,
        "department_id": active_wo.department_id if active_wo is not None else None,
    }
    after: dict[str, Any] = dict(before)
    now = datetime.now(UTC)

    if category_id is not None:
        complaint.category_id = category_id
        after["category_id"] = category_id

    if priority_level is not None:
        complaint.priority_level = priority_level
        after["priority_level"] = priority_level
        if active_wo is not None:
            active_wo.priority_level = priority_level
        assessment = session.scalars(
            select(PriorityAssessment)
            .where(
                PriorityAssessment.complaint_id == complaint.id,
                PriorityAssessment.is_current.is_(True),
            )
            .with_for_update()
        ).first()
        if assessment is not None:
            assessment.override_level = priority_level
            assessment.override_reason = clean_reason
            assessment.overridden_by = actor.id
            assessment.overridden_at = now

    if department_id is not None and active_wo is not None:
        moved = active_wo.department_id != department_id
        active_wo.department_id = department_id
        after["department_id"] = department_id
        if moved:
            _notify_officers(session, active_wo, moved=True)

    session.add(
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type="override",
            actor_id=actor.id,
            message=clean_reason,
            visibility="internal",
        )
    )
    audit.record(
        session,
        action="complaint.override",
        entity_type="complaint",
        entity_id=complaint.id,
        actor=actor,
        before=before,
        after=after,
        reason=clean_reason,
    )
    session.commit()
    session.refresh(complaint)
    return complaint


def manual_assign_complaint(
    session: Session,
    *,
    complaint_id: int,
    department_id: int,
    title: str,
    summary: str,
    actor: User,
    priority_level: str | None = None,
    category_id: int | None = None,
    reason: str | None = None,
) -> WorkOrder:
    """Manually assign a complaint under review, creating a work order and closing open tasks."""
    if scope_for(actor.role, Permission.DECIDE_REVIEW_TASKS) is Scope.NONE:
        raise PermissionDeniedError()

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")

    resolved_priority = priority_level or complaint.priority_level or "medium"
    wo = create_manual_work_order(
        session,
        complaint_id=complaint_id,
        department_id=department_id,
        title=title,
        summary=summary,
        priority_level=resolved_priority,
        actor=actor,
        reason=reason,
        category_id=category_id,
        commit=False,
    )

    for task in session.scalars(
        select(ReviewTask)
        .where(ReviewTask.complaint_id == complaint.id, ReviewTask.status == "open")
        .with_for_update()
    ):
        task.status = "cancelled"

    for info_req in session.scalars(
        select(InformationRequest)
        .where(
            InformationRequest.complaint_id == complaint.id,
            InformationRequest.status == "open",
        )
        .with_for_update()
    ):
        info_req.status = "cancelled"

    session.commit()
    session.refresh(wo)
    return wo


def handle_duplicate_cascade(
    session: Session,
    *,
    primary_complaint_id: int,
    actor: User | None = None,
    commit: bool = True,
) -> list[Complaint]:
    """Handle EC-13 when a primary complaint is rejected or withdrawn with linked duplicates."""
    primary = session.get(Complaint, primary_complaint_id)
    if primary is None:
        raise NotFoundError("That complaint does not exist.")

    children = list(
        session.scalars(
            select(Complaint)
            .where(
                Complaint.primary_complaint_id == primary_complaint_id,
                Complaint.status == "DUPLICATE",
            )
            .order_by(Complaint.id.asc())
            .with_for_update()
        )
    )
    if not children:
        return []

    from app.services import review as review_service

    staff_users = list(
        session.scalars(select(User).where(User.role == "staff", User.is_active.is_(True)))
    )

    reason_text = (
        f"Primary complaint {primary.reference} was {primary.status.lower()}. "
        "Choose a new primary complaint or handle this complaint directly."
    )
    for child in children:
        child.primary_complaint_id = None
        lifecycle.change_status(
            session,
            complaint_id=child.id,
            to_status="UNDER_REVIEW",
            actor=None,
            commit=False,
        )
        audit.record(
            session,
            action="complaint.duplicate_cascade",
            entity_type="complaint",
            entity_id=child.id,
            actor=actor,
            before={"primary_complaint_id": primary.id},
            after={"primary_complaint_id": None},
            reason=reason_text,
        )
        review_service.open_review_task(
            session,
            complaint_id=child.id,
            workflow_run_id=None,
            step="duplicate_primary_closed",
            reasons=["primary_complaint_closed"],
            detail=reason_text,
            dedupe_key=f"duplicate_cascade:{primary.id}:{child.id}",
            commit=False,
        )

        for staff_user in staff_users:
            dedupe_key = f"duplicate_cascade:{primary.id}:{child.id}:{staff_user.id}"
            existing_notif = session.scalars(
                select(Notification).where(Notification.dedupe_key == dedupe_key)
            ).first()
            if existing_notif is None:
                session.add(
                    Notification(
                        user_id=staff_user.id,
                        complaint_id=child.id,
                        event_type="duplicate_primary_closed",
                        message=(
                            f"Duplicate complaint {child.reference} needs review because primary "
                            f"complaint {primary.reference} was {primary.status.lower()}."
                        ),
                        dedupe_key=dedupe_key,
                    )
                )

    session.flush()
    if commit:
        session.commit()
        for child in children:
            session.refresh(child)
    return children


__all__ = [
    "add_work_order_note",
    "close_complaint",
    "complete_work_order",
    "create_manual_work_order",
    "create_work_order_from_run",
    "get_work_order_detail",
    "handle_duplicate_cascade",
    "list_work_orders_scoped",
    "manual_assign_complaint",
    "override_complaint_fields",
    "reopen_complaint",
    "return_work_order",
    "start_work_order",
]
