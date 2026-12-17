"""Distance between two nearby points, for results that do not come from our database."""

import math

from app.support.gis.coordinates import GeoPoint

_EARTH_RADIUS_M = 6_371_000


def distance_m(a: GeoPoint, b: GeoPoint) -> float:
    lat_a, lat_b = math.radians(a.latitude), math.radians(b.latitude)
    half_lat = (lat_b - lat_a) / 2
    half_lon = math.radians(b.longitude - a.longitude) / 2
    h = math.sin(half_lat) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lon) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(h))
