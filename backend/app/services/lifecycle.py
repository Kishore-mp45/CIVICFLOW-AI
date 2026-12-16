"""The complaint lifecycle: the one place that changes a complaint's status.

The allowed moves are the table `TRANSITIONS` (PROJECT_REQUIREMENTS.md, Section 8.3). Every
change locks the complaint, checks who is asking, and writes the timeline entry and the audit
record in the same transaction. Nothing else in the application may set `complaint.status`.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailedError,
)
from app.db.models import Complaint, ComplaintEvent, User, WorkOrder
from app.db.models.constants import ACTIVE_WORK_ORDER_STATUSES
from app.services import audit, notification

SYSTEM = "system"
TERMINAL = {"CLOSED", "REJECTED", "DUPLICATE", "WITHDRAWN"}


@dataclass(frozen=True)
class Transition:
    code: str
    sources: frozenset[str]
    target: str
    actors: frozenset[str]  # "system" or a role
    message: str  # shown to the citizen
    reason_required: bool = False
    reason_public: bool = False  # whether the citizen sees the reason
    citizen_must_own: bool = True


def _t(code: str, sources: str, target: str, actors: str, message: str, **kw: bool) -> Transition:
    return Transition(
        code, frozenset(sources.split("|")), target, frozenset(actors.split("|")), message, **kw
    )


_ALL_OPEN = "SUBMITTED|PROCESSING|NEEDS_INFO|UNDER_REVIEW"
TRANSITIONS: tuple[Transition, ...] = (
    _t("T2", "SUBMITTED", "PROCESSING", SYSTEM, "Your complaint is being processed."),
    _t("T3", "PROCESSING", "NEEDS_INFO", SYSTEM, "More information is needed from you."),
    _t("T4", "NEEDS_INFO", "PROCESSING", "citizen", "Thank you. Your reply was received."),
    _t(
        "T5",
        "NEEDS_INFO",
        "UNDER_REVIEW",
        SYSTEM,
        "No reply was received, so staff will review your complaint.",
    ),
    _t("T6", "PROCESSING", "UNDER_REVIEW", SYSTEM, "Your complaint is waiting for a staff review."),
    _t(
        "T7",
        "UNDER_REVIEW",
        "PROCESSING",
        "staff|admin",
        "Staff reviewed your complaint. Processing continues.",
    ),
    _t("T8", "UNDER_REVIEW", "NEEDS_INFO", "staff|admin", "Staff need more information from you."),
    _t(
        "T9",
        "UNDER_REVIEW",
        "REJECTED",
        "staff|admin",
        "Your complaint was rejected.",
        reason_required=True,
        reason_public=True,
    ),
    _t(
        "T10",
        "UNDER_REVIEW",
        "DUPLICATE",
        "staff|admin",
        "This complaint matches an earlier report and is now linked to it.",
    ),
    _t("T11", "PROCESSING", "ASSIGNED", SYSTEM, "Your complaint was assigned to a department."),
    _t(
        "T12",
        "UNDER_REVIEW",
        "ASSIGNED",
        "staff|admin",
        "Your complaint was assigned to a department.",
    ),
    _t("T13", "ASSIGNED", "IN_PROGRESS", "officer", "Work on your complaint has started."),
    _t(
        "T14",
        "ASSIGNED|IN_PROGRESS",
        "UNDER_REVIEW",
        "officer",
        "Your complaint is being reassigned.",
        reason_required=True,
    ),
    _t(
        "T15",
        "IN_PROGRESS",
        "RESOLVED",
        "officer",
        "The work is finished. Please confirm that the problem is fixed.",
    ),
    _t("T16", "RESOLVED", "CLOSED", "citizen|staff|admin", "Your complaint was closed."),
    _t(
        "T17",
        "RESOLVED",
        "UNDER_REVIEW",
        "citizen",
        "Your request to reopen was received.",
        reason_required=True,
        reason_public=True,
    ),
    _t("T18", _ALL_OPEN, "WITHDRAWN", "citizen", "You withdrew this complaint."),
    _t(
        "T19",
        "UNDER_REVIEW",
        "CLOSED",
        "staff|admin",
        "Your request to reopen was reviewed and the complaint stays closed.",
        reason_required=True,
        reason_public=True,
    ),
    _t(
        "T20",
        "DUPLICATE",
        "UNDER_REVIEW",
        SYSTEM,
        "The earlier report yours was linked to was closed without work, "
        "so staff will review your complaint.",
    ),
)
_BY_MOVE = {(source, t.target): t for t in TRANSITIONS for source in t.sources}
OFFICER_MOVES = {"T13", "T14", "T15"}


def find_transition(source: str, target: str) -> Transition | None:
    return _BY_MOVE.get((source, target))


def _count_work_orders(
    session: Session,
    complaint_id: int,
    *,
    department_id: int | None = None,
    active_only: bool = False,
) -> int:
    query = (
        select(func.count()).select_from(WorkOrder).where(WorkOrder.complaint_id == complaint_id)
    )
    if department_id is not None:
        query = query.where(WorkOrder.department_id == department_id)
    if active_only:
        query = query.where(WorkOrder.status.in_(ACTIVE_WORK_ORDER_STATUSES))
    return session.scalar(query) or 0


def record_created(session: Session, complaint: Complaint, actor: User) -> None:
    """The first timeline entry (transition T1). The complaint row itself is made by the caller."""
    session.add(
        ComplaintEvent(
            complaint_id=complaint.id,
            event_type="created",
            to_status="SUBMITTED",
            actor_id=actor.id,
            message=f"Your complaint was received. Its reference is {complaint.reference}.",
        )
    )
    audit.record(
        session,
        action="complaint.create",
        entity_type="complaint",
        entity_id=complaint.id,
        actor=actor,
        after={"status": "SUBMITTED", "reference": complaint.reference},
    )


def change_status(
    session: Session,
    *,
    complaint_id: int,
    to_status: str,
    actor: User | None,
    reason: str | None = None,
    commit: bool = True,
) -> Complaint:
    """Move a complaint to `to_status`. `actor=None` means the system itself."""
    # Read the row as it is now: a copy loaded earlier in this request may be out of date.
    session.flush()
    complaint = session.scalars(
        select(Complaint)
        .where(Complaint.id == complaint_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")

    transition = find_transition(complaint.status, to_status)
    if transition is None:
        raise ConflictError(
            f"This complaint cannot move from {complaint.status} to {to_status}.",
            code="invalid_transition",
        )
    who = SYSTEM if actor is None else actor.role
    if who not in transition.actors:
        raise PermissionDeniedError()
    if (
        who == "citizen"
        and transition.citizen_must_own
        and complaint.citizen_id != (actor.id if actor else None)
    ):
        raise PermissionDeniedError()
    if transition.reason_required and not (reason and reason.strip()):
        raise ValidationFailedError(fields={"reason": "A reason is required."})

    if transition.code == "T18" and _count_work_orders(session, complaint.id) > 0:
        raise ConflictError(
            "Work has already been assigned, so this complaint can no longer be withdrawn.",
            code="work_assigned",
        )
    if transition.code == "T10" and complaint.primary_complaint_id is None:
        raise ConflictError(
            "Choose the complaint this one duplicates first.", code="primary_required"
        )
    if transition.code in OFFICER_MOVES:
        department = actor.department_id if actor else None
        if department is None or not _count_work_orders(
            session, complaint.id, department_id=department, active_only=True
        ):
            raise PermissionDeniedError()

    before = complaint.status
    complaint.status = to_status
    message = transition.message
    if transition.reason_public and reason:
        message = f"{message} Reason: {reason.strip()}"
    event = ComplaintEvent(
        complaint_id=complaint.id,
        event_type="status_change",
        from_status=before,
        to_status=to_status,
        actor_id=actor.id if actor else None,
        message=message,
    )
    session.add(event)
    if reason and not transition.reason_public:
        session.add(
            ComplaintEvent(
                complaint_id=complaint.id,
                event_type="note",
                actor_id=actor.id if actor else None,
                message=reason.strip(),
                visibility="internal",
            )
        )
    audit.record(
        session,
        action="complaint.status_change",
        entity_type="complaint",
        entity_id=complaint.id,
        actor=actor,
        before={"status": before},
        after={"status": to_status, "transition": transition.code},
        reason=reason,
    )
    session.flush()
    notification.create_notification(
        session,
        user_id=complaint.citizen_id,
        complaint_id=complaint.id,
        event_type=f"complaint.{to_status.lower()}",
        message=f"{complaint.reference}: {message}",
        dedupe_key=f"status_event:{event.id}:{complaint.citizen_id}",
    )
    if commit:
        session.commit()
    return complaint
