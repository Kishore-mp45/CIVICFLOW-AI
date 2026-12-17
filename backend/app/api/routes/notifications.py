"""In-app user notification routes (P11-T06)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.schemas.analytics import (
    MarkAllReadOut,
    NotificationOut,
    NotificationPageOut,
    UnreadCountOut,
)
from app.services import notification as service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationPageOut)
def list_notifications(
    user: CurrentUser,
    db: DbSession,
    unread_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> NotificationPageOut:
    """List the signed-in user's notifications, newest first."""
    paged = service.list_notifications(
        db,
        user.id,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )
    return NotificationPageOut(
        items=[NotificationOut.model_validate(item) for item in paged.items],
        total=paged.total,
        page=paged.page,
        page_size=paged.page_size,
    )


@router.get("/unread-count", response_model=UnreadCountOut)
def get_unread_count(user: CurrentUser, db: DbSession) -> UnreadCountOut:
    """Return the signed-in user's unread notification count."""
    return UnreadCountOut(unread_count=service.unread_count(db, user.id))


@router.post("/read-all", response_model=MarkAllReadOut)
def mark_all_notifications_read(user: CurrentUser, db: DbSession) -> MarkAllReadOut:
    """Mark every unread notification of the signed-in user as read."""
    return MarkAllReadOut(updated=service.mark_all_read(db, user.id))


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    user: CurrentUser,
    db: DbSession,
) -> NotificationOut:
    """Mark one notification belonging to the signed-in user as read."""
    item = service.mark_read(db, user.id, notification_id)
    if item is None:
        raise NotFoundError("That notification does not exist.")
    return NotificationOut.model_validate(item)
