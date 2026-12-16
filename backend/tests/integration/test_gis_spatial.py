"""Integration tests for P6-T01 boundary import, P6-T02 jurisdiction lookup, and P6-T03 nearby search."""

from datetime import UTC, datetime, timedelta

import pytest
from geoalchemy2 import Geography
from sqlalchemy import cast, func, select, text
from sqlalchemy.orm import Session

from app.db.models import AdministrativeArea, Complaint
from app.support.gis.boundaries import BoundaryImportError, import_boundaries
from app.support.gis.coordinates import WGS84_SRID, GeoPoint
from app.support.gis.jurisdiction import lookup_jurisdiction
from app.support.gis.nearby import search_nearby_complaints
from tests.conftest import make_user
from tests.factories import make_area, make_category, make_complaint, point

pytestmark = pytest.mark.integration


def _rect_poly(lon0: float, lat0: float, lon1: float, lat1: float) -> dict[str, object]:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [lon0, lat0],
                [lon1, lat0],
                [lon1, lat1],
                [lon0, lat1],
                [lon0, lat0],
            ]
        ],
    }


def _sample_hierarchy_geojson() -> dict[str, object]:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "Metro City", "area_type": "city"},
                "geometry": _rect_poly(78.0, 20.0, 78.2, 20.2),
            },
            {
                "type": "Feature",
                "properties": {
                    "name": "North Zone",
                    "area_type": "zone",
                    "parent_name": "Metro City",
                },
                "geometry": _rect_poly(78.0, 20.0, 78.2, 20.1),
            },
            {
                "type": "Feature",
                "properties": {
                    "name": "Ward 1",
                    "area_type": "ward",
                    "parent_name": "North Zone",
                },
                "geometry": _rect_poly(78.0, 20.0, 78.1, 20.1),
            },
            {
                "type": "Feature",
                "properties": {
                    "name": "Ward 2",
                    "area_type": "ward",
                    "parent_name": "North Zone",
                },
                # Shares edge at lon=78.1 with Ward 1 (touching allowed)
                "geometry": _rect_poly(78.1, 20.0, 78.2, 20.1),
            },
        ],
    }


class TestBoundaryImport:
    def test_imports_hierarchy_and_updates_on_reimport(self, db: Session) -> None:
        geojson = _sample_hierarchy_geojson()
        dry = import_boundaries(db, geojson, dry_run=True)
        assert dry.created == 0
        assert dry.area_names == ["Metro City", "North Zone", "Ward 1", "Ward 2"]

        report = import_boundaries(db, geojson)
        assert report.created == 4
        assert report.updated == 0

        report_again = import_boundaries(db, geojson)
        assert report_again.created == 0
        assert report_again.updated == 4

    def test_rejects_overlapping_same_type_boundaries(self, db: Session) -> None:
        overlapping = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Ward A", "area_type": "ward"},
                    "geometry": _rect_poly(78.0, 20.0, 78.1, 20.1),
                },
                {
                    "type": "Feature",
                    "properties": {"name": "Ward B", "area_type": "ward"},
                    "geometry": _rect_poly(78.05, 20.0, 78.15, 20.1),
                },
            ],
        }
        with pytest.raises(BoundaryImportError, match="overlap"):
            import_boundaries(db, overlapping)

    def test_rejects_self_intersecting_geometry(self, db: Session) -> None:
        bowtie = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Bad Ward", "area_type": "ward"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [78.0, 20.0],
                                [78.1, 20.1],
                                [78.1, 20.0],
                                [78.0, 20.1],
                                [78.0, 20.0],
                            ]
                        ],
                    },
                }
            ],
        }
        with pytest.raises(BoundaryImportError, match="invalid"):
            import_boundaries(db, bowtie)

    def test_rejects_unknown_parent(self, db: Session) -> None:
        orphan = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Orphan Ward",
                        "area_type": "ward",
                        "parent_name": "Missing Zone",
                    },
                    "geometry": _rect_poly(78.0, 20.0, 78.1, 20.1),
                }
            ],
        }
        with pytest.raises(BoundaryImportError, match="unknown parent"):
            import_boundaries(db, orphan)


class TestJurisdictionLookup:
    def test_inside_returns_finest_area_and_hierarchy(self, db: Session) -> None:
        import_boundaries(db, _sample_hierarchy_geojson())

        result = lookup_jurisdiction(db, GeoPoint(latitude=20.05, longitude=78.05))
        assert result.status == "found"
        assert result.area_name == "Ward 1"
        assert result.area_type == "ward"
        assert result.area_id is not None
        assert [item.area_name for item in result.hierarchy] == [
            "Metro City",
            "North Zone",
            "Ward 1",
        ]

    def test_boundary_edges_are_straight_lines_as_in_geojson(self, db: Session) -> None:
        import_boundaries(db, _sample_hierarchy_geojson())

        # About 1 m inside the southern edge; a great-circle edge would put this point outside.
        result = lookup_jurisdiction(db, GeoPoint(latitude=20.00001, longitude=78.05))
        assert result.area_name == "Ward 1"

    def test_outside_returns_outside_even_with_large_accuracy(self, db: Session) -> None:
        import_boundaries(db, _sample_hierarchy_geojson())

        # ~1.1 km south of lat=20.0; accuracy=5000m reaches inside, but point itself is outside.
        result = lookup_jurisdiction(
            db,
            GeoPoint(latitude=19.99, longitude=78.05),
            accuracy_m=5000.0,
        )
        assert result.status == "outside"
        assert result.area_id is None
        assert result.hierarchy == []

    def test_shared_edge_between_two_wards_is_unclear(self, db: Session) -> None:
        import_boundaries(db, _sample_hierarchy_geojson())

        # Exact shared boundary at lon=78.1 between Ward 1 and Ward 2
        result = lookup_jurisdiction(db, GeoPoint(latitude=20.05, longitude=78.1))
        assert result.status == "unclear"
        assert result.area_id is None

    def test_overlapping_same_type_areas_are_unclear(self, db: Session) -> None:
        make_area(
            db,
            name="Overlap A",
            area_type="ward",
            wkt="MULTIPOLYGON(((78.0 20.0, 78.1 20.0, 78.1 20.1, 78.0 20.1, 78.0 20.0)))",
        )
        make_area(
            db,
            name="Overlap B",
            area_type="ward",
            wkt="MULTIPOLYGON(((78.02 20.02, 78.12 20.02, 78.12 20.12, 78.02 20.12, 78.02 20.02)))",
        )

        result = lookup_jurisdiction(db, GeoPoint(latitude=20.05, longitude=78.05))
        assert result.status == "unclear"
        assert result.area_id is None

    def test_gps_accuracy_crossing_boundary_is_unclear(self, db: Session) -> None:
        import_boundaries(db, _sample_hierarchy_geojson())

        # 0.0005 deg (~52 m) inside Ward 1 from lon=78.1 edge
        near_edge = GeoPoint(latitude=20.05, longitude=78.0995)

        small_acc = lookup_jurisdiction(db, near_edge, accuracy_m=10.0)
        assert small_acc.status == "found"
        assert small_acc.area_name == "Ward 1"

        large_acc = lookup_jurisdiction(db, near_edge, accuracy_m=200.0)
        assert large_acc.status == "unclear"
        assert large_acc.area_id is None

    def test_inactive_areas_are_ignored(self, db: Session) -> None:
        area = make_area(db, name="Inactive Ward", area_type="ward")
        area.is_active = False
        db.flush()

        result = lookup_jurisdiction(db, GeoPoint(latitude=20.05, longitude=78.05))
        assert result.status == "outside"


class TestNearbyComplaints:
    def test_nearby_filters_distance_category_time_and_open_vs_closed(self, db: Session) -> None:
        citizen = make_user(db, "citizen@example.com")
        roads = make_category(db, "Roads")
        water = make_category(db, "Water")

        origin = GeoPoint(latitude=20.05, longitude=78.05)
        now = datetime.now(UTC)

        c_open_near = make_complaint(
            db,
            citizen,
            category_id=roads.id,
            status="SUBMITTED",
            location=point(lon=78.0505, lat=20.0500),  # ~52 m
            created_at=now - timedelta(days=1),
        )
        c_closed_near = make_complaint(
            db,
            citizen,
            category_id=roads.id,
            status="CLOSED",
            location=point(lon=78.0510, lat=20.0500),  # ~104 m
            created_at=now - timedelta(days=1),
        )
        c_withdrawn_near = make_complaint(
            db,
            citizen,
            category_id=roads.id,
            status="WITHDRAWN",
            location=point(lon=78.0512, lat=20.0500),  # ~125 m
            created_at=now - timedelta(days=1),
        )
        c_rejected = make_complaint(
            db,
            citizen,
            category_id=roads.id,
            status="REJECTED",
            location=point(lon=78.0515, lat=20.0500),  # ~157 m
            created_at=now - timedelta(days=1),
        )
        c_other_cat = make_complaint(
            db,
            citizen,
            category_id=water.id,
            status="IN_PROGRESS",
            location=point(lon=78.0503, lat=20.0500),  # ~31 m
            created_at=now - timedelta(days=1),
        )
        c_old = make_complaint(
            db,
            citizen,
            category_id=roads.id,
            status="SUBMITTED",
            location=point(lon=78.0504, lat=20.0500),  # ~42 m
            created_at=now - timedelta(days=30),
        )
        c_far = make_complaint(
            db,
            citizen,
            category_id=roads.id,
            status="SUBMITTED",
            location=point(lon=78.0600, lat=20.0500),  # ~1045 m
            created_at=now - timedelta(days=1),
        )

        # All categories within 300 m, no time filter
        all_near = search_nearby_complaints(db, point=origin, radius_m=300.0)
        assert [m.complaint.id for m in all_near.open_matches] == [
            c_other_cat.id,
            c_old.id,
            c_open_near.id,
        ]
        assert [m.complaint.id for m in all_near.closed_matches] == [
            c_closed_near.id,
            c_withdrawn_near.id,
            c_rejected.id,
        ]
        assert all(m.distance_m <= 300.0 for m in all_near.open_matches + all_near.closed_matches)
        assert c_far.id not in {
            m.complaint.id for m in all_near.open_matches + all_near.closed_matches
        }

        # Filter by category, since_days, and exclude_complaint_id
        filtered = search_nearby_complaints(
            db,
            point=origin,
            radius_m=300.0,
            category_id=roads.id,
            since_days=7,
            exclude_complaint_id=c_closed_near.id,
        )
        assert [m.complaint.id for m in filtered.open_matches] == [c_open_near.id]
        assert [m.complaint.id for m in filtered.closed_matches] == [
            c_withdrawn_near.id,
            c_rejected.id,
        ]

    def test_gist_indexes_are_usable_by_spatial_queries(self, db: Session) -> None:
        citizen = make_user(db, "gist@example.com")
        make_area(db, name="GiST Ward", area_type="ward")
        make_complaint(db, citizen, location=point(lon=78.05, lat=20.05))
        db.flush()

        # Force planner to consider indexes instead of seqscan on tiny test tables.
        db.execute(text("SET LOCAL enable_seqscan = off"))

        pt_geom = func.ST_SetSRID(func.ST_MakePoint(78.05, 20.05), WGS84_SRID)
        area_stmt = select(AdministrativeArea).where(
            AdministrativeArea.is_active.is_(True),
            func.ST_Covers(AdministrativeArea.boundary, pt_geom),
        )
        area_plan = "\n".join(
            db.scalars(
                text(f"EXPLAIN {area_stmt.compile(compile_kwargs={'literal_binds': True})}")
            ).all()
        )
        assert "ix_administrative_areas_boundary" in area_plan

        complaint_stmt = select(Complaint).where(
            func.ST_DWithin(Complaint.location, pt_geom, 0.01),
            func.ST_DWithin(
                cast(Complaint.location, Geography),
                cast(pt_geom, Geography),
                250.0,
            ),
        )
        complaint_plan = "\n".join(
            db.scalars(
                text(f"EXPLAIN {complaint_stmt.compile(compile_kwargs={'literal_binds': True})}")
            ).all()
        )
        assert "ix_complaints_location" in complaint_plan
