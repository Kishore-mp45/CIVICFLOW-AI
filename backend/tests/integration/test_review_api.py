"""The staff review screens' API and the citizen's reply, end to end (AC-04, AC-05)."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.work_orders import get_storage
from app.db.models import Category, Department
from app.support.files.storage import LocalFileStorage
from tests.conftest import PASSWORD, csrf, sign_in
from tests.integration.test_agents import ANSWERS, no_policies  # noqa: F401  (autouse fixture)
from tests.integration.test_work_orders import Field
from tests.integration.test_workflow import Case, with_answer

pytestmark = pytest.mark.integration

# The smallest valid PNG: one white pixel.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c4944415408d763f8ffff3f0005fe02fedccc59e70000000049454e44ae426082"
)


def decide(client: TestClient, review_id: int, **body: Any) -> Any:
    url = f"/api/v1/reviews/{review_id}/decision"
    return client.post(url, json=body, headers=csrf(client))


def test_staff_read_the_queue_edit_the_draft_and_the_run_uses_it(
    db: Session, client: TestClient
) -> None:
    case = Case(db)
    case.advance()
    sign_in(client, case.staff.email, PASSWORD)
    queue = client.get("/api/v1/reviews").json()
    assert queue["total"] == 1
    review_id = queue["items"][0]["id"]
    detail = client.get(f"/api/v1/reviews/{review_id}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["complaint"]["reference"] == case.complaint.reference

    refused = (
        {"decision": "edit"},
        {"decision": "edit", "edits": {"priority_level": "critical"}},  # no reason
        {"decision": "edit", "edits": {"department_id": 999999}},
        {"decision": "edit", "edits": {"location": {"latitude": 200}}},
        {"decision": "edit", "edits": {"factor_ratings": {"urgency": 5}}},
        {"decision": "reject"},
        {"decision": "decline_reopen"},
        {"decision": "confirm_duplicate", "primary_complaint_id": case.complaint.id},
    )
    assert [decide(client, review_id, **body).status_code for body in refused] == [422] * len(
        refused
    )

    department = db.scalars(select(Department).order_by(Department.id.desc())).first()
    assert department is not None
    accepted = decide(
        client,
        review_id,
        decision="edit",
        reason="Seen on site.",
        edits={"priority_level": "critical", "department_id": department.id},
        work_order_title="Fill the hole by the market",
    )
    assert accepted.status_code == 200, accepted.text
    assert decide(client, review_id, decision="approve").status_code == 409

    case.resume(db.merge(_task(db, review_id)))
    if case.status != "ASSIGNED":  # the edited run may ask for one more approval
        case.resume(case.decide("approve"))
    (work_order,) = case.work_orders()
    assert (work_order.department_id, work_order.priority_level) == (department.id, "critical")
    assert work_order.title == "Fill the hole by the market"


def _task(db: Session, review_id: int) -> Any:
    from app.db.models import ReviewTask

    return db.get(ReviewTask, review_id)


def test_the_citizen_answers_through_the_api_and_staff_can_reject(
    db: Session, client: TestClient
) -> None:
    case = Case(db)
    case.advance(
        with_answer(
            "VerificationAgentOutput",
            is_complete=False,
            missing_details=["landmark"],
            citizen_question="Which landmark is nearby?",
        )
    )
    assert case.status == "NEEDS_INFO"
    sign_in(client, case.citizen.email, PASSWORD)
    url = f"/api/v1/complaints/{case.complaint.id}/information-reply"
    assert client.post(url, data={"reply": " "}, headers=csrf(client)).status_code == 422
    answer = client.post(url, data={"reply": "By the bus stand."}, headers=csrf(client))
    assert answer.status_code == 200, answer.text
    case.advance(ANSWERS)
    task = case.open_task()

    sign_in(client, case.staff.email, PASSWORD)
    assert decide(client, task.id, decision="reject", reason="Private road.").status_code == 200
    assert case.status == "REJECTED"
    assert case.work_orders() == []
    assert client.get("/api/v1/reviews", params={"status": "decided"}).json()["total"] == 1


def test_staff_can_correct_the_ratings_ask_the_citizen_or_assign_by_hand(
    db: Session, client: TestClient
) -> None:
    case = Case(db)
    case.advance()
    sign_in(client, case.staff.email, PASSWORD)
    task = case.open_task()

    bad: tuple[dict[str, Any], ...] = (
        {"category_id": 999999},
        {"category_id": "x"},
        {"priority_level": "urgent"},
        {"location": "here"},
        {"location": {"location_source": "guess", "location_accuracy_m": -1}},
        {"area_id": 999999},
        {"factor_ratings": []},
        {"factor_ratings": {"severity": " "}},
        {"factor_ratings": {"severity": {"numeric_value": 4}}},
        {"factor_ratings": {"severity": "enormous"}},
        {"work_order_draft": "text"},
        {"title": " ", "summary": " "},
    )
    statuses = [
        decide(client, task.id, decision="edit", reason="Check.", edits=edits).status_code
        for edits in bad
    ]
    assert statuses == [422] * len(bad)

    water = db.scalars(select(Category).where(Category.name == "Water leakage")).one()
    accepted = decide(
        client,
        task.id,
        decision="edit",
        reason="Visited the spot.",
        edits={
            "category_id": water.id,
            "location": {"latitude": 20.16, "longitude": 78.05, "address_text": "Market road"},
            "factor_ratings": {"severity": "high", "safety_risk": {"rating": "high"}},
        },
    )
    assert accepted.status_code == 200, accepted.text
    db.refresh(case.complaint)
    assert (case.complaint.category_id, case.complaint.address_text) == (water.id, "Market road")

    case.resume(db.merge(_task(db, task.id)))
    task = case.open_task()
    assert decide(client, task.id, decision="request_information").status_code == 422
    asked = decide(client, task.id, decision="request_information", question="How deep is it?")
    assert asked.status_code == 200, asked.text
    assert case.status == "NEEDS_INFO"

    sign_in(client, case.citizen.email, PASSWORD)
    url = f"/api/v1/complaints/{case.complaint.id}/information-reply"
    photo = {"files": ("hole.png", PNG, "image/png")}
    reply = client.post(url, data={"reply": "Knee deep."}, files=photo, headers=csrf(client))
    assert reply.status_code == 200, reply.text


def test_an_officer_works_an_order_through_the_api(
    db: Session, client: TestClient, tmp_path: Path
) -> None:
    case = Field(db)
    case.to_review()
    work_order = case.assign()
    client.app.dependency_overrides[get_storage] = lambda: LocalFileStorage(tmp_path)  # type: ignore[attr-defined]
    sign_in(client, case.officer.email, PASSWORD)

    base = "/api/v1/work-orders"
    for params in ({}, {"sort": "priority"}, {"sort": "oldest", "priority_level": "medium"}):
        assert client.get(base, params=params).status_code == 200
    for params in ({"status": "LOST"}, {"sort": "random"}, {"priority_level": "urgent"}):
        assert client.get(base, params=params).status_code == 422

    def post(action: str, **kwargs: Any) -> int:
        url = f"{base}/{work_order.id}/{action}"
        return client.post(url, headers=csrf(client), **kwargs).status_code

    assert post("start") == 200
    assert post("notes", json={"body": "Crew on site.", "visibility": "internal"}) == 201
    assert post("notes", json={"body": "", "visibility": "internal"}) == 422
    assert post("complete", data={"resolution_note": " "}) == 422
    photo = {"file": ("done.png", PNG, "image/png")}
    assert post("complete", data={"resolution_note": "Filled."}, files=photo) == 200
    detail = client.get(f"{base}/{work_order.id}").json()
    assert detail["status"] == "COMPLETED", detail
