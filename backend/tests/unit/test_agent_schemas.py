"""Every agent answer must match its schema exactly: nothing extra, nothing oversized."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from app.agents.complaint.schema import ComplaintAgentOutput
from app.agents.department.schema import DepartmentAgentOutput
from app.agents.prioritization.schema import PrioritizationLLMOutput
from app.agents.resolution.schema import ResolutionAgentOutput
from app.agents.verification.schema import VerificationAgentOutput

VALID: dict[type[BaseModel], dict[str, Any]] = {
    ComplaintAgentOutput: {"category_name": "Pothole", "summary": "A hole.", "confidence": 0.9},
    VerificationAgentOutput: {"is_complete": True, "confidence": 0.9},
    PrioritizationLLMOutput: {"factor_ratings": {}, "confidence": 0.9},
    DepartmentAgentOutput: {"department_id": 1, "reason": "Roads.", "confidence": 0.9},
    ResolutionAgentOutput: {"title": "Fix", "summary": "Fill it.", "confidence": 0.9},
}


@pytest.mark.parametrize("schema", list(VALID))
def test_valid_answers_pass_and_unexpected_fields_fail(schema: type[BaseModel]) -> None:
    schema.model_validate(VALID[schema])
    with pytest.raises(ValidationError):
        schema.model_validate({**VALID[schema], "priority_score": 99})


@pytest.mark.parametrize("schema", list(VALID))
def test_confidence_outside_zero_to_one_fails(schema: type[BaseModel]) -> None:
    with pytest.raises(ValidationError):
        schema.model_validate({**VALID[schema], "confidence": 1.5})


def test_oversized_answers_fail() -> None:
    base = VALID[ComplaintAgentOutput]
    with pytest.raises(ValidationError):
        ComplaintAgentOutput.model_validate({**base, "summary": "x" * 4001})
    with pytest.raises(ValidationError):
        ComplaintAgentOutput.model_validate({**base, "details": ["a"] * 26})
