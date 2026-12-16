"""Creating the very first Admin, before anyone can sign in to create accounts."""

from sqlalchemy.orm import Session

from app.core import security
from app.core.errors import ConflictError, ValidationFailedError
from app.db.models import User
from app.repositories import users
from app.schemas.auth import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from app.services import audit
from app.services.identity import email_taken, normalize_email


def create_first_admin(
    session: Session, *, email: str, password: str, allow_additional: bool = False
) -> User:
    """Create an Admin account. Refuses if an active Admin already exists, unless told not to.

    This is a command-line tool for the person who installs the system. Everyone after the
    first Admin is created through the Admin screens.
    """
    if not (PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH):
        raise ValidationFailedError(
            f"The password must be {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters long."
        )
    email = normalize_email(email)
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise ValidationFailedError("That does not look like an email address.")
    if users.get_by_email(session, email):
        raise email_taken()
    if not allow_additional and users.lock_active_admin_ids(session):
        raise ConflictError(
            "An active Admin already exists. Use the Admin screens to add more, "
            "or pass --allow-additional.",
            code="admin_exists",
        )

    user = User(
        email=email, password_hash=security.hash_password(password), role="admin", is_active=True
    )
    session.add(user)
    session.flush()
    audit.record(
        session,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        after={"role": "admin", "is_active": True},
        reason="First Admin created from the command line",
    )
    session.commit()
    return user
