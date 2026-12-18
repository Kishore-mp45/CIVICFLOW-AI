"""Provider-neutral LLM interface, LangChain adapters, and deterministic test fake."""

from __future__ import annotations

import inspect
import json
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

import httpx
from langchain_anthropic import ChatAnthropic
from langchain_core.exceptions import (
    ContextOverflowError,
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelError,
    ModelInvalidRequestError,
    ModelNotFoundError,
    ModelPermissionDeniedError,
    ModelRateLimitError,
    ModelRefusalError,
    ModelTimeoutError,
    OutputParserException,
)
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from pydantic import BaseModel, SecretStr, ValidationError

from app.core.config import Settings

T = TypeVar("T", bound=BaseModel)

_AGENT_MODEL_FIELDS: dict[str, str] = {
    "complaint": "llm_complaint_model",
    "verification": "llm_verification_model",
    "prioritization": "llm_prioritization_model",
    "department": "llm_department_model",
    "resolution": "llm_resolution_model",
}


class LLMError(Exception):
    """Base error for LLM calls; `retryable` indicates whether another attempt may help."""

    retryable: bool = False

    def __init__(self, message: str, *, retryable: bool | None = None) -> None:
        super().__init__(message)
        if retryable is not None:
            self.retryable = retryable


class LLMAuthError(LLMError):
    """Missing, invalid, or unauthorized LLM credentials."""

    retryable = False


class LLMUnavailableError(LLMError):
    """Temporary provider outage, timeout, connection failure, or rate limit."""

    retryable = True


class LLMQuotaExhaustedError(LLMUnavailableError):
    """The provider's daily request or token allowance is used up.

    Another attempt cannot help until the allowance renews, so it is not retried.
    """

    retryable = False


class LLMBadOutputError(LLMError):
    """Model returned empty, refused, unparseable, or schema-invalid output."""

    retryable = True


@dataclass(frozen=True, slots=True)
class LLMUsage:
    """Token counts and timing for one structured LLM call."""

    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_ms: int = 0


@dataclass(frozen=True, slots=True)
class LLMResult(Generic[T]):
    """Validated structured output paired with its call usage."""

    parsed: T
    usage: LLMUsage


class LLMClientAPI(Protocol):
    """Interface implemented by real and fake structured-output LLM clients."""

    def generate_structured(
        self,
        *,
        model_name: str,
        system_prompt: str,
        user_content: str,
        schema: type[T],
    ) -> LLMResult[T]:
        """Generate and validate a response conforming to `schema`."""
        ...


def parse_model_name(model_name: str) -> tuple[str, str]:
    """Split `<provider>:<model>` into normalized `(provider, model)`."""
    if ":" not in model_name:
        raise LLMError(
            f"Invalid model name {model_name!r}; expected '<provider>:<model>'.",
            retryable=False,
        )
    provider, raw_model = model_name.split(":", 1)
    normalized_provider = provider.strip().lower()
    normalized_model = raw_model.strip()
    if not normalized_provider or not normalized_model:
        raise LLMError(
            f"Invalid model name {model_name!r}; expected '<provider>:<model>'.",
            retryable=False,
        )
    return normalized_provider, normalized_model


def model_for_agent(settings: Settings, agent_name: str) -> str:
    """Return the configured `<provider>:<model>` string for `agent_name`."""
    field_name = _AGENT_MODEL_FIELDS.get(agent_name)
    if field_name is not None:
        override = getattr(settings, field_name, None)
        if isinstance(override, str) and override.strip():
            return override.strip()
    return settings.llm_default_model


class MultiProviderLLMClient:
    """Structured-output LLM client backed by Groq, Gemini and Claude via LangChain."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def generate_structured(
        self,
        *,
        model_name: str,
        system_prompt: str,
        user_content: str,
        schema: type[T],
    ) -> LLMResult[T]:
        started = time.perf_counter()
        chat_model = self._build_chat_model(model_name)
        messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_content)]

        try:
            structured = self._with_structured_output(chat_model, schema)
            raw_result = structured.invoke(messages)
        except LLMError:
            raise
        except Exception as exc:
            raise _classify_exception(exc) from exc

        parsed_obj, input_tokens, output_tokens = _extract_structured_payload(raw_result, schema)
        duration_ms = int((time.perf_counter() - started) * 1000)
        return LLMResult(
            parsed=parsed_obj,
            usage=LLMUsage(
                model=model_name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                duration_ms=duration_ms,
            ),
        )

    def _build_chat_model(self, model_name: str) -> Any:
        provider, raw_model = parse_model_name(model_name)
        timeout = self._settings.llm_timeout_seconds

        if provider == "groq":
            api_key = _require_secret(self._settings.groq_api_key, "GROQ_API_KEY")
            return ChatGroq(
                model_name=raw_model,
                api_key=api_key,
                temperature=0,
                reasoning_effort="low" if raw_model.startswith("openai/gpt-oss") else None,
                timeout=timeout,
                # The free plan limits tokens per minute. The SDK waits as long as the
                # `retry-after` header asks before trying again.
                max_retries=4,
            )

        if provider == "gemini":
            api_key = _require_secret(self._settings.gemini_api_key, "GEMINI_API_KEY")
            return ChatGoogleGenerativeAI(
                model=raw_model,
                google_api_key=api_key,
                temperature=0,
                timeout=timeout,
                max_retries=1,  # 1 disables SDK retries so agent retry logging tracks every try.
            )

        if provider == "claude":
            api_key = _require_secret(self._settings.anthropic_api_key, "ANTHROPIC_API_KEY")
            return ChatAnthropic(
                model=raw_model,
                anthropic_api_key=api_key,
                temperature=0,
                default_request_timeout=timeout,
                max_retries=0,
            )

        raise LLMError(f"Unsupported LLM provider {provider!r}.", retryable=False)

    @staticmethod
    def _with_structured_output(chat_model: Any, schema: type[T]) -> Any:
        if isinstance(chat_model, ChatGroq):
            # Not strict: the prioritization schema has an open-ended mapping, which Groq's
            # strict mode cannot express. Pydantic validates every answer afterwards.
            return chat_model.with_structured_output(schema, method="json_schema", include_raw=True)
        try:
            return chat_model.with_structured_output(schema, include_raw=True)
        except TypeError:
            return chat_model.with_structured_output(schema)


@dataclass(frozen=True, slots=True)
class FakeLLMCall:
    """Recorded invocation on `FakeLLMClient` for test assertions."""

    model_name: str
    system_prompt: str
    user_content: str
    schema: type[BaseModel]


class FakeLLMClient:
    """Deterministic structured-output fake supporting scripted or callable responses."""

    def __init__(
        self,
        responses: Mapping[type[BaseModel] | str, Any] | None = None,
        *,
        default_response: Any = None,
    ) -> None:
        self._responses: dict[type[BaseModel] | str, Any] = {}
        self._default_response = default_response
        self.calls: list[FakeLLMCall] = []
        if responses:
            for key, value in responses.items():
                self.register(key, value)

    def register(self, key: type[BaseModel] | str, response: Any) -> None:
        """Register a scripted value, sequence, exception, or callable for `key`."""
        if isinstance(response, list | tuple | deque) and not isinstance(response, BaseModel):
            self._responses[key] = deque(response)
        else:
            self._responses[key] = response

    def generate_structured(
        self,
        *,
        model_name: str,
        system_prompt: str,
        user_content: str,
        schema: type[T],
    ) -> LLMResult[T]:
        self.calls.append(
            FakeLLMCall(
                model_name=model_name,
                system_prompt=system_prompt,
                user_content=user_content,
                schema=schema,
            )
        )
        entry = self._resolve_entry(model_name, schema)
        if isinstance(entry, deque):
            if not entry:
                raise LLMError(
                    f"No scripted fake responses remaining for {schema.__name__} ({model_name}).",
                    retryable=False,
                )
            item = entry.popleft()
        else:
            item = entry

        if callable(item) and not (isinstance(item, type) and issubclass(item, BaseException)):
            item = _invoke_fake_callable(
                item,
                model_name=model_name,
                system_prompt=system_prompt,
                user_content=user_content,
                schema=schema,
            )

        if isinstance(item, type) and issubclass(item, BaseException):
            raise item("Scripted fake LLM failure")
        if isinstance(item, BaseException):
            raise item

        parsed = _validate_schema_output(item, schema)
        input_tokens = max(1, (len(system_prompt) + len(user_content)) // 4)
        output_tokens = max(1, len(parsed.model_dump_json()) // 4)
        return LLMResult(
            parsed=parsed,
            usage=LLMUsage(
                model=model_name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                duration_ms=0,
            ),
        )

    def _resolve_entry(self, model_name: str, schema: type[BaseModel]) -> Any:
        candidates: list[type[BaseModel] | str] = [model_name]
        if ":" in model_name:
            _, suffix = model_name.split(":", 1)
            candidates.append(suffix)
        candidates.extend([schema, schema.__name__])

        for key in candidates:
            if key in self._responses:
                return self._responses[key]
        if self._default_response is not None:
            return self._default_response
        raise LLMError(
            f"No fake LLM response configured for {schema.__name__} (model={model_name!r}).",
            retryable=False,
        )


def get_llm_client(settings: Settings) -> LLMClientAPI:
    """Return the configured LLM client (`FakeLLMClient` only when `fake:` is configured)."""
    if settings.llm_default_model.strip().lower().startswith("fake:"):
        return FakeLLMClient()
    return MultiProviderLLMClient(settings)


def _require_secret(secret: SecretStr | None, env_name: str) -> SecretStr:
    if secret is None or not secret.get_secret_value().strip():
        raise LLMAuthError(f"{env_name} is not set.")
    return secret


def _extract_structured_payload(
    raw_result: Any, schema: type[T]
) -> tuple[T, int | None, int | None]:
    input_tokens: int | None = None
    output_tokens: int | None = None

    if isinstance(raw_result, dict) and (
        "parsed" in raw_result or "parsing_error" in raw_result or "raw" in raw_result
    ):
        raw_message = raw_result.get("raw")
        usage_meta = getattr(raw_message, "usage_metadata", None)
        if isinstance(usage_meta, Mapping):
            raw_in = usage_meta.get("input_tokens")
            raw_out = usage_meta.get("output_tokens")
            input_tokens = int(raw_in) if isinstance(raw_in, int) else None
            output_tokens = int(raw_out) if isinstance(raw_out, int) else None

        parsing_error = raw_result.get("parsing_error")
        if parsing_error is not None:
            raise LLMBadOutputError(f"LLM returned unparseable structured output: {parsing_error}")
        payload = raw_result.get("parsed")
        if payload is None:
            raise LLMBadOutputError("LLM returned empty structured output.")
    else:
        payload = raw_result

    return _validate_schema_output(payload, schema), input_tokens, output_tokens


def _validate_schema_output(payload: Any, schema: type[T]) -> T:
    if isinstance(payload, schema):
        return payload
    try:
        return schema.model_validate(payload)
    except ValidationError as exc:
        raise LLMBadOutputError(
            f"Structured output failed {schema.__name__} validation: {exc}"
        ) from exc


_DAILY_LIMIT_MARKERS = ("requests per day", "tokens per day", "(rpd)", "(tpd)")


def _is_daily_limit(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _DAILY_LIMIT_MARKERS)


def _classify_exception(exc: Exception) -> LLMError:
    is_rate_limit = getattr(exc, "status_code", None) == 429 or isinstance(exc, ModelRateLimitError)
    if is_rate_limit and _is_daily_limit(exc):
        return LLMQuotaExhaustedError(
            "The AI provider's daily limit is used up; retrying cannot help until it renews."
        )
    if isinstance(exc, ModelAuthenticationError | ModelPermissionDeniedError):
        return LLMAuthError(f"LLM authentication failed: {exc}")
    if isinstance(
        exc, OutputParserException | ModelRefusalError | ValidationError | json.JSONDecodeError
    ):
        return LLMBadOutputError(f"LLM produced unusable structured output: {exc}")
    if isinstance(
        exc,
        ModelRateLimitError
        | ModelAPIError
        | ModelConnectionError
        | ModelTimeoutError
        | TimeoutError
        | ConnectionError
        | httpx.HTTPError,
    ):
        return LLMUnavailableError(f"LLM service unavailable: {exc}")
    if isinstance(exc, ModelInvalidRequestError | ModelNotFoundError | ContextOverflowError):
        return LLMError(f"LLM rejected the request: {exc}", retryable=False)
    if isinstance(exc, ModelError):
        return LLMError(f"LLM request failed: {exc}", retryable=bool(exc.is_retryable))

    status_code = getattr(exc, "status_code", None)
    if status_code in (401, 403):
        return LLMAuthError(f"LLM authentication failed ({status_code}): {exc}")
    if status_code == 429 or (isinstance(status_code, int) and status_code >= 500):
        return LLMUnavailableError(f"LLM service unavailable ({status_code}): {exc}")
    return LLMUnavailableError(f"Unexpected LLM error ({type(exc).__name__}): {exc}")


def _invoke_fake_callable(
    fn: Callable[..., Any],
    *,
    model_name: str,
    system_prompt: str,
    user_content: str,
    schema: type[BaseModel],
) -> Any:
    sig = inspect.signature(fn)
    params = sig.parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return fn(
            model_name=model_name,
            system_prompt=system_prompt,
            user_content=user_content,
            schema=schema,
        )

    available = {
        "model_name": model_name,
        "system_prompt": system_prompt,
        "user_content": user_content,
        "schema": schema,
    }
    kwargs = {name: available[name] for name in params if name in available}
    if kwargs:
        return fn(**kwargs)

    positional = [
        p
        for p in params.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if not positional:
        return fn()
    if len(positional) == 1:
        return fn(user_content)
    if len(positional) == 2:
        return fn(system_prompt, user_content)
    return fn(model_name, system_prompt, user_content, schema)
