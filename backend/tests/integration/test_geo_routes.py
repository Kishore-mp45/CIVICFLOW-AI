from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.routes import geo
from app.db.models import User
from app.db.session import get_db
from app.main import create_app
from app.support.gis.geocoder import NOMINATIM_ATTRIBUTION, FakeGeocoder, GeocodingResult
from tests.conftest import make_settings


@pytest.fixture
def fake_geocoder() -> FakeGeocoder:
    return FakeGeocoder(
        search_results=[
            GeocodingResult("Town Hall, Bengaluru", 12.9634, 77.5855),
            GeocodingResult("Town Hall Annex, Bengaluru", 12.9640, 77.5860),
        ],
        reverse_result=GeocodingResult("Town Hall, Bengaluru", 12.9634, 77.5855),
    )


@pytest.fixture
def geo_client(fake_geocoder: FakeGeocoder) -> Iterator[TestClient]:
    app = create_app(make_settings())
    app.include_router(geo.router, prefix="/api/v1")

    dummy_user = User(id=1, email="citizen@example.com", role="citizen", is_active=True)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_current_user] = lambda: dummy_user
    app.dependency_overrides[geo.get_geocoder] = lambda: fake_geocoder

    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def unauth_geo_client(fake_geocoder: FakeGeocoder) -> Iterator[TestClient]:
    app = create_app(make_settings())
    app.include_router(geo.router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[geo.get_geocoder] = lambda: fake_geocoder

    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        yield client


class TestGeoSearchRoute:
    def test_search_returns_results_and_attribution(
        self, geo_client: TestClient, fake_geocoder: FakeGeocoder
    ) -> None:
        response = geo_client.get("/api/v1/geo/search", params={"q": "Town Hall", "limit": 1})
        assert response.status_code == 200
        assert response.json() == {
            "results": [
                {
                    "display_name": "Town Hall, Bengaluru",
                    "latitude": 12.9634,
                    "longitude": 77.5855,
                }
            ],
            "attribution": NOMINATIM_ATTRIBUTION,
        }
        assert fake_geocoder.search_calls == [("Town Hall", 1)]

    def test_search_empty_results(
        self, geo_client: TestClient, fake_geocoder: FakeGeocoder
    ) -> None:
        fake_geocoder.search_results = []
        response = geo_client.get("/api/v1/geo/search", params={"q": "Nowhere"})
        assert response.status_code == 200
        assert response.json() == {"results": [], "attribution": NOMINATIM_ATTRIBUTION}

    def test_search_rejects_blank_query(self, geo_client: TestClient) -> None:
        response = geo_client.get("/api/v1/geo/search", params={"q": "   "})
        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"

    def test_search_requires_authentication(self, unauth_geo_client: TestClient) -> None:
        response = unauth_geo_client.get("/api/v1/geo/search", params={"q": "Town Hall"})
        assert response.status_code == 401
        assert response.json()["code"] == "not_authenticated"

    def test_search_timeout_returns_504_without_stack_trace(
        self, geo_client: TestClient, fake_geocoder: FakeGeocoder
    ) -> None:
        fake_geocoder.simulate_timeout = True
        response = geo_client.get("/api/v1/geo/search", params={"q": "Town Hall"})
        assert response.status_code == 504
        body = response.json()
        assert body["code"] == "geocoder_timeout"
        assert "Traceback" not in response.text

    def test_search_unavailable_returns_503(
        self, geo_client: TestClient, fake_geocoder: FakeGeocoder
    ) -> None:
        fake_geocoder.error_kind = "unavailable"
        response = geo_client.get("/api/v1/geo/search", params={"q": "Town Hall"})
        assert response.status_code == 503
        assert response.json()["code"] == "geocoder_unavailable"


class TestGeoReverseRoute:
    def test_reverse_returns_result_and_attribution(
        self, geo_client: TestClient, fake_geocoder: FakeGeocoder
    ) -> None:
        response = geo_client.get("/api/v1/geo/reverse", params={"lat": 12.9634, "lon": 77.5855})
        assert response.status_code == 200
        assert response.json() == {
            "result": {
                "display_name": "Town Hall, Bengaluru",
                "latitude": 12.9634,
                "longitude": 77.5855,
            },
            "attribution": NOMINATIM_ATTRIBUTION,
        }
        assert fake_geocoder.reverse_calls == [(12.9634, 77.5855)]

    def test_reverse_none_result(self, geo_client: TestClient, fake_geocoder: FakeGeocoder) -> None:
        fake_geocoder.reverse_result = None
        response = geo_client.get("/api/v1/geo/reverse", params={"lat": 0.0, "lon": 0.0})
        assert response.status_code == 200
        assert response.json() == {"result": None, "attribution": NOMINATIM_ATTRIBUTION}

    @pytest.mark.parametrize(
        ("lat", "lon"),
        [(-91.0, 0.0), (91.0, 0.0), (0.0, -181.0), (0.0, 181.0)],
    )
    def test_reverse_validates_coordinates(
        self, geo_client: TestClient, lat: float, lon: float
    ) -> None:
        response = geo_client.get("/api/v1/geo/reverse", params={"lat": lat, "lon": lon})
        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"

    def test_reverse_requires_authentication(self, unauth_geo_client: TestClient) -> None:
        response = unauth_geo_client.get("/api/v1/geo/reverse", params={"lat": 12.9, "lon": 77.5})
        assert response.status_code == 401
        assert response.json()["code"] == "not_authenticated"

    def test_reverse_timeout_returns_504(
        self, geo_client: TestClient, fake_geocoder: FakeGeocoder
    ) -> None:
        fake_geocoder.simulate_timeout = True
        response = geo_client.get("/api/v1/geo/reverse", params={"lat": 12.9, "lon": 77.5})
        assert response.status_code == 504
        assert response.json()["code"] == "geocoder_timeout"
