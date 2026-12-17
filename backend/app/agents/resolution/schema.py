"""Pydantic output schemas for the Resolution Agent (P8-T10)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RecommendedAction(BaseModel):
    """Single AI-suggested action item for a draft municipal work order (BR-07)."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    action: str = Field(..., min_length=1, max_length=500)
    is_ai_suggested: bool = Field(
        default=True,
        description="Marks the action as an AI-generated suggestion until staff/officer review.",
    )

    @field_validator("action")
    @classmethod
    def _strip_non_empty_action(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Recommended action text cannot be blank.")
        return cleaned


class ResolutionAgentOutput(BaseModel):
    """Structured work-order draft produced by the Resolution Agent LLM call."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    title: str = Field(..., min_length=1, max_length=200)
    summary: str = Field(..., min_length=1, max_length=4000)
    recommended_actions: list[RecommendedAction] = Field(default_factory=list, max_length=25)
    cited_chunk_ids: list[int] = Field(default_factory=list, max_length=25)
    confidence: float = Field(..., ge=0.0, le=1.0)

    @field_validator("title", "summary")
    @classmethod
    def _strip_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned
