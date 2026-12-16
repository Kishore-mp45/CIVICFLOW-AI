"""Deterministic priority score and level calculation (P8-T07, BR-10 to BR-12).

Scoring is strictly pure Python over validated configuration and factor inputs:
an LLM never computes the final priority score or level.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.schemas.configuration import LevelBoundaries, ScoringConfig

_HUNDRED = Decimal("100")
_TWO_PLACES = Decimal("0.01")
_ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class FactorRatingInput:
    """Single factor input from the Prioritization Agent, Python rules, or staff edit."""

    rating: str | None = None
    numeric_value: float | None = None
    reason: str = ""
    # No data source exists for this factor, so it is left out of the score altogether.
    unavailable: bool = False

    def __post_init__(self) -> None:
        if self.numeric_value is not None and (
            not math.isfinite(self.numeric_value) or not 0.0 <= self.numeric_value <= 1.0
        ):
            raise ValueError("numeric_value must be a finite number between 0 and 1.")


@dataclass(frozen=True, slots=True)
class ScoringResult:
    """Reproducible output of a priority calculation."""

    score: Decimal
    level: str
    factors: dict[str, Any]
    missing_factors: list[str]
    config_version_id: int

    @property
    def has_value(self) -> bool:
        """False when no factor had a value, so the score and level mean nothing."""
        return any(factor["value"] is not None for factor in self.factors.values())


def _level_for_score(score: Decimal, boundaries: LevelBoundaries) -> str:
    if score < Decimal(str(boundaries.medium)):
        return "low"
    if score < Decimal(str(boundaries.high)):
        return "medium"
    if score < Decimal(str(boundaries.critical)):
        return "high"
    return "critical"


def calculate_priority(
    config: ScoringConfig,
    config_version_id: int,
    factor_inputs: Mapping[str, FactorRatingInput],
) -> ScoringResult:
    """Calculate the weighted priority score (0-100) and level from ``factor_inputs``.

    Every factor in ``config.factor_weights`` with ``weight > 0`` is checked. Missing or
    unresolvable factors are recorded in ``missing_factors`` and never silently treated as zero
    (BR-12).
    """
    factors_out: dict[str, Any] = {}
    missing_factors: list[str] = []
    weighted_sum = Decimal("0")
    present_weight_sum = Decimal("0")

    for factor_name, weight in config.factor_weights.items():
        if weight <= 0:
            continue

        item = factor_inputs.get(factor_name)
        resolved_value: float | None = None
        resolved_rating: str | None = item.rating if item is not None else None
        reason = item.reason if item is not None else ""

        if item is not None:
            if item.numeric_value is not None:
                resolved_value = float(item.numeric_value)
            elif item.rating is not None and item.rating in config.rating_scale:
                resolved_value = float(config.rating_scale[item.rating])

        if resolved_value is None and item is not None and item.unavailable:
            factors_out[factor_name] = {
                "weight": float(weight),
                "rating": None,
                "value": None,
                "reason": reason,
                "missing": False,
                "unavailable": True,
            }
            continue

        if resolved_value is None:
            missing_factors.append(factor_name)
            factors_out[factor_name] = {
                "weight": float(weight),
                "rating": resolved_rating,
                "value": None,
                "reason": reason,
                "missing": True,
            }
            continue

        weight_dec = Decimal(str(weight))
        value_dec = Decimal(str(resolved_value))
        weighted_sum += weight_dec * value_dec
        present_weight_sum += weight_dec
        factors_out[factor_name] = {
            "weight": float(weight),
            "rating": resolved_rating,
            "value": resolved_value,
            "reason": reason,
            "missing": False,
        }

    if present_weight_sum > 0:
        raw_score = (_HUNDRED * weighted_sum) / present_weight_sum
        score = raw_score.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
        score = max(_ZERO, min(_HUNDRED.quantize(_TWO_PLACES), score))
    else:
        score = _ZERO

    level = _level_for_score(score, config.level_boundaries)
    return ScoringResult(
        score=score,
        level=level,
        factors=factors_out,
        missing_factors=missing_factors,
        config_version_id=config_version_id,
    )
