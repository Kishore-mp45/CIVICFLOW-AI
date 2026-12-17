"""Pydantic schemas for the Verification Agent (P8-T06)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.support.gis.jurisdiction import JurisdictionStatus


class VerificationAgentOutput(BaseModel):
    """Structured output produced by the Verification Agent LLM call."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    is_complete: bool
    missing_details: list[str] = Field(default_factory=list, max_length=25)
    contradictions: list[str] = Field(default_factory=list, max_length=25)
    possible_duplicate_ids: list[int] = Field(default_factory=list, max_length=25)
    citizen_question: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class VerificationStateOutput(BaseModel):
    """Combined Verification state section merging LLM output with Python GIS results."""

    is_complete: bool
    missing_details: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    possible_duplicate_ids: list[int] = Field(default_factory=list)
    citizen_question: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    jurisdiction_status: JurisdictionStatus
    area_id: int | None = None
    area_name: str | None = None
    jurisdiction_message: str | None = None
    nearby_open: list[dict[str, Any]] = Field(default_factory=list)
    nearby_closed: list[dict[str, Any]] = Field(default_factory=list)
