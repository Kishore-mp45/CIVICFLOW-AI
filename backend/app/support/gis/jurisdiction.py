"""Jurisdiction lookup service: resolves a point to its finest administrative area."""

from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from app.db.models import AdministrativeArea
from app.repositories.spatial import (
    accuracy_circle_crosses_boundary,
    find_areas_for_point,
)
from app.support.gis.coordinates import GeoPoint

JurisdictionStatus = Literal["found", "outside", "unclear"]

AREA_TYPE_RANK: dict[str, int] = {
    "country": 0,
    "state": 1,
    "region": 2,
    "city": 3,
    "municipality": 3,
    "district": 4,
    "zone": 5,
    "ward": 6,
    "neighborhood": 7,
    "sector": 7,
}


@dataclass(frozen=True)
class MatchedArea:
    """Summary of one administrative area covering the queried point."""

    area_id: int
    area_name: str
    area_type: str
    parent_id: int | None


@dataclass(frozen=True)
class JurisdictionResult:
    """Result of resolving a geographic point to an administrative jurisdiction."""

    status: JurisdictionStatus
    area_id: int | None = None
    area_name: str | None = None
    area_type: str | None = None
    hierarchy: list[MatchedArea] = field(default_factory=list)
    message: str | None = None


def _parent_depth(area: AdministrativeArea, by_id: dict[int, AdministrativeArea]) -> int:
    """Count how many matched ancestors an area has in ``by_id``."""
    depth = 0
    seen: set[int] = set()
    current = area
    while current.parent_id is not None and current.parent_id in by_id and current.id not in seen:
        seen.add(current.id)
        current = by_id[current.parent_id]
        depth += 1
    return depth


def _order_hierarchy(areas: list[AdministrativeArea]) -> list[AdministrativeArea]:
    """Sort matched areas from coarsest (root) to finest (deepest leaf)."""
    by_id = {area.id: area for area in areas}
    return sorted(
        areas,
        key=lambda area: (
            _parent_depth(area, by_id),
            AREA_TYPE_RANK.get(area.area_type.lower(), 100),
            area.id,
        ),
    )


def lookup_jurisdiction(
    session: Session,
    point: GeoPoint,
    accuracy_m: float | None = None,
) -> JurisdictionResult:
    """Determine the administrative jurisdiction covering ``point``.

    Returns:
    - ``"outside"`` when no active area covers the point (even with an accuracy radius).
    - ``"unclear"`` when multiple active areas of the same ``area_type`` cover the point,
      or when ``accuracy_m > 0`` and the accuracy circle crosses the finest area's boundary.
    - ``"found"`` when a single finest area is unambiguously matched.
    """
    if accuracy_m is not None and accuracy_m < 0:
        raise ValueError("accuracy_m must be non-negative.")

    matched = find_areas_for_point(session, point)
    if not matched:
        return JurisdictionResult(
            status="outside",
            message="Location is outside all active administrative boundaries.",
        )

    ordered = _order_hierarchy(matched)
    hierarchy = [
        MatchedArea(
            area_id=area.id,
            area_name=area.name,
            area_type=area.area_type,
            parent_id=area.parent_id,
        )
        for area in ordered
    ]

    by_type: dict[str, list[AdministrativeArea]] = {}
    for area in ordered:
        by_type.setdefault(area.area_type.lower(), []).append(area)
    duplicate_types = [atype for atype, group in by_type.items() if len(group) > 1]
    if duplicate_types:
        return JurisdictionResult(
            status="unclear",
            hierarchy=hierarchy,
            message=f"Multiple active areas matched for type: {', '.join(duplicate_types)}.",
        )

    finest = ordered[-1]
    if (
        accuracy_m is not None
        and accuracy_m > 0
        and accuracy_circle_crosses_boundary(
            session,
            area_id=finest.id,
            point=point,
            accuracy_m=accuracy_m,
        )
    ):
        return JurisdictionResult(
            status="unclear",
            hierarchy=hierarchy,
            message=(
                f"GPS accuracy radius ({accuracy_m:.0f}m) crosses the boundary of {finest.name}."
            ),
        )

    return JurisdictionResult(
        status="found",
        area_id=finest.id,
        area_name=finest.name,
        area_type=finest.area_type,
        hierarchy=hierarchy,
        message=None,
    )
