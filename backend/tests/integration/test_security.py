"""Every route against every role, CSRF, hostile input, personal data and failures (P12-T04..T07)."""

import logging
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.db.models import Complaint, Department, User
from app.db.session import get_db
from app.llm.client import FakeLLMClient
from app.main import create_app
from app.workflow.runner import run_complaint_workflow
from tests.conftest import PASSWORD, make_settings, make_user, sign_in
from tests.integration.test_agents import ANSWERS, no_policies  # noqa: F401  (autouse fixture)
from tests.integration.test_workflow import Case

pytestmark = pytest.mark.integration

ROLES = ("citizen", "staff", "officer", "admin")
PUBLIC = "public"
EVERYONE = "citizen staff officer admin"
INTERNAL = "staff officer admin"
DECIDERS = "staff admin"

# The permission matrix of PROJECT_REQUIREMENTS.md Section 7, route by route.
RULES: dict[str, str] = {
    "GET /health": PUBLIC,
    "GET /health/ready": PUBLIC,
    "POST /auth/register": PUBLIC,
    "POST /auth/login": PUBLIC,
    "POST /auth/logout": PUBLIC,
    "POST /auth/password-reset": PUBLIC,
    "GET /auth/me": EVERYONE,
    "GET /categories": EVERYONE,
    "GET /geo/search": EVERYONE,
    "GET /geo/reverse": EVERYONE,
    "GET /geo/jurisdiction": EVERYONE,
    "GET /geo/complaints": EVERYONE,
    "GET /notifications": EVERYONE,
    "GET /notifications/unread-count": EVERYONE,
    "POST /notifications/read-all": EVERYONE,
    "POST /notifications/{}/read": EVERYONE,
    "GET /complaints": EVERYONE,
    "GET /complaints/{}": EVERYONE,
    "GET /complaints/{}/timeline": EVERYONE,
    "GET /complaints/{}/feedback": EVERYONE,
    "GET /files/{}": EVERYONE,
    "POST /complaints": "citizen",
    "POST /complaints/{}/information-reply": "citizen",
    "POST /complaints/{}/withdraw": "citizen",
    "POST /complaints/{}/reopen": "citizen",
    "POST /complaints/{}/feedback": "citizen",
    "POST /complaints/{}/close": "citizen staff admin",
    "GET /policies/citations/{}": INTERNAL,
    "GET /analytics/dashboard": INTERNAL,
    "GET /workflow/runs": INTERNAL,
    "GET /workflow/complaints/{}/trace": INTERNAL,
    "POST /workflow/complaints/{}/simulate": DECIDERS,
    "GET /work-orders": INTERNAL,
    "GET /work-orders/{}": INTERNAL,
    "POST /work-orders/{}/notes": INTERNAL,
    "POST /work-orders/{}/start": "officer",
    "POST /work-orders/{}/complete": "officer",
    "POST /work-orders/{}/return": "officer",
    "POST /work-orders/{}/inspection": "officer",
    "GET /reviews": DECIDERS,
    "GET /reviews/{}": DECIDERS,
    "POST /reviews/{}/decision": DECIDERS,
    "POST /complaints/{}/override": DECIDERS,
    "POST /complaints/{}/manual-assign": DECIDERS,
}


def rule_for(method: str, path: str) -> str:
    return "admin" if path.startswith("/admin/") else RULES[f"{method} {path}"]


def all_routes(client: TestClient) -> list[tuple[str, str]]:
    paths = client.app.openapi()["paths"]  # type: ignore[attr-defined]
    return [
        (method.upper(), re.sub(r"\{\w+\}", "{}", path.removeprefix("/api/v1")))
        for path, operations in paths.items()
        for method in operations
    ]


def call(client: TestClient, method: str, path: str, **kwargs: Any) -> Any:
    filled = path.replace("config/{}", "config/scoring").replace("{}", "999999")
    return client.request(method, "/api/v1" + filled, **kwargs)


def users(db: Session) -> dict[str, User]:
    case = Case(db)
    officer = make_user(db, "kumar@example.org", role="officer", department=_department(db))
    admin = make_user(db, "root@example.org", role="admin")
    return {"citizen": case.citizen, "staff": case.staff, "officer": officer, "admin": admin}


def _department(db: Session) -> Any:
    return db.scalars(select(Department).order_by(Department.id)).first()


def test_every_route_obeys_the_permission_matrix_and_needs_a_csrf_token(db: Session) -> None:
    app = create_app(make_settings())
    app.dependency_overrides[get_db] = lambda: db
    everyone = users(db)
    wrong: list[str] = []

    with TestClient(app, base_url="http://localhost") as anonymous:
        routes = all_routes(anonymous)
        assert len(routes) > 55, "the route list was not found"
        for method, path in routes:
            if rule_for(method, path) != PUBLIC:
                status = call(anonymous, method, path).status_code
                if status != 401:
                    wrong.append(f"anonymous {method} {path}: {status}")

    for role in ROLES:
        with TestClient(app, base_url="http://localhost") as client:
            sign_in(client, everyone[role].email, PASSWORD)
            token = client.cookies.get("csrf_token")
            assert token
            for method, path in all_routes(client):
                allowed = rule_for(method, path)
                if allowed == PUBLIC:
                    continue
                permitted = role in allowed.split()
                if method != "GET":
                    response = call(client, method, path, json={})
                    code = response.json().get("code") if response.content else None
                    if response.status_code != 403 or (permitted and code != "csrf_failed"):
                        wrong.append(f"{role} without CSRF {method} {path}: {response.status_code}")
                headers = {"X-CSRF-Token": token}
                status = call(client, method, path, headers=headers, json={}).status_code
                if permitted and (status in (401, 403) or status >= 500):
                    wrong.append(f"{role} should reach {method} {path}: {status}")
                if not permitted and status != 403:
                    wrong.append(f"{role} should be refused {method} {path}: {status}")
    assert wrong == []


def test_hostile_search_text_is_only_text(db: Session, client: TestClient) -> None:
    everyone = users(db)
    before = db.scalar(select(func.count()).select_from(Complaint))
    sign_in(client, everyone["admin"].email, PASSWORD)
    attack = "x' OR '1'='1'; DROP TABLE complaints; --"
    for params in ({"complaint_reference": attack}, {"actor_email": attack}, {"action": "%_%"}):
        response = client.get("/api/v1/admin/audit", params=params)
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 0
    assert db.scalar(select(func.count()).select_from(Complaint)) == before


def test_contact_details_stay_out_of_the_model_checkpoints_and_logs(
    db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    case = Case(db)
    case.complaint.description = (
        "Deep pothole near the market. Call 9876543210 or write to zed.q@example.net."
    )
    db.commit()
    model = FakeLLMClient(ANSWERS)
    with caplog.at_level(logging.INFO):
        run_complaint_workflow(
            db, complaint_id=case.complaint.id, settings=case.settings, llm_client=model
        )
    assert model.calls
    secrets = ("9876543210", "zed.q@example.net", "asha@example.org")
    sent = " ".join(c.system_prompt + c.user_content for c in model.calls)
    assert [s for s in secrets if s in sent] == []
    logged = " ".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
    assert [s for s in (*secrets, "Deep pothole") if s in logged] == []
    for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
        rows = db.execute(
            text(f"SELECT t::text, t FROM langgraph_checkpoints.{table} t")  # noqa: S608
        ).all()
        stored = " ".join(str(row[0]) for row in rows)
        for secret in secrets:
            assert secret not in stored and secret.encode().hex() not in stored, (table, secret)


def test_a_database_outage_gives_a_clean_error(caplog: pytest.LogCaptureFixture) -> None:
    broken = make_settings(database_url="postgresql+psycopg://nobody:x@127.0.0.1:1/none")
    engine = create_engine(broken.database_url, connect_args={"connect_timeout": 2})
    app = create_app(broken)
    app.dependency_overrides[get_db] = lambda: Session(engine)
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        response = client.post(
            "/api/v1/auth/login", json={"email": "a@example.org", "password": PASSWORD}
        )
    assert response.status_code in (500, 503)
    assert "Traceback" not in response.text and "psycopg" not in response.text
    assert set(response.json()) >= {"code", "message"}
