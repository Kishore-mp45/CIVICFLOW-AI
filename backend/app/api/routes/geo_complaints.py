"""GeoJSON complaint map endpoint (P11-T03)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Access, DbSession, require_permission
from app.core.errors import ValidationFailedError
from app.core.permissions import Permission
from app.db.models.constants import COMPLAINT_STATUSES, PRIORITY_LEVELS
from app.repositories import analytics as repo
from app.schemas.analytics import (
    ComplaintGeoJsonCollectionOut,
    ComplaintGeoJsonFeatureOut,
    ComplaintMapPropertiesOut,
    GeoJsonPointOut,
)
from app.support.gis.coordinates import InvalidCoordinateError, validate_lat_lon

router = APIRouter(prefix="/geo", tags=["geo"])

ViewComplaints = Annotated[Access, Depends(require_permission(Permission.VIEW_COMPLAINTS))]


def _parse_bbox(
    min_lat: float | None,
    min_lon: float | None,
    max_lat: float | None,
    max_lon: float | None,
) -> tuple[float, float, float, float] | None:
    parts = (min_lat, min_lon, max_lat, max_lon)
    if all(part is None for part in parts):
        return None
    if min_lat is None or min_lon is None or max_lat is None or max_lon is None:
        raise ValidationFailedError(
            fields={"bbox": "Provide min_lat, min_lon, max_lat, and max_lon together."}
        )
    try:
        validate_lat_lon(min_lat, min_lon)
        validate_lat_lon(max_lat, max_lon)
    except InvalidCoordinateError as exc:
        raise ValidationFailedError(
            fields={"bbox": "Bounding box coordinates are out of WGS 84 range."}
        ) from exc
    if min_lat > max_lat or min_lon > max_lon:
        raise ValidationFailedError(
            fields={"bbox": "Bounding box minimum coordinates must not exceed maximums."}
        )
    return (min_lat, min_lon, max_lat, max_lon)


@router.get("/complaints", response_model=ComplaintGeoJsonCollectionOut)
def get_complaint_map(
    db: DbSession,
    access: ViewComplaints,
    min_lat: Annotated[float | None, Query(ge=-90.0, le=90.0)] = None,
    min_lon: Annotated[float | None, Query(ge=-180.0, le=180.0)] = None,
    max_lat: Annotated[float | None, Query(ge=-90.0, le=90.0)] = None,
    max_lon: Annotated[float | None, Query(ge=-180.0, le=180.0)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    category_id: Annotated[int | None, Query(ge=1)] = None,
    priority_level: Annotated[str | None, Query(max_length=10)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> ComplaintGeoJsonCollectionOut:
    """Return visible complaints as a GeoJSON FeatureCollection with no citizen PII."""
    bbox = _parse_bbox(min_lat, min_lon, max_lat, max_lon)

    clean_status = status.strip() or None if status is not None else None
    if clean_status is not None and clean_status not in COMPLAINT_STATUSES:
        raise ValidationFailedError(fields={"status": "Choose a valid complaint status."})

    clean_priority = priority_level.strip().lower() or None if priority_level is not None else None
    if clean_priority is not None and clean_priority not in PRIORITY_LEVELS:
        raise ValidationFailedError(fields={"priority_level": "Choose a valid priority level."})

    rows = repo.list_geo_complaints(
        db,
        access.context,
        bbox=bbox,
        status=clean_status,
        category_id=category_id,
        priority_level=clean_priority,
        bounds=repo.normalize_date_bounds(date_from, date_to),
        limit=limit + 1,  # one extra shows whether more matched than are returned
    )
    truncated, rows = len(rows) > limit, rows[:limit]
    return ComplaintGeoJsonCollectionOut(
        truncated=truncated,
        features=[
            ComplaintGeoJsonFeatureOut(
                id=row.id,
                geometry=GeoJsonPointOut(coordinates=[row.longitude, row.latitude]),
                properties=ComplaintMapPropertiesOut(
                    id=row.id,
                    reference=row.reference,
                    status=row.status,
                    category_id=row.category_id,
                    category_name=row.category_name,
                    priority_level=row.priority_level,
                    area_id=row.area_id,
                    area_name=row.area_name,
                    created_at=row.created_at,
                ),
            )
            for row in rows
        ],
    )
