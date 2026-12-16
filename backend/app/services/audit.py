"""The audit trail. Entries are written inside the caller's transaction, so an action and
its record are saved together or not at all."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import mask_sensitive, request_id_var
from app.db.models import AuditLog, User


def record(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: int | str | None = None,
    actor: User | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    """Add an audit entry. The caller commits. Sensitive keys are masked as a safety net."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before=mask_sensitive(before) if before is not None else None,
        after=mask_sensitive(after) if after is not None else None,
        reason=reason,
        request_id=request_id_var.get(),
    )
    session.add(entry)
    return entry
