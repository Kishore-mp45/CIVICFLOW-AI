"""Dashboard figures, map, audit search and the pipeline preview (Phase 11, AC-15, AC-16)."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import AgentRun, Notification, WorkflowRun, WorkOrder
from app.db.session import get_db
from app.main import create_app
from app.repositories.analytics import LOCAL_TIME
from app.services import work_order as work_order_service
from tests.conftest import PASSWORD, csrf, make_settings, make_user, sign_in
from tests.integration.test_agents import no_policies  # noqa: F401  (autouse fixture)
from tests.integration.test_work_orders import Field, context

pytestmark = pytest.mark.integration


def signed_in(client: TestClient, email: str) -> TestClient:
    client.cookies.clear()
    sign_in(client, email, PASSWORD)
    return client


def test_figures_count_the_cohort_and_only_real_overrides(
    db: Session, client: TestClient, tmp_path: Path
) -> None:
    case = Field(db)
    case.advance()  # five agents, then paused for approval
    case.resume(case.decide("approve"))
    work_order = db.scalars(select(WorkOrder)).one()
    work_order_service.override_complaint_fields(
        db,
        complaint_id=case.complaint.id,
        actor=case.staff,
        priority_level="critical",
        reason="Site visit.",
    )
    case.submit()  # a second complaint with no run and no department

    today = datetime.now(LOCAL_TIME).date().isoformat()
    signed_in(client, case.staff.email)
    query = {"date_from": today, "date_to": today}  # the whole of the last day counts
    body = client.get("/api/v1/analytics/dashboard", params=query).json()
    assert (body["total_complaints"], body["open_backlog"]) == (2, 2)
    assert {row["count"] for row in body["by_department"]} == {1}
    oversight = body["ai_oversight"]
    assert (oversight["total_runs"], oversight["review_rate"]) == (1, 1.0)
    # A priority change is not also counted as a department change.
    assert oversight["overrides_by_agent"] == [{"agent": "prioritization", "count": 1, "rate": 1.0}]
    assert (oversight["override_count"], oversight["override_rate"]) == (1, 1.0)

    empty = client.get("/api/v1/analytics/dashboard", params={"date_to": "2000-01-01"}).json()
    assert (empty["total_complaints"], empty["ai_oversight"]["total_runs"]) == (0, 0)

    mapped = client.get("/api/v1/geo/complaints", params={**query, "limit": 1}).json()
    assert (len(mapped["features"]), mapped["truncated"]) == (1, True)
    assert "citizen" not in str(mapped)

    officer = case.officer if work_order.department_id == case.department.id else case.outsider
    other = case.outsider if officer is case.officer else case.officer
    mine = signed_in(client, officer.email).get("/api/v1/analytics/dashboard").json()
    assert mine["total_complaints"] == 1
    assert [row["department_id"] for row in mine["by_department"]] == [officer.department_id]
    theirs = signed_in(client, other.email).get("/api/v1/analytics/dashboard").json()
    assert theirs["total_complaints"] == 0
    assert context(other).department_id != work_order.department_id


def test_audit_search_by_reference_and_email(db: Session, client: TestClient) -> None:
    case = Field(db)
    case.to_review()
    case.assign()
    make_user(db, "root@example.org", role="admin")
    signed_in(client, "root@example.org")

    def search(**params: str) -> list[str]:
        response = client.get("/api/v1/admin/audit", params={"page_size": "100", **params})
        assert response.status_code == 200, response.text
        return [item["action"] for item in response.json()["items"]]

    reference = case.complaint.reference.lower()
    assert "work_order.create" in search(complaint_reference=reference)
    assert "work_order.create" in search(actor_email="meena@")
    assert search(complaint_reference="CF-NOPE") == []
    today = datetime.now(LOCAL_TIME).date().isoformat()
    assert search(complaint_reference=reference, date_to=today)


def test_the_pipeline_preview_saves_nothing_and_is_development_only(db: Session) -> None:
    case = Field(db)
    case.advance()  # a run waiting for approval, with real agent records

    def counts() -> tuple[int, int, str]:
        run = db.scalars(select(WorkflowRun)).one()
        total = db.scalar(select(func.count()).select_from(AgentRun)) or 0
        return total, db.scalar(select(func.count()).select_from(WorkflowRun)) or 0, run.status

    before, level = counts(), case.complaint.priority_level
    url = f"/api/v1/workflow/complaints/{case.complaint.id}/simulate"
    for environment, expected in (("development", 200), ("test", 404)):
        settings = make_settings(app_env=environment)
        app = create_app(settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_settings] = lambda settings=settings: settings
        with TestClient(app, base_url="http://localhost") as client:
            sign_in(client, case.staff.email, PASSWORD)
            response = client.post(url, headers=csrf(client))
        assert response.status_code == expected, response.text
        if expected == 200:
            assert response.json()["simulated"] is True

    db.refresh(case.complaint)
    assert (counts(), case.complaint.priority_level) == (before, level)


def test_a_day_is_an_indian_day(db: Session, client: TestClient) -> None:
    case = Field(db)
    # 00:30 on 16 December in India is still 15 December in UTC.
    case.complaint.created_at = datetime(2026, 12, 15, 19, 0, tzinfo=UTC)
    db.commit()
    signed_in(client, case.staff.email)

    def on(day: date) -> dict[str, Any]:
        params = {"date_from": day.isoformat(), "date_to": day.isoformat()}
        return client.get("/api/v1/analytics/dashboard", params=params).json()

    body = on(date(2026, 12, 16))
    assert body["total_complaints"] == 1
    assert [row["date"] for row in body["daily_counts"]] == ["2026-12-16"]
    assert on(date(2026, 12, 15))["total_complaints"] == 0


def test_officers_hear_about_work_given_to_their_department(db: Session) -> None:
    case = Field(db)
    case.to_review()
    case.assign()
    work_order = db.scalars(select(WorkOrder)).one()

    def told(user_id: int) -> int:
        query = select(func.count()).select_from(Notification)
        query = query.where(
            Notification.user_id == user_id, Notification.event_type == "work_order_assigned"
        )
        return db.scalar(query) or 0

    mine, other = case.officer, case.outsider
    if work_order.department_id != case.department.id:
        mine, other = other, mine
    assert (told(mine.id), told(other.id)) == (1, 0)

    for department_id in (other.department_id, other.department_id):  # the repeat is not news
        work_order_service.override_complaint_fields(
            db,
            complaint_id=case.complaint.id,
            actor=case.staff,
            department_id=department_id,
            reason="Wrong department.",
        )
    assert (told(mine.id), told(other.id)) == (1, 1)
