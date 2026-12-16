"""Durable workflow execution and HITL resume orchestration (P9-T07)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import mask_pii
from app.core.config import Settings
from app.core.errors import NotFoundError
from app.db.models import (
    Complaint,
    ComplaintFile,
    DuplicateCandidate,
    InformationRequest,
    ReviewTask,
    User,
    WorkflowRun,
)
from app.db.models.constants import ACTIVE_RUN_STATUSES
from app.llm.client import LLMClientAPI, get_llm_client
from app.processing.pipeline import build_unified_input
from app.schemas.configuration import ReviewConfig
from app.services import configuration, lifecycle, review, work_order
from app.workflow.checkpoints import libpq_dsn, postgres_checkpointer, setup_checkpoint_schema
from app.workflow.graph import GRAPH_VERSION
from app.workflow.nodes import build_durable_graph
from app.workflow.routing import DEFAULT_REVIEW_CONFIG
from app.workflow.state import (
    WorkflowState,
    effective_category_id,
    effective_department_id,
    effective_priority_level,
    effective_work_order_draft,
    make_initial_state,
)

logger = logging.getLogger("app.workflow.runner")

_SCHEMA_SETUP_LOCK = threading.Lock()
_INITIALIZED_CHECKPOINT_DSNS: set[str] = set()


def _ensure_checkpoint_schema(database_url: str) -> None:
    """Create and migrate the LangGraph checkpoint schema at most once per DSN per process."""
    dsn = libpq_dsn(database_url)
    if dsn in _INITIALIZED_CHECKPOINT_DSNS:
        return
    with _SCHEMA_SETUP_LOCK:
        if dsn in _INITIALIZED_CHECKPOINT_DSNS:
            return
        setup_checkpoint_schema(database_url)
        _INITIALIZED_CHECKPOINT_DSNS.add(dsn)


def _resolve_pilot_review_all(session: Session) -> bool:
    version = configuration.get_active(session, "review")
    if version is not None and isinstance(version.content, Mapping):
        cfg = ReviewConfig.model_validate(dict(version.content))
        return bool(cfg.review_every_work_order)
    return bool(DEFAULT_REVIEW_CONFIG.review_every_work_order)


def _masked(value: Any) -> Any:
    """Text without phone numbers and emails, for everything that goes into a checkpoint."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, Mapping):
        return {key: _masked(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_masked(item) for item in value]
    return value


def _build_initial_workflow_state(
    session: Session,
    *,
    complaint: Complaint,
    workflow_run: WorkflowRun,
) -> WorkflowState:
    unified = build_unified_input(session, complaint)
    file_ids = list(
        session.scalars(
            select(ComplaintFile.id)
            .where(ComplaintFile.complaint_id == complaint.id)
            .order_by(ComplaintFile.id.asc())
        )
    )
    return make_initial_state(
        complaint_id=complaint.id,
        reference=complaint.reference,
        workflow_run_id=workflow_run.id,
        graph_version=workflow_run.graph_version,
        thread_id=str(workflow_run.thread_id),
        description=_masked(complaint.description),
        suggested_category_id=complaint.suggested_category_id,
        parts=_masked([part.model_dump() for part in unified.parts]),
        file_ids=file_ids,
        latitude=complaint.latitude,
        longitude=complaint.longitude,
        location_source=complaint.location_source,
        location_accuracy_m=(
            float(complaint.location_accuracy_m)
            if complaint.location_accuracy_m is not None
            else None
        ),
        address_text=_masked(complaint.address_text),
        area_id=complaint.area_id,
        pilot_review_all=_resolve_pilot_review_all(session),
    )


def _build_info_resume_payload(session: Session, complaint: Complaint) -> dict[str, Any]:
    latest_answered = session.scalars(
        select(InformationRequest)
        .where(
            InformationRequest.complaint_id == complaint.id,
            InformationRequest.status == "answered",
        )
        .order_by(InformationRequest.replied_at.desc().nulls_last(), InformationRequest.id.desc())
        .limit(1)
    ).first()
    reply_text = latest_answered.reply if latest_answered and latest_answered.reply else ""
    unified = build_unified_input(session, complaint)
    file_parts = [part.model_dump() for part in unified.parts if part.file_id is not None]
    file_ids = list(
        session.scalars(
            select(ComplaintFile.id)
            .where(ComplaintFile.complaint_id == complaint.id)
            .order_by(ComplaintFile.id.asc())
        )
    )
    return {
        "reply": _masked(reply_text),
        "parts": _masked(file_parts),
        "file_ids": file_ids,
    }


def _build_review_resume_payload(task: ReviewTask) -> dict[str, Any]:
    edits = dict(task.edits) if isinstance(task.edits, Mapping) else None
    raw_draft = edits.get("work_order_draft") if isinstance(edits, Mapping) else None
    draft: Mapping[str, Any] = raw_draft if isinstance(raw_draft, Mapping) else {}
    return {
        "review_task_id": task.id,
        "decision": task.decision,
        "decision_reason": task.decision_reason,
        "edits": edits,
        "reviewer_id": task.reviewer_id,
        "decided_at": task.decided_at.isoformat() if task.decided_at is not None else None,
        "question": edits.get("question") if isinstance(edits, Mapping) else None,
        "department_id": edits.get("department_id") if isinstance(edits, Mapping) else None,
        "primary_complaint_id": (
            edits.get("primary_complaint_id") if isinstance(edits, Mapping) else None
        ),
        "work_order_title": (
            draft.get("title")
            or (edits.get("work_order_title") if isinstance(edits, Mapping) else None)
            or (edits.get("title") if isinstance(edits, Mapping) else None)
        ),
        "work_order_summary": (
            draft.get("summary")
            or (edits.get("work_order_summary") if isinstance(edits, Mapping) else None)
            or (edits.get("summary") if isinstance(edits, Mapping) else None)
        ),
    }


def _save_duplicate_suggestions(
    session: Session, *, complaint_id: int, state: WorkflowState
) -> None:
    """Record the agent's possible duplicates so staff can confirm or dismiss them (FR-27)."""
    verification = state.get("verification") or {}
    suggested = verification.get("possible_duplicate_ids") or []
    nearby = {item["complaint_id"]: item for item in verification.get("nearby_open") or []}
    known = set(
        session.scalars(
            select(DuplicateCandidate.candidate_id).where(
                DuplicateCandidate.complaint_id == complaint_id
            )
        )
    )
    for candidate_id in suggested:
        if candidate_id in known or candidate_id == complaint_id:
            continue
        match = nearby.get(candidate_id) or {}
        session.add(
            DuplicateCandidate(
                complaint_id=complaint_id,
                candidate_id=candidate_id,
                distance_m=match.get("distance_m"),
                candidate_is_open=True,
            )
        )


def _make_callbacks(
    session: Session,
    *,
    complaint: Complaint,
    workflow_run: WorkflowRun,
) -> tuple[Any, Any, Any]:
    def _on_open_review(callback_state: WorkflowState) -> int:
        control = callback_state.get("control") or {}
        identity = callback_state.get("identity") or {}
        cid = int(identity.get("complaint_id") or complaint.id)
        run_id = int(identity.get("workflow_run_id") or workflow_run.id)
        _save_duplicate_suggestions(session, complaint_id=cid, state=callback_state)
        task = review.open_review_task(
            session,
            complaint_id=cid,
            workflow_run_id=run_id,
            step=str(control.get("review_step") or control.get("current_step") or "complaint"),
            reasons=list(control.get("review_reasons") or []),
            detail=control.get("review_detail"),
            dedupe_key=control.get("review_dedupe_key"),
            commit=True,
        )
        return task.id

    def _on_open_info_request(callback_state: WorkflowState) -> int:
        control = callback_state.get("control") or {}
        identity = callback_state.get("identity") or {}
        decisions = callback_state.get("decisions") or []
        cid = int(identity.get("complaint_id") or complaint.id)

        if decisions:
            last_decision = decisions[-1]
            if (
                isinstance(last_decision, Mapping)
                and last_decision.get("decision") == "request_information"
                and last_decision.get("review_task_id") is not None
            ):
                existing = session.scalars(
                    select(InformationRequest).where(
                        InformationRequest.dedupe_key
                        == f"review_info:{last_decision['review_task_id']}"
                    )
                ).first()
                if existing is not None:
                    return existing.id

        raw_requester = control.get("info_requested_by")
        requested_by = (
            int(raw_requester)
            if isinstance(raw_requester, int) and not isinstance(raw_requester, bool)
            else None
        )
        req = review.open_information_request(
            session,
            complaint_id=cid,
            question=str(
                control.get("info_question")
                or "Please provide additional details so we can process your complaint."
            ),
            requested_by=requested_by,
            dedupe_key=control.get("info_dedupe_key"),
            commit=True,
        )
        return req.id

    def _on_create_work_order(callback_state: WorkflowState) -> int | None:
        identity = callback_state.get("identity") or {}
        cid = int(identity.get("complaint_id") or complaint.id)
        run_id = int(identity.get("workflow_run_id") or workflow_run.id)

        dept_id = effective_department_id(callback_state)
        if dept_id is None:
            raise ValueError("Cannot create work order without an assigned department.")

        draft = effective_work_order_draft(callback_state) or {}
        inputs = callback_state.get("inputs") or {}

        raw_title = draft.get("title") or draft.get("work_order_title")
        title = (
            str(raw_title).strip()
            if isinstance(raw_title, str) and raw_title.strip()
            else f"Work order for complaint {identity.get('reference') or cid}"
        )

        raw_summary = (
            draft.get("summary") or draft.get("work_order_summary") or inputs.get("description")
        )
        summary = (
            str(raw_summary).strip()
            if isinstance(raw_summary, str) and raw_summary.strip()
            else title
        )

        recommended_actions: list[str] = []
        raw_actions = draft.get("recommended_actions")
        if isinstance(raw_actions, Sequence) and not isinstance(raw_actions, str | bytes):
            for item in raw_actions:
                if isinstance(item, str) and item.strip():
                    recommended_actions.append(item.strip())
                elif isinstance(item, Mapping):
                    action_text = item.get("action")
                    if isinstance(action_text, str) and action_text.strip():
                        recommended_actions.append(action_text.strip())

        cited_chunk_ids: list[int] = []
        raw_cids = draft.get("cited_chunk_ids")
        if not isinstance(raw_cids, Sequence) or isinstance(raw_cids, str | bytes):
            res_section = callback_state.get("resolution")
            raw_cids = (
                res_section.get("cited_chunk_ids") if isinstance(res_section, Mapping) else None
            )
        if isinstance(raw_cids, Sequence) and not isinstance(raw_cids, str | bytes):
            for raw_cid in raw_cids:
                if isinstance(raw_cid, int) and not isinstance(raw_cid, bool):
                    cited_chunk_ids.append(raw_cid)

        priority_level = effective_priority_level(callback_state) or "medium"

        priority_score: Decimal | None = None
        prio_section = callback_state.get("prioritization")
        if isinstance(prio_section, Mapping) and prio_section.get("score") is not None:
            try:
                priority_score = Decimal(str(prio_section["score"]))
            except (InvalidOperation, ValueError, TypeError):
                priority_score = None

        category_id = effective_category_id(callback_state)

        current_complaint = session.get(Complaint, cid)
        actor: User | None = None
        if current_complaint is not None and current_complaint.status == "UNDER_REVIEW":
            decisions = callback_state.get("decisions") or []
            for entry in reversed(decisions):
                if isinstance(entry, Mapping) and entry.get("reviewer_id") is not None:
                    actor = session.get(User, int(entry["reviewer_id"]))
                    if actor is not None:
                        break

        wo = work_order.create_work_order_from_run(
            session,
            complaint_id=cid,
            workflow_run_id=run_id,
            department_id=dept_id,
            title=title,
            summary=summary,
            recommended_actions=recommended_actions,
            priority_level=priority_level,
            priority_score=priority_score,
            category_id=category_id,
            cited_chunk_ids=cited_chunk_ids,
            actor=actor,
            commit=True,
        )
        return wo.id if wo is not None else None

    return _on_open_review, _on_open_info_request, _on_create_work_order


def _finalize_run_from_result(
    session: Session,
    *,
    compiled: CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState],
    config: RunnableConfig,
    workflow_run: WorkflowRun,
    complaint: Complaint,
    result: Any,
) -> WorkflowRun:
    interrupts = result.get("__interrupt__") if isinstance(result, Mapping) else None
    snapshot = compiled.get_state(config)
    next_nodes = tuple(snapshot.next or ())

    session.refresh(workflow_run)
    session.refresh(complaint)

    if workflow_run.status == "cancelled":
        if workflow_run.finished_at is None:
            workflow_run.finished_at = datetime.now(UTC)
        session.commit()
        session.refresh(workflow_run)
        return workflow_run

    control = result.get("control") if isinstance(result, Mapping) else None
    control_step = control.get("current_step") if isinstance(control, Mapping) else None

    if interrupts or next_nodes:
        workflow_run.status = "waiting"
        step_name = str(next_nodes[0]) if next_nodes else str(control_step or "waiting")
        workflow_run.current_step = step_name[:50]
        workflow_run.finished_at = None
    elif complaint.status == "WITHDRAWN":
        workflow_run.status = "cancelled"
        workflow_run.current_step = str(control_step)[:50] if control_step else "cancelled"
        workflow_run.finished_at = workflow_run.finished_at or datetime.now(UTC)
    else:
        workflow_run.status = "completed"
        workflow_run.current_step = str(control_step)[:50] if control_step else "completed"
        workflow_run.finished_at = datetime.now(UTC)

    session.commit()
    session.refresh(workflow_run)
    return workflow_run


def _handle_unhandled_run_error(
    session: Session,
    *,
    workflow_run_id: int,
    complaint_id: int,
    exc: Exception,
) -> WorkflowRun | None:
    logger.exception(
        "workflow_unhandled_error",
        extra={"workflow_run_id": workflow_run_id, "complaint_id": complaint_id},
    )
    session.rollback()
    failed_run = session.get(WorkflowRun, workflow_run_id)
    current_complaint = session.get(Complaint, complaint_id)

    if failed_run is not None:
        failed_run.status = "failed"
        failed_run.finished_at = datetime.now(UTC)

    if current_complaint is not None and current_complaint.status not in lifecycle.TERMINAL:
        detail = str(exc).strip()[:1000] or type(exc).__name__
        review.open_review_task(
            session,
            complaint_id=current_complaint.id,
            workflow_run_id=workflow_run_id,
            step=failed_run.current_step if failed_run is not None else "workflow",
            reasons=["workflow_error"],
            detail=detail,
            dedupe_key=f"workflow_error:{workflow_run_id}",
            commit=False,
        )

    session.commit()
    if failed_run is not None:
        session.refresh(failed_run)
    return failed_run


def _resume_from_review_task(
    session: Session,
    *,
    compiled: CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState],
    config: RunnableConfig,
    complaint: Complaint,
    task: ReviewTask,
) -> Any:
    result = compiled.invoke(
        Command(resume=_build_review_resume_payload(task)),
        config=config,
    )
    if task.decision == "request_information":
        after_review = compiled.get_state(config)
        if tuple(after_review.next or ()) == ("wait_info",):
            session.refresh(complaint)
            if complaint.status == "PROCESSING":
                result = compiled.invoke(
                    Command(resume=_build_info_resume_payload(session, complaint)),
                    config=config,
                )
    return result


def _resume_existing_checkpoint(
    session: Session,
    *,
    compiled: CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState],
    config: RunnableConfig,
    workflow_run: WorkflowRun,
    complaint: Complaint,
    initial_state_on_empty: bool = False,
) -> tuple[Any, bool]:
    """Resume from saved checkpoint; returns ``(result, still_waiting)``.

    A pause is only answered by the decision or reply that belongs to it, never by an earlier one.
    """

    def _still_waiting(step: str) -> tuple[None, bool]:
        workflow_run.status = "waiting"
        workflow_run.current_step = step
        session.commit()
        session.refresh(workflow_run)
        return None, True

    snapshot = compiled.get_state(config)
    next_nodes = tuple(snapshot.next or ())
    control = (snapshot.values or {}).get("control") or {}
    if next_nodes == ("wait_review",):
        task_id = control.get("review_task_id")
        task = session.get(ReviewTask, task_id) if task_id is not None else None
        if task is None or task.status != "decided":
            return _still_waiting("wait_review")
        return (
            _resume_from_review_task(
                session, compiled=compiled, config=config, complaint=complaint, task=task
            ),
            False,
        )
    if next_nodes == ("wait_info",):
        request_id = control.get("info_request_id")
        request = session.get(InformationRequest, request_id) if request_id is not None else None
        if request is None or request.status != "answered":
            return _still_waiting("wait_info")
        return (
            compiled.invoke(
                Command(resume=_build_info_resume_payload(session, complaint)),
                config=config,
            ),
            False,
        )
    if next_nodes or not initial_state_on_empty:
        return compiled.invoke(None, config=config), False

    initial_state = _build_initial_workflow_state(
        session, complaint=complaint, workflow_run=workflow_run
    )
    return compiled.invoke(initial_state, config=config), False


def run_complaint_workflow(
    session: Session,
    *,
    complaint_id: int,
    settings: Settings,
    llm_client: LLMClientAPI | None = None,
) -> WorkflowRun | None:
    """Start a durable complaint workflow or resume a waiting one after a citizen reply (P9-T07)."""
    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None or complaint.status in lifecycle.TERMINAL:
        return None

    existing_run = session.scalars(
        select(WorkflowRun)
        .where(
            WorkflowRun.complaint_id == complaint.id,
            WorkflowRun.status.in_(ACTIVE_RUN_STATUSES),
        )
        .order_by(WorkflowRun.id.desc())
        .with_for_update()
    ).first()

    if existing_run is not None and existing_run.status == "waiting":
        if complaint.status == "UNDER_REVIEW":
            return existing_run
        workflow_run = existing_run
        is_existing_run = True
    elif existing_run is not None:
        workflow_run = existing_run
        is_existing_run = True
    else:
        workflow_run = WorkflowRun(
            complaint_id=complaint.id,
            graph_version=GRAPH_VERSION,
            status="running",
            current_step="start",
        )
        session.add(workflow_run)
        session.flush()
        is_existing_run = False

    workflow_run.status = "running"
    session.commit()
    # Creating the checkpoint tables uses CREATE INDEX CONCURRENTLY, which waits for every open
    # transaction. It must run before the refresh below opens one, or it waits on itself.
    _ensure_checkpoint_schema(settings.database_url)
    session.refresh(workflow_run)
    session.refresh(complaint)

    resolved_llm = llm_client if llm_client is not None else get_llm_client(settings)
    config: RunnableConfig = {"configurable": {"thread_id": str(workflow_run.thread_id)}}

    on_open_review, on_open_info_request, on_create_work_order = _make_callbacks(
        session, complaint=complaint, workflow_run=workflow_run
    )

    try:
        with postgres_checkpointer(settings.database_url) as checkpointer:
            compiled = build_durable_graph(
                session=session,
                settings=settings,
                llm_client=resolved_llm,
                checkpointer=checkpointer,
                on_open_review=on_open_review,
                on_open_info_request=on_open_info_request,
                on_create_work_order=on_create_work_order,
            )

            if is_existing_run:
                result, still_waiting = _resume_existing_checkpoint(
                    session,
                    compiled=compiled,
                    config=config,
                    workflow_run=workflow_run,
                    complaint=complaint,
                    initial_state_on_empty=True,
                )
                if still_waiting:
                    return workflow_run
            else:
                initial_state = _build_initial_workflow_state(
                    session, complaint=complaint, workflow_run=workflow_run
                )
                result = compiled.invoke(initial_state, config=config)

            return _finalize_run_from_result(
                session,
                compiled=compiled,
                config=config,
                workflow_run=workflow_run,
                complaint=complaint,
                result=result,
            )
    except Exception as exc:
        return _handle_unhandled_run_error(
            session,
            workflow_run_id=workflow_run.id,
            complaint_id=complaint.id,
            exc=exc,
        )


def resume_complaint_workflow(
    session: Session,
    *,
    workflow_run_id: int,
    review_id: int | None = None,
    settings: Settings,
    llm_client: LLMClientAPI | None = None,
) -> WorkflowRun | None:
    """Resume a checkpointed ``WorkflowRun`` after a review decision or citizen reply (P9-T07).

    ``review_id`` only checks that the queued job makes sense; the checkpoint itself says which
    decision it is waiting for, so a repeated or late job cannot answer a newer review.
    """
    workflow_run = session.scalars(
        select(WorkflowRun).where(WorkflowRun.id == workflow_run_id).with_for_update()
    ).first()
    if workflow_run is None or workflow_run.status not in ACTIVE_RUN_STATUSES:
        return None

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == workflow_run.complaint_id).with_for_update()
    ).first()
    if complaint is None or complaint.status in lifecycle.TERMINAL:
        workflow_run.status = "cancelled"
        workflow_run.finished_at = datetime.now(UTC)
        session.commit()
        return None

    task: ReviewTask | None = None
    if review_id is not None:
        task = session.get(ReviewTask, review_id)
        if task is None:
            raise NotFoundError("That review task does not exist.")
        if task.status == "cancelled":
            return None
        if task.status != "decided":
            raise ValueError(f"Review task {review_id} has status {task.status!r}, not 'decided'.")
        if task.workflow_run_id is not None and task.workflow_run_id != workflow_run.id:
            raise ValueError(
                f"Review task {review_id} belongs to workflow run {task.workflow_run_id}, "
                f"not {workflow_run.id}."
            )

    workflow_run.status = "running"
    session.commit()
    # Creating the checkpoint tables uses CREATE INDEX CONCURRENTLY, which waits for every open
    # transaction. It must run before the refresh below opens one, or it waits on itself.
    _ensure_checkpoint_schema(settings.database_url)
    session.refresh(workflow_run)
    session.refresh(complaint)

    resolved_llm = llm_client if llm_client is not None else get_llm_client(settings)
    config: RunnableConfig = {"configurable": {"thread_id": str(workflow_run.thread_id)}}

    on_open_review, on_open_info_request, on_create_work_order = _make_callbacks(
        session, complaint=complaint, workflow_run=workflow_run
    )

    try:
        with postgres_checkpointer(settings.database_url) as checkpointer:
            compiled = build_durable_graph(
                session=session,
                settings=settings,
                llm_client=resolved_llm,
                checkpointer=checkpointer,
                on_open_review=on_open_review,
                on_open_info_request=on_open_info_request,
                on_create_work_order=on_create_work_order,
            )

            result, still_waiting = _resume_existing_checkpoint(
                session,
                compiled=compiled,
                config=config,
                workflow_run=workflow_run,
                complaint=complaint,
                initial_state_on_empty=False,
            )
            if still_waiting:
                return workflow_run

            return _finalize_run_from_result(
                session,
                compiled=compiled,
                config=config,
                workflow_run=workflow_run,
                complaint=complaint,
                result=result,
            )
    except Exception as exc:
        return _handle_unhandled_run_error(
            session,
            workflow_run_id=workflow_run.id,
            complaint_id=complaint.id,
            exc=exc,
        )


__all__ = [
    "resume_complaint_workflow",
    "run_complaint_workflow",
]
