"""Coordinate validation and axis-order conversions.

PostGIS and GeoJSON use ``(longitude, latitude)`` in SRID 4326.
Leaflet and most browser APIs use ``(latitude, longitude)``.
Keep all conversions here so the two orders are never mixed.
"""

from dataclasses import dataclass

WGS84_SRID = 4326
MIN_LATITUDE = -90.0
MAX_LATITUDE = 90.0
MIN_LONGITUDE = -180.0
MAX_LONGITUDE = 180.0


class InvalidCoordinateError(ValueError):
    """Raised when latitude or longitude is outside WGS 84 bounds."""


@dataclass(frozen=True)
class GeoPoint:
    """A validated WGS 84 point."""

    latitude: float
    longitude: float

    def __post_init__(self) -> None:
        validate_lat_lon(self.latitude, self.longitude)

    def to_wkt(self) -> str:
        """Return ``POINT(lon lat)`` for PostGIS SRID 4326."""
        return f"POINT({self.longitude} {self.latitude})"

    def to_geojson(self) -> list[float]:
        """Return ``[longitude, latitude]`` for GeoJSON."""
        return [self.longitude, self.latitude]

    def to_leaflet(self) -> tuple[float, float]:
        """Return ``(latitude, longitude)`` for Leaflet."""
        return (self.latitude, self.longitude)


def validate_lat_lon(latitude: float, longitude: float) -> None:
    """Ensure latitude and longitude are finite and within WGS 84 bounds."""
    if not (-90.0 <= latitude <= 90.0):
        raise InvalidCoordinateError(
            f"Latitude {latitude} is out of range [-90, 90] (check for swapped coordinates)."
        )
    if not (-180.0 <= longitude <= 180.0):
        raise InvalidCoordinateError(f"Longitude {longitude} is out of range [-180, 180].")


def from_geojson_coords(coords: list[float] | tuple[float, float]) -> GeoPoint:
    """Convert GeoJSON ``[longitude, latitude]`` to a validated :class:`GeoPoint`."""
    if len(coords) < 2:
        raise InvalidCoordinateError("GeoJSON coordinate must have at least [lon, lat].")
    lon, lat = float(coords[0]), float(coords[1])
    return GeoPoint(latitude=lat, longitude=lon)


def iter_geojson_ring_coords(geometry: dict[str, object]) -> list[tuple[float, float]]:
    """Extract all ``(longitude, latitude)`` pairs from a Polygon or MultiPolygon GeoJSON dict."""
    geom_type = geometry.get("type")
    raw_coords = geometry.get("coordinates")
    if not isinstance(raw_coords, list):
        raise InvalidCoordinateError("GeoJSON geometry is missing a coordinates list.")

    points: list[tuple[float, float]] = []
    if geom_type == "Polygon":
        polygons = [raw_coords]
    elif geom_type == "MultiPolygon":
        polygons = raw_coords
    else:
        raise InvalidCoordinateError(
            f"Expected Polygon or MultiPolygon geometry, got {geom_type!r}."
        )

    for polygon in polygons:
        if not isinstance(polygon, list):
            raise InvalidCoordinateError("Invalid Polygon ring structure.")
        for ring in polygon:
            if not isinstance(ring, list):
                raise InvalidCoordinateError("Invalid ring coordinate list.")
            for pair in ring:
                if not isinstance(pair, (list, tuple)) or len(pair) < 2:
                    raise InvalidCoordinateError("Each coordinate must be [longitude, latitude].")
                lon, lat = float(pair[0]), float(pair[1])
                validate_lat_lon(lat, lon)
                points.append((lon, lat))
    return points
