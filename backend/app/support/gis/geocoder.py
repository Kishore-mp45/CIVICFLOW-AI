"""Geocoding interface, Nominatim client, and deterministic test fake.

Nominatim usage policy requires:
- an explicit ``User-Agent`` identifying the application,
- at most one request per second (enforced here via ``min_interval_seconds >= 1.0``),
- caching of repeated lookups.

Only the address query text or ``(latitude, longitude)`` coordinates are ever sent
to the external geocoder.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol, cast

import httpx

from app.support.gis.coordinates import validate_lat_lon

DEFAULT_NOMINATIM_URL = "https://nominatim.openstreetmap.org"
NOMINATIM_ATTRIBUTION = "© OpenStreetMap contributors"

GeocoderErrorKind = Literal["timeout", "rate_limited", "unavailable"]


@dataclass(frozen=True)
class GeocodingResult:
    """A single geocoded location with validated WGS 84 coordinates."""

    display_name: str
    latitude: float
    longitude: float
    attribution: str = NOMINATIM_ATTRIBUTION

    def __post_init__(self) -> None:
        validate_lat_lon(self.latitude, self.longitude)


class GeocoderError(Exception):
    """Raised when an external geocoding lookup fails."""

    def __init__(self, kind: GeocoderErrorKind, message: str | None = None) -> None:
        default_messages: dict[GeocoderErrorKind, str] = {
            "timeout": "Geocoding service timed out.",
            "rate_limited": "Geocoding service rate limit exceeded.",
            "unavailable": "Geocoding service is unavailable.",
        }
        self.kind: GeocoderErrorKind = kind
        self.message = message or default_messages[kind]
        super().__init__(self.message)


class GeocoderAPI(Protocol):
    """Interface for forward and reverse address geocoding."""

    def search(self, query: str, *, limit: int = 5) -> list[GeocodingResult]:
        """Search for locations matching ``query``."""
        ...

    def reverse(self, latitude: float, longitude: float) -> GeocodingResult | None:
        """Look up the nearest address for ``(latitude, longitude)``."""
        ...


class NominatimGeocoder:
    """OpenStreetMap Nominatim geocoder with rate limiting and bounded TTL caching."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_NOMINATIM_URL,
        timeout_seconds: float = 5.0,
        user_agent: str = "CivicFlowAI/0.1",
        min_interval_seconds: float = 1.0,
        cache_ttl_seconds: float = 300.0,
        cache_max_entries: int = 256,
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if min_interval_seconds < 1.0:
            raise ValueError("min_interval_seconds must be at least 1.0 second.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")
        if not user_agent.strip():
            raise ValueError("user_agent must not be blank.")
        if cache_max_entries < 0:
            raise ValueError("cache_max_entries must be non-negative.")

        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.user_agent = user_agent.strip()
        self.min_interval_seconds = min_interval_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self.cache_max_entries = cache_max_entries
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last_request_at: float | None = None
        self._cache: OrderedDict[tuple[object, ...], tuple[float, object]] = OrderedDict()

    def search(self, query: str, *, limit: int = 5) -> list[GeocodingResult]:
        """Search Nominatim for ``query``, returning at most ``limit`` validated results."""
        cleaned = " ".join(query.split())
        if not cleaned:
            return []
        bounded_limit = max(1, min(limit, 20))
        cache_key: tuple[object, ...] = ("search", cleaned.casefold(), bounded_limit)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return list(cast(tuple[GeocodingResult, ...], cached))

        payload = self._request_json(
            "/search",
            params={
                "q": cleaned,
                "format": "jsonv2",
                "limit": str(bounded_limit),
            },
        )
        if not isinstance(payload, list):
            raise GeocoderError("unavailable", "Geocoding service returned unexpected data.")

        results: list[GeocodingResult] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            parsed = _parse_nominatim_item(item)
            if parsed is not None:
                results.append(parsed)

        self._cache_set(cache_key, tuple(results))
        return results

    def reverse(self, latitude: float, longitude: float) -> GeocodingResult | None:
        """Reverse-geocode ``(latitude, longitude)`` via Nominatim."""
        validate_lat_lon(latitude, longitude)
        cache_key: tuple[object, ...] = ("reverse", latitude, longitude)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cast(tuple[GeocodingResult | None], cached)[0]

        payload = self._request_json(
            "/reverse",
            params={
                "lat": f"{latitude}",
                "lon": f"{longitude}",
                "format": "jsonv2",
            },
            allow_not_found=True,
        )
        if payload is None:
            self._cache_set(cache_key, (None,))
            return None
        if not isinstance(payload, dict):
            raise GeocoderError("unavailable", "Geocoding service returned unexpected data.")
        if "error" in payload and ("lat" not in payload or "lon" not in payload):
            self._cache_set(cache_key, (None,))
            return None

        result = _parse_nominatim_item(payload)
        if result is None:
            raise GeocoderError("unavailable", "Geocoding service returned invalid coordinates.")
        self._cache_set(cache_key, (result,))
        return result

    def _cache_get(self, key: tuple[object, ...]) -> object | None:
        if self.cache_max_entries == 0 or self.cache_ttl_seconds <= 0:
            return None
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if self._clock() >= expires_at:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            return value

    def _cache_set(self, key: tuple[object, ...], value: object) -> None:
        if self.cache_max_entries == 0 or self.cache_ttl_seconds <= 0:
            return
        expires_at = self._clock() + self.cache_ttl_seconds
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            elif len(self._cache) >= self.cache_max_entries:
                self._cache.popitem(last=False)
            self._cache[key] = (expires_at, value)

    def _wait_for_rate_limit(self) -> None:
        now = self._clock()
        if self._last_request_at is not None:
            elapsed = now - self._last_request_at
            remaining = self.min_interval_seconds - elapsed
            if remaining > 0:
                self._sleep(remaining)
                now = self._clock()
        self._last_request_at = now

    def _request_json(
        self,
        path: str,
        *,
        params: dict[str, str],
        allow_not_found: bool = False,
    ) -> object:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }
        url = f"{self.base_url}{path}"
        with self._lock:
            self._wait_for_rate_limit()
            try:
                response = self._client.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.timeout_seconds,
                )
            except httpx.TimeoutException as exc:
                raise GeocoderError("timeout") from exc
            except httpx.HTTPError as exc:
                raise GeocoderError("unavailable") from exc

        if allow_not_found and response.status_code == 404:
            return None
        if response.status_code == 429:
            raise GeocoderError("rate_limited")
        if response.status_code >= 400:
            raise GeocoderError("unavailable")

        try:
            return response.json()
        except ValueError as exc:
            raise GeocoderError("unavailable", "Geocoding service returned invalid JSON.") from exc


def _parse_nominatim_item(item: dict[str, object]) -> GeocodingResult | None:
    raw_name = item.get("display_name")
    raw_lat = item.get("lat")
    raw_lon = item.get("lon")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return None
    if not isinstance(raw_lat, (str, int, float)) or not isinstance(raw_lon, (str, int, float)):
        return None
    try:
        latitude = float(raw_lat)
        longitude = float(raw_lon)
        return GeocodingResult(
            display_name=raw_name.strip(),
            latitude=latitude,
            longitude=longitude,
            attribution=NOMINATIM_ATTRIBUTION,
        )
    except ValueError:
        return None


@dataclass
class FakeGeocoder:
    """Deterministic in-memory geocoder for unit and integration tests."""

    search_results: list[GeocodingResult] = field(default_factory=list)
    reverse_result: GeocodingResult | None = None
    error_kind: GeocoderErrorKind | None = None
    simulate_timeout: bool = False
    search_calls: list[tuple[str, int]] = field(default_factory=list)
    reverse_calls: list[tuple[float, float]] = field(default_factory=list)

    def search(self, query: str, *, limit: int = 5) -> list[GeocodingResult]:
        self.search_calls.append((query, limit))
        if self.simulate_timeout:
            raise GeocoderError("timeout")
        if self.error_kind is not None:
            raise GeocoderError(self.error_kind)
        if not query.strip():
            return []
        return list(self.search_results[: max(0, limit)])

    def reverse(self, latitude: float, longitude: float) -> GeocodingResult | None:
        validate_lat_lon(latitude, longitude)
        self.reverse_calls.append((latitude, longitude))
        if self.simulate_timeout:
            raise GeocoderError("timeout")
        if self.error_kind is not None:
            raise GeocoderError(self.error_kind)
        return self.reverse_result
