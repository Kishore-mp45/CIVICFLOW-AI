"""What each agent read, checked and decided, and where the complaint went next.

People will rely on this record, so it is compared with what really happened: the prompts that
were sent, the reviews that were opened and the files that were deleted.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agents.activity import CROWDED_OUT_FILE
from app.db.models import (
    AgentRun,
    Complaint,
    ComplaintFile,
    ConfigVersion,
    Department,
    DepartmentResponsibility,
    FileExtraction,
    PriorityAssessment,
)
from app.llm.client import FakeLLMClient, LLMUnavailableError
from app.services import retention, review
from app.support.files.storage import LocalFileStorage
from app.workflow import nodes
from app.workflow.runner import run_complaint_workflow
from tests.conftest import PASSWORD, make_settings, sign_in
from tests.factories import add
from tests.integration.test_agents import AGENTS, ANSWERS, no_policies  # noqa: F401  (autouse)
from tests.integration.test_work_orders import Field
from tests.integration.test_workflow import Case, with_answer

pytestmark = pytest.mark.integration


def attach(db: Session, complaint: Complaint, kind: str, text: str) -> ComplaintFile:
    media = {"image_findings": "image", "transcript": "audio", "document_text": "document"}
    file: ComplaintFile = add(
        db,
        ComplaintFile(
            complaint_id=complaint.id,
            uploaded_by=complaint.citizen_id,
            storage_key=f"complaints/{complaint.id}-{kind}",
            original_name="upload",
            content_type="application/octet-stream",
            media_kind=media[kind],
            size_bytes=1,
            checksum_sha256="0" * 64,
        ),
    )
    add(db, FileExtraction(file_id=file.id, kind=kind, content=text, data={}, processor="test"))
    return file


def last_run(db: Session, agent: str) -> AgentRun:
    query = select(AgentRun).where(AgentRun.agent == agent).order_by(AgentRun.id.desc()).limit(1)
    return db.scalars(query).one()


def steps(db: Session, agent: str) -> dict[str, Any]:
    activity = last_run(db, agent).activity
    assert activity is not None, f"nothing was recorded for {agent}"
    return activity


def texts(db: Session, agent: str) -> dict[str, str]:
    return {item["label"]: item["text"] for item in steps(db, agent)["read"]}


def test_the_record_matches_what_was_sent_found_and_decided(db: Session) -> None:
    case = Case(
        db,
        description="Deep pothole outside the school gate. Call +91 98765 43210.",
        address_text="12 Gandhi Road",
    )
    attach(db, case.complaint, "image_findings", "A pothole full of water. Car TN 01 AB 1234.")
    answers = with_answer(
        "ComplaintAgentOutput", summary="Deep pothole at a school gate", details=["Full of water"]
    )
    llm = FakeLLMClient(answers)
    run_complaint_workflow(
        db, complaint_id=case.complaint.id, settings=case.settings, llm_client=llm
    )

    for agent, call in zip(AGENTS, llm.calls, strict=True):
        for item in steps(db, agent)["read"]:
            for line in item["text"].splitlines():
                assert line in call.user_content, f"{agent} never received: {line}"
        saved = json.dumps(steps(db, agent))
        assert "98765" not in saved and "1234" not in saved and "78.05" not in saved

    assert set(texts(db, "verification")) == {
        "Citizen's text",
        "Photo 1",
        "From the Complaint Agent",
        "Address",
    }
    # This agent never sees the citizen's own words or files.
    assert set(texts(db, "department")) == {"From the Complaint Agent", "Area and address"}

    found = {
        item["label"]: item["result"] for agent in AGENTS for item in steps(db, agent)["checked"]
    }
    assert found["Complaint categories"].startswith("6 in use: ")
    assert found["Municipal area"].startswith("Inside ")
    assert found["Similar complaints nearby"] == "None within 50 m in the last 14 days."
    assert found["Places within 250 m on the map"].startswith("Not known")  # off in tests
    assert found["Municipal policies"] == "No relevant passage was found."

    assert steps(db, "complaint")["decided"]["result"] == "Pothole"
    assert steps(db, "verification")["decided"]["result"] == "Ready to act on"
    score = db.scalars(select(PriorityAssessment.score)).one()
    assert steps(db, "prioritization")["decided"]["result"] == (
        f"P2 Medium priority, {round(score)} out of 100"
    )
    assert steps(db, "department")["decided"]["result"] == "[SAMPLE] Roads and Potholes"
    assert steps(db, "resolution")["decided"]["result"] == "Work order: Repair pothole"

    assert [steps(db, agent)["next"]["action"] for agent in AGENTS] == ["continue"] * 4 + ["review"]
    assert steps(db, "resolution")["next"]["reasons"] == case.open_task().reasons


def test_other_complaints_are_counted_but_never_named(db: Session) -> None:
    case = Case(db)
    case.advance()
    first = case.complaint
    case.complaint = case.submit()
    case.advance(with_answer("VerificationAgentOutput", possible_duplicate_ids=[first.id]))

    activity = steps(db, "verification")
    assert activity["checked"][1]["result"] == (
        "1 open and 0 closed within 50 m in the last 14 days. The nearest is 0 m away."
    )
    assert activity["decided"]["result"] == "It may already be reported"
    assert activity["next"]["reasons"] == case.open_task().reasons == ["possible_duplicate"]
    assert first.reference not in json.dumps(activity)


def test_a_step_settled_without_the_model_is_recorded_but_not_credited(
    db: Session, client: TestClient
) -> None:
    case = Case(db)
    db.execute(update(DepartmentResponsibility).values(is_active=False))
    case.advance()

    run = last_run(db, "department")
    assert (run.model, run.output, run.outcome) == (None, None, "ok")
    assert steps(db, "department")["checked"][0]["result"] == "None."
    assert steps(db, "department")["decided"]["result"] == "No department"
    assert steps(db, "department")["next"]["reasons"] == case.open_task().reasons

    case.decide(
        "assign_manually",
        department_id=db.scalars(select(Department.id).limit(1)).one(),
        work_order_title="Repair",
        work_order_summary="Repair the pothole.",
    )
    sign_in(client, case.staff.email, PASSWORD)
    oversight = client.get("/api/v1/analytics/dashboard").json()["ai_oversight"]
    # It suggested no department, so choosing one does not overrule it.
    assert "department" not in [row["agent"] for row in oversight["overrides_by_agent"]]


def test_a_failed_or_crashed_step_says_why_and_that_staff_have_it(db: Session) -> None:
    case = Case(db)
    case.settings = make_settings(llm_max_retries=1)
    case.advance({**ANSWERS, "VerificationAgentOutput": LLMUnavailableError("The model is busy")})
    runs = db.scalars(
        select(AgentRun).where(AgentRun.agent == "verification").order_by(AgentRun.id)
    ).all()
    assert [run.activity is None for run in runs] == [True, False]  # on the last attempt only
    failed = steps(db, "verification")
    assert failed["decided"] == {"result": "No valid answer", "reason": "The model is busy"}
    assert failed["next"]["action"] == "review" and failed["next"]["reasons"] == ["agent_failure"]
    assert "Citizen's text" in texts(db, "verification")  # what it had read is still shown

    # With no scoring rules the next agent stops before it can ask the model anything.
    db.execute(update(ConfigVersion).where(ConfigVersion.kind == "scoring").values(is_active=False))
    case.complaint = case.submit()
    case.advance()
    crashed = last_run(db, "prioritization")
    assert (crashed.outcome, crashed.model) == ("error", None)
    assert steps(db, "prioritization")["decided"]["result"] == "No valid answer"
    assert steps(db, "prioritization")["next"]["reasons"] == case.open_task().reasons


def test_a_step_that_cannot_be_recorded_still_reaches_staff(
    db: Session, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_args: object, **_values: object) -> None:
        raise RuntimeError("no room left")

    monkeypatch.setattr(nodes, "_save_activity", broken)
    case = Case(db)
    case.advance()
    assert case.open_task().reasons == ["agent_failure"]
    assert "agent_activity_not_saved" in caplog.messages


def test_the_page_shows_the_newest_pass(db: Session, client: TestClient, tmp_path: Path) -> None:
    case = Case(db)
    case.settings = make_settings(llm_max_retries=1)
    vague = with_answer(
        "VerificationAgentOutput",
        is_complete=False,
        missing_details=["size"],
        citizen_question="How large is it?",
    )
    pothole = ANSWERS["ComplaintAgentOutput"]
    unusable = {**pothole, "category_name": "no such category"}
    case.advance({**vague, "ComplaintAgentOutput": [unusable, pothole]})  # two attempts
    asked = steps(db, "verification")["next"]
    assert (asked["action"], asked["detail"]) == ("request_info", "How large is it?")

    review.submit_information_reply(
        db,
        case.settings,
        LocalFileStorage(tmp_path),
        complaint_id=case.complaint.id,
        citizen=case.citizen,
        reply_text="It is a rubbish heap",
    )
    case.advance(with_answer("ComplaintAgentOutput", category_name="garbage"))  # one attempt

    sign_in(client, case.staff.email, PASSWORD)
    url = f"/api/v1/workflow/complaints/{case.complaint.id}"
    stage = client.get(f"{url}/trace").json()["stages"][0]
    assert (stage["attempt"], stage["activity"]["decided"]["result"]) == (1, "Garbage")
    assert "It is a rubbish heap" in stage["activity"]["read"][0]["text"]


def test_staff_and_the_department_can_read_it_and_nobody_else(
    db: Session, client: TestClient
) -> None:
    case = Field(db)  # with an officer in each of two departments
    case.advance()
    task = case.open_task()
    sign_in(client, case.staff.email, PASSWORD)
    runs = client.get(f"/api/v1/reviews/{task.id}").json()["agent_runs"]
    assert [run["activity"]["next"]["action"] for run in runs] == ["continue"] * 4 + ["review"]

    case.resume(case.decide("approve"))
    url = f"/api/v1/workflow/complaints/{case.complaint.id}/trace"
    for person, status in ((case.officer, 200), (case.outsider, 404), (case.citizen, 403)):
        client.cookies.clear()
        sign_in(client, person.email, PASSWORD)
        assert client.get(url).status_code == status, person.role


def test_file_text_is_marked_when_unread_and_removed_with_the_file(
    db: Session, tmp_path: Path
) -> None:
    case = Case(db)
    attach(db, case.complaint, "transcript", "The road is broken. " * 300)
    photo = attach(db, case.complaint, "image_findings", "Water fills the hole.")
    case.advance()
    # The long recording leaves no room for the photo in this agent's evidence.
    assert texts(db, "verification")["Photo 1"] == CROWDED_OUT_FILE
    assert texts(db, "complaint")["Photo 1"] == "Water fills the hole."

    retention.delete_files(db, LocalFileStorage(tmp_path), [photo])
    db.expire_all()
    assert texts(db, "complaint")["Photo 1"] == "Deleted after the retention period."
    assert texts(db, "complaint")["Voice recording 1"].startswith("The road is broken.")
    assert "Water fills" not in json.dumps([steps(db, agent) for agent in AGENTS])
