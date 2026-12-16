"""Complaint queries. Every read goes through `visible()`, which applies the user's scope."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, Select, exists, false, select
from sqlalchemy.orm import Session

from app.core.permissions import Scope
from app.db.models import Complaint, ComplaintEvent, ComplaintFile, WorkOrder
from app.repositories.pagination import DEFAULT_PAGE_SIZE, Page, escape_like, paginate
from app.repositories.scope import ScopeContext


def _in_scope(context: ScopeContext) -> ColumnElement[bool]:
    match context.scope:
        case Scope.ALL:
            return Complaint.id.is_not(None)
        case Scope.OWN:
            return Complaint.citizen_id == context.user_id
        case Scope.DEPARTMENT:
            if context.department_id is None:
                return false()
            # A department sees a complaint that has, or ever had, a work order with it.
            return exists().where(
                WorkOrder.complaint_id == Complaint.id,
                WorkOrder.department_id == context.department_id,
            )
        case _:
            return false()


def visible(context: ScopeContext) -> Select[Complaint]:
    """Complaints this user may see. Build every complaint query on this."""
    return select(Complaint).where(_in_scope(context))


def get(session: Session, context: ScopeContext, complaint_id: int) -> Complaint | None:
    """The complaint, or None if it does not exist or is outside the user's scope.

    Callers answer "not found" in both cases, so the existence of a record is never revealed.
    """
    return session.scalars(visible(context).where(Complaint.id == complaint_id)).first()


def get_by_reference(session: Session, context: ScopeContext, reference: str) -> Complaint | None:
    return session.scalars(visible(context).where(Complaint.reference == reference)).first()


def list_complaints(
    session: Session,
    context: ScopeContext,
    *,
    statuses: Sequence[str] | None = None,
    category_id: int | None = None,
    area_id: int | None = None,
    search: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> Page[Complaint]:
    query = visible(context)
    if statuses:
        query = query.where(Complaint.status.in_(statuses))
    if category_id is not None:
        query = query.where(Complaint.category_id == category_id)
    if area_id is not None:
        query = query.where(Complaint.area_id == area_id)
    if search:
        pattern = f"%{escape_like(search.strip())}%"
        query = query.where(
            Complaint.description.ilike(pattern, escape="\\")
            | Complaint.reference.ilike(pattern, escape="\\")
        )
    if created_from is not None:
        query = query.where(Complaint.created_at >= created_from)
    if created_to is not None:
        query = query.where(Complaint.created_at < created_to)
    # Newest first; the id breaks ties, so a page never repeats or skips a row.
    query = query.order_by(Complaint.created_at.desc(), Complaint.id.desc())
    return paginate(session, query, page=page, page_size=page_size)


def timeline(
    session: Session, context: ScopeContext, complaint_id: int
) -> list[ComplaintEvent] | None:
    """The complaint's events, oldest first. None if the complaint is not visible.

    A citizen only sees public events; staff and officers also see internal ones.
    """
    if get(session, context, complaint_id) is None:
        return None
    query = select(ComplaintEvent).where(ComplaintEvent.complaint_id == complaint_id)
    if context.scope is Scope.OWN:
        query = query.where(ComplaintEvent.visibility == "public")
    return list(session.scalars(query.order_by(ComplaintEvent.created_at, ComplaintEvent.id)))


def files(session: Session, context: ScopeContext, complaint_id: int) -> list[ComplaintFile] | None:
    """The complaint's files, or None if the complaint is not visible."""
    if get(session, context, complaint_id) is None:
        return None
    return list(
        session.scalars(
            select(ComplaintFile)
            .where(ComplaintFile.complaint_id == complaint_id)
            .order_by(ComplaintFile.id)
        )
    )


def get_file(session: Session, context: ScopeContext, file_id: int) -> ComplaintFile | None:
    """One file, only if its complaint is visible."""
    return session.scalars(
        select(ComplaintFile)
        .join(Complaint, Complaint.id == ComplaintFile.complaint_id)
        .where(ComplaintFile.id == file_id, _in_scope(context))
    ).first()
