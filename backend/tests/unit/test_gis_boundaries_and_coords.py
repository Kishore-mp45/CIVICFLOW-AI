"""Unit tests for GIS coordinate conversions and GeoJSON boundary parsing."""

import pytest

from app.support.gis.boundaries import BoundaryImportError, parse_geojson_boundaries
from app.support.gis.coordinates import (
    GeoPoint,
    InvalidCoordinateError,
    from_geojson_coords,
    iter_geojson_ring_coords,
    validate_lat_lon,
)


def _square_polygon(lon0: float, lat0: float, size: float = 0.1) -> dict[str, object]:
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [lon0, lat0],
                [lon0 + size, lat0],
                [lon0 + size, lat0 + size],
                [lon0, lat0 + size],
                [lon0, lat0],
            ]
        ],
    }


class TestCoordinates:
    def test_validate_lat_lon_accepts_bounds(self) -> None:
        validate_lat_lon(0.0, 0.0)
        validate_lat_lon(-90.0, -180.0)
        validate_lat_lon(90.0, 180.0)
        validate_lat_lon(19.0760, 72.8777)

    @pytest.mark.parametrize(
        ("lat", "lon"),
        [
            (-90.1, 0.0),
            (90.1, 0.0),
            (0.0, -180.1),
            (0.0, 180.1),
            (95.0, 20.0),  # swapped (lon, lat) caught when lon > 90
        ],
    )
    def test_validate_lat_lon_rejects_out_of_range(self, lat: float, lon: float) -> None:
        with pytest.raises(InvalidCoordinateError):
            validate_lat_lon(lat, lon)

    def test_geopoint_conversions_preserve_axis_order(self) -> None:
        pt = GeoPoint(latitude=19.0760, longitude=72.8777)
        assert pt.to_wkt() == "POINT(72.8777 19.076)"
        assert pt.to_geojson() == [72.8777, 19.076]
        assert pt.to_leaflet() == (19.076, 72.8777)

    def test_geopoint_rejects_invalid_coordinates(self) -> None:
        with pytest.raises(InvalidCoordinateError):
            GeoPoint(latitude=100.0, longitude=72.0)

    def test_from_geojson_coords_swaps_lon_lat_to_geopoint(self) -> None:
        pt = from_geojson_coords([78.05, 20.05])
        assert pt == GeoPoint(latitude=20.05, longitude=78.05)

    def test_from_geojson_coords_rejects_short_or_invalid(self) -> None:
        with pytest.raises(InvalidCoordinateError):
            from_geojson_coords([78.05])
        with pytest.raises(InvalidCoordinateError):
            from_geojson_coords([78.05, 95.0])

    def test_iter_geojson_ring_coords_polygon_and_multipolygon(self) -> None:
        poly = _square_polygon(78.0, 20.0)
        pts = iter_geojson_ring_coords(poly)
        assert len(pts) == 5
        assert pts[0] == (78.0, 20.0)

        mpoly: dict[str, object] = {
            "type": "MultiPolygon",
            "coordinates": [poly["coordinates"]],
        }
        mpts = iter_geojson_ring_coords(mpoly)
        assert len(mpts) == 5

    def test_iter_geojson_ring_coords_rejects_bad_geometry(self) -> None:
        with pytest.raises(InvalidCoordinateError):
            iter_geojson_ring_coords({"type": "Point", "coordinates": [78.0, 20.0]})
        with pytest.raises(InvalidCoordinateError):
            iter_geojson_ring_coords({"type": "Polygon", "coordinates": "not-a-list"})
        with pytest.raises(InvalidCoordinateError):
            iter_geojson_ring_coords({"type": "Polygon", "coordinates": [[[78.0, 99.0]]]})


class TestParseGeojsonBoundaries:
    def test_parses_valid_feature_collection(self) -> None:
        geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": " Metro City ", "type": "CITY"},
                    "geometry": _square_polygon(78.0, 20.0, 0.2),
                },
                {
                    "type": "Feature",
                    "properties": {
                        "name": "Ward 1",
                        "area_type": "Ward",
                        "parent_name": "Metro City",
                    },
                    "geometry": {
                        "type": "MultiPolygon",
                        "coordinates": [_square_polygon(78.0, 20.0, 0.1)["coordinates"]],
                    },
                },
            ],
        }
        features = parse_geojson_boundaries(geojson)
        assert len(features) == 2
        assert features[0].name == "Metro City"
        assert features[0].area_type == "city"
        assert features[0].parent_name is None
        assert features[1].name == "Ward 1"
        assert features[1].area_type == "ward"
        assert features[1].parent_name == "Metro City"

    def test_rejects_non_feature_collection(self) -> None:
        with pytest.raises(BoundaryImportError, match="FeatureCollection"):
            parse_geojson_boundaries({"type": "Feature", "features": []})

    def test_rejects_empty_features(self) -> None:
        with pytest.raises(BoundaryImportError, match="at least one feature"):
            parse_geojson_boundaries({"type": "FeatureCollection", "features": []})

    def test_rejects_missing_name_or_area_type(self) -> None:
        geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Ward 1"},
                    "geometry": _square_polygon(78.0, 20.0),
                }
            ],
        }
        with pytest.raises(BoundaryImportError, match="area_type"):
            parse_geojson_boundaries(geojson)

    def test_rejects_missing_or_invalid_geometry(self) -> None:
        geojson_missing = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Ward 1", "area_type": "ward"},
                    "geometry": None,
                }
            ],
        }
        with pytest.raises(BoundaryImportError, match="missing a geometry"):
            parse_geojson_boundaries(geojson_missing)

        geojson_bad_coords = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Ward 1", "area_type": "ward"},
                    "geometry": _square_polygon(78.0, 95.0),
                }
            ],
        }
        with pytest.raises(BoundaryImportError, match="invalid coordinates"):
            parse_geojson_boundaries(geojson_bad_coords)
