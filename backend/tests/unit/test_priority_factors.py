"""The prioritization factors shipped with the sample configuration."""

from app.agents.prioritization.tools import MEASURABLE_FACTORS, UNSTATED_FACTORS
from app.schemas.configuration import ScoringConfig
from app.services.sample_data import SCORING
from app.services.scoring import FactorRatingInput, calculate_priority


def test_sample_configuration_has_every_factor() -> None:
    config = ScoringConfig.model_validate(SCORING)

    assert set(config.factor_weights) == UNSTATED_FACTORS | {
        "severity",
        "safety_risk",
        "report_count",
        "recurrence",
    }
    assert not UNSTATED_FACTORS & MEASURABLE_FACTORS


def test_only_optional_factors_may_be_unknown_without_a_review() -> None:
    config = ScoringConfig.model_validate(SCORING)
    inputs = {
        "severity": FactorRatingInput(rating="high"),
        "safety_risk": FactorRatingInput(rating="high"),
        "location_sensitivity": FactorRatingInput(rating="high"),
        "report_count": FactorRatingInput(rating="none"),
        "recurrence": FactorRatingInput(rating="high"),
        "environmental_conditions": FactorRatingInput(unavailable=True),
    }

    result = calculate_priority(config, 1, inputs)

    assert sorted(result.missing_factors) == ["duration", "people_affected"]
    # Provisional, from what is known: (3 + 3 + 2 + 0 + 1) / 10
    assert float(result.score) == 90.0
