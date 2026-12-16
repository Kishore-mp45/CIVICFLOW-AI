import hashlib

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import RateLimitedError
from app.repositories import rate_limits


def account_key(prefix: str, email: str) -> str:
    """Counters are keyed by a hash, so the table holds no readable email addresses."""
    digest = hashlib.sha256(email.encode()).hexdigest()[:32]
    return f"{prefix}:account:{digest}"


def enforce(session: Session, settings: Settings, key: str, limit: int) -> None:
    """Count one attempt and refuse it if the limit for this window is already used up.

    The counter is committed straight away, so a refused attempt still counts.
    """
    window = settings.rate_limit_window_minutes * 60
    count, retry_after = rate_limits.hit(session, key, window)
    session.commit()
    if count > limit:
        raise RateLimitedError(retry_after)
