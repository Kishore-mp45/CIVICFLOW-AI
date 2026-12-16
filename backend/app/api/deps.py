"""Checks shared by the routes: who is calling, whether they may, and basic request safety."""

import hmac
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings, get_settings
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.middleware import check_origin
from app.core.permissions import Permission, Scope, scope_for
from app.db.models import User
from app.db.session import get_db
from app.repositories import users
from app.repositories.scope import ScopeContext

logger = logging.getLogger("app.access")

SESSION_COOKIE = "civicflow_session"  # HttpOnly: scripts cannot read it
CSRF_COOKIE = "csrf_token"  # readable on purpose: the frontend copies it into a header
CSRF_HEADER = "x-csrf-token"
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


class CsrfError(PermissionDeniedError):
    code = "csrf_failed"
    default_message = "Your session could not be verified. Reload the page and try again."


def client_ip(request: Request) -> str:
    # Behind a proxy this is the proxy's address until trusted forwarding is set up
    # with the deployment (decision AD-10).
    return request.client.host if request.client else "unknown"


def verify_origin(request: Request, settings: AppSettings) -> None:
    check_origin(request.method, request.headers.get("origin"), settings.allowed_origins)


def get_current_user(request: Request, db: DbSession, settings: AppSettings) -> User:
    """The signed-in user, checked against the database on every request.

    A role change, deactivation or password change therefore applies immediately, even
    to a login token that has not expired yet.
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AuthenticationError()
    claims = security.decode_access_token(token, settings)
    try:
        user_id = int(claims["sub"])
    except (TypeError, ValueError) as error:
        raise AuthenticationError() from error

    user = users.get_by_id(db, user_id)
    if user is None or not user.is_active or user.token_version != claims["ver"]:
        raise AuthenticationError()

    if request.method in _UNSAFE_METHODS:
        header = request.headers.get(CSRF_HEADER)
        cookie = request.cookies.get(CSRF_COOKIE)
        if (
            not header
            or not cookie
            or not hmac.compare_digest(header, cookie)
            or not security.csrf_token_is_valid(header, user.id, settings)
        ):
            raise CsrfError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass(frozen=True)
class Access:
    """A signed-in user and how far this permission reaches (own, department or all)."""

    user: User
    scope: Scope

    @property
    def context(self) -> ScopeContext:
        """What the repositories need to limit queries to this user's reach."""
        return ScopeContext(
            scope=self.scope, user_id=self.user.id, department_id=self.user.department_id
        )


def require_permission(permission: Permission) -> Callable[..., Access]:
    """Allow the request only if the user's role has `permission`. Everything else is denied."""

    def dependency(request: Request, user: CurrentUser) -> Access:
        scope = scope_for(user.role, permission)
        if scope is Scope.NONE:
            logger.warning(
                "access_denied",
                extra={
                    "user_id": user.id,
                    "role": user.role,
                    "permission": permission.value,
                    "path": request.url.path,
                },
            )
            raise PermissionDeniedError()
        return Access(user=user, scope=scope)

    return dependency
