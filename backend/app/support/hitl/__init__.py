"""Shared HITL constants, and hazard-priority helpers (P9-T03)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

HAZARD_REASON = "possible_hazard"
URGENT_REASON = "urgent_hazard"

# Danger to life that should not wait in a queue. Deliberately narrow: an ordinary pothole is a
# hazard, not an emergency. English only; other languages are matched through the agent's English
# summary and hazard list. Sample list, not confirmed by the municipality (PC-07).
_URGENT = re.compile(
    r"\b(?:(?:live|exposed|dangling|fallen|snapped)(?: electric(?:al)?)? "
    r"(?:wires?|cables?|conductors?)"
    r"|(?:wires?|cables?|power ?lines?) (?:are |is |have |has )?"
    r"(?:down|hanging|fallen|exposed|dangling)"
    r"|electrocut\w*|electric(?:al)? shock|spark(?:s|ing)|gas leak\w*|leaking gas"
    r"|on fire|caught fire|fire hazard|(?:open|missing) manhole(?: cover)?|drown\w*"
    r"|(?:building|wall|roof|bridge) (?:has )?collaps\w*"
    r"|collaps(?:ed|ing) (?:building|wall|roof|bridge))\b",
    flags=re.IGNORECASE,
)


def is_urgent(*texts: str | None) -> bool:
    """True if any text describes an immediate danger to life."""
    return any(_URGENT.search(text) for text in texts if text)


REVIEW_REASON_LABELS: dict[str, str] = {
    "urgent_hazard": "Urgent: danger to life",
    "possible_hazard": "Possible immediate hazard",
    "other_category": "Classified as Other",
    "possible_multiple_issues": "Multiple issues in one complaint",
    "low_confidence": "Low AI confidence",
    "poor_evidence": "Evidence is unclear",
    "other_or_multiple_issues": "Other or multiple issues",
    "contradiction": "Contradiction in the report",
    "location_problem": "Location needs checking",
    "missing_factor": "Priority information missing",
    "no_or_multiple_departments": "Department needs confirming",
    "missing_details": "Details missing",
    "contradictions": "Contradictions with evidence",
    "jurisdiction_outside": "Location outside boundary",
    "jurisdiction_unclear": "Jurisdiction unclear",
    "possible_duplicate": "Possible duplicate complaint",
    "no_department_match": "No matching department responsibility",
    "details_still_missing": "Details still missing after citizen reply",
    "pilot_review_all": "Pilot review before work order creation",
    "no_usable_content": "No readable complaint content",
    "processing_failed": "Background processing failed",
    "work_order_returned": "Work order returned by officer",
    "reopen_requested": "Citizen requested reopening",
}


def has_hazard_reason(reasons: Sequence[str] | None) -> bool:
    """Return True if the review task carries the ``possible_hazard`` flag."""
    if not reasons:
        return False
    return HAZARD_REASON in reasons or URGENT_REASON in reasons


def make_decision_record(
    *,
    review_task_id: int,
    decision: str,
    reviewer_id: int,
    decided_at: datetime,
    step: str | None = None,
    reason: str | None = None,
    edits: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a JSON-serializable decision record compatible with ``WorkflowState.decisions``."""
    return {
        "review_task_id": review_task_id,
        "decision": decision,
        "decision_reason": reason,
        "reason": reason,
        "reviewer_id": reviewer_id,
        "decided_at": decided_at.isoformat(),
        "step": step,
        "edits": dict(edits) if edits is not None else None,
    }


__all__ = [
    "HAZARD_REASON",
    "REVIEW_REASON_LABELS",
    "has_hazard_reason",
    "make_decision_record",
]
