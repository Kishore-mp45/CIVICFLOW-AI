"""Work order queries, limited to what the user's scope allows."""

from collections.abc import Sequence

from sqlalchemy import ColumnElement, Select, false, func, select
from sqlalchemy.orm import Session

from app.core.permissions import Scope
from app.db.models import WorkOrder
from app.db.models.constants import ACTIVE_WORK_ORDER_STATUSES
from app.repositories.pagination import DEFAULT_PAGE_SIZE, Page, paginate
from app.repositories.scope import ScopeContext


def _in_scope(context: ScopeContext) -> ColumnElement[bool]:
    match context.scope:
        case Scope.ALL:
            return WorkOrder.id.is_not(None)
        case Scope.DEPARTMENT:
            if context.department_id is None:
                return false()
            return WorkOrder.department_id == context.department_id
        case _:  # citizens never see work orders
            return false()


def visible(context: ScopeContext) -> Select[WorkOrder]:
    return select(WorkOrder).where(_in_scope(context))


def get(session: Session, context: ScopeContext, work_order_id: int) -> WorkOrder | None:
    return session.scalars(visible(context).where(WorkOrder.id == work_order_id)).first()


def list_work_orders(
    session: Session,
    context: ScopeContext,
    *,
    statuses: Sequence[str] | None = None,
    department_id: int | None = None,
    complaint_id: int | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> Page[WorkOrder]:
    query = visible(context)
    if statuses:
        query = query.where(WorkOrder.status.in_(statuses))
    if department_id is not None:
        query = query.where(WorkOrder.department_id == department_id)
    if complaint_id is not None:
        query = query.where(WorkOrder.complaint_id == complaint_id)
    query = query.order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc())
    return paginate(session, query, page=page, page_size=page_size)


def count_active_for_department(session: Session, department_id: int) -> int:
    """Open or in-progress work orders. A department with any cannot be deactivated (EC-15)."""
    return (
        session.scalar(
            select(func.count())
            .select_from(WorkOrder)
            .where(
                WorkOrder.department_id == department_id,
                WorkOrder.status.in_(ACTIVE_WORK_ORDER_STATUSES),
            )
        )
        or 0
    )
