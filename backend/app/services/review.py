"""HITL review service: tasks, info requests, queue, details, decisions, and replies."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, TypeGuard
from uuid import uuid4

from geoalchemy2 import WKTElement
from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.prioritization.tools import (
    _count_confirmed_duplicates,
    _rate_report_count,
    _rating_with_fallback,
)
from app.agents.verification.tools import (
    DEFAULT_DUPLICATE_DISTANCE_M,
    DEFAULT_DUPLICATE_WINDOW_DAYS,
)
from app.core.config import Settings
from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailedError,
)
from app.core.logging import request_id_var
from app.core.permissions import Permission, Scope, scope_for
from app.db.models import (
    AdministrativeArea,
    AgentRun,
    Category,
    Complaint,
    ComplaintFile,
    Department,
    DuplicateCandidate,
    FileExtraction,
    InformationRequest,
    PolicyChunk,
    PolicyDocument,
    PolicyVersion,
    PriorityAssessment,
    ReviewTask,
    User,
    WorkflowRun,
    WorkOrder,
)
from app.db.models.constants import (
    ACTIVE_RUN_STATUSES,
    ACTIVE_WORK_ORDER_STATUSES,
    LOCATION_SOURCES,
    PRIORITY_LEVELS,
    REVIEW_DECISIONS,
    REVIEW_STATUSES,
)
from app.jobs import queue
from app.processing.text import normalize_text
from app.repositories.pagination import Page, paginate
from app.schemas.configuration import DuplicatesConfig, ScoringConfig
from app.services import audit, configuration, lifecycle, scoring
from app.services import work_order as work_order_service
from app.services.configuration import ConfigurationMissingError
from app.services.notification import create_notification
from app.services.scoring import FactorRatingInput
from app.support.files.storage import FileStorage, new_storage_key, sha256_hex
from app.support.files.validation import IncomingFile, UploadProblemError, check_files
from app.support.gis.coordinates import GeoPoint, InvalidCoordinateError
from app.support.gis.jurisdiction import lookup_jurisdiction
from app.support.gis.nearby import search_nearby_complaints
from app.support.hitl import (
    HAZARD_REASON,
    URGENT_REASON,
    has_hazard_reason,
    is_urgent,
)

_MAX_CITATION_EXCERPT_CHARS = 400
_TITLE_MAX_LENGTH = 200
_VALID_QUEUE_FILTERS = frozenset((*REVIEW_STATUSES, "all"))


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _is_int_id(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _close_active_runs_and_open_items(
    session: Session,
    *,
    complaint_id: int,
    exclude_task_id: int | None = None,
) -> None:
    now = datetime.now(UTC)
    active_runs = list(
        session.scalars(
            select(WorkflowRun)
            .where(
                WorkflowRun.complaint_id == complaint_id,
                WorkflowRun.status.in_(ACTIVE_RUN_STATUSES),
            )
            .with_for_update()
        )
    )
    for run in active_runs:
        run.status = "cancelled"
        run.finished_at = now

    open_tasks_stmt = select(ReviewTask).where(
        ReviewTask.complaint_id == complaint_id,
        ReviewTask.status == "open",
    )
    if exclude_task_id is not None:
        open_tasks_stmt = open_tasks_stmt.where(ReviewTask.id != exclude_task_id)
    for other_task in session.scalars(open_tasks_stmt.with_for_update()):
        other_task.status = "cancelled"

    open_requests = list(
        session.scalars(
            select(InformationRequest)
            .where(
                InformationRequest.complaint_id == complaint_id,
                InformationRequest.status == "open",
            )
            .with_for_update()
        )
    )
    for req in open_requests:
        req.status = "cancelled"


def _looks_urgent(session: Session, complaint: Complaint, workflow_run_id: int | None) -> bool:
    texts = [complaint.description]
    if workflow_run_id is not None:
        outputs = session.scalars(
            select(AgentRun.output).where(
                AgentRun.workflow_run_id == workflow_run_id,
                AgentRun.agent == "complaint",
                AgentRun.outcome == "ok",
            )
        )
        for output in outputs:
            if output:
                texts.append(output.get("summary"))
                texts.extend(output.get("hazard_indicators") or [])
    return is_urgent(*texts)


def _alert_staff(session: Session, complaint: Complaint) -> None:
    """Tell every active staff member and Admin at once; one alert each per complaint."""
    people = session.scalars(
        select(User.id).where(User.role.in_(("staff", "admin")), User.is_active.is_(True))
    )
    for user_id in people:
        create_notification(
            session,
            user_id=user_id,
            complaint_id=complaint.id,
            event_type="urgent_hazard",
            message=f"URGENT: {complaint.reference} may involve danger to life. Review it now.",
            dedupe_key=f"urgent:{complaint.id}:{user_id}",
        )


def open_review_task(
    session: Session,
    *,
    complaint_id: int,
    workflow_run_id: int | None = None,
    step: str | None = None,
    reasons: Sequence[str] | None = None,
    detail: str | None = None,
    dedupe_key: str | None = None,
    commit: bool = True,
) -> ReviewTask:
    """Create an idempotent ``ReviewTask`` and set status to ``UNDER_REVIEW`` if needed."""
    if dedupe_key is not None:
        existing = session.scalars(
            select(ReviewTask).where(ReviewTask.dedupe_key == dedupe_key)
        ).first()
        if existing is not None:
            return existing

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    if complaint.status in lifecycle.TERMINAL:
        raise ConflictError(
            "Cannot open a review task for a closed or withdrawn complaint.",
            code="invalid_transition",
        )

    clean_reasons = list(
        dict.fromkeys(str(item).strip() for item in (reasons or []) if str(item).strip())
    )
    urgent = _looks_urgent(session, complaint, workflow_run_id)
    if urgent:
        clean_reasons.insert(0, URGENT_REASON)

    task = ReviewTask(
        complaint_id=complaint_id,
        workflow_run_id=workflow_run_id,
        step=step,
        reasons=clean_reasons,
        detail=detail,
        status="open",
        dedupe_key=dedupe_key,
    )
    try:
        with session.begin_nested():
            session.add(task)
            session.flush()
    except IntegrityError:
        if dedupe_key is not None:
            existing = session.scalars(
                select(ReviewTask).where(ReviewTask.dedupe_key == dedupe_key)
            ).first()
            if existing is not None:
                return existing
        raise

    if complaint.status in ("PROCESSING", "NEEDS_INFO"):
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="UNDER_REVIEW",
            actor=None,
            commit=False,
        )

    audit.record(
        session,
        action="review_task.open",
        entity_type="review_task",
        entity_id=task.id,
        actor=None,
        after={
            "complaint_id": complaint.id,
            "workflow_run_id": workflow_run_id,
            "step": step,
            "reasons": clean_reasons,
        },
    )
    if urgent:
        _alert_staff(session, complaint)
    session.flush()
    if commit:
        session.commit()
        session.refresh(task)
    return task


def open_information_request(
    session: Session,
    *,
    complaint_id: int,
    question: str,
    requested_by: User | int | None = None,
    dedupe_key: str | None = None,
    commit: bool = True,
) -> InformationRequest:
    """Create an idempotent ``InformationRequest`` and move complaint to ``NEEDS_INFO`` (P9-T05)."""
    clean_question = _clean_text(question)
    if clean_question is None:
        raise ValidationFailedError(fields={"question": "Enter a question for the citizen."})

    if dedupe_key is not None:
        existing = session.scalars(
            select(InformationRequest).where(InformationRequest.dedupe_key == dedupe_key)
        ).first()
        if existing is not None:
            return existing

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    if complaint.status in lifecycle.TERMINAL:
        raise ConflictError(
            "Cannot request information on a closed or withdrawn complaint.",
            code="invalid_transition",
        )

    requester_id = requested_by.id if isinstance(requested_by, User) else requested_by
    req = InformationRequest(
        complaint_id=complaint.id,
        question=clean_question,
        requested_by=requester_id,
        status="open",
        deadline_at=None,
        dedupe_key=dedupe_key,
    )
    try:
        with session.begin_nested():
            session.add(req)
            session.flush()
    except IntegrityError:
        if dedupe_key is not None:
            existing = session.scalars(
                select(InformationRequest).where(InformationRequest.dedupe_key == dedupe_key)
            ).first()
            if existing is not None:
                return existing
        raise

    if complaint.status == "PROCESSING":
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="NEEDS_INFO",
            actor=None,
            commit=False,
        )
    elif complaint.status == "UNDER_REVIEW" and isinstance(requested_by, User):
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="NEEDS_INFO",
            actor=requested_by,
            commit=False,
        )

    audit.record(
        session,
        action="information_request.open",
        entity_type="information_request",
        entity_id=req.id,
        actor=requested_by if isinstance(requested_by, User) else None,
        after={
            "complaint_id": complaint.id,
            "question": clean_question,
            "deadline_at": None,
        },
    )
    session.flush()
    if commit:
        session.commit()
        session.refresh(req)
    return req


def list_review_queue(
    session: Session,
    *,
    status_filter: str | None = "open",
    page: int = 1,
    page_size: int = 20,
) -> Page[ReviewTask]:
    """Return a paginated queue of review tasks, hazards first and oldest first (P9-T08)."""
    if status_filter is not None and status_filter not in _VALID_QUEUE_FILTERS:
        raise ValidationFailedError(fields={"status": "Choose open, decided, cancelled, or all."})

    query = select(ReviewTask)
    if status_filter is not None and status_filter != "all":
        query = query.where(ReviewTask.status == status_filter)

    hazard_rank = case(
        (ReviewTask.reasons.contains([URGENT_REASON]), 0),
        (ReviewTask.reasons.contains([HAZARD_REASON]), 1),
        else_=2,
    )
    query = query.order_by(
        hazard_rank.asc(),
        ReviewTask.created_at.asc(),
        ReviewTask.id.asc(),
    )
    return paginate(session, query, page=page, page_size=page_size)


def serialize_review_task(task: ReviewTask) -> dict[str, Any]:
    reasons = list(task.reasons or [])
    return {
        "id": task.id,
        "complaint_id": task.complaint_id,
        "workflow_run_id": task.workflow_run_id,
        "step": task.step,
        "reasons": reasons,
        "is_hazard": has_hazard_reason(reasons),
        "detail": task.detail,
        "status": task.status,
        "decision": task.decision,
        "decision_reason": task.decision_reason,
        "edits": task.edits,
        "reviewer_id": task.reviewer_id,
        "decided_at": task.decided_at,
        "created_at": task.created_at,
    }


def enrich_review_queue(session: Session, tasks: Sequence[ReviewTask]) -> list[dict[str, Any]]:
    """Attach complaint reference, status, category, and priority to queued tasks without N+1."""
    if not tasks:
        return []

    complaint_ids = list({task.complaint_id for task in tasks})
    complaints_by_id = {
        c.id: c for c in session.scalars(select(Complaint).where(Complaint.id.in_(complaint_ids)))
    }
    category_ids = {c.category_id for c in complaints_by_id.values() if c.category_id is not None}
    categories_by_id: dict[int, Category] = {}
    if category_ids:
        categories_by_id = {
            cat.id: cat
            for cat in session.scalars(select(Category).where(Category.id.in_(category_ids)))
        }

    items: list[dict[str, Any]] = []
    for task in tasks:
        complaint = complaints_by_id.get(task.complaint_id)
        category_ref: dict[str, Any] | None = None
        if complaint is not None and complaint.category_id is not None:
            cat = categories_by_id.get(complaint.category_id)
            if cat is not None:
                category_ref = {"id": cat.id, "name": cat.name}
        reasons = list(task.reasons or [])
        items.append(
            {
                "id": task.id,
                "complaint_id": task.complaint_id,
                "complaint_reference": complaint.reference if complaint else "",
                "complaint_status": complaint.status if complaint else "",
                "complaint_description": complaint.description if complaint else None,
                "category": category_ref,
                "priority_level": complaint.priority_level if complaint else None,
                "workflow_run_id": task.workflow_run_id,
                "step": task.step,
                "reasons": reasons,
                "is_hazard": has_hazard_reason(reasons),
                "detail": task.detail,
                "status": task.status,
                "decision": task.decision,
                "reviewer_id": task.reviewer_id,
                "decided_at": task.decided_at,
                "created_at": task.created_at,
            }
        )
    return items


def _collect_cited_chunk_ids(agent_outputs: Mapping[str, Any]) -> list[int]:
    collected: list[int] = []
    seen: set[int] = set()
    for agent_name in ("department", "resolution"):
        output = agent_outputs.get(agent_name)
        if not isinstance(output, Mapping):
            continue
        raw_ids = output.get("cited_chunk_ids")
        if not isinstance(raw_ids, list):
            continue
        for item in raw_ids:
            if _is_int_id(item) and item not in seen:
                seen.add(item)
                collected.append(item)
    return collected


def _load_citations(session: Session, chunk_ids: Sequence[int]) -> list[dict[str, Any]]:
    if not chunk_ids:
        return []
    rows = session.execute(
        select(PolicyChunk, PolicyVersion, PolicyDocument)
        .join(PolicyVersion, PolicyChunk.version_id == PolicyVersion.id)
        .join(PolicyDocument, PolicyVersion.document_id == PolicyDocument.id)
        .where(PolicyChunk.id.in_(chunk_ids))
    ).all()
    by_id: dict[int, dict[str, Any]] = {}
    for chunk, version, document in rows:
        text = chunk.text.strip()
        excerpt = (
            text[: _MAX_CITATION_EXCERPT_CHARS - 3].rstrip() + "..."
            if len(text) > _MAX_CITATION_EXCERPT_CHARS
            else text
        )
        by_id[chunk.id] = {
            "chunk_id": chunk.id,
            "document_id": document.id,
            "document_title": document.title,
            "version_id": version.id,
            "version_label": version.version_label,
            "section": chunk.section,
            "heading_path": chunk.heading_path,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "excerpt": excerpt,
        }
    return [by_id[cid] for cid in chunk_ids if cid in by_id]


def _load_nearby_context(
    session: Session,
    complaint: Complaint,
    *,
    effective_category_id: int | None,
    category_names: Mapping[int, str],
) -> dict[str, list[dict[str, Any]]]:
    if complaint.latitude is None or complaint.longitude is None:
        return {"open": [], "closed": []}

    try:
        dup_cfg, _ = configuration.get_active_settings(session, "duplicates", DuplicatesConfig)
        radius_m = float(dup_cfg.distance_m)
        window_days = int(dup_cfg.window_days)
    except ConfigurationMissingError:
        radius_m = DEFAULT_DUPLICATE_DISTANCE_M
        window_days = DEFAULT_DUPLICATE_WINDOW_DAYS

    try:
        point = GeoPoint(latitude=float(complaint.latitude), longitude=float(complaint.longitude))
    except (InvalidCoordinateError, TypeError, ValueError):
        return {"open": [], "closed": []}

    nearby = search_nearby_complaints(
        session,
        point=point,
        radius_m=radius_m,
        category_id=effective_category_id,
        since_days=window_days,
        exclude_complaint_id=complaint.id,
    )

    def _serialize(match: Any) -> dict[str, Any]:
        c = match.complaint
        return {
            "complaint_id": c.id,
            "reference": c.reference,
            "status": c.status,
            "category_id": c.category_id,
            "category_name": category_names.get(c.category_id) if c.category_id else None,
            "distance_m": round(float(match.distance_m), 2),
            "address_text": c.address_text,
            "description": c.description,
            "created_at": c.created_at,
        }

    return {
        "open": [_serialize(m) for m in nearby.open_matches],
        "closed": [_serialize(m) for m in nearby.closed_matches],
    }


def get_review_detail(session: Session, review_id: int) -> dict[str, Any]:
    """Return full review context: complaint, evidence, AI outputs, scoring, and nearby."""
    task = session.get(ReviewTask, review_id)
    if task is None:
        raise NotFoundError("That review task does not exist.")

    complaint = session.get(Complaint, task.complaint_id)
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")

    all_categories = list(
        session.scalars(select(Category).order_by(Category.sort_order, Category.name))
    )
    category_names = {c.id: c.name for c in all_categories}

    active_departments = list(
        session.scalars(
            select(Department).where(Department.is_active.is_(True)).order_by(Department.name)
        )
    )

    area_name: str | None = None
    if complaint.area_id is not None:
        area = session.get(AdministrativeArea, complaint.area_id)
        if area is not None:
            area_name = area.name

    files = list(
        session.scalars(
            select(ComplaintFile)
            .where(ComplaintFile.complaint_id == complaint.id)
            .order_by(ComplaintFile.id)
        )
    )
    extractions = list(
        session.scalars(
            select(FileExtraction)
            .join(ComplaintFile, ComplaintFile.id == FileExtraction.file_id)
            .where(ComplaintFile.complaint_id == complaint.id)
            .order_by(FileExtraction.id)
        )
    )

    run_id = task.workflow_run_id
    if run_id is None:
        latest_run = session.scalars(
            select(WorkflowRun)
            .where(WorkflowRun.complaint_id == complaint.id)
            .order_by(WorkflowRun.id.desc())
            .limit(1)
        ).first()
        run_id = latest_run.id if latest_run is not None else None

    agent_runs: list[AgentRun] = []
    if run_id is not None:
        agent_runs = list(
            session.scalars(
                select(AgentRun)
                .where(AgentRun.workflow_run_id == run_id)
                .order_by(AgentRun.id.asc())
            )
        )

    agent_outputs: dict[str, dict[str, Any]] = {}
    for run in agent_runs:
        if run.outcome == "ok" and run.output is not None:
            agent_outputs[run.agent] = dict(run.output)

    cited_ids = _collect_cited_chunk_ids(agent_outputs)
    citations = _load_citations(session, cited_ids)

    assessment = session.scalars(
        select(PriorityAssessment)
        .where(
            PriorityAssessment.complaint_id == complaint.id,
            PriorityAssessment.is_current.is_(True),
        )
        .order_by(PriorityAssessment.id.desc())
    ).first()
    if assessment is None and run_id is not None:
        assessment = session.scalars(
            select(PriorityAssessment).where(PriorityAssessment.workflow_run_id == run_id)
        ).first()

    candidate_rows = list(
        session.scalars(
            select(DuplicateCandidate)
            .where(DuplicateCandidate.complaint_id == complaint.id)
            .order_by(DuplicateCandidate.distance_m.asc().nulls_last(), DuplicateCandidate.id.asc())
        )
    )
    candidate_ids = [row.candidate_id for row in candidate_rows]
    candidates_by_id: dict[int, Complaint] = {}
    if candidate_ids:
        candidates_by_id = {
            c.id: c
            for c in session.scalars(select(Complaint).where(Complaint.id.in_(candidate_ids)))
        }

    duplicate_candidates: list[dict[str, Any]] = []
    for row in candidate_rows:
        cand = candidates_by_id.get(row.candidate_id)
        duplicate_candidates.append(
            {
                "id": row.id,
                "complaint_id": row.complaint_id,
                "candidate_id": row.candidate_id,
                "candidate_reference": cand.reference if cand else "",
                "candidate_status": cand.status if cand else "",
                "candidate_description": cand.description if cand else None,
                "candidate_category_name": (
                    category_names.get(cand.category_id) if cand and cand.category_id else None
                ),
                "candidate_address_text": cand.address_text if cand else None,
                "candidate_created_at": cand.created_at if cand else None,
                "distance_m": float(row.distance_m) if row.distance_m is not None else None,
                "candidate_is_open": row.candidate_is_open,
                "comparison": row.comparison,
                "decision": row.decision,
                "decided_by": row.decided_by,
                "decided_at": row.decided_at,
            }
        )

    effective_cat_id = complaint.category_id
    if effective_cat_id is None and isinstance(agent_outputs.get("complaint"), Mapping):
        raw_cat = agent_outputs["complaint"].get("category_id")
        if _is_int_id(raw_cat):
            effective_cat_id = int(raw_cat)

    nearby_context = _load_nearby_context(
        session,
        complaint,
        effective_category_id=effective_cat_id,
        category_names=category_names,
    )

    info_requests = list(
        session.scalars(
            select(InformationRequest)
            .where(InformationRequest.complaint_id == complaint.id)
            .order_by(InformationRequest.id.asc())
        )
    )

    def _cat_ref(cid: int | None) -> dict[str, Any] | None:
        if cid is None:
            return None
        return {"id": cid, "name": category_names.get(cid, "")}

    return {
        "can_resume": _paused_run_exists(session, task),
        "review": serialize_review_task(task),
        "complaint": {
            "id": complaint.id,
            "reference": complaint.reference,
            "status": complaint.status,
            "description": complaint.description,
            "suggested_category": _cat_ref(complaint.suggested_category_id),
            "category": _cat_ref(complaint.category_id),
            "latitude": complaint.latitude,
            "longitude": complaint.longitude,
            "location_source": complaint.location_source,
            "location_accuracy_m": (
                float(complaint.location_accuracy_m)
                if complaint.location_accuracy_m is not None
                else None
            ),
            "address_text": complaint.address_text,
            "area_id": complaint.area_id,
            "area_name": area_name,
            "priority_level": complaint.priority_level,
            "priority_score": (
                float(complaint.priority_score) if complaint.priority_score is not None else None
            ),
            "primary_complaint_id": complaint.primary_complaint_id,
            "created_at": complaint.created_at,
            "updated_at": complaint.updated_at,
        },
        "files": [
            {
                "id": f.id,
                "original_name": f.original_name,
                "content_type": f.content_type,
                "media_kind": f.media_kind,
                "size_bytes": f.size_bytes,
                "purpose": f.purpose,
            }
            for f in files
        ],
        "extractions": [
            {
                "id": e.id,
                "file_id": e.file_id,
                "kind": e.kind,
                "content": e.content,
                "data": e.data,
                "language": e.language,
                "quality_flags": list(e.quality_flags or []),
                "processor": e.processor,
                "created_at": e.created_at,
            }
            for e in extractions
        ],
        "agent_runs": [
            {
                "id": r.id,
                "workflow_run_id": r.workflow_run_id,
                "agent": r.agent,
                "attempt": r.attempt,
                "model": r.model,
                "prompt_version": r.prompt_version,
                "duration_ms": r.duration_ms,
                "outcome": r.outcome,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "output": r.output,
                "error": r.error,
                "activity": r.activity,
                "created_at": r.created_at,
            }
            for r in agent_runs
        ],
        "agent_outputs": agent_outputs,
        "citations": citations,
        "priority_assessment": (
            {
                "id": assessment.id,
                "complaint_id": assessment.complaint_id,
                "workflow_run_id": assessment.workflow_run_id,
                "config_version_id": assessment.config_version_id,
                "factors": assessment.factors,
                "score": float(assessment.score),
                "level": assessment.level,
                "is_current": assessment.is_current,
                "override_level": assessment.override_level,
                "override_reason": assessment.override_reason,
                "overridden_by": assessment.overridden_by,
                "overridden_at": assessment.overridden_at,
                "created_at": assessment.created_at,
            }
            if assessment is not None
            else None
        ),
        "duplicate_candidates": duplicate_candidates,
        "nearby_context": nearby_context,
        "information_requests": [
            {
                "id": req.id,
                "question": req.question,
                "status": req.status,
                "reply": req.reply,
                "replied_at": req.replied_at,
                "created_at": req.created_at,
            }
            for req in info_requests
        ],
        "available_categories": [
            {"id": c.id, "name": c.name, "description": c.description}
            for c in all_categories
            if c.is_active
        ],
        "available_departments": [{"id": d.id, "name": d.name} for d in active_departments],
    }


def _extract_location_edits(
    edits: Mapping[str, Any],
    complaint: Complaint,
) -> dict[str, Any] | None:
    loc_section = edits.get("location")
    if loc_section is not None and not isinstance(loc_section, Mapping):
        raise ValidationFailedError(fields={"edits.location": "Location edits must be an object."})

    merged: dict[str, Any] = dict(loc_section) if isinstance(loc_section, Mapping) else {}
    for key in (
        "latitude",
        "longitude",
        "location_source",
        "location_accuracy_m",
        "address_text",
        "area_id",
    ):
        if key in edits and edits[key] is not None:
            merged[key] = edits[key]

    if not merged:
        return None

    fields: dict[str, str] = {}
    has_coords = "latitude" in merged or "longitude" in merged
    if has_coords:
        raw_lat = merged.get("latitude", complaint.latitude)
        raw_lon = merged.get("longitude", complaint.longitude)
        if not (_is_number(raw_lat) and _is_number(raw_lon)):
            fields["edits.location"] = "Enter valid latitude and longitude coordinates."
        else:
            try:
                GeoPoint(latitude=float(raw_lat), longitude=float(raw_lon))
            except InvalidCoordinateError:
                fields["edits.location"] = (
                    "Coordinates are outside valid latitude/longitude bounds."
                )

    if "location_source" in merged and merged["location_source"] not in LOCATION_SOURCES:
        fields["edits.location_source"] = "Choose a valid location source."

    if "location_accuracy_m" in merged:
        acc = merged["location_accuracy_m"]
        if not (_is_number(acc) and 0 <= float(acc) <= 1_000_000):
            fields["edits.location_accuracy_m"] = "The accuracy value is not valid."

    if fields:
        raise ValidationFailedError(fields=fields)

    return merged


def _validate_and_normalize_edits(
    session: Session,
    *,
    complaint: Complaint,
    edits: Mapping[str, Any],
    clean_reason: str | None,
) -> dict[str, Any]:
    normalized = deepcopy(dict(edits))
    fields: dict[str, str] = {}

    if "category_id" in normalized and normalized["category_id"] is not None:
        cat_id = normalized["category_id"]
        if not _is_int_id(cat_id):
            fields["edits.category_id"] = "Choose an active category."
        else:
            category = session.get(Category, cat_id)
            if category is None or not category.is_active:
                fields["edits.category_id"] = "Choose an active category."

    if "department_id" in normalized and normalized["department_id"] is not None:
        dept_id = normalized["department_id"]
        if not _is_int_id(dept_id):
            fields["edits.department_id"] = "Choose an active department."
        else:
            department = session.get(Department, dept_id)
            if department is None or not department.is_active:
                fields["edits.department_id"] = "Choose an active department."

    if "priority_level" in normalized and normalized["priority_level"] is not None:
        level = normalized["priority_level"]
        if level not in PRIORITY_LEVELS:
            fields["edits.priority_level"] = "Choose low, medium, high, or critical."
        elif clean_reason is None:
            fields["reason"] = "A reason is required when overriding priority."

    loc_edits = _extract_location_edits(normalized, complaint)
    if loc_edits is not None and "area_id" in loc_edits and loc_edits["area_id"] is not None:
        area_id = loc_edits["area_id"]
        if not _is_int_id(area_id):
            fields["edits.area_id"] = "Choose an active administrative area."
        else:
            area = session.get(AdministrativeArea, area_id)
            if area is None or not area.is_active:
                fields["edits.area_id"] = "Choose an active administrative area."

    raw_ratings = normalized.get("factor_ratings")
    if raw_ratings is None and "factors" in normalized:
        raw_ratings = normalized.get("factors")
    if raw_ratings is not None:
        if not isinstance(raw_ratings, Mapping):
            fields["edits.factor_ratings"] = "Factor ratings must be an object."
        else:
            for fname, fval in raw_ratings.items():
                if isinstance(fval, str):
                    if not fval.strip():
                        fields[f"edits.factor_ratings.{fname}"] = "Rating cannot be empty."
                elif isinstance(fval, Mapping):
                    num = fval.get("numeric_value")
                    if num is not None and not (_is_number(num) and 0.0 <= float(num) <= 1.0):
                        fields[f"edits.factor_ratings.{fname}"] = (
                            "numeric_value must be between 0 and 1."
                        )
                else:
                    fields[f"edits.factor_ratings.{fname}"] = "Invalid factor rating."

    draft = normalized.get("work_order_draft")
    if draft is not None and not isinstance(draft, Mapping):
        fields["edits.work_order_draft"] = "Work order draft must be an object."
    title_val = (
        draft.get("title")
        if isinstance(draft, Mapping) and "title" in draft
        else normalized.get("work_order_title", normalized.get("title"))
    )
    if title_val is not None:
        if not isinstance(title_val, str) or not title_val.strip():
            fields["edits.title"] = "Work order title cannot be blank."
        elif len(title_val.strip()) > _TITLE_MAX_LENGTH:
            fields["edits.title"] = f"Use no more than {_TITLE_MAX_LENGTH} characters."

    summary_val = (
        draft.get("summary")
        if isinstance(draft, Mapping) and "summary" in draft
        else normalized.get("work_order_summary", normalized.get("summary"))
    )
    if summary_val is not None and (not isinstance(summary_val, str) or not summary_val.strip()):
        fields["edits.summary"] = "Work order summary cannot be blank."

    if fields:
        raise ValidationFailedError(fields=fields)

    return normalized


def _coerce_factor_input(raw_val: Any, scoring_config: ScoringConfig) -> FactorRatingInput:
    if isinstance(raw_val, str):
        rating = raw_val.strip().lower() or None
        if rating is not None and rating not in scoring_config.rating_scale:
            raise ValidationFailedError(
                fields={"edits.factor_ratings": f"Unknown factor rating '{rating}'."}
            )
        return FactorRatingInput(rating=rating, reason="")
    if isinstance(raw_val, Mapping):
        raw_rating = raw_val.get("rating")
        rating = raw_rating.strip().lower() if isinstance(raw_rating, str) else None
        if rating == "":
            rating = None
        raw_num = raw_val.get("numeric_value", raw_val.get("value"))
        numeric_value = float(raw_num) if _is_number(raw_num) else None
        if (
            rating is not None
            and rating not in scoring_config.rating_scale
            and numeric_value is None
        ):
            raise ValidationFailedError(
                fields={"edits.factor_ratings": f"Unknown factor rating '{rating}'."}
            )
        reason = str(raw_val.get("reason") or "")
        return FactorRatingInput(
            rating=rating,
            numeric_value=numeric_value,
            reason=reason,
            unavailable=bool(raw_val.get("unavailable")) and rating is None,
        )
    return FactorRatingInput(rating=None, reason="")


def _apply_edits_to_models(
    session: Session,
    *,
    complaint: Complaint,
    edits: Mapping[str, Any],
    actor: User,
    clean_reason: str | None,
    now: datetime,
) -> None:
    if edits.get("category_id") is not None:
        complaint.category_id = int(edits["category_id"])

    loc_edits = _extract_location_edits(edits, complaint)
    if loc_edits is not None:
        coords_changed = "latitude" in loc_edits or "longitude" in loc_edits
        if coords_changed:
            point = GeoPoint(
                latitude=float(loc_edits.get("latitude", complaint.latitude)),
                longitude=float(loc_edits.get("longitude", complaint.longitude)),
            )
            complaint.location = WKTElement(point.to_wkt(), srid=4326)
        if "location_source" in loc_edits and loc_edits["location_source"] is not None:
            complaint.location_source = str(loc_edits["location_source"])
        if "location_accuracy_m" in loc_edits:
            acc = loc_edits["location_accuracy_m"]
            complaint.location_accuracy_m = acc
        if "address_text" in loc_edits:
            addr = loc_edits["address_text"]
            complaint.address_text = normalize_text(str(addr))[:500] if addr else None
        if "area_id" in loc_edits:
            complaint.area_id = int(loc_edits["area_id"]) if loc_edits["area_id"] else None
        elif coords_changed:
            acc_m = (
                float(complaint.location_accuracy_m)
                if complaint.location_accuracy_m is not None
                else None
            )
            jurisdiction = lookup_jurisdiction(
                session,
                GeoPoint(
                    latitude=float(loc_edits.get("latitude", complaint.latitude)),
                    longitude=float(loc_edits.get("longitude", complaint.longitude)),
                ),
                accuracy_m=acc_m,
            )
            complaint.area_id = jurisdiction.area_id if jurisdiction.status == "found" else None

    raw_ratings = edits.get("factor_ratings")
    if raw_ratings is None:
        raw_ratings = edits.get("factors")
    if isinstance(raw_ratings, Mapping):
        assessment = session.scalars(
            select(PriorityAssessment)
            .where(
                PriorityAssessment.complaint_id == complaint.id,
                PriorityAssessment.is_current.is_(True),
            )
            .with_for_update()
        ).first()
        if assessment is not None:
            try:
                scoring_cfg, cfg_version = configuration.get_active_settings(
                    session, "scoring", ScoringConfig
                )
            except ConfigurationMissingError:
                scoring_cfg = None
                cfg_version = None
            if scoring_cfg is not None and cfg_version is not None:
                merged_inputs: dict[str, FactorRatingInput] = {}
                for fname, fdata in (assessment.factors or {}).items():
                    merged_inputs[fname] = _coerce_factor_input(fdata, scoring_cfg)
                for fname, fval in raw_ratings.items():
                    merged_inputs[str(fname)] = _coerce_factor_input(fval, scoring_cfg)
                result = scoring.calculate_priority(scoring_cfg, cfg_version.id, merged_inputs)
                if result.has_value:
                    assessment.factors = dict(result.factors)
                    assessment.score = result.score
                    assessment.level = result.level
                    assessment.config_version_id = result.config_version_id
                    if assessment.override_level is None and edits.get("priority_level") is None:
                        complaint.priority_score = result.score
                        complaint.priority_level = result.level

    if edits.get("priority_level") is not None:
        new_level = str(edits["priority_level"])
        complaint.priority_level = new_level
        assessment = session.scalars(
            select(PriorityAssessment)
            .where(
                PriorityAssessment.complaint_id == complaint.id,
                PriorityAssessment.is_current.is_(True),
            )
            .with_for_update()
        ).first()
        if assessment is not None:
            assessment.override_level = new_level
            assessment.override_reason = clean_reason
            assessment.overridden_by = actor.id
            assessment.overridden_at = now


def _recalculate_primary_priority_after_duplicate(
    session: Session,
    *,
    primary: Complaint,
    actor: User,
) -> None:
    """Recalculate priority on ``primary`` and its active work order if not overridden (C-05)."""
    assessment = session.scalars(
        select(PriorityAssessment)
        .where(
            PriorityAssessment.complaint_id == primary.id,
            PriorityAssessment.is_current.is_(True),
        )
        .with_for_update()
    ).first()
    if assessment is None or assessment.override_level is not None:
        return

    try:
        scoring_cfg, cfg_version = configuration.get_active_settings(
            session, "scoring", ScoringConfig
        )
    except ConfigurationMissingError:
        return

    factor_inputs: dict[str, FactorRatingInput] = {}
    for fname, fdata in (assessment.factors or {}).items():
        if fname == "report_count" or not isinstance(fdata, Mapping):
            continue
        raw_rating = fdata.get("rating")
        rating = str(raw_rating).strip().lower() if isinstance(raw_rating, str) else None
        raw_val = fdata.get("value")
        numeric_val = (
            float(raw_val)
            if _is_number(raw_val) and (rating is None or rating not in scoring_cfg.rating_scale)
            else None
        )
        factor_inputs[fname] = FactorRatingInput(
            rating=rating,
            numeric_value=numeric_val,
            reason=str(fdata.get("reason") or ""),
            unavailable=bool(fdata.get("unavailable")),
        )

    if scoring_cfg.factor_weights.get("report_count", 0) > 0:
        confirmed_count = _count_confirmed_duplicates(session, primary.id)
        rating_label, fallback_val = _rate_report_count(confirmed_count)
        factor_inputs["report_count"] = _rating_with_fallback(
            scoring_cfg,
            rating=rating_label,
            fallback_numeric=fallback_val,
            reason=f"{confirmed_count} confirmed duplicate report(s) linked to this complaint.",
        )

    result = scoring.calculate_priority(scoring_cfg, cfg_version.id, factor_inputs)
    if result.missing_factors:
        return

    before: dict[str, Any] = {
        "score": str(assessment.score),
        "level": assessment.level,
    }
    assessment.factors = dict(result.factors)
    assessment.score = result.score
    assessment.level = result.level
    assessment.config_version_id = result.config_version_id
    primary.priority_score = result.score
    primary.priority_level = result.level

    after: dict[str, Any] = {
        "score": str(result.score),
        "level": result.level,
    }
    active_wo = session.scalars(
        select(WorkOrder)
        .where(
            WorkOrder.complaint_id == primary.id,
            WorkOrder.status.in_(ACTIVE_WORK_ORDER_STATUSES),
        )
        .with_for_update()
    ).first()
    if active_wo is not None:
        before["work_order_id"] = active_wo.id
        before["work_order_priority"] = active_wo.priority_level
        active_wo.priority_level = result.level
        after["work_order_id"] = active_wo.id
        after["work_order_priority"] = result.level

    audit.record(
        session,
        action="priority.recalculate",
        entity_type="complaint",
        entity_id=primary.id,
        actor=actor,
        before=before,
        after=after,
        reason="Confirmed duplicate linked",
    )


def _paused_run_exists(session: Session, task: ReviewTask) -> bool:
    """Whether there is an AI run waiting that approving or editing could continue."""
    if task.workflow_run_id is None:
        return False
    run = session.get(WorkflowRun, task.workflow_run_id)
    return run is not None and run.status in ACTIVE_RUN_STATUSES


def _suggested_department(session: Session, task: ReviewTask) -> int | None:
    output = session.scalars(
        select(AgentRun.output)
        .where(
            AgentRun.workflow_run_id == task.workflow_run_id,
            AgentRun.agent == "department",
            AgentRun.outcome == "ok",
        )
        .order_by(AgentRun.id.desc())
        .limit(1)
    ).first()
    return output.get("department_id") if output else None


def _check_can_continue(
    session: Session, task: ReviewTask, decision: str, edits: Mapping[str, Any]
) -> None:
    """Refuse an approval or edit that the paused run could not act on."""
    if not _paused_run_exists(session, task):
        raise ValidationFailedError(
            fields={
                "decision": "There is no paused AI run to continue. Assign the complaint "
                "manually, ask the citizen for information, or reject it."
            }
        )
    reasons = task.reasons or []
    # "site_inspection" goes on with the provisional score and leaves the unknown factors for
    # the department to record on site.
    rated = any(
        edits.get(key) for key in ("priority_level", "factor_ratings", "factors", "site_inspection")
    )
    if "missing_factor" in reasons and not rated:
        raise ValidationFailedError(
            fields={
                "decision": "A scoring factor is unknown. Edit to fill it in, "
                "or send it for site inspection."
            }
        )
    if (
        "no_or_multiple_departments" in reasons
        and edits.get("department_id") is None
        and _suggested_department(session, task) is None
    ):
        raise ValidationFailedError(
            fields={"decision": "No department was matched. Edit and choose a department."}
        )
    drafted = any(
        edits.get(key) for key in ("work_order_draft", "work_order_title", "work_order_summary")
    )
    if decision == "edit" and drafted and task.step != "resolution":
        raise ValidationFailedError(
            fields={"edits": "There is no work order draft to edit at this step."}
        )


def decide_review_task(
    session: Session,
    *,
    review_id: int,
    actor: User,
    decision: str,
    reason: str | None = None,
    edits: dict[str, Any] | None = None,
    primary_complaint_id: int | None = None,
    question: str | None = None,
    department_id: int | None = None,
    work_order_title: str | None = None,
    work_order_summary: str | None = None,
) -> ReviewTask:
    """Record a staff/admin review decision, audit it, and enqueue workflow resume if needed."""
    if scope_for(actor.role, Permission.DECIDE_REVIEW_TASKS) is Scope.NONE:
        raise PermissionDeniedError()

    if decision not in REVIEW_DECISIONS:
        raise ValidationFailedError(fields={"decision": "Choose a valid review decision."})

    if (
        decision == "confirm_duplicate"
        and scope_for(actor.role, Permission.REJECT_OR_CONFIRM_DUPLICATE) is Scope.NONE
    ):
        raise PermissionDeniedError()

    task = session.scalars(
        select(ReviewTask).where(ReviewTask.id == review_id).with_for_update()
    ).first()
    if task is None:
        raise NotFoundError("That review task does not exist.")
    if task.status != "open":
        raise ConflictError(
            "This review task has already been decided.",
            code="already_decided",
        )

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == task.complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    if complaint.status in lifecycle.TERMINAL:
        raise ConflictError(
            "This complaint is already in a final status.",
            code="invalid_transition",
        )

    clean_reason = _clean_text(reason)
    now = datetime.now(UTC)
    before_task = {"status": task.status, "decision": task.decision}

    normalized_edits: dict[str, Any] | None = None
    if edits is not None or (
        decision == "edit"
        and any(v is not None for v in (department_id, work_order_title, work_order_summary))
    ):
        merged_edits: dict[str, Any] = deepcopy(dict(edits)) if edits else {}
        if decision == "edit":
            if department_id is not None and "department_id" not in merged_edits:
                merged_edits["department_id"] = department_id
            if work_order_title is not None:
                draft = dict(merged_edits.get("work_order_draft") or {})
                draft.setdefault("title", work_order_title)
                merged_edits["work_order_draft"] = draft
            if work_order_summary is not None:
                draft = dict(merged_edits.get("work_order_draft") or {})
                draft.setdefault("summary", work_order_summary)
                merged_edits["work_order_draft"] = draft
        if merged_edits:
            normalized_edits = _validate_and_normalize_edits(
                session,
                complaint=complaint,
                edits=merged_edits,
                clean_reason=clean_reason,
            )

    if decision in ("approve", "edit"):
        _check_can_continue(session, task, decision, normalized_edits or {})
        if "possible_duplicate" in (task.reasons or []):
            # Carrying on with the complaint means staff judged it not to be a duplicate.
            for candidate in session.scalars(
                select(DuplicateCandidate).where(
                    DuplicateCandidate.complaint_id == complaint.id,
                    DuplicateCandidate.decision == "pending",
                )
            ):
                candidate.decision = "dismissed"
                candidate.decided_by = actor.id
                candidate.decided_at = now
    if decision == "decline_reopen" and "reopen_requested" not in (task.reasons or []):
        raise ValidationFailedError(
            fields={"decision": "The citizen has not asked to reopen this complaint."}
        )

    if decision == "approve":
        if normalized_edits:
            _apply_edits_to_models(
                session,
                complaint=complaint,
                edits=normalized_edits,
                actor=actor,
                clean_reason=clean_reason,
                now=now,
            )
        task.status = "decided"
        task.decision = "approve"
        task.decision_reason = clean_reason
        task.edits = normalized_edits
        task.reviewer_id = actor.id
        task.decided_at = now
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="PROCESSING",
            actor=actor,
            reason=clean_reason,
            commit=False,
        )

    elif decision == "edit":
        if not normalized_edits:
            raise ValidationFailedError(fields={"edits": "Provide at least one field to update."})
        _apply_edits_to_models(
            session,
            complaint=complaint,
            edits=normalized_edits,
            actor=actor,
            clean_reason=clean_reason,
            now=now,
        )
        task.status = "decided"
        task.decision = "edit"
        task.decision_reason = clean_reason
        task.edits = normalized_edits
        task.reviewer_id = actor.id
        task.decided_at = now
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="PROCESSING",
            actor=actor,
            reason=clean_reason,
            commit=False,
        )

    elif decision == "reject":
        if clean_reason is None:
            raise ValidationFailedError(fields={"reason": "A reason is required."})
        task.status = "decided"
        task.decision = "reject"
        task.decision_reason = clean_reason
        task.edits = None
        task.reviewer_id = actor.id
        task.decided_at = now
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="REJECTED",
            actor=actor,
            reason=clean_reason,
            commit=False,
        )
        work_order_service.handle_duplicate_cascade(
            session, primary_complaint_id=complaint.id, actor=actor, commit=False
        )
        _close_active_runs_and_open_items(
            session, complaint_id=complaint.id, exclude_task_id=task.id
        )

    elif decision == "confirm_duplicate":
        raw_primary = (
            primary_complaint_id
            if primary_complaint_id is not None
            else (edits.get("primary_complaint_id") if edits else None)
        )
        if not _is_int_id(raw_primary):
            raise ValidationFailedError(
                fields={"primary_complaint_id": "Choose the primary complaint."}
            )
        if raw_primary == complaint.id:
            raise ValidationFailedError(
                fields={"primary_complaint_id": "A complaint cannot be a duplicate of itself."}
            )
        primary = session.scalars(
            select(Complaint).where(Complaint.id == raw_primary).with_for_update()
        ).first()
        if primary is None:
            raise ValidationFailedError(
                fields={"primary_complaint_id": "That primary complaint does not exist."}
            )
        if primary.status == "DUPLICATE" or primary.primary_complaint_id is not None:
            raise ValidationFailedError(
                fields={
                    "primary_complaint_id": "Cannot link to a complaint that is itself a duplicate."
                }
            )
        if primary.status in ("REJECTED", "WITHDRAWN"):
            raise ValidationFailedError(
                fields={"primary_complaint_id": "Cannot link to a rejected or withdrawn complaint."}
            )

        complaint.primary_complaint_id = primary.id
        # Its own duplicates follow it, so none links to a duplicate (BR-05).
        for child in session.scalars(
            select(Complaint)
            .where(Complaint.primary_complaint_id == complaint.id, Complaint.id != primary.id)
            .with_for_update()
        ):
            child.primary_complaint_id = primary.id
            audit.record(
                session,
                action="complaint.duplicate_relink",
                entity_type="complaint",
                entity_id=child.id,
                actor=actor,
                before={"primary_complaint_id": complaint.id},
                after={"primary_complaint_id": primary.id},
            )
        candidate_rows = list(
            session.scalars(
                select(DuplicateCandidate)
                .where(DuplicateCandidate.complaint_id == complaint.id)
                .with_for_update()
            )
        )
        matched_candidate = False
        for cand in candidate_rows:
            if cand.candidate_id == primary.id:
                cand.decision = "confirmed"
                cand.decided_by = actor.id
                cand.decided_at = now
                matched_candidate = True
            elif cand.decision == "pending":
                cand.decision = "dismissed"
                cand.decided_by = actor.id
                cand.decided_at = now
        if not matched_candidate:
            session.add(
                DuplicateCandidate(
                    complaint_id=complaint.id,
                    candidate_id=primary.id,
                    candidate_is_open=primary.status not in ("CLOSED", "WITHDRAWN"),
                    decision="confirmed",
                    decided_by=actor.id,
                    decided_at=now,
                )
            )
        session.flush()

        task.status = "decided"
        task.decision = "confirm_duplicate"
        task.decision_reason = clean_reason
        task.edits = {"primary_complaint_id": primary.id}
        task.reviewer_id = actor.id
        task.decided_at = now
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="DUPLICATE",
            actor=actor,
            reason=clean_reason,
            commit=False,
        )
        _close_active_runs_and_open_items(
            session, complaint_id=complaint.id, exclude_task_id=task.id
        )
        _recalculate_primary_priority_after_duplicate(session, primary=primary, actor=actor)

    elif decision == "request_information":
        raw_question = (
            question if question is not None else (edits.get("question") if edits else None)
        )
        clean_question = _clean_text(raw_question) if isinstance(raw_question, str) else None
        if clean_question is None:
            raise ValidationFailedError(fields={"question": "Enter a question for the citizen."})

        task.status = "decided"
        task.decision = "request_information"
        task.decision_reason = clean_reason
        task.edits = {"question": clean_question}
        task.reviewer_id = actor.id
        task.decided_at = now
        open_information_request(
            session,
            complaint_id=complaint.id,
            question=clean_question,
            requested_by=actor,
            dedupe_key=f"review_info:{task.id}",
            commit=False,
        )

    elif decision == "assign_manually":
        raw_dept = (
            department_id
            if department_id is not None
            else (edits.get("department_id") if edits else None)
        )
        raw_title = (
            work_order_title
            if work_order_title is not None
            else (edits.get("work_order_title", edits.get("title")) if edits else None)
        )
        raw_summary = (
            work_order_summary
            if work_order_summary is not None
            else (edits.get("work_order_summary", edits.get("summary")) if edits else None)
        )
        fields: dict[str, str] = {}
        if not _is_int_id(raw_dept):
            fields["department_id"] = "Choose an active department."
        if not isinstance(raw_title, str) or not raw_title.strip():
            fields["work_order_title"] = "Enter a work order title."
        if not isinstance(raw_summary, str) or not raw_summary.strip():
            fields["work_order_summary"] = "Enter a work order summary."
        if (
            fields
            or not isinstance(raw_dept, int)
            or not isinstance(raw_title, str)
            or not isinstance(raw_summary, str)
        ):
            raise ValidationFailedError(fields=fields)

        raw_priority = edits.get("priority_level") if edits else None
        prio = (
            str(raw_priority)
            if raw_priority is not None
            else (complaint.priority_level or "medium")
        )
        raw_cat = edits.get("category_id") if edits else None
        cat_id = int(raw_cat) if _is_int_id(raw_cat) else None

        task.status = "decided"
        task.decision = "assign_manually"
        task.decision_reason = clean_reason
        task.edits = {
            "department_id": raw_dept,
            "work_order_title": raw_title.strip(),
            "work_order_summary": raw_summary.strip(),
            "priority_level": prio,
            **({"category_id": cat_id} if cat_id is not None else {}),
        }
        task.reviewer_id = actor.id
        task.decided_at = now

        work_order_service.create_manual_work_order(
            session,
            complaint_id=complaint.id,
            department_id=raw_dept,
            title=raw_title,
            summary=raw_summary,
            priority_level=prio,
            actor=actor,
            reason=clean_reason,
            category_id=cat_id,
            commit=False,
        )
        _close_active_runs_and_open_items(
            session, complaint_id=complaint.id, exclude_task_id=task.id
        )

    elif decision == "decline_reopen":
        if clean_reason is None:
            raise ValidationFailedError(fields={"reason": "A reason is required."})
        task.status = "decided"
        task.decision = "decline_reopen"
        task.decision_reason = clean_reason
        task.edits = None
        task.reviewer_id = actor.id
        task.decided_at = now
        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="CLOSED",
            actor=actor,
            reason=clean_reason,
            commit=False,
        )
        _close_active_runs_and_open_items(
            session, complaint_id=complaint.id, exclude_task_id=task.id
        )

    session.flush()
    audit.record(
        session,
        action="review_task.decide",
        entity_type="review_task",
        entity_id=task.id,
        actor=actor,
        before=before_task,
        after={
            "status": task.status,
            "decision": task.decision,
            "complaint_id": complaint.id,
            "workflow_run_id": task.workflow_run_id,
            "edits": task.edits,
        },
        reason=clean_reason,
    )
    session.flush()

    if decision in ("approve", "edit"):
        queue.enqueue(
            session,
            "resume_workflow",
            {
                "complaint_id": complaint.id,
                "workflow_run_id": task.workflow_run_id,
                "review_task_id": task.id,
                "request_id": request_id_var.get(),
            },
            dedupe_key=f"resume_workflow:{task.workflow_run_id}:{task.id}",
        )

    session.commit()
    session.refresh(task)
    return task


def submit_information_reply(
    session: Session,
    settings: Settings,
    storage: FileStorage,
    *,
    complaint_id: int,
    citizen: User,
    reply_text: str,
    incoming_files: list[IncomingFile] | None = None,
) -> Complaint:
    """Record a citizen's answer to an open information request and resume processing (P9-T11)."""
    clean_reply = _clean_text(normalize_text(reply_text)) if reply_text else None
    raw_files = incoming_files or []
    if clean_reply is None and not raw_files:
        raise ValidationFailedError(
            fields={"reply_text": "Enter a reply or attach at least one file."}
        )

    checked_files = []
    if raw_files:
        try:
            checked_files = check_files(raw_files, settings)
        except UploadProblemError as problem:
            raise ValidationFailedError(
                problem.message, code=problem.code, fields={"files": problem.message}
            ) from problem

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    if citizen.role != "citizen" or complaint.citizen_id != citizen.id:
        raise PermissionDeniedError()
    if complaint.status != "NEEDS_INFO":
        raise ConflictError(
            f"This complaint is currently {complaint.status} and is not waiting for information.",
            code="invalid_transition",
        )

    stored_keys: list[str] = []
    try:
        for item in checked_files:
            key = new_storage_key("complaints", item.type.extension)
            storage.save(key, item.data)
            stored_keys.append(key)
            session.add(
                ComplaintFile(
                    complaint_id=complaint.id,
                    uploaded_by=citizen.id,
                    storage_key=key,
                    original_name=item.name,
                    content_type=item.type.content_type,
                    media_kind=item.type.media_kind,
                    size_bytes=len(item.data),
                    checksum_sha256=sha256_hex(item.data),
                    purpose="complaint",
                )
            )

        now = datetime.now(UTC)
        open_requests = list(
            session.scalars(
                select(InformationRequest)
                .where(
                    InformationRequest.complaint_id == complaint.id,
                    InformationRequest.status == "open",
                )
                .order_by(InformationRequest.id.asc())
                .with_for_update()
            )
        )
        stored_reply = clean_reply or "(Files attached)"
        for req in open_requests:
            req.status = "answered"
            req.reply = stored_reply
            req.replied_at = now

        lifecycle.change_status(
            session,
            complaint_id=complaint.id,
            to_status="PROCESSING",
            actor=citizen,
            commit=False,
        )

        audit.record(
            session,
            action="information_request.reply",
            entity_type="complaint",
            entity_id=complaint.id,
            actor=citizen,
            after={
                "information_request_ids": [req.id for req in open_requests],
                "files_added": len(checked_files),
            },
        )
        session.flush()

        cycle_token = str(open_requests[-1].id) if open_requests else uuid4().hex
        queue.enqueue(
            session,
            "process_complaint",
            {
                "complaint_id": complaint.id,
                "information_reply": stored_reply,
                "request_id": request_id_var.get(),
            },
            dedupe_key=f"process_complaint:{complaint.id}:reply:{cycle_token}",
        )
        session.commit()
    except Exception:
        session.rollback()
        for key in stored_keys:
            storage.delete(key)
        raise

    session.refresh(complaint)
    return complaint


def cancel_active_workflow_for_withdrawal(
    session: Session,
    complaint_id: int,
    *,
    commit: bool = False,
) -> None:
    """Cancel active/waiting runs, open review tasks, and open info requests on withdrawal."""
    _close_active_runs_and_open_items(session, complaint_id=complaint_id)
    session.flush()
    if commit:
        session.commit()


__all__ = [
    "cancel_active_workflow_for_withdrawal",
    "decide_review_task",
    "enrich_review_queue",
    "get_review_detail",
    "list_review_queue",
    "open_information_request",
    "open_review_task",
    "serialize_review_task",
    "submit_information_reply",
]
