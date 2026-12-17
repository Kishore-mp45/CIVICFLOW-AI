"""Pure Python conditional routing and edit-continuation rules (P9-T01).

All routing decisions are deterministic functions of ``WorkflowState`` and ``ReviewConfig``;
an LLM never chooses the next workflow step (SYSTEM_ARCHITECTURE.md Section 7.3, 11.2).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from app.processing import schemas as processing
from app.schemas.configuration import ReviewConfig
from app.workflow.state import WorkflowState, effective_department_id

RouteAction = Literal["continue", "request_info", "review", "create_work_order"]
AgentName = Literal["complaint", "verification", "prioritization", "department", "resolution"]

DEFAULT_REVIEW_CONFIG = ReviewConfig(
    confidence_thresholds={
        "complaint": 0.7,
        "verification": 0.7,
        "prioritization": 0.7,
        "department": 0.7,
        "resolution": 0.7,
    },
    review_every_work_order=True,
    max_agent_retries=2,
)

_STEP_ORDER: dict[str, int] = {
    "complaint": 0,
    "verification": 1,
    "prioritization": 2,
    "scoring_recalc": 3,
    "department": 4,
    "resolution": 5,
    "create_work_order": 6,
}

_NEXT_STEP_MAP: dict[str, str] = {
    "start": "complaint",
    "complaint": "verification",
    "verification": "prioritization",
    "prioritization": "department",
    "scoring_recalc": "department",
    "department": "resolution",
    "resolution": "create_work_order",
    "create_work_order": "create_work_order",
}

# Flags meaning the evidence may have been misread, so the AI's reading needs a person.
_POOR_EVIDENCE_FLAGS = frozenset(
    {
        processing.FLAG_BLURRED,
        processing.FLAG_DARK,
        processing.FLAG_UNRELATED,
        processing.FLAG_EMPTY_TRANSCRIPT,
        processing.FLAG_SHORT_TRANSCRIPT,
        processing.FLAG_UNSUPPORTED_LANGUAGE,
        processing.FLAG_LOW_LANGUAGE_CONFIDENCE,
        processing.FLAG_NO_TEXT,
        processing.FLAG_PARTIAL,
        processing.FLAG_FAILED,
    }
)

_LOCATION_EDIT_KEYS = frozenset(
    {
        "location",
        "latitude",
        "longitude",
        "location_source",
        "location_accuracy_m",
        "address_text",
        "area_id",
    }
)

_WORK_ORDER_EDIT_KEYS = frozenset(
    {
        "work_order_draft",
        "work_order",
        "work_order_title",
        "work_order_summary",
        "title",
        "summary",
        "recommended_actions",
        "citations",
        "notes",
        "target_date",
    }
)


@dataclass(frozen=True, slots=True)
class RouteDecision:
    """Result of a post-agent routing evaluation."""

    action: RouteAction
    reasons: list[str] = field(default_factory=list)
    detail: str | None = None


def _non_empty_strings(raw: Any) -> list[str]:
    if not isinstance(raw, Sequence) or isinstance(raw, str | bytes):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


def _has_agent_error(state: WorkflowState, agent_name: AgentName) -> tuple[bool, str | None]:
    section = state.get(agent_name)
    if section is None or not isinstance(section, Mapping):
        return True, f"{agent_name} agent produced no output."

    section_error = section.get("error")
    if isinstance(section_error, str) and section_error.strip():
        return True, section_error.strip()
    if section_error:
        return True, str(section_error)

    control = state.get("control")
    if isinstance(control, Mapping):
        raw_errors = control.get("errors")
        if isinstance(raw_errors, Sequence) and not isinstance(raw_errors, str | bytes):
            for entry in raw_errors:
                if not isinstance(entry, Mapping):
                    continue
                if entry.get("agent") == agent_name or entry.get("step") == agent_name:
                    msg = entry.get("error")
                    return True, str(msg).strip() if msg else f"{agent_name} agent failed."

    return False, None


def _low_confidence_detail(
    section: Mapping[str, Any],
    *,
    agent: AgentName,
    review_config: ReviewConfig,
    allow_missing: bool = False,
) -> str | None:
    threshold = float(review_config.confidence_thresholds[agent])
    raw_conf = section.get("confidence")
    if raw_conf is None:
        return None if allow_missing else f"{agent} confidence missing (threshold {threshold:.2f})"
    if isinstance(raw_conf, bool) or not isinstance(raw_conf, int | float):
        return f"{agent} confidence invalid ({raw_conf!r})"
    conf = float(raw_conf)
    if not math.isfinite(conf):
        return f"{agent} confidence is not finite ({raw_conf!r})"
    if conf < threshold:
        return f"{agent} confidence {conf:.2f} < threshold {threshold:.2f}"
    return None


def _hazard_already_reviewed(state: WorkflowState) -> bool:
    decisions = state.get("decisions")
    if not isinstance(decisions, Sequence) or isinstance(decisions, str | bytes):
        return False
    for entry in decisions:
        if not isinstance(entry, Mapping):
            continue
        decision = entry.get("decision")
        if decision not in ("approve", "edit"):
            continue
        reasons = entry.get("reasons")
        if (
            isinstance(reasons, Sequence)
            and not isinstance(reasons, str | bytes)
            and "possible_hazard" in reasons
        ):
            return True
        if entry.get("step") == "complaint":
            return True
    return False


def _has_meaningful_edit(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, Mapping):
        return any(v is not None for v in value.values())
    if isinstance(value, str):
        return bool(value.strip())
    return True


def route_after_complaint(
    state: WorkflowState,
    review_config: ReviewConfig | None = None,
) -> RouteDecision:
    """Determine the next action after the Complaint Agent runs."""
    config = review_config or DEFAULT_REVIEW_CONFIG
    failed, err_detail = _has_agent_error(state, "complaint")
    if failed:
        return RouteDecision(action="review", reasons=["agent_failure"], detail=err_detail)

    complaint = state.get("complaint")
    if not isinstance(complaint, Mapping):
        return RouteDecision(
            action="review",
            reasons=["agent_failure"],
            detail="complaint section missing.",
        )

    reasons: list[str] = []
    details: list[str] = []

    category_name = str(complaint.get("category_name") or "").strip().lower()
    multiple = bool(complaint.get("possible_multiple_issues"))
    if category_name == "other" or multiple:
        reasons.append("other_or_multiple_issues")
        if category_name == "other" and multiple:
            details.append("category is 'other' and multiple issues detected")
        elif category_name == "other":
            details.append("category is 'other'")
        else:
            details.append("possible multiple issues detected")

    hazards = _non_empty_strings(complaint.get("hazard_indicators"))
    if hazards:
        reasons.append("possible_hazard")
        details.append(f"hazard indicators: {', '.join(hazards)}")

    low_conf = _low_confidence_detail(complaint, agent="complaint", review_config=config)
    if low_conf is not None:
        reasons.append("low_confidence")
        details.append(low_conf)

    flags = sorted(
        {
            flag
            for part in (state.get("inputs") or {}).get("parts") or []
            for flag in part.get("quality_flags") or []
            if flag in _POOR_EVIDENCE_FLAGS
        }
    )
    if flags:
        reasons.append("poor_evidence")
        details.append(f"evidence quality: {', '.join(flags)}")

    if reasons:
        return RouteDecision(action="review", reasons=reasons, detail="; ".join(details) or None)
    return RouteDecision(action="continue", reasons=[], detail=None)


def route_after_verification(
    state: WorkflowState,
    review_config: ReviewConfig | None = None,
) -> RouteDecision:
    """Determine the next action after the Verification Agent runs.

    Review triggers always take precedence over ``request_info``. When details are
    missing and no review trigger applies, one automatic information request is allowed
    per run; subsequent incomplete cycles escalate to staff review (``details_still_missing``,
    C-02).
    """
    config = review_config or DEFAULT_REVIEW_CONFIG
    failed, err_detail = _has_agent_error(state, "verification")
    if failed:
        return RouteDecision(action="review", reasons=["agent_failure"], detail=err_detail)

    verification = state.get("verification")
    if not isinstance(verification, Mapping):
        return RouteDecision(
            action="review",
            reasons=["agent_failure"],
            detail="verification section missing.",
        )

    reasons: list[str] = []
    details: list[str] = []

    contradictions = _non_empty_strings(verification.get("contradictions"))
    if contradictions:
        reasons.append("contradiction")
        details.append(f"contradictions: {', '.join(contradictions)}")

    raw_dups = verification.get("possible_duplicate_ids")
    dup_ids = (
        [item for item in raw_dups if item is not None]
        if isinstance(raw_dups, Sequence) and not isinstance(raw_dups, str | bytes)
        else []
    )
    if dup_ids:
        reasons.append("possible_duplicate")
        details.append(f"possible duplicate IDs: {', '.join(str(i) for i in dup_ids)}")

    jurisdiction_status = verification.get("jurisdiction_status")
    if jurisdiction_status in ("outside", "unclear"):
        reasons.append("location_problem")
        msg = verification.get("jurisdiction_message")
        details.append(
            str(msg).strip()
            if isinstance(msg, str) and msg.strip()
            else f"jurisdiction_status={jurisdiction_status}"
        )

    low_conf = _low_confidence_detail(verification, agent="verification", review_config=config)
    if low_conf is not None:
        reasons.append("low_confidence")
        details.append(low_conf)

    missing_details = _non_empty_strings(verification.get("missing_details"))
    is_incomplete = (verification.get("is_complete") is False) or bool(missing_details)

    control = state.get("control")
    raw_info_count = control.get("info_request_count", 0) if isinstance(control, Mapping) else 0
    info_request_count = int(raw_info_count) if isinstance(raw_info_count, int) else 0

    if is_incomplete:
        if info_request_count == 0 and not reasons:
            raw_question = verification.get("citizen_question")
            question = (
                str(raw_question).strip()
                if isinstance(raw_question, str) and raw_question.strip()
                else (", ".join(missing_details) or "Additional details requested.")
            )
            return RouteDecision(
                action="request_info",
                reasons=["missing_details"],
                detail=question,
            )
        if info_request_count > 0:
            reasons.append("details_still_missing")
            details.append(
                f"details still missing after {info_request_count} information request(s)"
            )

    if reasons:
        return RouteDecision(action="review", reasons=reasons, detail="; ".join(details) or None)
    return RouteDecision(action="continue", reasons=[], detail=None)


def route_after_prioritization(
    state: WorkflowState,
    review_config: ReviewConfig | None = None,
) -> RouteDecision:
    """Determine the next action after the Prioritization Agent runs."""
    config = review_config or DEFAULT_REVIEW_CONFIG
    failed, err_detail = _has_agent_error(state, "prioritization")
    if failed:
        return RouteDecision(action="review", reasons=["agent_failure"], detail=err_detail)

    prioritization = state.get("prioritization")
    if not isinstance(prioritization, Mapping):
        return RouteDecision(
            action="review",
            reasons=["agent_failure"],
            detail="prioritization section missing.",
        )

    reasons: list[str] = []
    details: list[str] = []

    missing_factors = _non_empty_strings(prioritization.get("missing_factors"))
    if missing_factors:
        reasons.append("missing_factor")
        details.append(f"missing factors: {', '.join(missing_factors)}")

    prio_hazards = _non_empty_strings(prioritization.get("hazard_indicators"))
    prio_hazard_flag = bool(prioritization.get("possible_hazard"))
    complaint_section = state.get("complaint")
    complaint_hazards = (
        _non_empty_strings(complaint_section.get("hazard_indicators"))
        if isinstance(complaint_section, Mapping)
        else []
    )
    if (
        prio_hazards
        or prio_hazard_flag
        or (complaint_hazards and not _hazard_already_reviewed(state))
    ):
        reasons.append("possible_hazard")
        hazard_list = prio_hazards or complaint_hazards
        details.append(
            f"hazard indicators: {', '.join(hazard_list)}"
            if hazard_list
            else "possible safety hazard flagged"
        )

    low_conf = _low_confidence_detail(prioritization, agent="prioritization", review_config=config)
    if low_conf is not None:
        reasons.append("low_confidence")
        details.append(low_conf)

    if reasons:
        return RouteDecision(action="review", reasons=reasons, detail="; ".join(details) or None)
    return RouteDecision(action="continue", reasons=[], detail=None)


def route_after_department(
    state: WorkflowState,
    review_config: ReviewConfig | None = None,
) -> RouteDecision:
    """Determine the next action after the Department Agent runs."""
    config = review_config or DEFAULT_REVIEW_CONFIG
    failed, err_detail = _has_agent_error(state, "department")
    if failed:
        return RouteDecision(action="review", reasons=["agent_failure"], detail=err_detail)

    department = state.get("department")
    if not isinstance(department, Mapping):
        return RouteDecision(
            action="review",
            reasons=["agent_failure"],
            detail="department section missing.",
        )

    reasons: list[str] = []
    details: list[str] = []

    # A department chosen by staff settles the question, whatever the agent found.
    decisions = state.get("decisions") or []
    if any((entry.get("edits") or {}).get("department_id") for entry in decisions):
        return RouteDecision(action="continue")

    dept_id = effective_department_id(state)
    candidates = department.get("candidates")
    several = isinstance(candidates, Sequence) and len(candidates) > 1
    no_candidate = bool(department.get("no_candidate"))
    if dept_id is None or no_candidate:
        reasons.append("no_or_multiple_departments")
        reason_text = department.get("reason")
        details.append(
            str(reason_text).strip()
            if isinstance(reason_text, str) and reason_text.strip()
            else "no matching department selected"
        )
    else:
        if several:
            # EC-14: never choose between departments without a person.
            reasons.append("no_or_multiple_departments")
            details.append("several departments are responsible for this category")
        low_conf = _low_confidence_detail(department, agent="department", review_config=config)
        if low_conf is not None:
            reasons.append("low_confidence")
            details.append(low_conf)

    if reasons:
        return RouteDecision(action="review", reasons=reasons, detail="; ".join(details) or None)
    return RouteDecision(action="continue", reasons=[], detail=None)


def route_after_resolution(
    state: WorkflowState,
    review_config: ReviewConfig | None = None,
) -> RouteDecision:
    """Determine the next action after the Resolution Agent runs."""
    config = review_config or DEFAULT_REVIEW_CONFIG
    failed, err_detail = _has_agent_error(state, "resolution")
    if failed:
        return RouteDecision(action="review", reasons=["agent_failure"], detail=err_detail)

    resolution = state.get("resolution")
    if not isinstance(resolution, Mapping):
        return RouteDecision(
            action="review",
            reasons=["agent_failure"],
            detail="resolution section missing.",
        )

    reasons: list[str] = []
    details: list[str] = []

    control = state.get("control")
    pilot_review_all = (
        bool(control.get("pilot_review_all")) if isinstance(control, Mapping) else False
    )
    if pilot_review_all or config.review_every_work_order:
        reasons.append("pilot_approval")
        details.append("pilot work order approval required")

    low_conf = _low_confidence_detail(
        resolution,
        agent="resolution",
        review_config=config,
        allow_missing=True,
    )
    if low_conf is not None:
        reasons.append("low_confidence")
        details.append(low_conf)

    if reasons:
        return RouteDecision(action="review", reasons=reasons, detail="; ".join(details) or None)
    return RouteDecision(action="create_work_order", reasons=[], detail=None)


def next_step_after_review(current_step: str) -> str:
    """Return the workflow step immediately following a review at ``current_step``."""
    return _NEXT_STEP_MAP.get(current_step, "verification")


def continuation_step_for_edits(edits: Mapping[str, Any], *, current_step: str) -> str:
    """Return the earliest graph node affected by staff ``edits`` (Section 11.2).

    Mapping:
    - ``category_id`` or location fields -> ``"verification"``
    - ``factor_ratings`` / ``factors`` -> ``"scoring_recalc"``
    - ``priority_level`` -> step after review (calculated score is kept)
    - ``department_id`` -> ``"resolution"``
    - ``work_order_draft`` / ``work_order`` / draft text fields -> ``"create_work_order"``
    """
    candidates: list[str] = []

    for key, value in edits.items():
        if not _has_meaningful_edit(value):
            continue
        if key == "category_id" or key in _LOCATION_EDIT_KEYS:
            candidates.append("verification")
        elif key in ("factor_ratings", "factors"):
            candidates.append("scoring_recalc")
        elif key == "priority_level":
            candidates.append(next_step_after_review(current_step))
        elif key == "department_id":
            candidates.append("resolution")
        elif key in _WORK_ORDER_EDIT_KEYS:
            candidates.append("create_work_order")

    # An edit can send the run back, never forward past a step that has not run yet.
    candidates.append(next_step_after_review(current_step))

    return min(candidates, key=lambda step: _STEP_ORDER.get(step, len(_STEP_ORDER)))


__all__ = [
    "DEFAULT_REVIEW_CONFIG",
    "RouteAction",
    "RouteDecision",
    "continuation_step_for_edits",
    "next_step_after_review",
    "route_after_complaint",
    "route_after_department",
    "route_after_prioritization",
    "route_after_resolution",
    "route_after_verification",
]
