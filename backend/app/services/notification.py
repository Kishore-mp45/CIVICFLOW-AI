"""In-app notification service (P11-T06)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Notification
from app.repositories import notifications as repo
from app.repositories.pagination import DEFAULT_PAGE_SIZE, Page


def create_notification(
    session: Session,
    *,
    user_id: int,
    complaint_id: int | None,
    event_type: str,
    message: str,
    dedupe_key: str | None = None,
) -> Notification | None:
    """Create an in-app notification idempotently on ``dedupe_key``.

    Returns ``None`` if a notification with the same ``dedupe_key`` already exists.
    The caller owns the outer transaction; a savepoint guards against concurrent inserts.
    """
    clean_key = dedupe_key.strip() if dedupe_key is not None else None
    if clean_key == "":
        clean_key = None

    if clean_key is not None:
        existing = session.scalars(
            select(Notification).where(Notification.dedupe_key == clean_key)
        ).first()
        if existing is not None:
            return None

    item = Notification(
        user_id=user_id,
        complaint_id=complaint_id,
        event_type=event_type,
        message=message,
        dedupe_key=clean_key,
    )
    try:
        with session.begin_nested():
            session.add(item)
            session.flush()
    except IntegrityError:
        return None
    return item


def list_notifications(
    session: Session,
    user_id: int,
    *,
    unread_only: bool = False,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> Page[Notification]:
    """Return paginated notifications belonging to ``user_id``."""
    return repo.list_for_user(
        session,
        user_id,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )


def unread_count(session: Session, user_id: int) -> int:
    """Return the count of unread notifications for ``user_id``."""
    return repo.unread_count(session, user_id)


def mark_all_read(session: Session, user_id: int, *, commit: bool = True) -> int:
    """Mark all of ``user_id``'s unread notifications as read. Returns how many changed."""
    changed = repo.mark_all_read(session, user_id)
    if commit:
        session.commit()
    else:
        session.flush()
    return changed


def mark_read(
    session: Session,
    user_id: int,
    notification_id: int,
    *,
    commit: bool = True,
) -> Notification | None:
    """Mark one of ``user_id``'s notifications as read. Returns None if missing or not theirs."""
    updated = repo.mark_read(session, user_id, notification_id)
    if not updated:
        return None
    if commit:
        session.commit()
    else:
        session.flush()
    return session.get(Notification, notification_id)
