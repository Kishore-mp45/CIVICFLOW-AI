"""Database and GIS helper tools for the Prioritization Agent (P8-T08)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models.complaints import Complaint, DuplicateCandidate
from app.db.models.workflow import PriorityAssessment
from app.schemas.configuration import ScoringConfig
from app.services.scoring import FactorRatingInput, ScoringResult
from app.support.gis.coordinates import GeoPoint
from app.support.gis.nearby import search_nearby_complaints
from app.workflow.state import WorkflowState, effective_category_id, effective_location

MEASURABLE_FACTORS = frozenset({"report_count", "sensitive_place_nearby", "recurrence"})

# Left out of the weighted average when unknown.
OPTIONAL_FACTORS = frozenset({"environmental_conditions"})

# The model may say nothing about these. Unless optional, an unknown one sends the complaint to
# staff, who fill it in or have the department check it on site.
UNSTATED_FACTORS = OPTIONAL_FACTORS | {"location_sensitivity", "people_affected", "duration"}

# A problem that was fixed and has come back.
_FIXED_STATUSES = frozenset({"RESOLVED", "CLOSED"})

SensitivePlaceLookup = Callable[[Session, WorkflowState], FactorRatingInput | str | bool | None]


def _extract_complaint_id(state: WorkflowState) -> int | None:
    identity = state.get("identity")
    if isinstance(identity, dict):
        raw_id = identity.get("complaint_id")
        if isinstance(raw_id, int):
            return raw_id
    return None


def _rating_with_fallback(
    scoring_config: ScoringConfig,
    *,
    rating: str,
    fallback_numeric: float,
    reason: str,
) -> FactorRatingInput:
    numeric_value = None if rating in scoring_config.rating_scale else fallback_numeric
    return FactorRatingInput(rating=rating, numeric_value=numeric_value, reason=reason)


def _count_confirmed_duplicates(session: Session, complaint_id: int) -> int:
    linked_ids = set(
        session.scalars(
            select(Complaint.id).where(Complaint.primary_complaint_id == complaint_id)
        ).all()
    )
    candidate_targets = set(
        session.scalars(
            select(DuplicateCandidate.candidate_id).where(
                DuplicateCandidate.complaint_id == complaint_id,
                DuplicateCandidate.decision == "confirmed",
            )
        ).all()
    )
    candidate_sources = set(
        session.scalars(
            select(DuplicateCandidate.complaint_id).where(
                DuplicateCandidate.candidate_id == complaint_id,
                DuplicateCandidate.decision == "confirmed",
            )
        ).all()
    )
    all_confirmed = (linked_ids | candidate_targets | candidate_sources) - {complaint_id}
    return len(all_confirmed)


def _rate_report_count(confirmed_duplicates: int) -> tuple[str, float]:
    if confirmed_duplicates <= 0:
        return "none", 0.0
    if confirmed_duplicates <= 2:
        return "low", 0.33
    if confirmed_duplicates <= 5:
        return "medium", 0.66
    return "high", 1.0


def _resolve_sensitive_place(
    session: Session,
    state: WorkflowState,
    scoring_config: ScoringConfig,
    sensitive_place_lookup: SensitivePlaceLookup | None,
) -> FactorRatingInput:
    if sensitive_place_lookup is not None:
        hook_result = sensitive_place_lookup(session, state)
        if isinstance(hook_result, FactorRatingInput):
            if (
                hook_result.numeric_value is None
                and hook_result.rating is not None
                and hook_result.rating not in scoring_config.rating_scale
            ):
                fallback = 1.0 if hook_result.rating == "high" else 0.0
                return FactorRatingInput(
                    rating=hook_result.rating,
                    numeric_value=fallback,
                    reason=hook_result.reason,
                )
            return hook_result
        if isinstance(hook_result, bool):
            rating = "high" if hook_result else "none"
            fallback = 1.0 if hook_result else 0.0
            reason = (
                "Sensitive place detected near complaint location."
                if hook_result
                else "No sensitive place detected near complaint location."
            )
            return _rating_with_fallback(
                scoring_config, rating=rating, fallback_numeric=fallback, reason=reason
            )
        if isinstance(hook_result, str) and hook_result.strip():
            normalized = hook_result.strip().lower()
            fallback_map = {"none": 0.0, "low": 0.33, "medium": 0.66, "high": 1.0}
            return _rating_with_fallback(
                scoring_config,
                rating=normalized,
                fallback_numeric=fallback_map.get(normalized, 0.0),
                reason=f"Sensitive place proximity rated '{normalized}' via GIS lookup.",
            )

    return FactorRatingInput(
        reason="No sensitive-places dataset is loaded, so this factor is left out of the score.",
        unavailable=True,
    )


def _resolve_recurrence(
    session: Session, state: WorkflowState, scoring_config: ScoringConfig
) -> FactorRatingInput:
    """Count earlier fixed complaints of the same category at this place (PostGIS)."""
    location = effective_location(state)
    latitude, longitude = location.get("latitude"), location.get("longitude")
    category_id = effective_category_id(state)
    if latitude is None or longitude is None or category_id is None:
        return FactorRatingInput(
            reason="Location or category is unknown, so recurrence cannot be checked.",
            unavailable=True,
        )

    nearby = search_nearby_complaints(
        session,
        point=GeoPoint(latitude=float(latitude), longitude=float(longitude)),
        radius_m=scoring_config.recurrence_distance_m,
        category_id=category_id,
        since_days=scoring_config.recurrence_window_days,
        exclude_complaint_id=_extract_complaint_id(state),
    )
    count = sum(
        match.complaint.status in _FIXED_STATUSES
        for match in (*nearby.open_matches, *nearby.closed_matches)
    )
    rating, fallback = (
        ("none", 0.0),
        ("low", 0.33),
        ("medium", 0.66),
        ("high", 1.0),
    )[min(count, 3)]
    return _rating_with_fallback(
        scoring_config,
        rating=rating,
        fallback_numeric=fallback,
        reason=(
            f"{count} fixed complaint(s) of this category within "
            f"{scoring_config.recurrence_distance_m:g} m in the last "
            f"{scoring_config.recurrence_window_days} days."
        ),
    )


def gather_measurable_factors(
    session: Session,
    state: WorkflowState,
    scoring_config: ScoringConfig,
    *,
    sensitive_place_lookup: SensitivePlaceLookup | None = None,
) -> dict[str, FactorRatingInput]:
    """Compute configured deterministic Python factors without filling qualitative factors (BR-12).

    Only measurable factors configured with ``weight > 0`` in ``scoring_config.factor_weights``
    are returned. Unknown or missing required qualitative factors are intentionally omitted so
    ``calculate_priority`` records them in ``missing_factors`` rather than treating them as zero.
    """
    factors: dict[str, FactorRatingInput] = {}
    weights: dict[str, Any] = scoring_config.factor_weights

    if weights.get("report_count", 0) > 0:
        complaint_id = _extract_complaint_id(state)
        confirmed_count = (
            _count_confirmed_duplicates(session, complaint_id) if complaint_id is not None else 0
        )
        rating, fallback = _rate_report_count(confirmed_count)
        factors["report_count"] = _rating_with_fallback(
            scoring_config,
            rating=rating,
            fallback_numeric=fallback,
            reason=f"{confirmed_count} confirmed duplicate report(s) linked to this complaint.",
        )

    if weights.get("recurrence", 0) > 0:
        factors["recurrence"] = _resolve_recurrence(session, state, scoring_config)

    if weights.get("sensitive_place_nearby", 0) > 0:
        factors["sensitive_place_nearby"] = _resolve_sensitive_place(
            session,
            state,
            scoring_config,
            sensitive_place_lookup,
        )

    return factors


def persist_priority_assessment(
    session: Session,
    *,
    complaint_id: int,
    workflow_run_id: int | None,
    scoring_result: ScoringResult,
) -> None:
    """Persist a valid ``PriorityAssessment`` row, marking any earlier assessment non-current."""
    # With a factor still unknown the score is provisional; its `factors` say which.
    if workflow_run_id is None or not scoring_result.has_value:
        return

    existing = session.scalars(
        select(PriorityAssessment).where(PriorityAssessment.workflow_run_id == workflow_run_id)
    ).first()

    deactivate_stmt = (
        update(PriorityAssessment)
        .where(
            PriorityAssessment.complaint_id == complaint_id,
            PriorityAssessment.is_current.is_(True),
        )
        .values(is_current=False)
    )
    if existing is not None:
        deactivate_stmt = deactivate_stmt.where(PriorityAssessment.id != existing.id)
    session.execute(deactivate_stmt)
    session.flush()

    if existing is not None:
        existing.complaint_id = complaint_id
        existing.config_version_id = scoring_result.config_version_id
        existing.factors = dict(scoring_result.factors)
        existing.score = scoring_result.score
        existing.level = scoring_result.level
        existing.is_current = True
    else:
        session.add(
            PriorityAssessment(
                complaint_id=complaint_id,
                workflow_run_id=workflow_run_id,
                config_version_id=scoring_result.config_version_id,
                factors=dict(scoring_result.factors),
                score=scoring_result.score,
                level=scoring_result.level,
                is_current=True,
            )
        )
    session.flush()
