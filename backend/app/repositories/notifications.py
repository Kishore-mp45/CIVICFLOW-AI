from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.models import Notification
from app.repositories.pagination import DEFAULT_PAGE_SIZE, Page, paginate


def list_for_user(
    session: Session,
    user_id: int,
    *,
    unread_only: bool = False,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> Page[Notification]:
    """A user's own notifications. There is no way to ask for anyone else's."""
    query = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    query = query.order_by(Notification.created_at.desc(), Notification.id.desc())
    return paginate(session, query, page=page, page_size=page_size)


def unread_count(session: Session, user_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


def mark_all_read(session: Session, user_id: int) -> int:
    """Mark every unread notification of the user as read. Returns how many changed."""
    result = session.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    return result.rowcount or 0  # type: ignore[attr-defined]


def mark_read(session: Session, user_id: int, notification_id: int) -> bool:
    """Mark one of the user's notifications as read. False if it is not theirs or is missing."""
    result = session.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == user_id)
        .values(read_at=func.coalesce(Notification.read_at, func.now()))
    )
    return (result.rowcount or 0) > 0  # type: ignore[attr-defined]
