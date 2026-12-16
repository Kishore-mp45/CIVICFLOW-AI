"""PostGIS spatial queries for administrative areas and nearby complaints."""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.db.models import AdministrativeArea, Complaint
from app.support.gis.coordinates import WGS84_SRID, GeoPoint

# Finished complaints are shown as information, never as duplicate candidates (C-04).
CLOSED_COMPLAINT_STATUSES = frozenset({"CLOSED", "REJECTED", "DUPLICATE", "WITHDRAWN"})


@dataclass(frozen=True)
class NearbyComplaintMatch:
    """A complaint within a search radius along with its spheroidal distance in meters."""

    complaint: Complaint
    distance_m: float


@dataclass(frozen=True)
class NearbyComplaintsResult:
    """Nearby complaints partitioned into open and closed buckets (C-04)."""

    open_matches: list[NearbyComplaintMatch]
    closed_matches: list[NearbyComplaintMatch]


def _point_geometry(point: GeoPoint) -> Any:
    """Build a PostGIS SRID 4326 Point expression from a validated GeoPoint."""
    return func.ST_SetSRID(func.ST_MakePoint(point.longitude, point.latitude), WGS84_SRID)


def _degree_bound(latitude: float, radius_m: float) -> float:
    """Return a conservative degree radius so geometry GiST indexes pre-filter safely."""
    cos_lat = max(math.cos(math.radians(latitude)), 0.01)
    return (radius_m / (111_000.0 * cos_lat)) + 0.001


def find_areas_for_point(session: Session, point: GeoPoint) -> list[AdministrativeArea]:
    """Return active administrative areas whose boundary covers ``point``."""
    pt_geom = _point_geometry(point)
    query = (
        select(AdministrativeArea)
        .where(
            AdministrativeArea.is_active.is_(True),
            # Planar test: GeoJSON edges are straight lines (RFC 7946). A geography test would
            # bend them into great circles and move the boundary. Uses the GiST index.
            func.ST_Covers(AdministrativeArea.boundary, pt_geom),
        )
        .order_by(AdministrativeArea.id.asc())
    )
    return list(session.scalars(query).all())


def find_areas_within_radius(
    session: Session,
    point: GeoPoint,
    radius_m: float,
) -> list[AdministrativeArea]:
    """Return active administrative areas within ``radius_m`` meters of ``point``."""
    if radius_m < 0:
        raise ValueError("radius_m must be non-negative.")
    pt_geom = _point_geometry(point)
    deg_bound = _degree_bound(point.latitude, radius_m)
    query = (
        select(AdministrativeArea)
        .where(
            AdministrativeArea.is_active.is_(True),
            func.ST_DWithin(AdministrativeArea.boundary, pt_geom, deg_bound),
            func.ST_DWithin(
                cast(AdministrativeArea.boundary, Geography),
                cast(pt_geom, Geography),
                radius_m,
            ),
        )
        .order_by(AdministrativeArea.id.asc())
    )
    return list(session.scalars(query).all())


def find_nearby_complaints(
    session: Session,
    *,
    point: GeoPoint,
    radius_m: float,
    category_id: int | None = None,
    since: datetime | None = None,
    exclude_complaint_id: int | None = None,
) -> NearbyComplaintsResult:
    """Find complaints within ``radius_m`` meters, split into open and closed matches."""
    if radius_m < 0:
        raise ValueError("radius_m must be non-negative.")

    pt_geom = _point_geometry(point)
    pt_geog = cast(pt_geom, Geography)
    loc_geog = cast(Complaint.location, Geography)
    distance_expr = func.ST_Distance(loc_geog, pt_geog).label("distance_m")
    deg_bound = _degree_bound(point.latitude, radius_m)

    query = select(Complaint, distance_expr).where(
        func.ST_DWithin(Complaint.location, pt_geom, deg_bound),
        func.ST_DWithin(loc_geog, pt_geog, radius_m),
    )

    if category_id is not None:
        query = query.where(Complaint.category_id == category_id)
    if since is not None:
        query = query.where(Complaint.created_at >= since)
    if exclude_complaint_id is not None:
        query = query.where(Complaint.id != exclude_complaint_id)

    query = query.order_by(distance_expr.asc(), Complaint.id.asc())
    rows = session.execute(query).all()

    open_matches: list[NearbyComplaintMatch] = []
    closed_matches: list[NearbyComplaintMatch] = []
    for complaint, distance_m in rows:
        match = NearbyComplaintMatch(complaint=complaint, distance_m=float(distance_m))
        if complaint.status in CLOSED_COMPLAINT_STATUSES:
            closed_matches.append(match)
        else:
            open_matches.append(match)

    return NearbyComplaintsResult(open_matches=open_matches, closed_matches=closed_matches)


def accuracy_circle_crosses_boundary(
    session: Session,
    *,
    area_id: int,
    point: GeoPoint,
    accuracy_m: float,
) -> bool:
    """Return True if an ``accuracy_m`` circle around ``point`` crosses the area's edge."""
    if accuracy_m <= 0:
        return False
    pt_geom = _point_geometry(point)
    result = session.scalar(
        select(
            func.ST_DWithin(
                cast(func.ST_Boundary(AdministrativeArea.boundary), Geography),
                cast(pt_geom, Geography),
                accuracy_m,
            )
        ).where(AdministrativeArea.id == area_id)
    )
    return bool(result)
