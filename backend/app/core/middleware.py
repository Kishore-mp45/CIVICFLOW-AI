"""Request ID, one log line per request, and a basic cross-site request check."""

import logging
import re
import time
import uuid
from urllib.parse import urlsplit

import anyio
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import PermissionDeniedError
from app.core.logging import request_id_var
from app.db.session import POOL_OVERFLOW, POOL_SIZE

logger = logging.getLogger("app.request")

_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class RequestContextMiddleware:
    """Gives every request an ID (shown in errors and logs) and logs how it ended."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        # More requests than database connections would leave each waiting for the others.
        # The rest queue here, holding nothing.
        self._slots = anyio.Semaphore(POOL_SIZE + POOL_OVERFLOW)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get("x-request-id", "")
        request_id = incoming if _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                # Error responses already carry the ID from the error handler.
                if not any(name.lower() == b"x-request-id" for name, _ in headers):
                    headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            async with self._slots:
                await self.app(scope, receive, send_with_id)
        finally:
            # Only the path is logged. Query strings and bodies can hold secrets.
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            request_id_var.reset(token)


def check_origin(method: str, origin: str | None, allowed_origins: list[str]) -> None:
    """Refuse data-changing requests that a browser says came from another website.

    Requests without an Origin header (scripts, tests, curl) are not browsers on another
    site, so they are allowed here. They still need the login cookie and CSRF token.
    """
    if method not in _UNSAFE_METHODS or not origin:
        return
    parts = urlsplit(origin)
    normalized = f"{parts.scheme}://{parts.netloc}"
    if normalized not in allowed_origins:
        raise PermissionDeniedError("This request came from an address that is not allowed.")
