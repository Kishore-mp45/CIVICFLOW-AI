"""GIS and configuration tools for the Verification Agent (P8-T06)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.base import mask_pii
from app.repositories.spatial import NearbyComplaintMatch
from app.schemas.configuration import DuplicatesConfig
from app.services import configuration
from app.services.configuration import ConfigurationMissingError
from app.support.gis.coordinates import GeoPoint, InvalidCoordinateError
from app.support.gis.jurisdiction import lookup_jurisdiction
from app.support.gis.nearby import search_nearby_complaints
from app.workflow.state import WorkflowState, effective_category_id, effective_location

DEFAULT_DUPLICATE_DISTANCE_M = 50.0
DEFAULT_DUPLICATE_WINDOW_DAYS = 14
_MAX_NEARBY_DESCRIPTION_CHARS = 500


def _load_duplicates_config(session: Session) -> tuple[float, int]:
    """Read active duplicate-detection bounds with safe defaults if unconfigured."""
    try:
        config, _version = configuration.get_active_settings(
            session, "duplicates", DuplicatesConfig
        )
        return float(config.distance_m), int(config.window_days)
    except ConfigurationMissingError:
        return DEFAULT_DUPLICATE_DISTANCE_M, DEFAULT_DUPLICATE_WINDOW_DAYS


def _serialize_nearby_match(match: NearbyComplaintMatch) -> dict[str, Any]:
    """Convert a spatial complaint match into a PII-masked, identity-free dict."""
    complaint = match.complaint
    raw_description = (complaint.description or "").strip()
    masked_description = mask_pii(raw_description)
    if len(masked_description) > _MAX_NEARBY_DESCRIPTION_CHARS:
        masked_description = (
            masked_description[: _MAX_NEARBY_DESCRIPTION_CHARS - 3].rstrip() + "..."
        )

    raw_address = (complaint.address_text or "").strip()
    masked_address = mask_pii(raw_address) if raw_address else None
    created_at = complaint.created_at.isoformat() if complaint.created_at is not None else None

    return {
        "complaint_id": int(complaint.id),
        "reference": str(complaint.reference),
        "status": str(complaint.status),
        "category_id": int(complaint.category_id) if complaint.category_id is not None else None,
        "distance_m": round(float(match.distance_m), 2),
        "address_text": masked_address,
        "description": masked_description,
        "created_at": created_at,
    }


def gather_gis_context(session: Session, state: WorkflowState) -> dict[str, Any]:
    """Run PostGIS jurisdiction lookup and nearby complaint search for the complaint."""
    distance_m, window_days = _load_duplicates_config(session)
    location = effective_location(state)
    raw_lat = location.get("latitude")
    raw_lon = location.get("longitude")

    if raw_lat is None or raw_lon is None:
        return {
            "jurisdiction_status": "unclear",
            "area_id": None,
            "area_name": None,
            "area_type": None,
            "jurisdiction_message": "Location coordinates are missing.",
            "nearby_open": [],
            "nearby_closed": [],
            "nearby_searched": False,
            "search_distance_m": distance_m,
            "search_window_days": window_days,
        }

    try:
        point = GeoPoint(latitude=float(raw_lat), longitude=float(raw_lon))
    except (InvalidCoordinateError, TypeError, ValueError) as exc:
        return {
            "jurisdiction_status": "unclear",
            "area_id": None,
            "area_name": None,
            "area_type": None,
            "jurisdiction_message": f"Invalid location coordinates: {exc}",
            "nearby_open": [],
            "nearby_closed": [],
            "nearby_searched": False,
            "search_distance_m": distance_m,
            "search_window_days": window_days,
        }

    raw_accuracy = location.get("location_accuracy_m")
    accuracy_m: float | None = None
    if raw_accuracy is not None:
        try:
            parsed_accuracy = float(raw_accuracy)
        except (TypeError, ValueError):
            parsed_accuracy = -1.0
        if parsed_accuracy >= 0.0:
            accuracy_m = parsed_accuracy

    jurisdiction = lookup_jurisdiction(session, point, accuracy_m=accuracy_m)

    identity = state.get("identity") or {}
    raw_complaint_id = identity.get("complaint_id")
    exclude_complaint_id = int(raw_complaint_id) if raw_complaint_id is not None else None
    category_id = effective_category_id(state)

    nearby = search_nearby_complaints(
        session,
        point=point,
        radius_m=distance_m,
        category_id=category_id,
        since_days=window_days,
        exclude_complaint_id=exclude_complaint_id,
    )

    return {
        "jurisdiction_status": jurisdiction.status,
        "area_id": jurisdiction.area_id,
        "area_name": jurisdiction.area_name,
        "area_type": jurisdiction.area_type,
        "jurisdiction_message": jurisdiction.message,
        "nearby_open": [_serialize_nearby_match(m) for m in nearby.open_matches],
        "nearby_closed": [_serialize_nearby_match(m) for m in nearby.closed_matches],
        "nearby_searched": True,
        "search_distance_m": distance_m,
        "search_window_days": window_days,
    }
