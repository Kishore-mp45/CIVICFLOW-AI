"""Sensitive or busy places near a complaint, from OpenStreetMap (Overpass API).

Only the coordinates are sent. A failed or disabled lookup returns None, which means
"not known", never "nothing there".
"""

import logging
from dataclasses import dataclass

import httpx

from app.core.config import Settings
from app.support.gis.coordinates import GeoPoint
from app.support.gis.nearby_distance import distance_m

logger = logging.getLogger("app.places")

SEARCH_RADIUS_M = 250
NEAR_M = 100
_SENSITIVE = frozenset({"school", "college", "university", "kindergarten", "hospital", "clinic"})
_BUSY = frozenset({"bus_stop", "bus_station", "marketplace"})


@dataclass(frozen=True, slots=True)
class Place:
    kind: str
    name: str
    distance_m: float


def rate_places(places: list[Place]) -> str:
    """high: school, hospital and the like within 100 m. medium: one within 250 m,
    or a bus stop or market within 100 m. Otherwise none."""
    if any(p.kind in _SENSITIVE and p.distance_m <= NEAR_M for p in places):
        return "high"
    if any(p.kind in _SENSITIVE or (p.kind in _BUSY and p.distance_m <= NEAR_M) for p in places):
        return "medium"
    return "none"


def find_places(settings: Settings, point: GeoPoint) -> list[Place] | None:
    if not settings.places_lookup_url:
        return None
    around = f"around:{SEARCH_RADIUS_M},{point.latitude:.6f},{point.longitude:.6f}"
    query = (
        "[out:json][timeout:20];("
        f'nwr({around})[amenity~"^(school|college|university|kindergarten|hospital|clinic|'
        'bus_station|marketplace)$"];'
        f"node({around})[highway=bus_stop];"
        ");out center 40;"
    )
    try:
        response = httpx.post(
            settings.places_lookup_url,
            data={"data": query},
            headers={"User-Agent": settings.geocoder_user_agent},
            timeout=settings.places_timeout_seconds,
        )
        response.raise_for_status()
        body = response.json()
        if "remark" in body:  # the server gave up part way, so an empty list proves nothing
            raise ValueError("incomplete answer")
        elements = body["elements"]
        found = []
        for element in elements:
            tags = element.get("tags", {})
            where = element.get("center", element)
            kind = tags.get("amenity") or tags.get("highway")
            here = GeoPoint(latitude=float(where["lat"]), longitude=float(where["lon"]))
            found.append(Place(str(kind), str(tags.get("name", "")), distance_m(point, here)))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        logger.warning("places_lookup_failed", extra={"error": type(error).__name__})
        return None
    return sorted(found, key=lambda p: p.distance_m)
