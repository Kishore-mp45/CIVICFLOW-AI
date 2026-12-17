"""Pydantic output schema for the Complaint Agent (P8-T05)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_FORBIDDEN_COORDINATE_KEYS = frozenset(
    {"latitude", "longitude", "lat", "lon", "lng", "coordinates", "coords"}
)


class ComplaintAgentOutput(BaseModel):
    """Structured classification and extraction produced by the Complaint Agent."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    category_id: int | None = None
    category_name: str
    summary: str
    details: list[str] = Field(default_factory=list, max_length=25)
    hazard_indicators: list[str] = Field(default_factory=list, max_length=25)
    possible_multiple_issues: bool = False
    location_clues: list[str] = Field(default_factory=list, max_length=25)
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="before")
    @classmethod
    def _reject_coordinates(cls, data: Any) -> Any:
        if isinstance(data, Mapping):
            present = _FORBIDDEN_COORDINATE_KEYS.intersection(
                str(key).strip().lower() for key in data
            )
            if present:
                joined = ", ".join(sorted(present))
                raise ValueError(f"Agent output must not contain coordinates ({joined}).")
        return data

    @field_validator("category_name", "summary")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty.")
        return cleaned

    @field_validator("details", "hazard_indicators", "location_clues", mode="before")
    @classmethod
    def _clean_string_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("Expected a list of strings.")
        cleaned: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("List items must be strings.")
            stripped = item.strip()
            if stripped:
                cleaned.append(stripped)
        return cleaned

    @field_validator("confidence")
    @classmethod
    def _finite_confidence(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("confidence must be a finite number between 0.0 and 1.0.")
        return value
