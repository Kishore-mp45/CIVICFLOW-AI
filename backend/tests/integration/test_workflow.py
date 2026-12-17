"""Pause, resume and decide: the durable workflow on PostgreSQL checkpoints (Phase 9, AC-05/06).

Each call to `advance` builds a new graph and checkpoint connection, as a restarted worker would.
"""

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailedError
from app.db.models import (
    Complaint,
    Department,
    DuplicateCandidate,
    ReviewTask,
    WorkflowRun,
    WorkOrder,
)
from app.llm.client import FakeLLMClient, LLMUnavailableError
from app.services import lifecycle, review, sample_data
from app.support.files.storage import LocalFileStorage
from app.workflow.runner import resume_complaint_workflow, run_complaint_workflow
from tests.conftest import PASSWORD, make_settings, make_user
from tests.factories import make_complaint, point
from tests.integration.test_agents import ANSWERS, no_policies  # noqa: F401  (autouse fixture)

pytestmark = pytest.mark.integration


class Case:
    def __init__(self, db: Session, **complaint: Any) -> None:
        self.db = db
        self.settings = make_settings(llm_max_retries=0)
        sample_data.seed(db, self.settings, dev_password=PASSWORD)
        self.citizen = make_user(db, "asha@example.org")
        self.staff = make_user(db, "meena@example.org", role="staff")
        self.complaint = self.submit(**complaint)

    def submit(self, **values: Any) -> Complaint:
        complaint = make_complaint(self.db, self.citizen, location=point(78.05, 20.15), **values)
        lifecycle.change_status(
            self.db, complaint_id=complaint.id, to_status="PROCESSING", actor=None
        )
        return complaint

    def advance(self, answers: dict[Any, Any] | None = None) -> None:
        run_complaint_workflow(
            self.db,
            complaint_id=self.complaint.id,
            settings=self.settings,
            llm_client=FakeLLMClient(answers or ANSWERS),
        )

    def resume(self, task: ReviewTask, answers: dict[Any, Any] | None = None) -> None:
        assert task.workflow_run_id is not None
        resume_complaint_workflow(
            self.db,
            workflow_run_id=task.workflow_run_id,
            review_id=task.id,
            settings=self.settings,
            llm_client=FakeLLMClient(answers or ANSWERS),
        )

    def open_task(self) -> ReviewTask:
        return self.db.scalars(
            select(ReviewTask).where(
                ReviewTask.complaint_id == self.complaint.id, ReviewTask.status == "open"
            )
        ).one()

    def decide(self, decision: str, **values: Any) -> ReviewTask:
        return review.decide_review_task(
            self.db,
            review_id=self.open_task().id,
            actor=self.staff,
            decision=decision,
            **values,
        )

    @property
    def status(self) -> str:
        self.db.refresh(self.complaint)
        return self.complaint.status

    def work_orders(self) -> list[WorkOrder]:
        return list(
            self.db.scalars(select(WorkOrder).where(WorkOrder.complaint_id == self.complaint.id))
        )


def with_answer(name: str, **changes: Any) -> dict[Any, Any]:
    return {**ANSWERS, name: {**ANSWERS[name], **changes}}


def test_approval_creates_exactly_one_work_order_and_old_jobs_cannot_approve(db: Session) -> None:
    case = Case(db)
    hazard = with_answer("ComplaintAgentOutput", hazard_indicators=["open manhole"])
    case.advance(hazard)
    first = case.open_task()
    assert case.status == "UNDER_REVIEW" and "possible_hazard" in first.reasons

    case.decide("approve")
    case.resume(first, hazard)
    second = case.open_task()
    assert second.reasons == ["urgent_hazard", "pilot_approval"]  # still urgent until assigned

    # The first decision's job runs again after a restart: it must not answer the new review.
    case.resume(first, hazard)
    case.advance(hazard)
    assert case.work_orders() == [] and case.open_task().id == second.id

    case.decide("approve")
    with pytest.raises(ConflictError):  # a second reviewer (EC-21)
        review.decide_review_task(
            db, review_id=second.id, actor=case.staff, decision="reject", reason="late"
        )
    case.resume(second)
    case.resume(second)
    assert case.status == "ASSIGNED" and len(case.work_orders()) == 1


def test_a_citizen_is_asked_once_and_the_reply_continues_the_run(db: Session, tmp_path) -> None:
    case = Case(db)
    vague = with_answer(
        "VerificationAgentOutput",
        is_complete=False,
        missing_details=["size"],
        citizen_question="How large is it?",
    )
    case.advance(vague)
    case.advance(vague)
    assert case.status == "NEEDS_INFO"

    review.submit_information_reply(
        db,
        case.settings,
        LocalFileStorage(tmp_path),
        complaint_id=case.complaint.id,
        citizen=case.citizen,
        reply_text="About one metre",
    )
    case.advance(vague)  # still vague: staff now, not a second question (C-02)
    assert case.status == "UNDER_REVIEW"
    assert "details_still_missing" in case.open_task().reasons


def test_an_unavailable_model_leaves_the_complaint_with_staff(db: Session) -> None:
    case = Case(db)
    down = {"ComplaintAgentOutput": LLMUnavailableError("down")}
    case.advance(down)
    task = case.open_task()
    assert task.reasons == ["agent_failure"]

    case.decide("approve")  # tries the failed step again rather than skipping it
    case.resume(task, down)
    assert case.open_task().reasons == ["agent_failure"] and case.status == "UNDER_REVIEW"

    case.decide(
        "assign_manually",
        department_id=_department_id(db),
        work_order_title="Repair",
        work_order_summary="Repair the pothole.",
    )
    assert case.status == "ASSIGNED" and len(case.work_orders()) == 1


def test_decisions_the_run_cannot_act_on_are_refused(db: Session) -> None:
    case = Case(db)
    review.open_review_task(db, complaint_id=case.complaint.id, reasons=["processing_failed"])
    for decision in ("approve", "decline_reopen"):
        with pytest.raises(ValidationFailedError):
            case.decide(decision, reason="x")
    assert case.status == "UNDER_REVIEW"


def test_a_suggested_duplicate_can_be_confirmed(db: Session) -> None:
    case = Case(db)
    primary = case.complaint
    case.advance()  # the first report is processed and waits for approval
    case.complaint = case.submit()
    case.advance(with_answer("VerificationAgentOutput", possible_duplicate_ids=[primary.id]))
    suggestion = db.scalars(select(DuplicateCandidate)).one()
    assert (suggestion.candidate_id, suggestion.decision) == (primary.id, "pending")

    case.decide("confirm_duplicate", primary_complaint_id=primary.id)
    db.refresh(suggestion)
    assert case.status == "DUPLICATE" and suggestion.decision == "confirmed"
    runs = select(WorkflowRun.status).where(WorkflowRun.complaint_id == case.complaint.id)
    assert db.scalars(runs).all() == ["cancelled"]


def _department_id(db: Session) -> int:
    return db.scalars(select(Department.id).where(Department.name.like("%Roads%"))).one()


def test_a_withdrawn_complaint_never_gets_a_work_order(db: Session) -> None:
    case = Case(db)
    case.advance()
    task = case.open_task()
    lifecycle.change_status(
        db, complaint_id=case.complaint.id, to_status="WITHDRAWN", actor=case.citizen
    )
    review.cancel_active_workflow_for_withdrawal(db, case.complaint.id, commit=True)

    case.resume(task)
    case.advance()
    assert case.status == "WITHDRAWN" and case.work_orders() == []
