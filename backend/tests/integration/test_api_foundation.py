import io
import json
import logging

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.logging import JsonFormatter
from app.main import create_app
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


def test_liveness(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_checks_the_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


class TestErrorFormat:
    def assert_standard(self, body: dict[str, object]) -> None:
        assert set(body) == {"code", "message", "fields", "request_id"}
        assert isinstance(body["fields"], dict)

    def test_unknown_address(self, client: TestClient) -> None:
        response = client.get("/api/v1/nothing-here")
        assert response.status_code == 404
        self.assert_standard(response.json())
        assert response.json()["code"] == "not_found"

    def test_wrong_method(self, client: TestClient) -> None:
        response = client.delete("/api/v1/health")
        assert response.status_code == 405
        self.assert_standard(response.json())

    def test_validation_errors_list_the_fields(self, client: TestClient) -> None:
        response = client.post("/api/v1/auth/register", json={"email": "nope", "password": "x"})
        body = response.json()
        assert response.status_code == 422
        self.assert_standard(body)
        assert body["code"] == "validation_error"
        assert body["fields"]["email"] == "Enter a valid email address, such as name@example.com."
        assert body["fields"]["password"] == "Use at least 8 characters."

    def test_validation_errors_never_repeat_what_was_sent(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/auth/register", json={"email": "a@example.com", "password": "short"}
        )
        assert "short" not in response.text.replace("Use at least", "")

    def test_missing_fields(self, client: TestClient) -> None:
        body = client.post("/api/v1/auth/login", json={}).json()
        assert body["fields"] == {
            "email": "This field is required.",
            "password": "This field is required.",
        }

    def test_unexpected_errors_hide_the_details(self, db: Session) -> None:
        settings = make_settings()
        app = create_app(settings)
        router = APIRouter()

        @router.get("/boom")
        def boom() -> None:
            raise RuntimeError("secret internal detail: password=hunter2")

        app.include_router(router)
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.get("/boom")
        assert response.status_code == 500
        body = response.json()
        assert body["code"] == "internal_error"
        assert body["message"] == "Something went wrong. Please try again."
        assert "hunter2" not in response.text
        assert "Traceback" not in response.text
        assert body["request_id"] == response.headers["X-Request-ID"]


class TestRequestId:
    def test_every_response_has_one(self, client: TestClient) -> None:
        assert len(client.get("/api/v1/health").headers["X-Request-ID"]) >= 8

    def test_each_request_gets_its_own(self, client: TestClient) -> None:
        first = client.get("/api/v1/health").headers["X-Request-ID"]
        second = client.get("/api/v1/health").headers["X-Request-ID"]
        assert first != second

    def test_a_reasonable_incoming_id_is_kept(self, client: TestClient) -> None:
        response = client.get("/api/v1/health", headers={"X-Request-ID": "trace-12345678"})
        assert response.headers["X-Request-ID"] == "trace-12345678"

    @pytest.mark.parametrize("bad", ["x", "has spaces in it", "a" * 200, "bad\tchars-123456"])
    def test_a_strange_incoming_id_is_replaced(self, client: TestClient, bad: str) -> None:
        response = client.get("/api/v1/health", headers={"X-Request-ID": bad})
        assert response.headers["X-Request-ID"] != bad

    def test_errors_carry_the_same_id(self, client: TestClient) -> None:
        response = client.get("/api/v1/missing")
        assert response.json()["request_id"] == response.headers["X-Request-ID"]

    def test_each_request_is_logged_without_query_or_body(self, client: TestClient) -> None:
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        logging.getLogger().addHandler(handler)
        try:
            client.post(
                "/api/v1/auth/login?token=in-the-url",
                json={"email": "a@example.com", "password": "hunter2-body"},
            )
        finally:
            logging.getLogger().removeHandler(handler)
        lines = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        entry = next(line for line in lines if line["message"] == "request")
        assert entry["path"] == "/api/v1/auth/login"
        assert entry["status"] == 401
        assert "in-the-url" not in stream.getvalue()
        assert "hunter2-body" not in stream.getvalue()
        assert entry["request_id"]


class TestCors:
    def test_the_frontend_origin_is_allowed_with_cookies(self, client: TestClient) -> None:
        response = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert response.headers["access-control-allow-credentials"] == "true"

    def test_another_origin_gets_no_permission(self, client: TestClient) -> None:
        response = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in response.headers

    def test_preflight_allows_the_csrf_header(self, client: TestClient) -> None:
        response = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-csrf-token,content-type",
            },
        )
        assert response.status_code == 200
        assert "x-csrf-token" in response.headers["access-control-allow-headers"].lower()


class TestApiDocs:
    def test_available_in_development_and_test(self, client: TestClient) -> None:
        assert client.get("/api/docs").status_code == 200

    def test_hidden_in_production(self, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
        # The production start-up check has its own tests (test_configuration.py).
        monkeypatch.setattr("app.main.run_startup_checks", lambda _settings: None)
        settings = make_settings(
            app_env="production", cookie_secure=True, allowed_origins=["https://a.example"]
        )
        with TestClient(create_app(settings)) as production_client:
            assert production_client.get("/api/docs").status_code == 404
            assert production_client.get("/api/openapi.json").status_code == 404
