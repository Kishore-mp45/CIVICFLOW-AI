"""Nearby complaint search service wrapping PostGIS spatial repository queries."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.repositories.spatial import (
    NearbyComplaintMatch,
    NearbyComplaintsResult,
    find_nearby_complaints,
)
from app.support.gis.coordinates import GeoPoint

DEFAULT_NEARBY_RADIUS_M = 250.0

__all__ = [
    "DEFAULT_NEARBY_RADIUS_M",
    "NearbyComplaintMatch",
    "NearbyComplaintsResult",
    "search_nearby_complaints",
]


def search_nearby_complaints(
    session: Session,
    *,
    point: GeoPoint,
    radius_m: float = DEFAULT_NEARBY_RADIUS_M,
    category_id: int | None = None,
    since: datetime | None = None,
    since_days: int | None = None,
    exclude_complaint_id: int | None = None,
) -> NearbyComplaintsResult:
    """Search for nearby complaints within ``radius_m`` meters, split into open and closed.

    If ``since`` is omitted and ``since_days`` is provided, only complaints created within
    the last ``since_days`` days (UTC) are returned.
    """
    if since_days is not None and since_days < 0:
        raise ValueError("since_days must be non-negative.")

    effective_since = since
    if effective_since is None and since_days is not None:
        effective_since = datetime.now(UTC) - timedelta(days=since_days)

    return find_nearby_complaints(
        session,
        point=point,
        radius_m=radius_m,
        category_id=category_id,
        since=effective_since,
        exclude_complaint_id=exclude_complaint_id,
    )
