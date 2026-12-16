import io
import json
import logging

import pytest

from app.core.logging import JsonFormatter, is_sensitive_key, mask_sensitive, request_id_var


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "new_password",
        "access_token",
        "csrf_token",
        "JWT_SECRET",
        "Authorization",
        "cookie",
        "set-cookie",
        "code",
        "reset_code",
        "api_key",
    ],
)
def test_sensitive_keys_are_recognised(key: str) -> None:
    assert is_sensitive_key(key)


@pytest.mark.parametrize(
    "key", ["status", "status_code", "path", "user_id", "role", "email_domain"]
)
def test_ordinary_keys_are_left_alone(key: str) -> None:
    assert not is_sensitive_key(key)


def test_nested_values_are_masked() -> None:
    masked = mask_sensitive({"user": {"id": 1, "password": "hunter2"}, "items": [{"token": "abc"}]})
    assert masked == {"user": {"id": 1, "password": "***"}, "items": [{"token": "***"}]}


def test_secrets_written_into_a_message_are_masked() -> None:
    assert "hunter2" not in mask_sensitive("login failed, password=hunter2 for user 4")
    assert "abc123" not in mask_sensitive("sent Authorization: abc123")


def capture(message: str, **extra: object) -> dict[str, object]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("test.capture")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.info(message, extra=extra)
    return json.loads(stream.getvalue())


def test_log_lines_are_json_with_the_request_id() -> None:
    token = request_id_var.set("req-12345678")
    try:
        entry = capture("hello", path="/x")
    finally:
        request_id_var.reset(token)
    assert entry["message"] == "hello"
    assert entry["request_id"] == "req-12345678"
    assert entry["path"] == "/x"
    assert entry["level"] == "INFO"


def test_sensitive_extra_fields_never_reach_the_log() -> None:
    entry = capture("event", password="hunter2", reset_code="ABCD-EFGH-JKLM", status=200)
    assert entry["password"] == "***"
    assert entry["reset_code"] == "***"
    assert entry["status"] == 200


def test_exception_text_is_masked_too() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("test.exception")
    logger.handlers = [handler]
    logger.propagate = False
    try:
        raise ValueError("bad value, token=supersecret")
    except ValueError:
        logger.exception("failed")
    assert "supersecret" not in stream.getvalue()
