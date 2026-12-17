"""Structured output schema for the Department Agent (P8-T09)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DepartmentAgentOutput(BaseModel):
    """Validated structured response produced by the Department Agent LLM call."""

    model_config = ConfigDict(extra="forbid", str_max_length=4000)

    department_id: int | None = Field(
        default=None,
        description=(
            "Selected active department ID from the supplied candidate departments, "
            "or null if none match."
        ),
    )
    reason: str = Field(
        min_length=1,
        description=(
            "Clear explanation for why the department is responsible, "
            "referencing retrieved policy if available."
        ),
    )
    cited_chunk_ids: list[int] = Field(
        default_factory=list,
        max_length=25,
        description="IDs of retrieved policy chunks cited to support the routing decision.",
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0.",
    )

    @field_validator("reason")
    @classmethod
    def _strip_non_empty_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("reason must not be blank.")
        return cleaned
