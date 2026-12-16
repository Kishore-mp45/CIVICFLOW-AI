import json
import math

import httpx
import pytest

from app.support.gis.coordinates import InvalidCoordinateError
from app.support.gis.geocoder import (
    NOMINATIM_ATTRIBUTION,
    FakeGeocoder,
    GeocoderError,
    GeocodingResult,
    NominatimGeocoder,
)


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class TestGeocodingResult:
    def test_valid_coordinates(self) -> None:
        result = GeocodingResult(
            display_name="MG Road, Bengaluru",
            latitude=12.9756,
            longitude=77.6066,
        )
        assert result.attribution == NOMINATIM_ATTRIBUTION

    @pytest.mark.parametrize(
        ("lat", "lon"),
        [(-91.0, 0.0), (91.0, 0.0), (0.0, -181.0), (0.0, 181.0), (math.nan, 0.0)],
    )
    def test_rejects_invalid_coordinates(self, lat: float, lon: float) -> None:
        with pytest.raises(InvalidCoordinateError):
            GeocodingResult(display_name="Bad", latitude=lat, longitude=lon)


class TestNominatimGeocoderValidation:
    def test_rejects_rate_limit_under_one_second(self) -> None:
        with pytest.raises(ValueError, match="min_interval_seconds"):
            NominatimGeocoder(min_interval_seconds=0.5)

    def test_rejects_non_positive_timeout(self) -> None:
        with pytest.raises(ValueError, match="timeout_seconds"):
            NominatimGeocoder(timeout_seconds=0)

    def test_rejects_blank_user_agent(self) -> None:
        with pytest.raises(ValueError, match="user_agent"):
            NominatimGeocoder(user_agent="   ")


class TestNominatimGeocoderHTTP:
    def test_search_sends_only_query_and_user_agent_and_parses_results(self) -> None:
        captured: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(
                200,
                json=[
                    {
                        "display_name": "City Hall, Main Street",
                        "lat": "12.9716",
                        "lon": "77.5946",
                    },
                    {
                        "display_name": "Invalid Point",
                        "lat": "999.0",
                        "lon": "77.5946",
                    },
                ],
            )

        client = httpx.Client(transport=httpx.MockTransport(handler))
        geocoder = NominatimGeocoder(
            base_url="https://nominatim.test",
            user_agent="CivicFlowTest/1.0",
            client=client,
        )

        results = geocoder.search("  Main   Street  ", limit=3)
        assert len(results) == 1
        assert results[0] == GeocodingResult(
            display_name="City Hall, Main Street",
            latitude=12.9716,
            longitude=77.5946,
            attribution=NOMINATIM_ATTRIBUTION,
        )
        assert len(captured) == 1
        req = captured[0]
        assert req.url.path == "/search"
        assert dict(req.url.params) == {"q": "Main Street", "format": "jsonv2", "limit": "3"}
        assert req.headers["user-agent"] == "CivicFlowTest/1.0"

    def test_blank_search_does_not_call_http(self) -> None:
        called = False

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(200, json=[])

        client = httpx.Client(transport=httpx.MockTransport(handler))
        geocoder = NominatimGeocoder(client=client)
        assert geocoder.search("   ") == []
        assert not called

    def test_reverse_parses_match_and_handles_not_found(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert dict(request.url.params) == {
                "lat": "12.9716",
                "lon": "77.5946",
                "format": "jsonv2",
            }
            return httpx.Response(
                200,
                json={
                    "display_name": "Cubbon Park, Bengaluru",
                    "lat": "12.9716",
                    "lon": "77.5946",
                },
            )

        client = httpx.Client(transport=httpx.MockTransport(handler))
        geocoder = NominatimGeocoder(client=client)
        result = geocoder.reverse(12.9716, 77.5946)
        assert result == GeocodingResult(
            display_name="Cubbon Park, Bengaluru",
            latitude=12.9716,
            longitude=77.5946,
            attribution=NOMINATIM_ATTRIBUTION,
        )

        def not_found_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"error": "Unable to geocode"})

        geocoder_nf = NominatimGeocoder(
            client=httpx.Client(transport=httpx.MockTransport(not_found_handler))
        )
        assert geocoder_nf.reverse(0.0, 0.0) is None

    def test_reverse_rejects_out_of_range_input(self) -> None:
        geocoder = NominatimGeocoder(
            client=httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200)))
        )
        with pytest.raises(InvalidCoordinateError):
            geocoder.reverse(95.0, 10.0)


class TestNominatimRateLimitAndCache:
    def test_rate_limit_enforces_min_interval(self) -> None:
        clock = FakeClock()
        calls = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json=[])

        geocoder = NominatimGeocoder(
            min_interval_seconds=1.5,
            cache_max_entries=0,
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            clock=clock,
            sleep=clock.sleep,
        )
        geocoder.search("First")
        clock.now += 0.5
        geocoder.search("Second")
        assert calls == 2
        assert clock.sleeps == [1.0]

    def test_ttl_cache_hits_then_expires_and_evicts_lru(self) -> None:
        clock = FakeClock()
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            q = request.url.params["q"]
            calls.append(q)
            return httpx.Response(
                200,
                json=[{"display_name": q, "lat": "10.0", "lon": "20.0"}],
            )

        geocoder = NominatimGeocoder(
            cache_ttl_seconds=60.0,
            cache_max_entries=2,
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            clock=clock,
            sleep=clock.sleep,
        )

        # First lookup misses, second hits cache
        assert geocoder.search("Alpha")[0].display_name == "Alpha"
        assert geocoder.search("alpha")[0].display_name == "Alpha"
        assert calls == ["Alpha"]

        # Add Beta and Gamma -> Alpha is evicted (max_entries=2)
        geocoder.search("Beta")
        geocoder.search("Gamma")
        assert calls == ["Alpha", "Beta", "Gamma"]

        # Alpha now misses again
        geocoder.search("Alpha")
        assert calls == ["Alpha", "Beta", "Gamma", "Alpha"]

        # Advance past TTL -> Alpha expires
        clock.now += 61.0
        geocoder.search("Alpha")
        assert calls == ["Alpha", "Beta", "Gamma", "Alpha", "Alpha"]


class TestNominatimErrors:
    def test_timeout_maps_to_timeout_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        geocoder = NominatimGeocoder(
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        with pytest.raises(GeocoderError) as exc_info:
            geocoder.search("Main")
        assert exc_info.value.kind == "timeout"

    def test_429_maps_to_rate_limited_error(self) -> None:
        geocoder = NominatimGeocoder(
            client=httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(429))),
        )
        with pytest.raises(GeocoderError) as exc_info:
            geocoder.search("Main")
        assert exc_info.value.kind == "rate_limited"

    def test_500_and_invalid_json_map_to_unavailable_error(self) -> None:
        geocoder_500 = NominatimGeocoder(
            client=httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503))),
        )
        with pytest.raises(GeocoderError) as exc_info:
            geocoder_500.search("Main")
        assert exc_info.value.kind == "unavailable"

        geocoder_bad_json = NominatimGeocoder(
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(
                        200, content=b"{not-json", headers={"content-type": "application/json"}
                    )
                )
            ),
        )
        with pytest.raises(GeocoderError) as exc_info2:
            geocoder_bad_json.search("Main")
        assert exc_info2.value.kind == "unavailable"
        assert json.loads('{"ok": true}')["ok"] is True


class TestFakeGeocoder:
    def test_normal_empty_multiple_and_timeout(self) -> None:
        r1 = GeocodingResult("Place A", 12.9, 77.5)
        r2 = GeocodingResult("Place B", 12.91, 77.51)

        fake = FakeGeocoder(search_results=[r1, r2], reverse_result=r1)
        assert fake.search("Place", limit=1) == [r1]
        assert fake.search("Place", limit=5) == [r1, r2]
        assert fake.reverse(12.9, 77.5) == r1
        assert fake.search_calls == [("Place", 1), ("Place", 5)]
        assert fake.reverse_calls == [(12.9, 77.5)]

        empty = FakeGeocoder()
        assert empty.search("Nothing") == []
        assert empty.reverse(0.0, 0.0) is None

        timeout_fake = FakeGeocoder(simulate_timeout=True)
        with pytest.raises(GeocoderError) as exc_info:
            timeout_fake.search("Place")
        assert exc_info.value.kind == "timeout"
