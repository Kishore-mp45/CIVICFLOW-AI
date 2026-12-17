"""What each kind of configuration may contain.

Every value here is a [Proposed] shape. The real factors, weights and thresholds are decided by
the municipality (PC-05, PC-08, PC-09). Changing them is a new saved version, never an edit.
"""

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
AGENTS = ("complaint", "verification", "prioritization", "department", "resolution")

Fraction = Annotated[float, Field(ge=0, le=1)]


class LevelBoundaries(BaseModel):
    """Scores from 0 up to `medium` are Low, and so on. Must rise from 0 to 100."""

    model_config = ConfigDict(extra="forbid")
    medium: float
    high: float
    critical: float

    @model_validator(mode="after")
    def _check_order(self) -> "LevelBoundaries":
        if not 0 < self.medium < self.high < self.critical <= 100:
            raise ValueError("boundaries must rise: 0 < medium < high < critical <= 100")
        return self


class ScoringConfig(BaseModel):
    """Priority score = 100 x sum(weight x factor value) / sum(weight). See BR-10 to BR-12."""

    model_config = ConfigDict(extra="forbid")
    # Names are not fixed yet (PC-05); any lower-case name can be a factor.
    factor_weights: dict[str, Annotated[float, Field(ge=0)]]
    # How a qualitative rating from the Prioritization Agent becomes a number from 0 to 1.
    rating_scale: dict[str, Fraction]
    level_boundaries: LevelBoundaries
    # The `recurrence` factor counts fixed problems of the same category this close and recent.
    recurrence_distance_m: Annotated[float, Field(gt=0, le=1000)] = 50
    recurrence_window_days: Annotated[int, Field(ge=1, le=1095)] = 180

    @model_validator(mode="after")
    def _check(self) -> "ScoringConfig":
        if not self.factor_weights or not any(w > 0 for w in self.factor_weights.values()):
            raise ValueError("at least one factor needs a weight above zero")
        bad = [n for n in (*self.factor_weights, *self.rating_scale) if not NAME.match(n)]
        if bad:
            raise ValueError(f"names must be lower case letters, digits and underscores: {bad[0]}")
        if not self.rating_scale:
            raise ValueError("the rating scale cannot be empty")
        return self


class ReviewConfig(BaseModel):
    """When the workflow stops for a person (PC-08)."""

    model_config = ConfigDict(extra="forbid")
    # Below this confidence an agent's result goes to staff review.
    confidence_thresholds: dict[
        Literal["complaint", "verification", "prioritization", "department", "resolution"], Fraction
    ]
    # During the pilot every work order is approved by staff before it is created.
    review_every_work_order: bool = True
    max_agent_retries: Annotated[int, Field(ge=0, le=5)] = 2

    @model_validator(mode="after")
    def _all_agents(self) -> "ReviewConfig":
        missing = [a for a in AGENTS if a not in self.confidence_thresholds]
        if missing:
            raise ValueError(f"a confidence threshold is needed for: {', '.join(missing)}")
        return self


class DuplicatesConfig(BaseModel):
    """How close and how recent two complaints must be to count as possible duplicates (PC-09)."""

    model_config = ConfigDict(extra="forbid")
    distance_m: Annotated[float, Field(gt=0, le=10_000)]
    window_days: Annotated[int, Field(ge=1, le=365)]


CONTENT_MODELS: dict[str, type[BaseModel]] = {
    "scoring": ScoringConfig,
    "review": ReviewConfig,
    "duplicates": DuplicatesConfig,
}


class ConfigVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    version: int
    content: dict[str, Any]
    is_active: bool
    is_sample: bool
    note: str | None
    created_by: int | None
    created_at: Any


class ConfigPublish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: dict[str, Any]
    note: Annotated[str | None, Field(max_length=500)] = None
