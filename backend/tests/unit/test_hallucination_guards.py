"""Figures must come from the evidence, and unclear evidence must reach a person."""

import pytest

from app.agents.base import check_figures
from app.processing import schemas as processing
from app.workflow.routing import route_after_complaint


@pytest.mark.parametrize(
    "output", ["The pothole is 10 cm deep.", "Repair within 48 hours.", "Affects 30% of road."]
)
def test_invented_figure_is_rejected(output: str) -> None:
    with pytest.raises(ValueError, match="Remove these figures"):
        check_figures([output], ["There is a deep pothole near house 48."])


@pytest.mark.parametrize(
    ("output", "source"),
    [
        ("Blocked for 2 days.", "Drain blocked for two days"),
        ("A 5 m stretch is damaged.", "about 5 metres of road broken"),
        ("Waste has been there 3 days.", "3 நாட்களாக குப்பை"),
        ("Priority P1 for complaint CF-2026-000012.", "pothole"),
    ],
)
def test_supported_figure_is_accepted(output: str, source: str) -> None:
    check_figures([output], [source])


@pytest.mark.parametrize(
    ("flags", "expected"),
    [([processing.FLAG_BLURRED], True), ([processing.FLAG_PEOPLE], False), ([], False)],
)
def test_unclear_evidence_goes_to_review(flags: list[str], expected: bool) -> None:
    state = {
        "complaint": {"category_name": "Pothole", "confidence": 0.95},
        "inputs": {"parts": [{"quality_flags": flags}]},
    }
    decision = route_after_complaint(state)  # type: ignore[arg-type]
    assert ("poor_evidence" in decision.reasons) is expected
