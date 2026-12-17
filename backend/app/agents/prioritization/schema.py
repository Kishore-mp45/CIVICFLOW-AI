"""Pydantic output schemas for the Prioritization Agent (P8-T08)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FactorRatingLiteral = Literal["none", "low", "medium", "high"]


class FactorRatingOutput(BaseModel):
    """Qualitative factor rating and justification returned by the LLM."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    rating: FactorRatingLiteral | None
    reason: str

    @field_validator("rating", mode="before")
    @classmethod
    def _null_as_text(cls, value: object) -> object:
        """Smaller models sometimes write the word "null" for an unknown rating."""
        return None if value == "null" else value


class PrioritizationLLMOutput(BaseModel):
    """Structured output returned by the Prioritization Agent LLM call."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    factor_ratings: dict[str, FactorRatingOutput]
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("confidence")
    @classmethod
    def _check_finite_confidence(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("confidence must be a finite number between 0 and 1.")
        return value
