"""One error format for the whole API: {code, message, fields, request_id}.

Clients never receive stack traces or internal details. The full error is logged.
"""

import logging
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")

UNEXPECTED_MESSAGE = "Something went wrong. Please try again."


class AppError(Exception):
    """An expected problem that should be reported to the client as-is."""

    status_code = 500
    code = "internal_error"
    default_message = UNEXPECTED_MESSAGE

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        fields: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message or self.default_message)
        if code:
            self.code = code  # a more specific code than the class default
        self.message = message or self.default_message
        self.fields = fields or {}
        self.headers = headers or {}


class AuthenticationError(AppError):
    status_code = 401
    code = "not_authenticated"
    default_message = "Sign in to continue."


class InvalidCredentialsError(AuthenticationError):
    code = "invalid_credentials"
    default_message = "The email or password is not correct."


class PermissionDeniedError(AppError):
    status_code = 403
    code = "forbidden"
    default_message = "You do not have permission to do that."


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    default_message = "That item does not exist."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    default_message = "That change conflicts with the current state."


class ValidationFailedError(AppError):
    status_code = 422
    code = "validation_error"
    default_message = "Some details need fixing."


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"
    default_message = "Too many attempts. Wait a few minutes and try again."

    def __init__(self, retry_after_seconds: int) -> None:
        minutes = max(1, -(-retry_after_seconds // 60))
        unit = "minute" if minutes == 1 else "minutes"
        super().__init__(
            f"Too many attempts. Try again in {minutes} {unit}.",
            headers={"Retry-After": str(max(1, retry_after_seconds))},
        )


def get_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def error_response(
    status_code: int,
    code: str,
    message: str,
    request: Request,
    fields: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = get_request_id(request)
    response_headers = dict(headers or {})
    if request_id:
        response_headers["X-Request-ID"] = request_id
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "fields": fields or {},
            "request_id": request_id,
        },
        headers=response_headers,
    )


def _friendly_validation_message(error: dict[str, Any]) -> str:
    """Plain wording for the common validation failures. Never echoes the submitted value."""
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    if kind == "missing":
        return "This field is required."
    if kind == "string_too_short":
        return f"Use at least {ctx.get('min_length')} characters."
    if kind == "string_too_long":
        return f"Use no more than {ctx.get('max_length')} characters."
    if "email" in kind or "email" in str(error.get("msg", "")).lower():
        return "Enter a valid email address, such as name@example.com."
    if kind in {"literal_error", "enum"}:
        return "Choose one of the allowed values."
    if kind.endswith("_type") or kind.endswith("_parsing"):
        return "This value is not the right type."
    return "This value is not valid."


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(AppError, exc)
    return error_response(
        exc.status_code, exc.code, exc.message, request, fields=exc.fields, headers=exc.headers
    )


async def _validation_handler(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(RequestValidationError, exc)
    fields: dict[str, str] = {}
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", ()) if part not in ("body", "query")]
        name = ".".join(location) if location else "request"
        fields.setdefault(name, _friendly_validation_message(error))
    return error_response(
        422, ValidationFailedError.code, ValidationFailedError.default_message, request, fields
    )


async def _http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(StarletteHTTPException, exc)
    messages = {
        404: ("not_found", "That address does not exist."),
        405: ("method_not_allowed", "That action is not allowed on this address."),
    }
    code, message = messages.get(exc.status_code, (f"http_{exc.status_code}", UNEXPECTED_MESSAGE))
    return error_response(exc.status_code, code, message, request, headers=dict(exc.headers or {}))


async def _unexpected_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled_exception",
        exc_info=exc,
        extra={"request_id": get_request_id(request), "path": request.url.path},
    )
    return error_response(500, AppError.code, UNEXPECTED_MESSAGE, request)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _unexpected_handler)
