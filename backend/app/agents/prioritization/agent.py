"""Prioritization Agent: LLM qualitative ratings + deterministic Python score (P8-T08)."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.agents.activity import AgentActivity
from app.agents.base import run_agent_with_retry
from app.agents.prioritization.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.prioritization.schema import PrioritizationLLMOutput
from app.agents.prioritization.tools import (
    MEASURABLE_FACTORS,
    OPTIONAL_FACTORS,
    UNSTATED_FACTORS,
    SensitivePlaceLookup,
    gather_measurable_factors,
    persist_priority_assessment,
)
from app.core.config import Settings
from app.llm.client import LLMClientAPI, model_for_agent
from app.schemas.configuration import ScoringConfig
from app.services import configuration, scoring
from app.services.scoring import FactorRatingInput, ScoringResult
from app.support.gis.coordinates import GeoPoint
from app.support.gis.places import SEARCH_RADIUS_M, find_places, rate_places
from app.workflow.state import (
    WorkflowState,
    effective_category_id,
    effective_factor_ratings,
    effective_location,
)


def _as_str_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


def _extract_evidence_findings(state: WorkflowState) -> list[Mapping[str, Any]]:
    inputs = state.get("inputs")
    if not isinstance(inputs, Mapping):
        return []
    parts = inputs.get("parts")
    if not isinstance(parts, list):
        return []
    return [
        part
        for part in parts
        if isinstance(part, Mapping) and str(part.get("kind") or "") != "text"
    ]


def _format_location_summary(location: Mapping[str, Any]) -> str | None:
    parts: list[str] = []
    address = location.get("address_text")
    if isinstance(address, str) and address.strip():
        parts.append(f"Address: {address.strip()}")
    return "; ".join(parts) if parts else None


def _format_verification_notes(verification: Mapping[str, Any]) -> str | None:
    notes: list[str] = []
    missing = _as_str_list(verification.get("missing_details"))
    contradictions = _as_str_list(verification.get("contradictions"))
    if missing:
        notes.append(f"Missing details noted: {', '.join(missing)}")
    if contradictions:
        notes.append(f"Contradictions noted: {', '.join(contradictions)}")
    area_name = verification.get("area_name")
    if isinstance(area_name, str) and area_name.strip():
        notes.append(f"Jurisdiction area: {area_name.strip()}")
    return "\n".join(notes) if notes else None


def _coerce_factor_input(raw_value: Any) -> FactorRatingInput:
    if isinstance(raw_value, FactorRatingInput):
        return raw_value
    if isinstance(raw_value, str):
        normalized = raw_value.strip().lower()
        return FactorRatingInput(rating=normalized or None, reason="")
    if isinstance(raw_value, Mapping):
        raw_rating = raw_value.get("rating")
        rating = raw_rating.strip().lower() if isinstance(raw_rating, str) else None
        if rating == "":
            rating = None
        raw_numeric = raw_value.get("numeric_value")
        numeric_value = float(raw_numeric) if isinstance(raw_numeric, int | float) else None
        reason = str(raw_value.get("reason") or "")
        return FactorRatingInput(
            rating=rating,
            numeric_value=numeric_value,
            reason=reason,
            unavailable=bool(raw_value.get("unavailable")),
        )
    return FactorRatingInput(rating=None, reason="")


def _serialize_factor_rating(item: FactorRatingInput) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "rating": item.rating,
        "reason": item.reason,
    }
    if item.numeric_value is not None:
        payload["numeric_value"] = item.numeric_value
    if item.unavailable:
        payload["unavailable"] = True
    return payload


def _normalize_llm_factor_ratings(
    llm_output: PrioritizationLLMOutput,
    qualitative_factors: list[str],
) -> dict[str, FactorRatingInput]:
    qualitative_set = set(qualitative_factors)
    normalized_lookup = {name.lower(): name for name in qualitative_factors}
    ratings: dict[str, FactorRatingInput] = {}

    for raw_name, item in llm_output.factor_ratings.items():
        if raw_name in MEASURABLE_FACTORS:
            continue
        target_name = raw_name
        if target_name not in qualitative_set:
            candidate = raw_name.strip().lower().replace(" ", "_")
            if candidate in normalized_lookup:
                target_name = normalized_lookup[candidate]
        if target_name in MEASURABLE_FACTORS:
            continue
        ratings[target_name] = FactorRatingInput(
            rating=item.rating,
            reason=item.reason.strip(),
        )
    return ratings


_RATING_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}
_LEVEL_NAMES = {
    "critical": "P0 Critical",
    "high": "P1 High",
    "medium": "P2 Medium",
    "low": "P3 Low",
}
_MEASURED_LABELS = {
    "report_count": "Other reports of the same problem",
    "recurrence": "Fixed here before",
    "sensitive_place_nearby": "Sensitive places list",
}


def _words(factor_name: str) -> str:
    return factor_name.replace("_", " ")


def _describe_score(result: ScoringResult) -> tuple[str, str]:
    """The result and the reason. The model only rates; `services/scoring.py` sets the score."""
    rated = [
        f"{_words(name)} {factor['rating'] or factor['value']}"
        for name, factor in result.factors.items()
        if factor["value"] is not None
    ]
    unknown = [_words(name) for name in result.missing_factors]
    still_needed = f"Not known: {', '.join(unknown)}." if unknown else ""
    if not result.has_value:
        return "No score, because nothing could be rated", still_needed
    score = int(result.score + Decimal("0.5"))  # halves round up, as the web pages do
    level = f"{_LEVEL_NAMES[result.level]} priority, {score} out of 100"
    return (
        f"Provisional: {level}" if unknown else level,
        f"Fixed rules worked out the score from these ratings: {', '.join(rated)}.\n{still_needed}",
    )


def _add_map_places(
    ratings: dict[str, FactorRatingInput],
    state: WorkflowState,
    settings: Settings,
    activity: AgentActivity,
) -> None:
    """Raise `location_sensitivity` to what the map shows is nearby (never lower it)."""
    label = f"Places within {SEARCH_RADIUS_M} m on the map"
    location = effective_location(state)
    latitude, longitude = location.get("latitude"), location.get("longitude")
    if latitude is None or longitude is None:
        activity.check(label, "Not searched, because the location is missing.")
        return
    found = find_places(settings, GeoPoint(latitude=float(latitude), longitude=float(longitude)))
    if found is None:
        activity.check(label, "Not known, because the map service is off or did not answer.")
        return
    mapped = rate_places(found)
    nearest = ", ".join(
        f"{p.name or p.kind.replace('_', ' ')} ({p.distance_m:.0f} m)" for p in found[:3]
    )
    activity.check(
        label,
        f"{len(found)} found. Nearest: {nearest}."
        if found
        else "No school, hospital, bus stop or market.",
    )
    current = ratings.get("location_sensitivity")
    said = current.rating if current is not None else None
    if said is not None and _RATING_RANK.get(said, 0) >= _RATING_RANK[mapped]:
        return
    ratings["location_sensitivity"] = FactorRatingInput(
        rating=mapped,
        reason=(
            f"OpenStreetMap: {nearest}."
            if nearest
            else "OpenStreetMap shows no school, hospital, bus stop or market nearby."
        ),
    )


def run_prioritization_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    sensitive_place_lookup: SensitivePlaceLookup | None = None,
    activity: AgentActivity | None = None,
) -> dict[str, Any]:
    """Run the Prioritization Agent and deterministic Python scoring (P8-T08).

    The LLM supplies qualitative factor ratings and justifications only. Deterministic Python
    gathers measurable factors, applies staff factor overrides from ``state["decisions"]``,
    computes the score and level via ``services/scoring.py``, and persists ``PriorityAssessment``
    when ``workflow_run_id`` is present and no required factor is missing.
    """
    activity = activity or AgentActivity()
    identity = state.get("identity") or {}
    raw_complaint_id = identity.get("complaint_id")
    raw_workflow_run_id = identity.get("workflow_run_id")
    complaint_id = int(raw_complaint_id) if isinstance(raw_complaint_id, int) else None
    workflow_run_id = int(raw_workflow_run_id) if isinstance(raw_workflow_run_id, int) else None

    scoring_config, config_version = configuration.get_active_settings(
        session, "scoring", ScoringConfig
    )
    qualitative_factors = [
        name
        for name, weight in scoring_config.factor_weights.items()
        if weight > 0 and name not in MEASURABLE_FACTORS
    ]
    weighted = sum(weight > 0 for weight in scoring_config.factor_weights.values())
    activity.check("Scoring rules", f"Version {config_version.version}, with {weighted} factors.")

    updated_control = deepcopy(dict(state.get("control") or {}))
    updated_control["current_step"] = "prioritization"

    if qualitative_factors:
        inputs_section = state.get("inputs") or {}
        complaint_section = state.get("complaint") or {}
        verification_section = state.get("verification") or {}
        location = effective_location(state)
        verification_notes = _format_verification_notes(verification_section)

        user_content = build_user_prompt(
            qualitative_factors=qualitative_factors,
            rating_scale=scoring_config.rating_scale,
            complaint_summary=str(complaint_section.get("summary") or ""),
            description=str(inputs_section.get("description") or ""),
            category_name=(
                str(complaint_section["category_name"])
                if complaint_section.get("category_name")
                else None
            ),
            category_id=effective_category_id(state),
            hazard_indicators=_as_str_list(complaint_section.get("hazard_indicators")),
            details=_as_str_list(complaint_section.get("details")),
            evidence_findings=_extract_evidence_findings(state),
            location_summary=_format_location_summary(location),
            verification_notes=verification_notes,
        )
        activity.read_submission(inputs_section, user_content)
        activity.read(
            "From the Complaint Agent",
            complaint_section.get("category_name"),
            complaint_section.get("summary"),
            *_as_str_list(complaint_section.get("details")),
            *_as_str_list(complaint_section.get("hazard_indicators")),
        )
        activity.read("From the Verification Agent", verification_notes)
        activity.read("Address", location.get("address_text"))

        def _require_every_factor(output: PrioritizationLLMOutput) -> PrioritizationLLMOutput:
            rated = _normalize_llm_factor_ratings(output, qualitative_factors)
            omitted = [
                name
                for name in qualitative_factors
                if name not in rated and name not in UNSTATED_FACTORS
            ]
            if omitted:
                raise ValueError(
                    f"factor_ratings must include {', '.join(omitted)}; "
                    "use a null rating when the evidence is insufficient."
                )
            return output

        llm_output, error = run_agent_with_retry(
            agent="prioritization",
            schema=PrioritizationLLMOutput,
            llm_client=llm_client,
            model_name=model_for_agent(settings, "prioritization"),
            system_prompt=SYSTEM_PROMPT,
            user_content=user_content,
            prompt_version=PROMPT_VERSION,
            validator=_require_every_factor,
            session=session,
            workflow_run_id=workflow_run_id,
            max_retries=settings.llm_max_retries,
            activity=activity,
        )
        if llm_output is None:
            errors = list(updated_control.get("errors") or [])
            errors.append(
                {
                    "agent": "prioritization",
                    "step": "prioritization",
                    "error": error or "Prioritization agent failed to produce valid ratings.",
                }
            )
            updated_control["errors"] = errors
            return {"prioritization": None, "control": updated_control}
    else:
        llm_output = PrioritizationLLMOutput(factor_ratings={}, confidence=1.0)

    llm_ratings = _normalize_llm_factor_ratings(llm_output, qualitative_factors)
    for name in OPTIONAL_FACTORS.intersection(qualitative_factors):
        item = llm_ratings.get(name)
        if item is None or item.rating is None:
            llm_ratings[name] = FactorRatingInput(
                reason=(item.reason if item else "") or "The complaint does not say.",
                unavailable=True,
            )
    if "location_sensitivity" in qualitative_factors:
        _add_map_places(llm_ratings, state, settings, activity)
    measurable_ratings = gather_measurable_factors(
        session,
        state,
        scoring_config,
        sensitive_place_lookup=sensitive_place_lookup,
    )
    for name, item in measurable_ratings.items():
        activity.check(_MEASURED_LABELS[name], item.reason)

    # Combine fresh LLM qualitative ratings + fresh measurable factors, then apply any staff
    # edits from state["decisions"] via effective_factor_ratings() without mutating `state`.
    merged_agent_ratings: dict[str, dict[str, Any]] = {
        name: _serialize_factor_rating(item) for name, item in llm_ratings.items()
    }
    for name, item in measurable_ratings.items():
        merged_agent_ratings[name] = _serialize_factor_rating(item)

    candidate_state: WorkflowState = {
        **state,
        "prioritization": {"factor_ratings": merged_agent_ratings},
    }
    effective_raw = effective_factor_ratings(candidate_state)

    factor_inputs: dict[str, FactorRatingInput] = {}
    serialized_ratings: dict[str, dict[str, Any]] = {}
    for factor_name, raw_val in effective_raw.items():
        coerced = _coerce_factor_input(raw_val)
        factor_inputs[factor_name] = coerced
        serialized_ratings[factor_name] = _serialize_factor_rating(coerced)

    scoring_result = scoring.calculate_priority(
        scoring_config,
        config_version.id,
        factor_inputs,
    )
    activity.decide(*_describe_score(scoring_result))

    if complaint_id is not None and workflow_run_id is not None:
        persist_priority_assessment(
            session,
            complaint_id=complaint_id,
            workflow_run_id=workflow_run_id,
            scoring_result=scoring_result,
        )

    return {
        "prioritization": {
            "factor_ratings": serialized_ratings,
            "factors": scoring_result.factors,
            "score": float(scoring_result.score) if scoring_result.has_value else None,
            "level": scoring_result.level if scoring_result.has_value else None,
            "config_version_id": scoring_result.config_version_id,
            "missing_factors": list(scoring_result.missing_factors),
            "confidence": float(llm_output.confidence),
        },
        "control": updated_control,
    }
