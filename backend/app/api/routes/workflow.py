"""Read-only routes for the 5-agent workflow: the list of runs, and the trace of one complaint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Access, DbSession, require_permission
from app.core.errors import NotFoundError
from app.core.permissions import Permission
from app.db.models import (
    AgentRun,
    Category,
    Complaint,
    PriorityAssessment,
    ReviewTask,
    WorkflowRun,
)
from app.repositories import complaints as complaints_repo
from app.schemas.workflow import (
    AgentNameLiteral,
    AgentStageOut,
    ComplaintPipelineTraceOut,
    StageStatusLiteral,
    WorkflowRunSummaryOut,
)

router = APIRouter(prefix="/workflow", tags=["workflow"])

ViewAI = Annotated[Access, Depends(require_permission(Permission.VIEW_AI_OUTPUT))]

_PIPELINE_STAGE_SPECS: tuple[tuple[AgentNameLiteral, int, str, str], ...] = (
    (
        "complaint",
        1,
        "1. Complaint Agent",
        "Classifies category, extracts key facts, and flags safety hazards.",
    ),
    (
        "verification",
        2,
        "2. Verification Agent",
        "Validates completeness, GIS jurisdiction, and nearby duplicates.",
    ),
    (
        "prioritization",
        3,
        "3. Prioritization Agent",
        "Rates how serious it is. Fixed rules turn the ratings into a score.",
    ),
    (
        "department",
        4,
        "4. Department Agent",
        "Routes to the responsible municipal department with policy RAG.",
    ),
    (
        "resolution",
        5,
        "5. Resolution Agent",
        "Generates the work order draft and AI-suggested field actions.",
    ),
)


def _resolve_stage_status(
    *,
    agent: AgentNameLiteral,
    latest_agent_run: AgentRun | None,
    workflow_run: WorkflowRun | None,
) -> StageStatusLiteral:
    if latest_agent_run is not None:
        if latest_agent_run.outcome == "ok":
            return "completed"
        return "failed"
    if workflow_run is not None:
        if workflow_run.current_step == agent and workflow_run.status == "running":
            return "running"
        if workflow_run.status == "waiting":
            return "waiting"
    return "pending"


def _build_pipeline_trace(db: Session, complaint: Complaint) -> ComplaintPipelineTraceOut:
    latest_run = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.complaint_id == complaint.id)
        .order_by(WorkflowRun.created_at.desc(), WorkflowRun.id.desc())
        .limit(1)
    ).first()

    latest_by_agent: dict[str, AgentRun] = {}
    if latest_run is not None:
        agent_runs = list(
            db.scalars(
                select(AgentRun)
                .where(AgentRun.workflow_run_id == latest_run.id)
                # By id, not attempt: an agent runs again after a citizen reply or a staff edit,
                # and the count of attempts then starts from one.
                .order_by(AgentRun.id.asc())
            )
        )
        for item in agent_runs:
            latest_by_agent[item.agent] = item

    stages: list[AgentStageOut] = []
    for agent_name, step_number, title, description in _PIPELINE_STAGE_SPECS:
        agent_run = latest_by_agent.get(agent_name)
        status = _resolve_stage_status(
            agent=agent_name,
            latest_agent_run=agent_run,
            workflow_run=latest_run,
        )
        stages.append(
            AgentStageOut(
                agent=agent_name,
                step_number=step_number,
                title=title,
                description=description,
                status=status,
                attempt=agent_run.attempt if agent_run is not None else None,
                model=agent_run.model if agent_run is not None else None,
                prompt_version=agent_run.prompt_version if agent_run is not None else None,
                duration_ms=agent_run.duration_ms if agent_run is not None else None,
                input_tokens=agent_run.input_tokens if agent_run is not None else None,
                output_tokens=agent_run.output_tokens if agent_run is not None else None,
                output=dict(agent_run.output)
                if agent_run is not None and agent_run.output is not None
                else None,
                error=agent_run.error if agent_run is not None else None,
                activity=agent_run.activity if agent_run is not None else None,
                created_at=agent_run.created_at if agent_run is not None else None,
            )
        )

    assessment: PriorityAssessment | None = None
    if latest_run is not None:
        assessment = db.scalars(
            select(PriorityAssessment)
            .where(PriorityAssessment.workflow_run_id == latest_run.id)
            .order_by(PriorityAssessment.id.desc())
            .limit(1)
        ).first()
    if assessment is None:
        assessment = db.scalars(
            select(PriorityAssessment)
            .where(
                PriorityAssessment.complaint_id == complaint.id,
                PriorityAssessment.is_current.is_(True),
            )
            .order_by(PriorityAssessment.id.desc())
            .limit(1)
        ).first()

    priority_score: float | None = None
    if complaint.priority_score is not None:
        priority_score = float(complaint.priority_score)
    elif assessment is not None:
        priority_score = float(assessment.score)

    priority_level = complaint.priority_level
    if priority_level is None and assessment is not None:
        priority_level = assessment.override_level or assessment.level

    review_task: ReviewTask | None = None
    if latest_run is not None:
        review_task = db.scalars(
            select(ReviewTask)
            .where(ReviewTask.workflow_run_id == latest_run.id)
            .order_by(ReviewTask.id.desc())
            .limit(1)
        ).first()
    if review_task is None:
        review_task = db.scalars(
            select(ReviewTask)
            .where(ReviewTask.complaint_id == complaint.id)
            .order_by(ReviewTask.id.desc())
            .limit(1)
        ).first()

    review_reasons = [str(reason) for reason in (review_task.reasons or [])] if review_task else []

    return ComplaintPipelineTraceOut(
        complaint_id=complaint.id,
        complaint_reference=complaint.reference,
        complaint_status=complaint.status,
        description=complaint.description,
        workflow_run_id=latest_run.id if latest_run is not None else None,
        thread_id=str(latest_run.thread_id) if latest_run is not None else None,
        run_status=latest_run.status if latest_run is not None else None,
        current_step=latest_run.current_step if latest_run is not None else None,
        graph_version=latest_run.graph_version if latest_run is not None else None,
        stages=stages,
        priority_score=priority_score,
        priority_level=priority_level,
        review_reasons=review_reasons,
    )


@router.get("/runs", response_model=list[WorkflowRunSummaryOut])
def list_workflow_runs(
    db: DbSession,
    access: ViewAI,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[WorkflowRunSummaryOut]:
    """List recent workflow runs scoped to visible complaints, newest first."""
    visible_ids = complaints_repo.visible(access.context).with_only_columns(Complaint.id)
    rows = db.execute(
        select(
            WorkflowRun,
            Complaint.reference,
            Complaint.status,
            Complaint.priority_level,
            Category.name,
        )
        .join(Complaint, Complaint.id == WorkflowRun.complaint_id)
        .outerjoin(Category, Category.id == Complaint.category_id)
        .where(Complaint.id.in_(visible_ids))
        .order_by(WorkflowRun.created_at.desc(), WorkflowRun.id.desc())
        .limit(limit)
    ).all()

    run_ids = [run.id for run, *_ in rows]
    completed_by_run: dict[int, int] = {}
    if run_ids:
        agent_rows = db.execute(
            select(AgentRun.workflow_run_id, AgentRun.agent, AgentRun.outcome)
            .where(AgentRun.workflow_run_id.in_(run_ids))
            .order_by(AgentRun.id.asc())
        ).all()
        latest_outcome: dict[tuple[int, str], str] = {}
        for wf_run_id, agent_name, outcome in agent_rows:
            latest_outcome[(wf_run_id, agent_name)] = outcome
        for (wf_run_id, _agent_name), outcome in latest_outcome.items():
            if outcome == "ok":
                completed_by_run[wf_run_id] = completed_by_run.get(wf_run_id, 0) + 1

    return [
        WorkflowRunSummaryOut(
            id=run.id,
            complaint_id=run.complaint_id,
            complaint_reference=comp_ref,
            complaint_status=comp_status,
            category_name=category_name,
            priority_level=priority_level,
            status=run.status,
            current_step=run.current_step,
            graph_version=run.graph_version,
            completed_agents=completed_by_run.get(run.id, 0),
            created_at=run.created_at,
            finished_at=run.finished_at,
        )
        for run, comp_ref, comp_status, priority_level, category_name in rows
    ]


@router.get("/complaints/{complaint_id}/trace", response_model=ComplaintPipelineTraceOut)
def get_complaint_pipeline_trace(
    complaint_id: int,
    db: DbSession,
    access: ViewAI,
) -> ComplaintPipelineTraceOut:
    """Return the ordered 5-stage sequential workflow trace for a visible complaint."""
    complaint = complaints_repo.get(db, access.context, complaint_id)
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    return _build_pipeline_trace(db, complaint)
