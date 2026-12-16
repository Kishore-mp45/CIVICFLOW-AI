"""Each review trigger, and where an edit sends the run back to (AC-05, NFR-21)."""

from typing import Any

import pytest

from app.workflow import routing

SURE = {"confidence": 0.9}


def state(**sections: Any) -> Any:
    return {"control": {}, "decisions": [], **sections}


@pytest.mark.parametrize(
    ("step", "output", "expected"),
    [
        ("complaint", None, "agent_failure"),
        ("complaint", {**SURE, "error": "boom"}, "agent_failure"),
        ("complaint", {**SURE, "category_name": "Other"}, "other_or_multiple_issues"),
        ("complaint", {**SURE, "hazard_indicators": ["live wire"]}, "possible_hazard"),
        ("complaint", {"confidence": 0.2}, "low_confidence"),
        ("complaint", {"confidence": float("nan")}, "low_confidence"),
        ("complaint", {"confidence": True}, "low_confidence"),
        ("verification", {**SURE, "contradictions": ["photo differs"]}, "contradiction"),
        ("verification", {**SURE, "possible_duplicate_ids": [4]}, "possible_duplicate"),
        ("verification", {**SURE, "jurisdiction_status": "outside"}, "location_problem"),
        ("prioritization", {**SURE, "missing_factors": ["urgency"]}, "missing_factor"),
        ("prioritization", {**SURE, "possible_hazard": True}, "possible_hazard"),
        ("department", {**SURE, "no_candidate": True}, "no_or_multiple_departments"),
        ("resolution", {}, "pilot_approval"),
    ],
)
def test_review_triggers(step: str, output: dict[str, Any] | None, expected: str) -> None:
    route = getattr(routing, f"route_after_{step}")
    decision = route(state(**{step: output}))
    assert (decision.action, expected in decision.reasons) == ("review", True)


def test_missing_details_are_asked_for_once() -> None:
    output = {**SURE, "is_complete": False, "missing_details": ["landmark"]}
    first = routing.route_after_verification(state(verification=output))
    assert (first.action, first.detail) == ("request_info", "landmark")
    again = routing.route_after_verification(
        {"control": {"info_request_count": 1}, "verification": output}
    )
    assert (again.action, again.reasons) == ("review", ["details_still_missing"])


def test_clear_results_continue_without_review() -> None:
    for step in ("complaint", "verification", "prioritization"):
        route = getattr(routing, f"route_after_{step}")
        assert route(state(**{step: SURE})).action == "continue"
    config = routing.DEFAULT_REVIEW_CONFIG.model_copy(update={"review_every_work_order": False})
    assert routing.route_after_resolution(state(resolution={}), config).action == (
        "create_work_order"
    )
    chosen = state(department={}, decisions=[{"edits": {"department_id": 3}}])
    assert routing.route_after_department(chosen).action == "continue"


@pytest.mark.parametrize(
    ("edits", "current", "expected"),
    [
        ({"category_id": 2}, "resolution", "verification"),
        ({"factor_ratings": {"urgency": "high"}}, "resolution", "scoring_recalc"),
        ({"priority_level": "high"}, "prioritization", "department"),
        ({"department_id": 2}, "resolution", "resolution"),
        ({"title": "New"}, "resolution", "create_work_order"),
        ({"category_id": None, "title": " "}, "complaint", "verification"),
        # An edit never skips forward past a step that has not run.
        ({"title": "New"}, "complaint", "verification"),
    ],
)
def test_edits_send_the_run_to_the_earliest_affected_step(
    edits: dict[str, Any], current: str, expected: str
) -> None:
    assert routing.continuation_step_for_edits(edits, current_step=current) == expected
