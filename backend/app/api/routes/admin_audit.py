"""Admin audit trail search route (P11-T08)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Access, DbSession, require_permission
from app.core.permissions import Permission
from app.repositories import analytics as repo
from app.schemas.analytics import AuditLogOut, AuditLogPageOut

router = APIRouter(prefix="/admin/audit", tags=["admin"])

ViewAuditTrail = Annotated[Access, Depends(require_permission(Permission.VIEW_AUDIT_TRAIL))]


@router.get("", response_model=AuditLogPageOut)
def list_audit_logs(
    db: DbSession,
    _access: ViewAuditTrail,
    complaint_id: Annotated[int | None, Query(ge=1)] = None,
    actor_id: Annotated[int | None, Query(ge=1)] = None,
    complaint_reference: Annotated[str | None, Query(max_length=40)] = None,
    actor_email: Annotated[str | None, Query(max_length=320)] = None,
    action: Annotated[str | None, Query(max_length=100)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AuditLogPageOut:
    """Search append-only audit logs by complaint, actor, action, and date range."""
    paged = repo.search_audit_logs(
        db,
        complaint_id=complaint_id,
        actor_id=actor_id,
        complaint_reference=complaint_reference,
        actor_email=actor_email,
        action=action,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return AuditLogPageOut(
        items=[
            AuditLogOut(
                id=record.entry.id,
                created_at=record.entry.created_at,
                actor_id=record.entry.actor_id,
                actor_email=record.actor_email,
                actor_role=record.entry.actor_role,
                action=record.entry.action,
                entity_type=record.entry.entity_type,
                entity_id=record.entry.entity_id,
                before=record.entry.before,
                after=record.entry.after,
                reason=record.entry.reason,
                request_id=record.entry.request_id,
            )
            for record in paged.items
        ],
        total=paged.total,
        page=paged.page,
        page_size=paged.page_size,
    )
