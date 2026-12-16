"""Shared LangGraph workflow state and effective-value resolution (P8-T01, P8-T02).

Staff edits are appended to ``state["decisions"]`` and never overwrite agent sections.
Both values remain preserved for audit and override metrics (FR-21, BR-06).
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any, TypedDict

_DECISION_META_KEYS = frozenset(
    {
        "decision",
        "decision_reason",
        "reason",
        "reviewer_id",
        "decided_at",
        "step",
        "review_task_id",
        "edits",
        "created_at",
    }
)
_LOCATION_FIELDS = (
    "latitude",
    "longitude",
    "location_source",
    "location_accuracy_m",
    "address_text",
    "area_id",
)
_WORK_ORDER_DRAFT_FIELDS = (
    "title",
    "summary",
    "recommended_actions",
    "citations",
    "notes",
    "target_date",
)
_SECTION_SEARCH_ORDER = (
    "resolution",
    "department",
    "prioritization",
    "verification",
    "complaint",
    "location",
    "inputs",
    "identity",
    "control",
)


class WorkflowState(TypedDict, total=False):
    """Serializable shared state passed between workflow nodes and checkpoints.

    Each section has a single owner. Never store raw file bytes or database sessions here.
    """

    identity: dict[str, Any]
    inputs: dict[str, Any]
    location: dict[str, Any]
    complaint: dict[str, Any] | None
    verification: dict[str, Any] | None
    prioritization: dict[str, Any] | None
    department: dict[str, Any] | None
    resolution: dict[str, Any] | None
    decisions: list[dict[str, Any]]
    control: dict[str, Any]


def make_initial_state(
    *,
    complaint_id: int,
    reference: str,
    workflow_run_id: int,
    graph_version: str,
    thread_id: str,
    description: str | None = None,
    suggested_category_id: int | None = None,
    parts: list[dict[str, Any]] | None = None,
    file_ids: list[int] | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    location_source: str | None = None,
    location_accuracy_m: float | None = None,
    address_text: str | None = None,
    area_id: int | None = None,
    pilot_review_all: bool = True,
) -> WorkflowState:
    """Create a clean, JSON-serializable initial ``WorkflowState`` for a new run."""
    return WorkflowState(
        identity={
            "complaint_id": complaint_id,
            "reference": reference,
            "workflow_run_id": workflow_run_id,
            "graph_version": graph_version,
            "thread_id": thread_id,
        },
        inputs={
            "description": description or "",
            "suggested_category_id": suggested_category_id,
            "parts": list(parts or []),
            "file_ids": list(file_ids or []),
        },
        location={
            "latitude": latitude,
            "longitude": longitude,
            "location_source": location_source,
            "location_accuracy_m": location_accuracy_m,
            "address_text": address_text,
            "area_id": area_id,
        },
        complaint=None,
        verification=None,
        prioritization=None,
        department=None,
        resolution=None,
        decisions=[],
        control={
            "current_step": "start",
            "review_reasons": [],
            "retry_counts": {},
            "info_request_count": 0,
            "errors": [],
            "pilot_review_all": pilot_review_all,
            "should_stop": False,
            "terminal_decision": None,
            "work_order_id": None,
            "restart_from": None,
        },
    )


def _extract_from_decision(entry: Mapping[str, Any], key: str) -> Any:
    edits = entry.get("edits")
    if isinstance(edits, Mapping):
        if key in edits and edits[key] is not None:
            return edits[key]
        if "." in key:
            nested = _lookup_dotted(edits, key)
            if nested is not None:
                return nested
    if key not in _DECISION_META_KEYS and key in entry and entry[key] is not None:
        return entry[key]
    if "." in key:
        head = key.split(".", 1)[0]
        if head not in _DECISION_META_KEYS:
            nested = _lookup_dotted(entry, key)
            if nested is not None:
                return nested
    return None


def _lookup_dotted(mapping: Mapping[str, Any], dotted_key: str) -> Any:
    current: Any = mapping
    for part in dotted_key.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _latest_decision_value(state: WorkflowState, *keys: str) -> Any:
    decisions = state.get("decisions") or []
    for entry in reversed(decisions):
        if not isinstance(entry, Mapping):
            continue
        for key in keys:
            value = _extract_from_decision(entry, key)
            if value is not None:
                return value
    return None


def effective_category_id(state: WorkflowState) -> int | None:
    """Return the effective category ID (staff edit over Complaint Agent output)."""
    staff_val = _latest_decision_value(state, "category_id")
    if staff_val is not None:
        return int(staff_val)
    complaint = state.get("complaint")
    if isinstance(complaint, Mapping):
        agent_val = complaint.get("category_id")
        if agent_val is not None:
            return int(agent_val)
    return None


def effective_location(state: WorkflowState) -> dict[str, Any]:
    """Return the effective location dict, merging chronological staff edits over base location."""
    base_raw = state.get("location")
    resolved: dict[str, Any] = deepcopy(dict(base_raw)) if isinstance(base_raw, Mapping) else {}

    for entry in state.get("decisions") or []:
        if not isinstance(entry, Mapping):
            continue
        loc_edit = _extract_from_decision(entry, "location")
        if isinstance(loc_edit, Mapping):
            for field_name, field_value in loc_edit.items():
                if field_value is not None:
                    resolved[str(field_name)] = deepcopy(field_value)
        for field_name in _LOCATION_FIELDS:
            direct_val = _extract_from_decision(entry, field_name)
            if direct_val is not None:
                resolved[field_name] = deepcopy(direct_val)

    return resolved


def effective_factor_ratings(state: WorkflowState) -> dict[str, Any]:
    """Return effective factor ratings, merging staff edits over Prioritization Agent ratings."""
    prioritization = state.get("prioritization")
    base: dict[str, Any] = {}
    if isinstance(prioritization, Mapping):
        raw = prioritization.get("factor_ratings")
        if not isinstance(raw, Mapping):
            raw = prioritization.get("factors")
        if isinstance(raw, Mapping):
            base = deepcopy(dict(raw))

    for entry in state.get("decisions") or []:
        if not isinstance(entry, Mapping):
            continue
        edit_ratings = _extract_from_decision(entry, "factor_ratings")
        if not isinstance(edit_ratings, Mapping):
            edit_ratings = _extract_from_decision(entry, "factors")
        if isinstance(edit_ratings, Mapping):
            for factor_name, factor_val in edit_ratings.items():
                if factor_val is not None:
                    base[str(factor_name)] = deepcopy(factor_val)

    return base


def effective_priority_level(state: WorkflowState) -> str | None:
    """Return the effective priority level (staff edit/override over calculated level)."""
    staff_val = _latest_decision_value(state, "priority_level")
    if staff_val is not None:
        return str(staff_val)
    prioritization = state.get("prioritization")
    if isinstance(prioritization, Mapping):
        level = prioritization.get("priority_level")
        if level is None:
            level = prioritization.get("level")
        if level is not None:
            return str(level)
    return None


def effective_department_id(state: WorkflowState) -> int | None:
    """Return the effective department ID (staff edit over Department Agent output)."""
    staff_val = _latest_decision_value(state, "department_id")
    if staff_val is not None:
        return int(staff_val)
    department = state.get("department")
    if isinstance(department, Mapping):
        agent_val = department.get("department_id")
        if agent_val is not None:
            return int(agent_val)
    return None


def effective_work_order_draft(state: WorkflowState) -> dict[str, Any] | None:
    """Return the effective work order draft, merging staff edits over Resolution Agent output."""
    resolution = state.get("resolution")
    draft: dict[str, Any] | None = None
    if isinstance(resolution, Mapping):
        nested = resolution.get("work_order_draft")
        if isinstance(nested, Mapping):
            draft = deepcopy(dict(nested))
        else:
            draft = deepcopy(dict(resolution))

    for entry in state.get("decisions") or []:
        if not isinstance(entry, Mapping):
            continue
        draft_edit = _extract_from_decision(entry, "work_order_draft")
        if not isinstance(draft_edit, Mapping):
            draft_edit = _extract_from_decision(entry, "work_order")
        if isinstance(draft_edit, Mapping):
            if draft is None:
                draft = {}
            for field_name, field_value in draft_edit.items():
                if field_value is not None:
                    draft[str(field_name)] = deepcopy(field_value)
        for field_name in _WORK_ORDER_DRAFT_FIELDS:
            direct_val = _extract_from_decision(entry, field_name)
            if direct_val is not None:
                if draft is None:
                    draft = {}
                draft[field_name] = deepcopy(direct_val)

    return draft


def effective_value(state: WorkflowState, key: str, default: Any = None) -> Any:
    """Return the effective value for ``key`` (latest staff decision over agent output).

    Staff edits in ``state["decisions"]`` always take precedence without mutating any
    underlying agent section.
    """
    if key == "category_id":
        val = effective_category_id(state)
        return default if val is None else val
    if key == "location":
        loc = effective_location(state)
        return loc if loc else default
    if key == "factor_ratings":
        ratings = effective_factor_ratings(state)
        return ratings if ratings else default
    if key == "priority_level":
        level = effective_priority_level(state)
        return default if level is None else level
    if key == "department_id":
        dept_id = effective_department_id(state)
        return default if dept_id is None else dept_id
    if key == "work_order_draft":
        draft = effective_work_order_draft(state)
        return default if draft is None else draft

    staff_val = _latest_decision_value(state, key)
    if staff_val is not None:
        return deepcopy(staff_val)

    if "." in key:
        nested = _lookup_dotted(state, key)
        return default if nested is None else deepcopy(nested)

    for section_name in _SECTION_SEARCH_ORDER:
        section = state.get(section_name)
        if isinstance(section, Mapping) and key in section and section[key] is not None:
            return deepcopy(section[key])

    return default
