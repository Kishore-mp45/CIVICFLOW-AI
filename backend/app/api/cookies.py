from fastapi import Response

from app.api.deps import CSRF_COOKIE, SESSION_COOKIE
from app.core import security
from app.core.config import Settings
from app.db.models import User


def set_session_cookies(response: Response, user: User, settings: Settings) -> None:
    max_age = settings.jwt_expiry_minutes * 60
    common = {"max_age": max_age, "secure": settings.cookie_secure, "samesite": "lax", "path": "/"}
    response.set_cookie(
        SESSION_COOKIE,
        security.create_access_token(user.id, user.token_version, settings),
        httponly=True,
        **common,  # type: ignore[arg-type]
    )
    response.set_cookie(
        CSRF_COOKIE,
        security.create_csrf_token(user.id, settings),
        httponly=False,
        **common,  # type: ignore[arg-type]
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure, samesite="lax")
