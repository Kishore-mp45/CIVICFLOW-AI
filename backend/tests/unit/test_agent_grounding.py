"""Output rules shared by the agents: missing policy evidence is stated, temperature is zero."""

import pytest
from pydantic import SecretStr

from app.agents.base import policy_evidence_note
from app.agents.prioritization.schema import FactorRatingOutput
from app.core.config import get_settings
from app.llm.client import MultiProviderLLMClient


def test_missing_policy_evidence_is_stated() -> None:
    assert policy_evidence_note(True, None) == ""
    assert "No supporting municipal policy" in policy_evidence_note(False, None)
    assert "unavailable" in policy_evidence_note(False, "chroma is down")


@pytest.mark.parametrize("model", ["gemini:gemini-2.5-flash", "claude:claude-sonnet-5-5"])
def test_every_provider_uses_temperature_zero(model: str) -> None:
    settings = get_settings().model_copy(
        update={"gemini_api_key": SecretStr("x"), "anthropic_api_key": SecretStr("x")}
    )
    assert MultiProviderLLMClient(settings)._build_chat_model(model).temperature == 0


def test_a_rating_written_as_the_word_null_means_unknown() -> None:
    assert FactorRatingOutput.model_validate({"rating": "null", "reason": "x"}).rating is None
