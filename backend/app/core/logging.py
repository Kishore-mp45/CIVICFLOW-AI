"""Structured (JSON) logging with a request ID and masking of sensitive values."""

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

MASK = "***"

_SENSITIVE_EXACT = {"authorization", "cookie", "set-cookie", "code", "reset_code", "api_key"}
_SENSITIVE_PARTS = ("password", "passwd", "token", "secret")

# Catches "password=abc" or "token: abc" that ended up inside a message string.
_INLINE_SECRET = re.compile(
    r"(?i)\b(password|passwd|token|secret|authorization|api[_-]?key)\b(\s*[=:]\s*)([^\s,;&]+)"
)

# Attributes every LogRecord has; anything else was passed through `extra=`.
_STANDARD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {
    "message",
    "asctime",
    "taskName",
}


def is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return lowered in _SENSITIVE_EXACT or any(part in lowered for part in _SENSITIVE_PARTS)


def mask_sensitive(value: Any) -> Any:
    """Return a copy of `value` with the contents of sensitive keys replaced by ***."""
    if isinstance(value, dict):
        return {
            key: MASK if is_sensitive_key(str(key)) else mask_sensitive(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [mask_sensitive(item) for item in value]
    if isinstance(value, str):
        return _INLINE_SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}", value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_sensitive(record.getMessage()),
            "request_id": request_id_var.get(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and key not in entry:
                entry[key] = MASK if is_sensitive_key(key) else mask_sensitive(value)
        if record.exc_info:
            entry["exception"] = mask_sensitive(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Send all logs to stdout as JSON. Safe to call more than once."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Our request middleware writes one line per request, so uvicorn's would duplicate it.
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
