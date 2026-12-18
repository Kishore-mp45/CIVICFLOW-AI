"""The Groq provider: configured from settings, and refused without a key."""

import pytest
from langchain_groq import ChatGroq
from pydantic import BaseModel

from app.agents.base import run_agent_with_retry
from app.llm.client import (
    LLMAuthError,
    LLMQuotaExhaustedError,
    LLMUnavailableError,
    MultiProviderLLMClient,
    _classify_exception,
)
from tests.conftest import make_settings

MODEL = "groq:openai/gpt-oss-120b"


def test_builds_a_groq_model_from_the_configured_key() -> None:
    client = MultiProviderLLMClient(make_settings(groq_api_key="test-key"))

    model = client._build_chat_model(MODEL)

    assert isinstance(model, ChatGroq)
    assert model.model_name == "openai/gpt-oss-120b"


def test_missing_groq_key_is_an_authentication_error() -> None:
    client = MultiProviderLLMClient(make_settings(groq_api_key=""))

    with pytest.raises(LLMAuthError, match="GROQ_API_KEY"):
        client._build_chat_model(MODEL)


class _Answer(BaseModel):
    text: str = ""


class _HttpError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


DAILY_429 = "Rate limit reached ... on requests per day (RPD): Limit 100, Used 100, Requested 1."
MINUTE_429 = "Rate limit reached ... on tokens per minute (TPM): Limit 8000, Used 8000."


def test_a_daily_limit_is_not_retryable_and_hides_provider_details() -> None:
    error = _classify_exception(_HttpError(DAILY_429, 429))

    assert isinstance(error, LLMQuotaExhaustedError)
    assert isinstance(error, LLMUnavailableError)
    assert error.retryable is False
    assert "Limit 100" not in str(error)


def test_a_per_minute_limit_can_still_be_retried() -> None:
    error = _classify_exception(_HttpError(MINUTE_429, 429))

    assert isinstance(error, LLMUnavailableError)
    assert not isinstance(error, LLMQuotaExhaustedError)
    assert error.retryable is True


def test_a_daily_limit_uses_one_request_not_three() -> None:
    calls: list[int] = []

    def call() -> _Answer:
        calls.append(1)
        raise _classify_exception(_HttpError(DAILY_429, 429))

    result, error = run_agent_with_retry(
        agent="complaint", schema=_Answer, call=call, max_retries=2
    )

    assert result is None
    assert error is not None
    assert len(calls) == 1
