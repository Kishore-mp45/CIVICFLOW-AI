"""Work orders, closing, rating, reopening, overrides and linked duplicates (Phase 10)."""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailedError,
)
from app.core.permissions import Scope
from app.db.models import Complaint, Department, ReviewTask, User, WorkOrder
from app.repositories import complaints as complaints_repo
from app.repositories.scope import ScopeContext
from app.services import feedback, lifecycle, review
from app.services import work_order as service
from app.support.files.storage import LocalFileStorage
from tests.conftest import make_user
from tests.integration.test_agents import no_policies  # noqa: F401  (autouse fixture)
from tests.integration.test_workflow import Case, with_answer

pytestmark = pytest.mark.integration


def context(user: User) -> ScopeContext:
    scope = {"citizen": Scope.OWN, "officer": Scope.DEPARTMENT}.get(user.role, Scope.ALL)
    return ScopeContext(scope=scope, user_id=user.id, department_id=user.department_id)


class Field(Case):
    """A complaint with two departments and one officer in each."""

    def __init__(self, db: Session) -> None:
        super().__init__(db)
        first, second = db.scalars(select(Department).order_by(Department.id).limit(2))
        self.department, self.other = first, second
        self.officer = make_user(db, "ravi@example.org", role="officer", department=first)
        self.outsider = make_user(db, "kala@example.org", role="officer", department=second)

    def to_review(self, complaint: Complaint | None = None) -> None:
        target = complaint or self.complaint
        lifecycle.change_status(
            self.db, complaint_id=target.id, to_status="UNDER_REVIEW", actor=None
        )

    def assign(self) -> WorkOrder:
        return service.manual_assign_complaint(
            self.db,
            complaint_id=self.complaint.id,
            department_id=self.department.id,
            title="Repair the road",
            summary="Fill the pothole.",
            actor=self.staff,
        )

    def start(self, work_order: WorkOrder) -> WorkOrder:
        return service.start_work_order(
            self.db, context(self.officer), work_order_id=work_order.id, actor=self.officer
        )

    def complete(self, work_order: WorkOrder, tmp_path: Path, note: str = "Filled.") -> WorkOrder:
        return service.complete_work_order(
            self.db,
            context(self.officer),
            self.settings,
            LocalFileStorage(tmp_path),
            work_order_id=work_order.id,
            actor=self.officer,
            resolution_note=note,
        )

    def close(self, actor: User) -> Complaint:
        return service.close_complaint(
            self.db, context(actor), complaint_id=self.complaint.id, actor=actor
        )

    def current_status(self) -> str:
        self.db.refresh(self.complaint)
        return self.complaint.status


def test_assigned_work_is_completed_closed_and_rated_once(db: Session, tmp_path: Path) -> None:
    case = Field(db)
    case.to_review()
    work_order = case.assign()

    with pytest.raises(NotFoundError):
        service.get_work_order_detail(db, context(case.outsider), work_order.id)
    with pytest.raises(NotFoundError):
        service.start_work_order(
            db, context(case.outsider), work_order_id=work_order.id, actor=case.outsider
        )
    with pytest.raises(ConflictError):  # not started yet
        case.complete(work_order, tmp_path)
    case.start(work_order)
    assert case.current_status() == "IN_PROGRESS"

    service.add_work_order_note(
        db,
        context(case.officer),
        work_order_id=work_order.id,
        actor=case.officer,
        body="Contractor rate dispute.",
    )
    seen = complaints_repo.timeline(db, context(case.citizen), case.complaint.id)
    assert seen is not None
    assert all("dispute" not in (event.message or "") for event in seen)

    with pytest.raises(ValidationFailedError):
        case.complete(work_order, tmp_path, note="  ")
    assert case.complete(work_order, tmp_path).status == "COMPLETED"
    assert case.current_status() == "RESOLVED"

    assert case.close(case.citizen).status == "CLOSED"

    def rate() -> None:
        feedback.submit_feedback(db, complaint_id=case.complaint.id, citizen=case.citizen, rating=5)

    rate()
    with pytest.raises(ConflictError):
        rate()


def test_returned_and_reopened_work_gets_new_orders_and_keeps_old(
    db: Session, tmp_path: Path
) -> None:
    case = Field(db)
    case.to_review()
    first = case.assign()
    with pytest.raises(ConflictError):  # one active work order at a time
        case.assign()
    service.return_work_order(
        db, context(case.officer), work_order_id=first.id, actor=case.officer, reason="Not ours."
    )
    assert case.current_status() == "UNDER_REVIEW"
    assert case.open_task().reasons == ["work_order_returned"]
    with pytest.raises(ConflictError):  # closing must not skip the review
        case.close(case.staff)
    assert case.current_status() == "UNDER_REVIEW"

    second = case.assign()
    case.start(second)
    case.complete(second, tmp_path)
    service.reopen_complaint(
        db,
        context(case.citizen),
        complaint_id=case.complaint.id,
        citizen=case.citizen,
        reason="Still broken.",
    )
    case.decide("decline_reopen", reason="Checked on site.")
    assert case.current_status() == "CLOSED"
    statuses = db.scalars(select(WorkOrder.status).order_by(WorkOrder.id)).all()
    assert statuses == ["CANCELLED", "COMPLETED"]


def test_staff_overrides_move_the_work_and_cannot_be_overwritten(db: Session) -> None:
    case = Field(db)
    case.advance()  # paused for approval

    def override(actor: User, priority: str, department_id: int | None = None) -> None:
        service.override_complaint_fields(
            db,
            complaint_id=case.complaint.id,
            actor=actor,
            priority_level=priority,
            department_id=department_id,
            reason="Site visit.",
        )

    with pytest.raises(ConflictError):
        override(case.staff, "critical")
    with pytest.raises(PermissionDeniedError):
        override(case.officer, "low")

    case.resume(case.decide("approve"))
    work_order = db.scalars(select(WorkOrder)).one()
    target = case.other if work_order.department_id != case.other.id else case.department
    override(case.staff, "critical", target.id)
    db.refresh(work_order)
    assert (work_order.priority_level, work_order.department_id) == ("critical", target.id)
    detail = service.get_work_order_detail(db, context(case.staff), work_order.id)
    assert detail["priority_assessment"]["override_level"] == "critical"
    assert detail["priority_assessment"]["level"] != "critical"  # the calculated value is kept
    assert detail["available_departments"]


@pytest.mark.parametrize("end", ["rejected", "withdrawn"])
def test_duplicates_return_to_staff_when_their_primary_is_closed(db: Session, end: str) -> None:
    case = Field(db)
    child = case.submit()
    case.to_review(child)
    child.primary_complaint_id = case.complaint.id
    lifecycle.change_status(db, complaint_id=child.id, to_status="DUPLICATE", actor=case.staff)

    case.advance()
    if end == "rejected":
        case.decide("reject", reason="Private land.")
    else:
        lifecycle.change_status(
            db,
            complaint_id=case.complaint.id,
            to_status="WITHDRAWN",
            actor=case.citizen,
            commit=False,
        )
        review.cancel_active_workflow_for_withdrawal(db, case.complaint.id)
        service.handle_duplicate_cascade(db, primary_complaint_id=case.complaint.id)

    row = db.execute(
        select(Complaint.status, Complaint.primary_complaint_id).where(Complaint.id == child.id)
    ).one()
    assert tuple(row) == ("UNDER_REVIEW", None)
    task = db.scalars(select(ReviewTask).where(ReviewTask.complaint_id == child.id)).one()
    assert task.reasons == ["primary_complaint_closed"]


def test_unknown_factors_go_to_site_inspection_and_rescore(db: Session) -> None:
    high = {"rating": "high", "reason": "Stated."}
    answers = with_answer(
        "PrioritizationLLMOutput",
        factor_ratings={"severity": high, "safety_risk": high, "location_sensitivity": high},
    )
    case = Field(db)
    case.advance(answers)
    task = case.open_task()
    assert "missing_factor" in task.reasons
    with pytest.raises(ValidationFailedError):  # staff must deal with the unknowns
        case.decide("approve")
    case.decide("edit", edits={"site_inspection": True})
    case.resume(task, answers)
    approval = case.open_task()
    case.decide("approve")
    case.resume(approval, answers)

    [work_order] = case.work_orders()
    department = db.get(Department, work_order.department_id)
    worker = make_user(db, "site@example.org", role="officer", department=department)
    provisional = work_order.priority_level

    def inspect(values: dict[str, str]) -> WorkOrder:
        return service.record_site_inspection(
            db, context(worker), work_order_id=work_order.id, actor=worker, ratings=values
        )

    with pytest.raises(ValidationFailedError):  # a known factor cannot be changed here
        inspect({"severity": "none"})
    assert inspect({"duration": "none", "people_affected": "none"}).priority_level != provisional
    with pytest.raises(ConflictError):
        inspect({"duration": "high"})
