"""Load fictional sample data plus synthetic end-to-end demo records. Refuses in production.

Run from the backend folder:
  uv run python scripts/seed_demo_data.py --dev-password "dev-password-123"
"""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import (
    AdministrativeArea,
    AgentRun,
    Category,
    Complaint,
    ComplaintEvent,
    Department,
    DuplicateCandidate,
    Feedback,
    InformationRequest,
    PriorityAssessment,
    ReviewTask,
    User,
    WorkflowRun,
    WorkOrder,
    WorkOrderNote,
)
from app.db.session import get_engine
from app.services import audit, configuration, sample_data
from app.services import notification as notification_service
from app.services.sample_data import SAMPLE_PREFIX, SampleDataRefusedError, SeedReport

DEMO_REF_PREFIX = "CF-DEMO-"


@dataclass(frozen=True)
class _DemoSpec:
    reference: str
    status: str
    category_name: str
    suggested_category_name: str | None
    ward_name: str
    lon: float
    lat: float
    address_text: str
    description: str
    priority_level: str | None
    priority_score: Decimal | None
    days_ago: int
    hours_offset: int = 0


@dataclass(frozen=True)
class _ReviewSpec:
    dedupe_key: str
    complaint: Complaint
    run: WorkflowRun | None
    step: str
    reasons: list[str]
    detail: str
    status: str
    decision: str | None = None
    decision_reason: str | None = None
    edits: dict[str, Any] | None = None
    reviewer: User | None = None
    decided_at: datetime | None = None


@dataclass(frozen=True)
class _WorkOrderSpec:
    reference: str
    complaint: Complaint
    run: WorkflowRun
    department: Department
    status: str
    title: str
    summary: str
    actions: list[str]
    priority_level: str
    created_offset_h: int
    officer: User
    started_offset_h: int | None = None
    completed_offset_h: int | None = None
    resolution_note: str | None = None
    return_reason: str | None = None


_DEMO_COMPLAINTS: tuple[_DemoSpec, ...] = (
    _DemoSpec(
        reference="CF-DEMO-001",
        status="SUBMITTED",
        category_name="Other",
        suggested_category_name="Pothole",
        ward_name=f"{SAMPLE_PREFIX}Ward N1",
        lon=78.042,
        lat=20.145,
        address_text="14 Market Road, Ward N1",
        description="Deep pothole near bus stop causing cyclists to swerve into traffic.",
        priority_level=None,
        priority_score=None,
        days_ago=0,
        hours_offset=2,
    ),
    _DemoSpec(
        reference="CF-DEMO-002",
        status="PROCESSING",
        category_name="Garbage",
        suggested_category_name="Garbage",
        ward_name=f"{SAMPLE_PREFIX}Ward N2",
        lon=78.148,
        lat=20.162,
        address_text="East Park Lane, Ward N2",
        description="Overflowing community waste bin has not been collected for three days.",
        priority_level="medium",
        priority_score=Decimal("42.50"),
        days_ago=1,
        hours_offset=4,
    ),
    _DemoSpec(
        reference="CF-DEMO-003",
        status="NEEDS_INFO",
        category_name="Streetlight",
        suggested_category_name="Streetlight",
        ward_name=f"{SAMPLE_PREFIX}Ward S1",
        lon=78.055,
        lat=20.052,
        address_text="Near South Crossing, Ward S1",
        description="Streetlights are dark on the lane behind the clinic.",
        priority_level="medium",
        priority_score=Decimal("38.00"),
        days_ago=2,
        hours_offset=5,
    ),
    _DemoSpec(
        reference="CF-DEMO-004",
        status="UNDER_REVIEW",
        category_name="Water leakage",
        suggested_category_name="Water leakage",
        ward_name=f"{SAMPLE_PREFIX}Ward N1",
        lon=78.065,
        lat=20.175,
        address_text="22 Substation Avenue, Ward N1",
        description=(
            "Burst water main flooding the sidewalk next to exposed electrical transformer box."
        ),
        priority_level="critical",
        priority_score=Decimal("88.00"),
        days_ago=1,
        hours_offset=8,
    ),
    _DemoSpec(
        reference="CF-DEMO-005",
        status="ASSIGNED",
        category_name="Pothole",
        suggested_category_name="Pothole",
        ward_name=f"{SAMPLE_PREFIX}Ward N1",
        lon=78.050,
        lat=20.150,
        address_text="101 School Gate Road, Ward N1",
        description="Large crater across the pedestrian crossing outside primary school.",
        priority_level="high",
        priority_score=Decimal("71.00"),
        days_ago=3,
        hours_offset=6,
    ),
    _DemoSpec(
        reference="CF-DEMO-006",
        status="IN_PROGRESS",
        category_name="Water leakage",
        suggested_category_name="Water leakage",
        ward_name=f"{SAMPLE_PREFIX}Ward S2",
        lon=78.142,
        lat=20.064,
        address_text="88 Canal Bank Road, Ward S2",
        description="Continuous clean water leak from roadside valve since Monday morning.",
        priority_level="high",
        priority_score=Decimal("64.50"),
        days_ago=4,
        hours_offset=3,
    ),
    _DemoSpec(
        reference="CF-DEMO-007",
        status="RESOLVED",
        category_name="Pothole",
        suggested_category_name="Pothole",
        ward_name=f"{SAMPLE_PREFIX}Ward N2",
        lon=78.160,
        lat=20.140,
        address_text="55 Station Approach, Ward N2",
        description="Asphalt sunken around manhole cover creating trip hazard.",
        priority_level="high",
        priority_score=Decimal("61.00"),
        days_ago=5,
        hours_offset=2,
    ),
    _DemoSpec(
        reference="CF-DEMO-008",
        status="CLOSED",
        category_name="Water leakage",
        suggested_category_name="Water leakage",
        ward_name=f"{SAMPLE_PREFIX}Ward S1",
        lon=78.038,
        lat=20.041,
        address_text="9 Riverview Street, Ward S1",
        description="Leaking municipal standpipe wasting water onto paved walkway.",
        priority_level="medium",
        priority_score=Decimal("44.00"),
        days_ago=6,
        hours_offset=1,
    ),
    _DemoSpec(
        reference="CF-DEMO-009",
        status="DUPLICATE",
        category_name="Pothole",
        suggested_category_name="Pothole",
        ward_name=f"{SAMPLE_PREFIX}Ward N1",
        lon=78.0504,
        lat=20.1503,
        address_text="103 School Gate Road, Ward N1",
        description="Duplicate report of the wide pothole right in front of the school gate.",
        priority_level="high",
        priority_score=Decimal("71.00"),
        days_ago=2,
        hours_offset=9,
    ),
    _DemoSpec(
        reference="CF-DEMO-010",
        status="UNDER_REVIEW",
        category_name="Drainage",
        suggested_category_name="Drainage",
        ward_name=f"{SAMPLE_PREFIX}Ward S2",
        lon=78.155,
        lat=20.055,
        address_text="12 Lowland Culvert, Ward S2",
        description="Blocked storm drain causing stagnant water; work order was returned.",
        priority_level="medium",
        priority_score=Decimal("48.00"),
        days_ago=3,
        hours_offset=10,
    ),
)


def _demo_factors(level: str) -> dict[str, object]:
    rating_map = {
        "critical": ("high", 1.0),
        "high": ("high", 0.85),
        "medium": ("medium", 0.66),
        "low": ("low", 0.33),
    }
    rating, value = rating_map.get(level, ("medium", 0.5))
    return {
        "severity": {
            "weight": 3,
            "rating": rating,
            "value": value,
            "reason": "Synthetic demo severity assessment.",
        },
        "safety_risk": {
            "weight": 3,
            "rating": rating,
            "value": value,
            "reason": "Synthetic demo public safety assessment.",
        },
        "report_count": {
            "weight": 1,
            "rating": "low",
            "value": 0.33,
            "reason": "Single initial report at triage time.",
        },
        "sensitive_place_nearby": {
            "weight": 2,
            "rating": "medium" if level in ("high", "critical") else "none",
            "value": 0.66 if level in ("high", "critical") else 0.0,
            "reason": "Proximity to school/clinic corridor.",
        },
    }


def _demo_uuid(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"civicflow-demo-{name}")


def seed_demo(
    session: Session,
    settings: Settings,
    *,
    dev_password: str | None = None,
) -> SeedReport:
    """Seed base sample data and idempotent synthetic demo complaints and workflows."""
    report = sample_data.seed(session, settings, dev_password=dev_password)

    users_by_email = {u.email: u for u in session.scalars(select(User)).all()}
    citizen = users_by_email["sample.citizen@example.com"]
    staff = users_by_email["sample.staff@example.com"]
    admin = users_by_email["sample.admin@example.com"]
    roads_officer = users_by_email["sample.officer.roads@example.com"]
    water_officer = users_by_email["sample.officer.water@example.com"]

    categories = {c.name: c for c in session.scalars(select(Category)).all()}
    departments = {
        d.name.removeprefix(SAMPLE_PREFIX): d for d in session.scalars(select(Department)).all()
    }
    areas = {a.name: a for a in session.scalars(select(AdministrativeArea)).all()}
    scoring_cfg = configuration.get_active(session, "scoring")
    if scoring_cfg is None:
        raise RuntimeError("Active scoring configuration missing after sample_data.seed().")

    now = datetime.now(UTC)
    complaints_by_ref: dict[str, Complaint] = {}
    newly_created_refs: set[str] = set()

    for spec in _DEMO_COMPLAINTS:
        existing = session.scalars(
            select(Complaint).where(Complaint.reference == spec.reference)
        ).first()
        if existing is not None:
            complaints_by_ref[spec.reference] = existing
            continue

        created_at = now - timedelta(days=spec.days_ago, hours=spec.hours_offset)
        complaint = Complaint(
            reference=spec.reference,
            citizen_id=citizen.id,
            status=spec.status,
            description=spec.description,
            suggested_category_id=(
                categories[spec.suggested_category_name].id
                if spec.suggested_category_name in categories
                else None
            ),
            category_id=(
                categories[spec.category_name].id if spec.category_name in categories else None
            ),
            location=WKTElement(f"POINT({spec.lon} {spec.lat})", srid=4326),
            location_source="map_pin",
            address_text=spec.address_text,
            area_id=areas[spec.ward_name].id if spec.ward_name in areas else None,
            priority_level=spec.priority_level,
            priority_score=spec.priority_score,
            idempotency_key=f"demo-idem-{spec.reference}",
            created_at=created_at,
            updated_at=created_at + timedelta(hours=1),
        )
        session.add(complaint)
        session.flush()
        complaints_by_ref[spec.reference] = complaint
        newly_created_refs.add(spec.reference)
        report.count("demo_complaints")

        session.add(
            ComplaintEvent(
                complaint_id=complaint.id,
                event_type="created",
                to_status="SUBMITTED",
                actor_id=citizen.id,
                message=f"Your complaint was received. Its reference is {complaint.reference}.",
                visibility="public",
                created_at=created_at,
            )
        )
        audit.record(
            session,
            action="complaint.create",
            entity_type="complaint",
            entity_id=complaint.id,
            actor=citizen,
            after={"status": "SUBMITTED", "reference": complaint.reference},
            reason="SAMPLE demo data",
        )

    dup_complaint = complaints_by_ref["CF-DEMO-009"]
    primary_complaint = complaints_by_ref["CF-DEMO-005"]
    if dup_complaint.primary_complaint_id is None:
        dup_complaint.primary_complaint_id = primary_complaint.id
        session.flush()

    existing_dup_cand = session.scalars(
        select(DuplicateCandidate).where(
            DuplicateCandidate.complaint_id == dup_complaint.id,
            DuplicateCandidate.candidate_id == primary_complaint.id,
        )
    ).first()
    if existing_dup_cand is None:
        session.add(
            DuplicateCandidate(
                complaint_id=dup_complaint.id,
                candidate_id=primary_complaint.id,
                distance_m=Decimal("18.40"),
                candidate_is_open=True,
                comparison="Same pothole outside School Gate Road within 20 m.",
                decision="confirmed",
                decided_by=staff.id,
                decided_at=dup_complaint.created_at + timedelta(hours=2),
            )
        )
        report.count("demo_duplicate_candidates")

    runs_by_ref: dict[str, WorkflowRun] = {}
    run_specs: list[tuple[str, str, str | None]] = [
        ("CF-DEMO-002", "running", "prioritization"),
        ("CF-DEMO-003", "waiting", "information_request"),
        ("CF-DEMO-004", "waiting", "review"),
        ("CF-DEMO-005", "completed", None),
        ("CF-DEMO-006", "completed", None),
        ("CF-DEMO-007", "completed", None),
        ("CF-DEMO-008", "completed", None),
        ("CF-DEMO-009", "completed", None),
        ("CF-DEMO-010", "completed", None),
    ]
    for ref, run_status, step in run_specs:
        comp = complaints_by_ref[ref]
        thread_uuid = _demo_uuid(ref)
        run = session.scalars(
            select(WorkflowRun).where(WorkflowRun.thread_id == thread_uuid)
        ).first()
        if run is None:
            run_created = comp.created_at + timedelta(minutes=5)
            run = WorkflowRun(
                complaint_id=comp.id,
                thread_id=thread_uuid,
                graph_version="v1",
                status=run_status,
                current_step=step,
                finished_at=(
                    run_created + timedelta(minutes=15)
                    if run_status in ("completed", "failed", "cancelled")
                    else None
                ),
                created_at=run_created,
            )
            session.add(run)
            session.flush()
            report.count("demo_workflow_runs")

            for agent_name in ("complaint", "verification", "prioritization", "department"):
                session.add(
                    AgentRun(
                        workflow_run_id=run.id,
                        agent=agent_name,
                        attempt=1,
                        model="demo-synthetic-model",
                        prompt_version="v1",
                        duration_ms=420,
                        outcome="ok",
                        input_tokens=310,
                        output_tokens=115,
                        output={"summary": f"Demo {agent_name} result for {ref}"},
                        created_at=run_created + timedelta(seconds=10),
                    )
                )
            if run_status == "completed":
                session.add(
                    AgentRun(
                        workflow_run_id=run.id,
                        agent="resolution",
                        attempt=1,
                        model="demo-synthetic-model",
                        prompt_version="v1",
                        duration_ms=510,
                        outcome="ok",
                        input_tokens=380,
                        output_tokens=140,
                        output={"summary": f"Demo resolution draft for {ref}"},
                        created_at=run_created + timedelta(seconds=20),
                    )
                )
        runs_by_ref[ref] = run

        if comp.priority_level and comp.priority_score is not None:
            existing_pa = session.scalars(
                select(PriorityAssessment).where(PriorityAssessment.complaint_id == comp.id)
            ).first()
            if existing_pa is None:
                is_overridden = ref == "CF-DEMO-005"
                session.add(
                    PriorityAssessment(
                        complaint_id=comp.id,
                        workflow_run_id=run.id,
                        config_version_id=scoring_cfg.id,
                        factors=_demo_factors(comp.priority_level),
                        score=comp.priority_score,
                        level="medium" if is_overridden else comp.priority_level,
                        is_current=True,
                        override_level=comp.priority_level if is_overridden else None,
                        override_reason=(
                            "Directly adjacent to school crossing." if is_overridden else None
                        ),
                        overridden_by=staff.id if is_overridden else None,
                        overridden_at=(
                            comp.created_at + timedelta(hours=1) if is_overridden else None
                        ),
                        created_at=comp.created_at + timedelta(minutes=10),
                    )
                )
                report.count("demo_priority_assessments")

    info_comp = complaints_by_ref["CF-DEMO-003"]
    info_dedupe = "demo-info-CF-DEMO-003"
    if (
        session.scalars(
            select(InformationRequest).where(InformationRequest.dedupe_key == info_dedupe)
        ).first()
        is None
    ):
        session.add(
            InformationRequest(
                complaint_id=info_comp.id,
                question="Could you share the nearest streetlight pole number or landmark?",
                requested_by=None,
                status="open",
                deadline_at=now + timedelta(days=5),
                dedupe_key=info_dedupe,
                created_at=info_comp.created_at + timedelta(minutes=15),
            )
        )
        report.count("demo_information_requests")

    review_specs: tuple[_ReviewSpec, ...] = (
        _ReviewSpec(
            dedupe_key="demo-review-CF-DEMO-004-hazard",
            complaint=complaints_by_ref["CF-DEMO-004"],
            run=runs_by_ref["CF-DEMO-004"],
            step="verification",
            reasons=["possible_hazard", "low_confidence"],
            detail=(
                "Water main leak is next to an energized electrical transformer; immediate triage."
            ),
            status="open",
        ),
        _ReviewSpec(
            dedupe_key="demo-review-CF-DEMO-010-returned",
            complaint=complaints_by_ref["CF-DEMO-010"],
            run=None,
            step="work_order_returned",
            reasons=["work_order_returned"],
            detail="Officer reported culvert blockage requires Drainage instead of Roads.",
            status="open",
        ),
        _ReviewSpec(
            dedupe_key="demo-review-CF-DEMO-005-edit",
            complaint=complaints_by_ref["CF-DEMO-005"],
            run=runs_by_ref["CF-DEMO-005"],
            step="department",
            reasons=["pilot_review_all"],
            detail="Staff confirmed Roads and Potholes assignment and updated priority.",
            status="decided",
            decision="edit",
            decision_reason="School crossing requires Roads crew dispatch.",
            edits={"department_id": departments["Roads and Potholes"].id},
            reviewer=staff,
            decided_at=complaints_by_ref["CF-DEMO-005"].created_at + timedelta(hours=1),
        ),
    )
    for rspec in review_specs:
        if (
            session.scalars(
                select(ReviewTask).where(ReviewTask.dedupe_key == rspec.dedupe_key)
            ).first()
            is None
        ):
            session.add(
                ReviewTask(
                    complaint_id=rspec.complaint.id,
                    workflow_run_id=rspec.run.id if rspec.run else None,
                    step=rspec.step,
                    reasons=rspec.reasons,
                    detail=rspec.detail,
                    status=rspec.status,
                    decision=rspec.decision,
                    decision_reason=rspec.decision_reason,
                    edits=rspec.edits,
                    reviewer_id=rspec.reviewer.id if rspec.reviewer else None,
                    decided_at=rspec.decided_at,
                    dedupe_key=rspec.dedupe_key,
                    created_at=rspec.complaint.created_at + timedelta(minutes=20),
                )
            )
            report.count("demo_review_tasks")

    wo_specs: tuple[_WorkOrderSpec, ...] = (
        _WorkOrderSpec(
            reference="WO-DEMO-001",
            complaint=complaints_by_ref["CF-DEMO-005"],
            run=runs_by_ref["CF-DEMO-005"],
            department=departments["Roads and Potholes"],
            status="OPEN",
            title="Repair school gate pothole",
            summary="Mill damaged asphalt and patch 1.5m x 1.0m pothole on School Gate Road.",
            actions=[
                "Place safety cones and pedestrian detour signage",
                "Compact base aggregate and lay hot-mix asphalt patch",
            ],
            priority_level="high",
            created_offset_h=2,
            officer=roads_officer,
        ),
        _WorkOrderSpec(
            reference="WO-DEMO-002",
            complaint=complaints_by_ref["CF-DEMO-006"],
            run=runs_by_ref["CF-DEMO-006"],
            department=departments["Water Supply"],
            status="IN_PROGRESS",
            title="Seal leaking roadside water valve",
            summary="Inspect packing gland and replace damaged gasket on Canal Bank valve.",
            actions=[
                "Isolate feeder branch pressure",
                "Replace worn valve packing and test for zero seepage",
            ],
            priority_level="high",
            created_offset_h=3,
            started_offset_h=10,
            officer=water_officer,
        ),
        _WorkOrderSpec(
            reference="WO-DEMO-003",
            complaint=complaints_by_ref["CF-DEMO-007"],
            run=runs_by_ref["CF-DEMO-007"],
            department=departments["Roads and Potholes"],
            status="COMPLETED",
            title="Re-level asphalt around Station Approach manhole",
            summary="Raise sunken apron around manhole frame and resurface perimeter.",
            actions=[
                "Reset manhole collar ring",
                "Apply cold-patch asphalt and compact flush with grade",
            ],
            priority_level="high",
            created_offset_h=2,
            started_offset_h=6,
            completed_offset_h=18,
            resolution_note="Resurfaced apron around manhole and cleared loose gravel.",
            officer=roads_officer,
        ),
        _WorkOrderSpec(
            reference="WO-DEMO-004",
            complaint=complaints_by_ref["CF-DEMO-008"],
            run=runs_by_ref["CF-DEMO-008"],
            department=departments["Water Supply"],
            status="COMPLETED",
            title="Repair Riverview Street standpipe tap",
            summary="Replace broken brass tap spindle and stop continuous runoff.",
            actions=[
                "Shut off standpipe isolation valve",
                "Install heavy-duty self-closing tap assembly",
            ],
            priority_level="medium",
            created_offset_h=1,
            started_offset_h=4,
            completed_offset_h=14,
            resolution_note="Installed new self-closing tap and verified zero leaks.",
            officer=water_officer,
        ),
        _WorkOrderSpec(
            reference="WO-DEMO-005",
            complaint=complaints_by_ref["CF-DEMO-010"],
            run=runs_by_ref["CF-DEMO-010"],
            department=departments["Roads and Potholes"],
            status="CANCELLED",
            title="Clear blocked culvert on Lowland Road",
            summary="Initial routing sent culvert flooding job to Roads.",
            actions=["Inspect storm culvert inlet and clear debris"],
            priority_level="medium",
            created_offset_h=2,
            return_reason="Storm culvert blockage falls under Drainage department.",
            officer=roads_officer,
        ),
    )

    for wspec in wo_specs:
        if (
            session.scalars(select(WorkOrder).where(WorkOrder.reference == wspec.reference)).first()
            is not None
        ):
            continue

        wo_created = wspec.complaint.created_at + timedelta(hours=wspec.created_offset_h)
        wo_started = (
            wspec.complaint.created_at + timedelta(hours=wspec.started_offset_h)
            if wspec.started_offset_h is not None
            else None
        )
        wo_completed = (
            wspec.complaint.created_at + timedelta(hours=wspec.completed_offset_h)
            if wspec.completed_offset_h is not None
            else None
        )

        wo = WorkOrder(
            reference=wspec.reference,
            complaint_id=wspec.complaint.id,
            workflow_run_id=wspec.run.id,
            department_id=wspec.department.id,
            status=wspec.status,
            title=wspec.title,
            summary=wspec.summary,
            recommended_actions=wspec.actions,
            priority_level=wspec.priority_level,
            resolution_note=wspec.resolution_note,
            return_reason=wspec.return_reason,
            started_at=wo_started,
            completed_at=wo_completed,
            created_at=wo_created,
            updated_at=wo_completed or wo_started or wo_created,
        )
        session.add(wo)
        session.flush()
        report.count("demo_work_orders")

        session.add(
            WorkOrderNote(
                work_order_id=wo.id,
                author_id=wspec.officer.id,
                body=f"Field crew log initialized for {wspec.reference}.",
                visibility="internal",
                created_at=wo_created + timedelta(minutes=30),
            )
        )
        audit.record(
            session,
            action="work_order.create",
            entity_type="work_order",
            entity_id=wo.id,
            actor=staff,
            after={
                "reference": wo.reference,
                "complaint_id": wspec.complaint.id,
                "department_id": wspec.department.id,
                "status": wo.status,
            },
            reason="SAMPLE demo data",
        )
        if wo.status == "COMPLETED":
            audit.record(
                session,
                action="work_order.complete",
                entity_type="work_order",
                entity_id=wo.id,
                actor=wspec.officer,
                after={"complaint_id": wspec.complaint.id, "status": "COMPLETED"},
                reason=wo.resolution_note,
            )
        elif wo.status == "CANCELLED" and wo.return_reason:
            audit.record(
                session,
                action="work_order.return",
                entity_type="work_order",
                entity_id=wo.id,
                actor=wspec.officer,
                after={"complaint_id": wspec.complaint.id, "status": "CANCELLED"},
                reason=wo.return_reason,
            )

    closed_comp = complaints_by_ref["CF-DEMO-008"]
    if (
        session.scalars(select(Feedback).where(Feedback.complaint_id == closed_comp.id)).first()
        is None
    ):
        session.add(
            Feedback(
                complaint_id=closed_comp.id,
                citizen_id=citizen.id,
                rating=5,
                comment="Leak was fixed quickly and the walkway is dry again.",
                created_at=closed_comp.created_at + timedelta(hours=20),
            )
        )
        audit.record(
            session,
            action="complaint.close",
            entity_type="complaint",
            entity_id=closed_comp.id,
            actor=citizen,
            before={"status": "RESOLVED"},
            after={"status": "CLOSED"},
            reason="SAMPLE demo data",
        )
        report.count("demo_feedback")

    if "CF-DEMO-005" in newly_created_refs:
        audit.record(
            session,
            action="complaint.override",
            entity_type="complaint",
            entity_id=complaints_by_ref["CF-DEMO-005"].id,
            actor=staff,
            before={"priority_level": "medium"},
            after={"priority_level": "high", "complaint_id": complaints_by_ref["CF-DEMO-005"].id},
            reason="Directly adjacent to school crossing.",
        )

    notif_specs: list[tuple[User, Complaint | None, str, str, str, bool]] = [
        (
            citizen,
            complaints_by_ref["CF-DEMO-003"],
            "information_requested",
            "More details needed for CF-DEMO-003: please share the streetlight pole number.",
            "demo-notif-citizen-003-info",
            False,
        ),
        (
            citizen,
            complaints_by_ref["CF-DEMO-007"],
            "complaint_resolved",
            "Work on CF-DEMO-007 is finished. Please confirm whether the issue is resolved.",
            "demo-notif-citizen-007-resolved",
            False,
        ),
        (
            citizen,
            complaints_by_ref["CF-DEMO-008"],
            "complaint_closed",
            "Complaint CF-DEMO-008 has been closed. Thank you for your feedback.",
            "demo-notif-citizen-008-closed",
            True,
        ),
        (
            staff,
            complaints_by_ref["CF-DEMO-004"],
            "review_required",
            "Hazard review needed for CF-DEMO-004 (burst water main near transformer).",
            "demo-notif-staff-004-hazard",
            False,
        ),
        (
            staff,
            complaints_by_ref["CF-DEMO-010"],
            "work_order_returned",
            "Work order WO-DEMO-005 for CF-DEMO-010 was returned by Roads and Potholes.",
            "demo-notif-staff-010-returned",
            False,
        ),
        (
            roads_officer,
            complaints_by_ref["CF-DEMO-005"],
            "work_order_assigned",
            "New high-priority work order WO-DEMO-001 assigned for CF-DEMO-005.",
            "demo-notif-roads-005-assigned",
            False,
        ),
        (
            water_officer,
            complaints_by_ref["CF-DEMO-006"],
            "work_order_assigned",
            "Work order WO-DEMO-002 for CF-DEMO-006 is in progress.",
            "demo-notif-water-006-assigned",
            True,
        ),
        (
            admin,
            complaints_by_ref["CF-DEMO-004"],
            "review_required",
            "High-priority hazard complaint CF-DEMO-004 is awaiting staff review.",
            "demo-notif-admin-004-hazard",
            False,
        ),
    ]
    for recipient, comp_ref, event_type, message, dedupe_key, mark_read in notif_specs:
        created = notification_service.create_notification(
            session,
            user_id=recipient.id,
            complaint_id=comp_ref.id if comp_ref else None,
            event_type=event_type,
            message=message,
            dedupe_key=dedupe_key,
        )
        if created is not None:
            if mark_read:
                created.read_at = now - timedelta(hours=1)
            report.count("demo_notifications")

    session.commit()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Load sample data plus synthetic end-to-end demo data."
    )
    parser.add_argument(
        "--dev-password",
        help="Give every sample user this password (development only, min 8 chars)",
    )
    args = parser.parse_args()
    if args.dev_password is not None and len(args.dev_password) < 8:
        print("The password must be at least 8 characters.", file=sys.stderr)
        return 1

    settings = get_settings()
    try:
        with Session(get_engine()) as session:
            report = seed_demo(session, settings, dev_password=args.dev_password)
    except SampleDataRefusedError as error:
        print(f"Nothing was loaded: {error}", file=sys.stderr)
        return 1

    added = ", ".join(f"{count} {name}" for name, count in report.created.items()) or "nothing new"
    print(f"Demo data loaded: {added}.")
    for email, (code, expires) in report.reset_codes.items():
        print(f"  {email}: code {code} (valid until {expires:%Y-%m-%d %H:%M} UTC)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
