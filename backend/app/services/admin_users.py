"""User management by Admins."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.db.models import PasswordResetToken, User
from app.repositories import departments, reset_tokens, users
from app.services import audit
from app.services.identity import email_taken, normalize_email


def _snapshot(user: User) -> dict[str, Any]:
    return {"role": user.role, "department_id": user.department_id, "is_active": user.is_active}


def _check_department(session: Session, role: str, department_id: int | None) -> None:
    """Officers belong to one active department. Nobody else belongs to a department."""
    if role == "officer":
        if department_id is None:
            raise ValidationFailedError(fields={"department_id": "Choose a department."})
        department = departments.get_by_id(session, department_id)
        if department is None or not department.is_active:
            raise ValidationFailedError(
                fields={"department_id": "Choose a department that exists and is active."}
            )
    elif department_id is not None:
        raise ValidationFailedError(
            fields={"department_id": "Only Department Officers belong to a department."}
        )


def issue_code(
    session: Session, settings: Settings, user: User, actor: User
) -> tuple[str, datetime]:
    """Make a single-use code for `user`, replacing any unused one. The caller commits."""
    reset_tokens.delete_unused_for_user(session, user.id)
    code = security.generate_reset_code()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.reset_code_expiry_minutes)
    session.add(
        PasswordResetToken(
            user_id=user.id,
            code_hash=security.hash_reset_code(code),
            created_by=actor.id,
            expires_at=expires_at,
        )
    )
    audit.record(
        session,
        action="user.reset_code_issued",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        after={"expires_at": expires_at.isoformat()},
    )
    return code, expires_at


def create_user(
    session: Session,
    settings: Settings,
    *,
    actor: User,
    email: str,
    role: str,
    department_id: int | None,
) -> tuple[User, str, datetime]:
    """Create an account with no password. The returned code lets the user choose one."""
    _check_department(session, role, department_id)
    email = normalize_email(email)
    if users.get_by_email(session, email):
        raise email_taken()

    user = User(email=email, password_hash=None, role=role, department_id=department_id)
    session.add(user)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise email_taken() from error

    audit.record(
        session,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        after=_snapshot(user),
    )
    code, expires_at = issue_code(session, settings, user, actor)
    session.commit()
    return user, code, expires_at


def update_user(session: Session, *, actor: User, user_id: int, changes: dict[str, Any]) -> User:
    """Change a user's role, department or active status. Takes effect immediately."""
    user = users.get_by_id_for_update(session, user_id)
    if user is None:
        raise NotFoundError("That user does not exist.")

    before = _snapshot(user)
    new_role = changes.get("role", user.role)
    new_active = changes.get("is_active", user.is_active)
    if "department_id" in changes:
        new_department = changes["department_id"]
    elif new_role != "officer":
        new_department = None  # leaving the officer role also leaves the department
    else:
        new_department = user.department_id
    _check_department(session, new_role, new_department)

    after = {"role": new_role, "department_id": new_department, "is_active": new_active}
    if after == before:
        return user

    if user.role == "admin" and user.is_active and (new_role != "admin" or not new_active):
        if user.id == actor.id and new_role != "admin":
            raise ConflictError("You cannot remove your own Admin role.", code="cannot_demote_self")
        if len(users.lock_active_admin_ids(session)) <= 1:
            raise ConflictError(
                "There must always be at least one active Admin.", code="last_admin"
            )

    user.role = new_role
    user.department_id = new_department
    user.is_active = new_active
    user.token_version += 1  # ends the user's current logins straight away
    audit.record(
        session,
        action="user.update",
        entity_type="user",
        entity_id=user.id,
        actor=actor,
        before=before,
        after=after,
    )
    session.commit()
    return user


def issue_reset_code(
    session: Session, settings: Settings, *, actor: User, user_id: int
) -> tuple[str, datetime]:
    user = users.get_by_id_for_update(session, user_id)
    if user is None:
        raise NotFoundError("That user does not exist.")
    if not user.is_active:
        raise ConflictError("This account is deactivated.", code="user_inactive")
    code, expires_at = issue_code(session, settings, user, actor)
    session.commit()
    return code, expires_at
