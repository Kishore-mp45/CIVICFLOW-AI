"""The Groq provider: configured from settings, and refused without a key."""

import pytest
from langchain_groq import ChatGroq

from app.llm.client import LLMAuthError, MultiProviderLLMClient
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
