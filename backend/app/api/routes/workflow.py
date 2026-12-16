"""Routes for the 5-agent workflow trace, and a development-only preview that saves nothing."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.department.tools import find_candidate_departments
from app.api.deps import Access, AppSettings, DbSession, require_permission
from app.core.errors import NotFoundError
from app.core.permissions import Permission
from app.db.models import (
    AdministrativeArea,
    AgentRun,
    Category,
    Complaint,
    Department,
    DuplicateCandidate,
    PriorityAssessment,
    ReviewTask,
    WorkflowRun,
)
from app.repositories import complaints as complaints_repo
from app.schemas.configuration import ScoringConfig
from app.schemas.workflow import (
    AgentNameLiteral,
    AgentStageOut,
    ComplaintPipelineTraceOut,
    StageStatusLiteral,
    WorkflowRunSummaryOut,
)
from app.services import configuration, scoring
from app.services.scoring import FactorRatingInput
from app.support.gis.coordinates import GeoPoint, InvalidCoordinateError
from app.support.gis.jurisdiction import lookup_jurisdiction
from app.support.gis.nearby import search_nearby_complaints

router = APIRouter(prefix="/workflow", tags=["workflow"])

ViewAI = Annotated[Access, Depends(require_permission(Permission.VIEW_AI_OUTPUT))]
DecideReviews = Annotated[Access, Depends(require_permission(Permission.DECIDE_REVIEW_TASKS))]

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
        "Scores severity and urgency factors from policy thresholds.",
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

_HAZARD_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("electrical", "Potential electrical hazard near public right-of-way"),
    ("transformer", "Proximity to energized transformer infrastructure"),
    ("exposed", "Exposed utility or structural hazard reported"),
    ("live wire", "Possible live electrical line hazard"),
    ("flood", "Active water accumulation or flooding hazard"),
    ("burst", "Pressurized pipe or main rupture reported"),
    ("crater", "Severe road surface deformation affecting safety"),
    ("collapse", "Possible structural or pavement collapse"),
    ("sewage", "Sanitary overflow or public health exposure"),
    ("school", "High pedestrian exposure near school zone"),
    ("clinic", "High pedestrian exposure near medical facility"),
    ("hospital", "High pedestrian exposure near hospital zone"),
)

_HIGH_SEVERITY_TERMS = frozenset(
    {"burst", "flooding", "crater", "deep", "dark", "overflowing", "blocked", "broken", "leak"}
)
_HIGH_IMPACT_TERMS = frozenset(
    {"school", "clinic", "hospital", "bus", "station", "crossing", "market", "traffic", "main"}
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
                .order_by(AgentRun.attempt.asc(), AgentRun.id.asc())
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


def _pick_category(db: Session, complaint: Complaint, description: str) -> tuple[int | None, str]:
    categories = list(
        db.scalars(
            select(Category).where(Category.is_active.is_(True)).order_by(Category.sort_order.asc())
        )
    )
    by_id = {cat.id: cat for cat in categories}

    if complaint.category_id is not None and complaint.category_id in by_id:
        cat = by_id[complaint.category_id]
        if cat.name.lower() != "other":
            return cat.id, cat.name

    lowered = description.lower()
    keyword_groups: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
        (("pothole", "asphalt", "crater", "road", "manhole", "pavement"), ("pothole", "road")),
        (("water", "leak", "pipe", "valve", "standpipe", "main"), ("water",)),
        (("streetlight", "street light", "lamp", "dark", "bulb"), ("streetlight", "light")),
        (("garbage", "waste", "trash", "bin", "rubbish"), ("garbage", "waste")),
        (("drain", "culvert", "sewer", "storm", "stagnant"), ("drain", "drainage")),
    )
    for text_keys, cat_keys in keyword_groups:
        if any(tok in lowered for tok in text_keys):
            for cat in categories:
                cat_lower = cat.name.lower()
                if any(ck in cat_lower for ck in cat_keys):
                    return cat.id, cat.name

    if complaint.suggested_category_id is not None and complaint.suggested_category_id in by_id:
        cat = by_id[complaint.suggested_category_id]
        return cat.id, cat.name
    if complaint.category_id is not None and complaint.category_id in by_id:
        cat = by_id[complaint.category_id]
        return cat.id, cat.name
    if categories:
        return categories[0].id, categories[0].name
    return None, "Municipal Maintenance"


def _resolve_jurisdiction_context(
    db: Session,
    complaint: Complaint,
) -> tuple[str, int | None, str | None, str | None]:
    if complaint.area_id is not None:
        area = db.get(AdministrativeArea, complaint.area_id)
        if area is not None:
            return (
                "found",
                area.id,
                area.name,
                f"Confirmed inside {area.name} ({area.area_type}).",
            )

    try:
        point = GeoPoint(latitude=float(complaint.latitude), longitude=float(complaint.longitude))
        accuracy = (
            float(complaint.location_accuracy_m)
            if complaint.location_accuracy_m is not None
            and float(complaint.location_accuracy_m) >= 0
            else None
        )
        result = lookup_jurisdiction(db, point, accuracy_m=accuracy)
        return result.status, result.area_id, result.area_name, result.message
    except (InvalidCoordinateError, TypeError, ValueError, Exception):
        return "unclear", None, None, "Jurisdiction boundary lookup unavailable."


def _find_possible_duplicates(
    db: Session,
    complaint: Complaint,
    category_id: int | None,
) -> list[int]:
    cand_ids = list(
        db.scalars(
            select(DuplicateCandidate.candidate_id)
            .where(DuplicateCandidate.complaint_id == complaint.id)
            .order_by(DuplicateCandidate.id.asc())
            .limit(5)
        )
    )
    if cand_ids:
        return [int(cid) for cid in cand_ids]

    try:
        point = GeoPoint(latitude=float(complaint.latitude), longitude=float(complaint.longitude))
        nearby = search_nearby_complaints(
            db,
            point=point,
            radius_m=50.0,
            category_id=category_id,
            since_days=14,
            exclude_complaint_id=complaint.id,
        )
        return [int(match.complaint.id) for match in nearby.open_matches[:5]]
    except Exception:
        return []


def _select_department(
    db: Session,
    *,
    category_id: int | None,
    category_name: str,
    area_id: int | None,
) -> tuple[int | None, str | None]:
    candidates = find_candidate_departments(db, category_id=category_id, area_id=area_id)
    if candidates:
        return candidates[0]

    departments = list(
        db.scalars(
            select(Department).where(Department.is_active.is_(True)).order_by(Department.id.asc())
        )
    )
    cat_lower = category_name.lower()
    for dept in departments:
        dept_lower = dept.name.lower()
        if any(word in dept_lower for word in cat_lower.split() if len(word) > 3):
            return dept.id, dept.name
    if departments:
        return departments[0].id, departments[0].name
    return None, None


def _compute_simulated_priority(
    db: Session,
    *,
    description: str,
    hazard_indicators: list[str],
    duplicate_ids: list[int],
) -> tuple[dict[str, dict[str, str]], float, str]:
    lowered = description.lower()
    has_hazard = bool(hazard_indicators)
    has_severity_word = any(term in lowered for term in _HIGH_SEVERITY_TERMS)
    has_high_impact = any(term in lowered for term in _HIGH_IMPACT_TERMS)

    safety_rating = "high" if has_hazard else ("medium" if has_severity_word else "low")
    impact_rating = "high" if has_high_impact else "medium"
    urgency_rating = (
        "high" if (has_hazard or "burst" in lowered or "flood" in lowered) else "medium"
    )
    dup_rating = "medium" if duplicate_ids else "none"
    sensitive_rating = (
        "high" if any(k in lowered for k in ("school", "clinic", "hospital")) else "none"
    )

    base_ratings: dict[str, tuple[str, str]] = {
        "safety_hazard": (
            safety_rating,
            "Elevated hazard indicators detected in report."
            if has_hazard
            else "Standard municipal safety profile based on description.",
        ),
        "public_impact": (
            impact_rating,
            "High public footfall or arterial corridor mentioned."
            if has_high_impact
            else "Localized neighborhood service disruption.",
        ),
        "urgency": (
            urgency_rating,
            "Requires prompt field stabilization."
            if urgency_rating == "high"
            else "Routine scheduled dispatch window.",
        ),
        "report_count": (
            dup_rating,
            f"{len(duplicate_ids)} nearby related report(s) detected."
            if duplicate_ids
            else "Single independent citizen submission.",
        ),
        "sensitive_place_nearby": (
            sensitive_rating,
            "Located near a school or medical facility."
            if sensitive_rating == "high"
            else "No sensitive facility proximity flagged.",
        ),
    }

    scoring_version = configuration.get_active(db, "scoring")
    if scoring_version is not None:
        scoring_cfg = ScoringConfig.model_validate(scoring_version.content)
        factor_inputs: dict[str, FactorRatingInput] = {}
        ratings_out: dict[str, dict[str, str]] = {}
        for factor_name, weight in scoring_cfg.factor_weights.items():
            if weight <= 0:
                continue
            rating_val, reason_val = base_ratings.get(
                factor_name,
                ("medium" if has_hazard else "low", f"Assessed {factor_name.replace('_', ' ')}."),
            )
            if rating_val not in scoring_cfg.rating_scale:
                rating_val = next(iter(scoring_cfg.rating_scale))
            factor_inputs[factor_name] = FactorRatingInput(rating=rating_val, reason=reason_val)
            ratings_out[factor_name] = {"rating": rating_val, "reason": reason_val}

        result = scoring.calculate_priority(scoring_cfg, scoring_version.id, factor_inputs)
        return ratings_out, float(result.score), result.level

    score_map = {"none": 0.0, "low": 0.33, "medium": 0.66, "high": 1.0}
    weights = {
        "safety_hazard": 0.35,
        "public_impact": 0.25,
        "urgency": 0.20,
        "report_count": 0.10,
        "sensitive_place_nearby": 0.10,
    }
    total = sum(weights[k] * score_map[base_ratings[k][0]] for k in weights) * 100.0
    score_val = round(total, 2)
    if score_val >= 80.0:
        level = "critical"
    elif score_val >= 60.0:
        level = "high"
    elif score_val >= 35.0:
        level = "medium"
    else:
        level = "low"
    ratings_out = {k: {"rating": v[0], "reason": v[1]} for k, v in base_ratings.items()}
    return ratings_out, score_val, level


def _recommended_actions_for_category(category_name: str, has_hazard: bool) -> list[str]:
    lowered = category_name.lower()
    actions: list[str] = []
    if has_hazard:
        actions.append("Establish perimeter safety cones and hazard warning signage immediately.")
    if "pothole" in lowered or "road" in lowered:
        actions.extend(
            [
                "Clean loose debris and mill damaged asphalt edges to sound pavement.",
                "Compact sub-base aggregate and apply hot-mix asphalt patch flush to grade.",
            ]
        )
    elif "water" in lowered:
        actions.extend(
            [
                "Isolate affected feeder valve and inspect joint/gasket for pressure loss.",
                "Replace damaged seal or pipe section and flush line prior to restoring flow.",
            ]
        )
    elif "light" in lowered:
        actions.extend(
            [
                "Test pole circuit breaker, photocell sensor, and luminaire ballast.",
                "Replace faulty lamp/driver module and verify dusk-to-dawn illumination.",
            ]
        )
    elif "garbage" in lowered or "waste" in lowered:
        actions.extend(
            [
                "Dispatch collection vehicle to clear overflowing waste and sanitize bin pad.",
                "Audit bin pickup cadence for capacity adjustments.",
            ]
        )
    elif "drain" in lowered:
        actions.extend(
            [
                "Clear sediment and surface debris from culvert grate and catch basin.",
                "Jet downstream storm lateral to restore unobstructed drainage flow.",
            ]
        )
    else:
        actions.extend(
            [
                "Conduct on-site inspection and log field condition assessment.",
                "Execute standard municipal remediation and capture completion photo evidence.",
            ]
        )
    if not has_hazard:
        actions.append("Capture post-completion photo evidence and notify citizen upon resolution.")
    return actions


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
            .order_by(AgentRun.attempt.asc(), AgentRun.id.asc())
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
    settings: AppSettings,
) -> ComplaintPipelineTraceOut:
    """Return the ordered 5-stage sequential workflow trace for a visible complaint."""
    complaint = complaints_repo.get(db, access.context, complaint_id)
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    trace = _build_pipeline_trace(db, complaint)
    trace.can_simulate = settings.app_env == "development"
    return trace


@router.post("/complaints/{complaint_id}/simulate", response_model=ComplaintPipelineTraceOut)
def simulate_complaint_pipeline(
    complaint_id: int,
    db: DbSession,
    access: DecideReviews,
    settings: AppSettings,
) -> ComplaintPipelineTraceOut:
    """Show what a run could look like, from keyword rules. Development only; saves nothing."""
    if settings.app_env != "development":
        raise NotFoundError("That page does not exist.")
    complaint = complaints_repo.get(db, access.context, complaint_id)
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")

    description = (complaint.description or "").strip()
    lowered_desc = description.lower()

    cat_id, cat_name = _pick_category(db, complaint, description)
    hazard_indicators = [msg for key, msg in _HAZARD_KEYWORDS if key in lowered_desc]
    summary = (
        description
        if len(description) <= 180
        else f"{description[:177].rstrip()}..."
        if description
        else f"{cat_name} complaint reported at {complaint.address_text or 'specified location'}."
    )
    details: list[str] = []
    if description:
        details.append(f"Reported issue: {summary}")
    if complaint.address_text:
        details.append(f"Location reference: {complaint.address_text}")
    details.append(f"Classified under {cat_name}.")

    complaint_output: dict[str, Any] = {
        "category_id": cat_id,
        "category_name": cat_name,
        "summary": summary,
        "details": details,
        "hazard_indicators": hazard_indicators,
        "possible_multiple_issues": " and " in lowered_desc and len(hazard_indicators) > 1,
        "location_clues": [complaint.address_text] if complaint.address_text else [],
        "confidence": 0.94 if description else 0.78,
    }

    jurisdiction_status, area_id, area_name, jurisdiction_message = _resolve_jurisdiction_context(
        db, complaint
    )
    duplicate_ids = _find_possible_duplicates(db, complaint, cat_id)
    is_complete = len(description) >= 15
    missing_details = (
        [] if is_complete else ["Additional landmark or severity details requested from citizen"]
    )
    citizen_question = (
        None
        if is_complete
        else "Could you share a nearby landmark or photo to confirm the exact location?"
    )
    verification_output: dict[str, Any] = {
        "is_complete": is_complete,
        "missing_details": missing_details,
        "contradictions": [],
        "possible_duplicate_ids": duplicate_ids,
        "citizen_question": citizen_question,
        "confidence": 0.91 if is_complete else 0.74,
        "jurisdiction_status": jurisdiction_status,
        "area_id": area_id,
        "area_name": area_name,
        "jurisdiction_message": jurisdiction_message
        or (f"Verified inside {area_name}." if area_name else "Area lookup completed."),
    }

    factor_ratings, score_val, level = _compute_simulated_priority(
        db,
        description=description,
        hazard_indicators=hazard_indicators,
        duplicate_ids=duplicate_ids,
    )
    prioritization_output: dict[str, Any] = {
        "factor_ratings": factor_ratings,
        "score": score_val,
        "level": level,
        "priority_level": level,
        "confidence": 0.89,
    }

    dept_id, dept_name = _select_department(
        db,
        category_id=cat_id,
        category_name=cat_name,
        area_id=area_id,
    )
    department_output: dict[str, Any] = {
        "department_id": dept_id,
        "department_name": dept_name,
        "reason": (
            f"Assigned to {dept_name} based on category '{cat_name}'"
            + (f" within {area_name}." if area_name else ".")
            if dept_name
            else "No active department matched; queued for staff assignment."
        ),
        "cited_chunk_ids": [],
        "confidence": 0.92 if dept_id is not None else 0.55,
    }

    actions = _recommended_actions_for_category(cat_name, bool(hazard_indicators))
    location_label = complaint.address_text or area_name or "reported coordinates"
    resolution_title = f"Resolve {cat_name.lower()} report ({complaint.reference})"[:200]
    resolution_output: dict[str, Any] = {
        "title": resolution_title,
        "summary": (f"Dispatch {dept_name or 'field team'} to {location_label}. {summary}").strip(),
        "recommended_actions": [{"action": item, "is_ai_suggested": True} for item in actions],
        "cited_chunk_ids": [],
        "confidence": 0.90,
    }

    outputs: dict[AgentNameLiteral, dict[str, Any]] = {
        "complaint": complaint_output,
        "verification": verification_output,
        "prioritization": prioritization_output,
        "department": department_output,
        "resolution": resolution_output,
    }
    return ComplaintPipelineTraceOut(
        complaint_id=complaint.id,
        complaint_reference=complaint.reference,
        complaint_status=complaint.status,
        description=complaint.description,
        stages=[
            AgentStageOut(
                agent=agent,
                step_number=step,
                title=title,
                description=text,
                status="completed",
                output=outputs[agent],
            )
            for agent, step, title, text in _PIPELINE_STAGE_SPECS
        ],
        priority_score=score_val,
        priority_level=level,
        review_reasons=[],
        simulated=True,
        can_simulate=True,
    )
