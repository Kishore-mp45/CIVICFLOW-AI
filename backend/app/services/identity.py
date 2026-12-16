"""Registration, login and password reset."""

from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.core.errors import (
    AppError,
    ConflictError,
    InvalidCredentialsError,
)
from app.db.models import User
from app.repositories import reset_tokens, users
from app.services import audit, rate_limit

EMAIL_TAKEN_MESSAGE = "This email is already registered."


class InvalidResetCodeError(AppError):
    status_code = 400
    code = "invalid_code"
    default_message = "This code is not valid or has expired."


def normalize_email(email: str) -> str:
    return email.strip().lower()


def email_taken() -> ConflictError:
    return ConflictError(
        EMAIL_TAKEN_MESSAGE, code="email_taken", fields={"email": EMAIL_TAKEN_MESSAGE}
    )


def register_citizen(
    session: Session, settings: Settings, *, email: str, password: str, ip: str
) -> User:
    rate_limit.enforce(session, settings, f"register:ip:{ip}", settings.rate_limit_attempts_per_ip)

    email = normalize_email(email)
    if users.get_by_email(session, email):
        raise email_taken()

    user = User(email=email, password_hash=security.hash_password(password), role="citizen")
    session.add(user)
    try:
        session.flush()
    except IntegrityError as error:  # someone registered the same email a moment ago
        session.rollback()
        raise email_taken() from error

    audit.record(
        session,
        action="user.register",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        after={"role": user.role},
    )
    session.commit()
    return user


def login(session: Session, settings: Settings, *, email: str, password: str, ip: str) -> User:
    email = normalize_email(email)
    rate_limit.enforce(session, settings, f"login:ip:{ip}", settings.rate_limit_attempts_per_ip)
    rate_limit.enforce(
        session,
        settings,
        rate_limit.account_key("login", email),
        settings.rate_limit_attempts_per_account,
    )

    user = users.get_by_email(session, email)
    password_ok = security.verify_password(user.password_hash if user else None, password)

    if user is None or not password_ok or not user.is_active:
        # The answer is the same in every case, so it does not reveal which emails exist.
        if user is not None:
            reason = "inactive" if password_ok and not user.is_active else "bad_password"
            audit.record(
                session,
                action="auth.login_failed",
                entity_type="user",
                entity_id=user.id,
                after={"reason": reason},
            )
            session.commit()
        raise InvalidCredentialsError()

    if user.password_hash and security.password_needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)

    audit.record(session, action="auth.login", entity_type="user", entity_id=user.id, actor=user)
    session.commit()
    return user


def reset_password(
    session: Session, settings: Settings, *, code: str, new_password: str, ip: str
) -> None:
    rate_limit.enforce(session, settings, f"reset:ip:{ip}", settings.rate_limit_attempts_per_ip)

    token = reset_tokens.get_by_hash_for_update(session, security.hash_reset_code(code))
    now = datetime.now(UTC)
    if token is None or token.used_at is not None or token.expires_at <= now:
        raise InvalidResetCodeError()
    user = users.get_by_id_for_update(session, token.user_id)
    if user is None or not user.is_active:
        raise InvalidResetCodeError()

    user.password_hash = security.hash_password(new_password)
    user.token_version += 1  # ends every login the old password made
    reset_tokens.mark_all_used_for_user(session, user.id, now)
    audit.record(
        session, action="user.password_reset", entity_type="user", entity_id=user.id, actor=user
    )
    session.commit()
