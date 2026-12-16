"""GeoJSON boundary validation and import into ``administrative_areas`` (SRID 4326)."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models.reference import AdministrativeArea
from app.support.gis.coordinates import (
    WGS84_SRID,
    InvalidCoordinateError,
    iter_geojson_ring_coords,
)


class BoundaryImportError(ValueError):
    """Raised when GeoJSON boundaries are invalid, overlapping, or missing hierarchy data."""


@dataclass(frozen=True)
class BoundaryFeature:
    """One validated boundary feature parsed from GeoJSON."""

    name: str
    area_type: str
    parent_name: str | None
    geometry: dict[str, Any]


@dataclass
class ImportReport:
    """Summary of a boundary import run."""

    created: int = 0
    updated: int = 0
    area_names: list[str] = field(default_factory=list)


def parse_geojson_boundaries(geojson: dict[str, Any]) -> list[BoundaryFeature]:
    """Parse and structurally validate a GeoJSON FeatureCollection of boundaries."""
    if geojson.get("type") != "FeatureCollection":
        raise BoundaryImportError("GeoJSON root must be a FeatureCollection.")
    raw_features = geojson.get("features")
    if not isinstance(raw_features, list) or not raw_features:
        raise BoundaryImportError("GeoJSON FeatureCollection must contain at least one feature.")

    features: list[BoundaryFeature] = []
    for idx, feat in enumerate(raw_features):
        if not isinstance(feat, dict) or feat.get("type") != "Feature":
            raise BoundaryImportError(f"Feature at index {idx} is not a valid GeoJSON Feature.")
        props = feat.get("properties") or {}
        if not isinstance(props, dict):
            raise BoundaryImportError(f"Feature at index {idx} has invalid properties.")

        name = str(props.get("name") or "").strip()
        area_type = str(props.get("area_type") or props.get("type") or "").strip().lower()
        raw_parent = props.get("parent") or props.get("parent_name")
        parent_name = str(raw_parent).strip() if raw_parent else None
        if not name or not area_type:
            raise BoundaryImportError(
                f"Feature at index {idx} must include 'name' and "
                "'area_type' (or 'type') properties."
            )

        geometry = feat.get("geometry")
        if not isinstance(geometry, dict):
            raise BoundaryImportError(f"Feature '{name}' is missing a geometry object.")
        try:
            points = iter_geojson_ring_coords(geometry)
        except InvalidCoordinateError as exc:
            raise BoundaryImportError(f"Feature '{name}' has invalid coordinates: {exc}") from exc
        if not points:
            raise BoundaryImportError(f"Feature '{name}' has an empty geometry.")

        features.append(
            BoundaryFeature(
                name=name,
                area_type=area_type,
                parent_name=parent_name,
                geometry=geometry,
            )
        )
    return features


def _geojson_to_multipolygon_expr(geometry: dict[str, Any]) -> Any:
    """Build a PostGIS expression converting GeoJSON to SRID 4326 MultiPolygon."""
    return func.ST_SetSRID(func.ST_Multi(func.ST_GeomFromGeoJSON(json.dumps(geometry))), WGS84_SRID)


def _validate_geometry_in_postgis(session: Session, feature: BoundaryFeature) -> None:
    """Verify PostGIS validity and non-emptiness for one feature."""
    geom_expr = _geojson_to_multipolygon_expr(feature.geometry)
    row = session.execute(
        select(
            func.ST_IsValid(geom_expr).label("valid"),
            func.ST_IsValidReason(geom_expr).label("reason"),
            func.ST_IsEmpty(geom_expr).label("empty"),
        )
    ).one()
    if row.empty:
        raise BoundaryImportError(f"Boundary '{feature.name}' is empty.")
    if not row.valid:
        raise BoundaryImportError(f"Boundary '{feature.name}' is invalid: {row.reason}")


def _check_overlaps(
    session: Session,
    features: list[BoundaryFeature],
    *,
    replace_existing: bool,
) -> None:
    """Check for 2D interior overlaps among areas of the same ``area_type``.

    Touching along a shared edge or corner (0D/1D intersection) is allowed;
    only shared interior area (intersection dimension == 2) is rejected.
    """
    by_type: dict[str, list[BoundaryFeature]] = {}
    for feat in features:
        by_type.setdefault(feat.area_type, []).append(feat)

    for area_type, group in by_type.items():
        # 1. Pairwise check within the imported batch
        for i in range(len(group)):
            geom_a = _geojson_to_multipolygon_expr(group[i].geometry)
            for j in range(i + 1, len(group)):
                geom_b = _geojson_to_multipolygon_expr(group[j].geometry)
                dim = session.scalar(
                    select(func.ST_Dimension(func.ST_Intersection(geom_a, geom_b)))
                )
                if dim == 2:
                    raise BoundaryImportError(
                        f"Boundaries '{group[i].name}' and '{group[j].name}' "
                        f"(type '{area_type}') overlap."
                    )

        # 2. Check against existing active areas in the database (unless replacing all)
        if not replace_existing:
            existing = session.scalars(
                select(AdministrativeArea).where(
                    AdministrativeArea.area_type == area_type,
                    AdministrativeArea.is_active.is_(True),
                )
            ).all()
            for feat in group:
                geom_new = _geojson_to_multipolygon_expr(feat.geometry)
                for area in existing:
                    parent = (
                        session.get(AdministrativeArea, area.parent_id) if area.parent_id else None
                    )
                    parent_name = parent.name if parent else None
                    if (area.name, parent_name) == (feat.name, feat.parent_name):
                        continue  # the same area being re-imported
                    dim = session.scalar(
                        select(func.ST_Dimension(func.ST_Intersection(geom_new, area.boundary)))
                    )
                    if dim == 2:
                        raise BoundaryImportError(
                            f"Boundary '{feat.name}' overlaps existing '{area.name}' "
                            f"(type '{area_type}')."
                        )


def import_boundaries(
    session: Session,
    geojson: dict[str, Any],
    *,
    replace_existing: bool = False,
    dry_run: bool = False,
) -> ImportReport:
    """Validate and import GeoJSON boundaries into ``administrative_areas``.

    Parents referenced by ``parent_name`` must either appear earlier in the file
    or already exist as active areas in the database.
    """
    features = parse_geojson_boundaries(geojson)
    for feat in features:
        _validate_geometry_in_postgis(session, feat)
    _check_overlaps(session, features, replace_existing=replace_existing)

    report = ImportReport()
    if dry_run:
        report.area_names = [f.name for f in features]
        return report

    if replace_existing:
        session.execute(
            text("UPDATE administrative_areas SET is_active = false WHERE is_active = true")
        )
        session.flush()

    known_by_name: dict[str, AdministrativeArea] = {}
    ambiguous: set[str] = set()
    for area in session.scalars(
        select(AdministrativeArea).where(AdministrativeArea.is_active.is_(True))
    ):
        if area.name in known_by_name:
            ambiguous.add(area.name)
        known_by_name[area.name] = area

    for feat in features:
        parent_id: int | None = None
        if feat.parent_name is not None:
            if feat.parent_name in ambiguous:
                raise BoundaryImportError(
                    f"Parent '{feat.parent_name}' of '{feat.name}' is ambiguous: "
                    "several active areas have that name."
                )
            parent_area = known_by_name.get(feat.parent_name)
            if parent_area is None:
                raise BoundaryImportError(
                    f"Boundary '{feat.name}' references unknown parent '{feat.parent_name}'."
                )
            parent_id = parent_area.id

        geom_expr = _geojson_to_multipolygon_expr(feat.geometry)
        existing_area = session.scalars(
            select(AdministrativeArea).where(
                AdministrativeArea.parent_id == parent_id,
                AdministrativeArea.area_type == feat.area_type,
                AdministrativeArea.name == feat.name,
            )
        ).first()

        if existing_area is None:
            area = AdministrativeArea(
                name=feat.name,
                area_type=feat.area_type,
                parent_id=parent_id,
                boundary=geom_expr,
                is_active=True,
            )
            session.add(area)
            session.flush()
            known_by_name[feat.name] = area
            report.created += 1
        else:
            existing_area.boundary = geom_expr
            existing_area.is_active = True
            session.flush()
            known_by_name[feat.name] = existing_area
            report.updated += 1
        report.area_names.append(feat.name)

    return report


def import_boundaries_from_file(
    session: Session,
    path: Path,
    *,
    replace_existing: bool = False,
    dry_run: bool = False,
) -> ImportReport:
    """Read a GeoJSON file from disk and import its boundaries."""
    if not path.is_file():
        raise BoundaryImportError(f"GeoJSON file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BoundaryImportError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise BoundaryImportError("GeoJSON file must contain a JSON object.")
    return import_boundaries(
        session,
        data,
        replace_existing=replace_existing,
        dry_run=dry_run,
    )
