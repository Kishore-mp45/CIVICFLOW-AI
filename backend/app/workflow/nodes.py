"""Durable LangGraph workflow with conditional HITL routing and interrupts (P9-T04, P9-T05).

Every human pause uses two separate nodes: an idempotent ``open_*`` node that persists the
review task or information request, followed by a side-effect-free ``wait_*`` node that calls
``langgraph.types.interrupt(...)`` and routes on the validated resume payload.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from typing import Any, Protocol, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.activity import AgentActivity, shown
from app.agents.complaint.agent import run_complaint_agent
from app.agents.department.agent import run_department_agent
from app.agents.prioritization.agent import run_prioritization_agent
from app.agents.prioritization.tools import persist_priority_assessment
from app.agents.resolution.agent import run_resolution_agent
from app.agents.verification.agent import run_verification_agent
from app.core.config import Settings
from app.db.models.complaints import Complaint
from app.db.models.workflow import AgentRun, WorkflowRun
from app.llm.client import LLMClientAPI
from app.schemas.configuration import ReviewConfig, ScoringConfig
from app.schemas.workflow import ActivityNext
from app.services import configuration, lifecycle, scoring
from app.services.scoring import FactorRatingInput
from app.workflow.routing import (
    DEFAULT_REVIEW_CONFIG,
    RouteDecision,
    continuation_step_for_edits,
    next_step_after_review,
    route_after_complaint,
    route_after_department,
    route_after_prioritization,
    route_after_resolution,
    route_after_verification,
)
from app.workflow.state import (
    WorkflowState,
    effective_category_id,
    effective_factor_ratings,
)

logger = logging.getLogger("app.workflow.nodes")

_VALID_REVIEW_RESUME_DECISIONS = frozenset(
    {
        "approve",
        "edit",
        "reject",
        "confirm_duplicate",
        "request_information",
        "assign_manually",
        "decline_reopen",
    }
)
_TERMINAL_REVIEW_DECISIONS = frozenset(
    {"reject", "confirm_duplicate", "assign_manually", "decline_reopen"}
)
_END_SENTINEL = "__end__"


class _AgentRunner(Protocol):
    def __call__(
        self,
        state: WorkflowState,
        *,
        session: Session,
        settings: Settings,
        llm_client: LLMClientAPI,
        activity: AgentActivity | None = None,
    ) -> dict[str, Any]: ...


class _GraphNode(Protocol):
    def __call__(self, state: WorkflowState) -> dict[str, Any]: ...


_AGENT_RUNNERS: dict[str, _AgentRunner] = {
    "complaint": run_complaint_agent,
    "verification": run_verification_agent,
    "prioritization": run_prioritization_agent,
    "department": run_department_agent,
    "resolution": run_resolution_agent,
}


def _copy_control(state: WorkflowState) -> dict[str, Any]:
    raw_control = state.get("control")
    return deepcopy(dict(raw_control)) if isinstance(raw_control, Mapping) else {}


def _extract_identity_ids(state: WorkflowState) -> tuple[int | None, int | None]:
    identity = state.get("identity")
    if not isinstance(identity, Mapping):
        return None, None
    raw_cid = identity.get("complaint_id")
    raw_run_id = identity.get("workflow_run_id")
    complaint_id = (
        int(raw_cid) if isinstance(raw_cid, int) and not isinstance(raw_cid, bool) else None
    )
    workflow_run_id = (
        int(raw_run_id)
        if isinstance(raw_run_id, int) and not isinstance(raw_run_id, bool)
        else None
    )
    return complaint_id, workflow_run_id


def _resolve_review_config(
    session: Session,
    explicit_config: ReviewConfig | None,
) -> ReviewConfig:
    if explicit_config is not None:
        return explicit_config
    if hasattr(session, "scalars"):
        version = configuration.get_active(session, "review")
        content = getattr(version, "content", None)
        if version is not None and isinstance(content, Mapping):
            return ReviewConfig.model_validate(dict(content))
    return DEFAULT_REVIEW_CONFIG


def _is_complaint_active(session: Session, state: WorkflowState) -> bool:
    control = state.get("control")
    if isinstance(control, Mapping) and (
        control.get("should_stop") or control.get("terminal_decision")
    ):
        return False

    complaint_id, run_id = _extract_identity_ids(state)
    if run_id is not None and hasattr(session, "scalar"):
        run_status = session.scalar(select(WorkflowRun.status).where(WorkflowRun.id == run_id))
        if run_status == "cancelled":
            return False
    if complaint_id is not None and hasattr(session, "scalar"):
        status = session.scalar(select(Complaint.status).where(Complaint.id == complaint_id))
        if isinstance(status, str) and status in lifecycle.TERMINAL:
            return False
    return True


def _clear_step_errors(control: dict[str, Any], step_name: str) -> list[dict[str, Any]]:
    raw_errors = control.get("errors")
    if not isinstance(raw_errors, Sequence) or isinstance(raw_errors, str | bytes):
        return []
    kept: list[dict[str, Any]] = []
    for entry in raw_errors:
        if not isinstance(entry, Mapping):
            continue
        if entry.get("agent") == step_name or entry.get("step") == step_name:
            continue
        kept.append(dict(entry))
    return kept


def _decision_for_step(
    step_name: str,
    state: WorkflowState,
    review_config: ReviewConfig,
) -> RouteDecision:
    if step_name == "complaint":
        return route_after_complaint(state, review_config)
    if step_name == "verification":
        return route_after_verification(state, review_config)
    if step_name == "prioritization":
        return route_after_prioritization(state, review_config)
    if step_name == "department":
        return route_after_department(state, review_config)
    if step_name == "resolution":
        return route_after_resolution(state, review_config)
    return RouteDecision(action="review", reasons=[], detail=None)


def _coerce_factor_input(raw_value: Any) -> FactorRatingInput:
    if isinstance(raw_value, FactorRatingInput):
        return raw_value
    if isinstance(raw_value, str):
        normalized = raw_value.strip().lower()
        return FactorRatingInput(rating=normalized or None, reason="")
    if isinstance(raw_value, Mapping):
        raw_rating = raw_value.get("rating")
        rating = raw_rating.strip().lower() if isinstance(raw_rating, str) else None
        if rating == "":
            rating = None
        raw_numeric = raw_value.get("numeric_value")
        numeric_value = (
            float(raw_numeric)
            if isinstance(raw_numeric, int | float) and not isinstance(raw_numeric, bool)
            else None
        )
        reason = str(raw_value.get("reason") or "")
        return FactorRatingInput(
            rating=rating,
            numeric_value=numeric_value,
            reason=reason,
            unavailable=bool(raw_value.get("unavailable")),
        )
    return FactorRatingInput(rating=None, reason="")


def _serialize_factor_rating(item: FactorRatingInput) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "rating": item.rating,
        "reason": item.reason,
    }
    if item.numeric_value is not None:
        payload["numeric_value"] = item.numeric_value
    if item.unavailable:
        payload["unavailable"] = True
    return payload


def _save_category(session: Session, state: WorkflowState) -> None:
    """Record the category at once: the duplicate search only compares categorised complaints."""
    complaint_id, _ = _extract_identity_ids(state)
    category_id = effective_category_id(state)
    if complaint_id is None or category_id is None:
        return
    complaint = session.get(Complaint, complaint_id)
    if complaint is not None:
        complaint.category_id = category_id


def _step_error(state: WorkflowState, agent: str) -> str | None:
    for entry in (state.get("control") or {}).get("errors") or []:
        if agent in (entry.get("agent"), entry.get("step")):
            return str(entry.get("error"))
    return None


def _save_activity(
    session: Session,
    activity: AgentActivity,
    *,
    agent: str,
    state: WorkflowState,
    review_config: ReviewConfig,
) -> None:
    """Put what the agent did, and where the rules send the complaint next, on its run row."""
    _, workflow_run_id = _extract_identity_ids(state)
    if workflow_run_id is None:
        return
    route = _decision_for_step(agent, state, review_config)
    failed = "agent_failure" in route.reasons
    problem = shown(_step_error(state, agent) or route.detail) if failed else None
    if failed:
        activity.decide("No valid answer", problem)
    activity.log.next = ActivityNext(
        action=route.action,
        reasons=route.reasons,
        detail=None if failed else shown(route.detail) or None,
    )

    run = activity.run
    if run is None:  # rules settled this step, or it stopped, before any model call was saved
        run = AgentRun(
            workflow_run_id=workflow_run_id,
            agent=agent,
            outcome="error" if failed else "ok",
            error=problem,
        )
        session.add(run)
    run.activity = activity.log.model_dump(mode="json")


def _make_durable_agent_node(
    *,
    node_name: str,
    runner: _AgentRunner,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    review_config: ReviewConfig | None,
) -> _GraphNode:
    """Wrap an agent runner with active-complaint guard and unexpected-error capture."""

    def _node(state: WorkflowState) -> dict[str, Any]:
        if not _is_complaint_active(session, state):
            updated_control = _copy_control(state)
            updated_control["current_step"] = node_name
            updated_control["should_stop"] = True
            return {"control": updated_control}

        updated_control = _copy_control(state)
        updated_control["current_step"] = node_name
        updated_control["errors"] = _clear_step_errors(updated_control, node_name)
        cleaned_state: WorkflowState = {**state, "control": updated_control}
        activity = AgentActivity()

        def save_activity(changes: Mapping[str, Any]) -> None:
            _save_activity(
                session,
                activity,
                agent=node_name,
                state=cast(WorkflowState, {**state, **changes}),
                review_config=_resolve_review_config(session, review_config),
            )

        try:
            result = runner(
                cleaned_state,
                session=session,
                settings=settings,
                llm_client=llm_client,
                activity=activity,
            )
            result_control = result.get("control")
            if isinstance(result_control, Mapping):
                merged_control = deepcopy(dict(result_control))
            else:
                merged_control = dict(updated_control)
            merged_control.setdefault("current_step", node_name)
            if node_name == "complaint":
                _save_category(session, cast(WorkflowState, {**state, **result}))
            changes = {**result, "control": merged_control}
            save_activity(changes)
            # Save before the checkpoint moves on, so a crash cannot lose what this step wrote.
            session.commit()
            return changes
        except Exception as exc:
            session.rollback()
            errors = list(updated_control.get("errors") or [])
            errors.append(
                {
                    "agent": node_name,
                    "step": node_name,
                    "error": str(exc) or type(exc).__name__,
                }
            )
            updated_control["errors"] = errors
            changes = {node_name: None, "control": updated_control}
            activity.run = None  # undone by the rollback
            try:
                save_activity(changes)
                session.commit()
            except Exception as problem:
                # Staff still get the complaint. Only the record of this step is lost.
                session.rollback()
                logger.warning(
                    "agent_activity_not_saved",
                    extra={"agent": node_name, "error": type(problem).__name__},
                )
            return changes

    return _node


def _merge_citizen_reply_into_inputs(
    state: WorkflowState,
    raw_reply: Any,
) -> dict[str, Any]:
    raw_inputs = state.get("inputs")
    updated_inputs: dict[str, Any] = (
        deepcopy(dict(raw_inputs)) if isinstance(raw_inputs, Mapping) else {}
    )
    parts = list(updated_inputs.get("parts") or [])
    file_ids = list(updated_inputs.get("file_ids") or [])

    reply_text: str | None = None
    extra_parts: Sequence[Any] = ()
    extra_file_ids: Sequence[Any] = ()

    if isinstance(raw_reply, str):
        reply_text = raw_reply.strip() or None
    elif isinstance(raw_reply, Mapping):
        raw_text = raw_reply.get("reply_text")
        if not isinstance(raw_text, str):
            raw_text = raw_reply.get("reply")
        if isinstance(raw_text, str) and raw_text.strip():
            reply_text = raw_text.strip()
        raw_parts = raw_reply.get("parts")
        if isinstance(raw_parts, Sequence) and not isinstance(raw_parts, str | bytes):
            extra_parts = raw_parts
        raw_file_ids = raw_reply.get("file_ids")
        if isinstance(raw_file_ids, Sequence) and not isinstance(raw_file_ids, str | bytes):
            extra_file_ids = raw_file_ids

    if reply_text:
        existing_desc = str(updated_inputs.get("description") or "").strip()
        note = f"Citizen reply: {reply_text}"
        updated_inputs["description"] = f"{existing_desc}\n\n{note}" if existing_desc else note
        parts.append({"kind": "text", "file_id": None, "content": note})

    existing_part_keys = {
        (p.get("kind"), p.get("file_id")) for p in parts if isinstance(p, Mapping)
    }
    for part in extra_parts:
        if not isinstance(part, Mapping):
            continue
        key = (part.get("kind"), part.get("file_id"))
        if part.get("file_id") is not None and key in existing_part_keys:
            continue
        parts.append(deepcopy(dict(part)))
        existing_part_keys.add(key)

    existing_file_ids = set(file_ids)
    for fid in extra_file_ids:
        if isinstance(fid, int) and not isinstance(fid, bool) and fid not in existing_file_ids:
            file_ids.append(fid)
            existing_file_ids.add(fid)

    updated_inputs["parts"] = parts
    updated_inputs["file_ids"] = file_ids
    return updated_inputs


def build_durable_graph(
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    on_open_review: Callable[..., int],
    on_open_info_request: Callable[..., int],
    on_create_work_order: Callable[..., int | None],
    review_config: ReviewConfig | None = None,
) -> CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]:
    """Compile the Phase 9 durable LangGraph with conditional routing, HITL, and work orders."""
    builder = StateGraph(WorkflowState)

    for node_name, runner in _AGENT_RUNNERS.items():
        builder.add_node(
            node_name,
            _make_durable_agent_node(
                node_name=node_name,
                runner=runner,
                session=session,
                settings=settings,
                llm_client=llm_client,
                review_config=review_config,
            ),
        )

    def scoring_recalc_node(state: WorkflowState) -> dict[str, Any]:
        updated_control = _copy_control(state)
        updated_control["current_step"] = "scoring_recalc"

        if not _is_complaint_active(session, state):
            updated_control["should_stop"] = True
            return {"control": updated_control}

        scoring_config, config_version = configuration.get_active_settings(
            session, "scoring", ScoringConfig
        )
        effective_raw = effective_factor_ratings(state)
        factor_inputs: dict[str, FactorRatingInput] = {}
        serialized_ratings: dict[str, dict[str, Any]] = {}
        for factor_name, raw_val in effective_raw.items():
            coerced = _coerce_factor_input(raw_val)
            factor_inputs[factor_name] = coerced
            serialized_ratings[factor_name] = _serialize_factor_rating(coerced)

        scoring_result = scoring.calculate_priority(
            scoring_config,
            config_version.id,
            factor_inputs,
        )
        complaint_id, workflow_run_id = _extract_identity_ids(state)
        if complaint_id is not None and workflow_run_id is not None:
            persist_priority_assessment(
                session,
                complaint_id=complaint_id,
                workflow_run_id=workflow_run_id,
                scoring_result=scoring_result,
            )
            session.commit()

        raw_prio = state.get("prioritization")
        updated_prio: dict[str, Any] = (
            deepcopy(dict(raw_prio)) if isinstance(raw_prio, Mapping) else {}
        )
        updated_prio.update(
            {
                "factor_ratings": serialized_ratings,
                "factors": scoring_result.factors,
                "score": float(scoring_result.score) if scoring_result.has_value else None,
                "level": scoring_result.level if scoring_result.has_value else None,
                "config_version_id": scoring_result.config_version_id,
                "missing_factors": list(scoring_result.missing_factors),
                "confidence": float(updated_prio.get("confidence", 1.0)),
            }
        )
        return {"prioritization": updated_prio, "control": updated_control}

    def open_review_node(state: WorkflowState) -> dict[str, Any]:
        updated_control = _copy_control(state)
        if not _is_complaint_active(session, state):
            updated_control["should_stop"] = True
            return {"control": updated_control}

        review_step = str(updated_control.get("current_step") or "complaint")
        resolved_cfg = _resolve_review_config(session, review_config)
        decision = _decision_for_step(review_step, state, resolved_cfg)

        existing_reasons = updated_control.get("review_reasons")
        reasons = (
            list(decision.reasons)
            if decision.reasons
            else (list(existing_reasons) if isinstance(existing_reasons, list) else [])
        )
        detail = decision.detail or updated_control.get("review_detail")

        _, workflow_run_id = _extract_identity_ids(state)
        raw_count = updated_control.get("review_count", 0)
        review_cycle = (int(raw_count) if isinstance(raw_count, int) else 0) + 1
        dedupe_key = f"review:{workflow_run_id}:{review_step}:{review_cycle}"

        updated_control["review_step"] = review_step
        updated_control["review_reasons"] = reasons
        updated_control["review_detail"] = detail
        updated_control["review_cycle"] = review_cycle
        updated_control["review_dedupe_key"] = dedupe_key

        callback_state: WorkflowState = {**state, "control": deepcopy(updated_control)}
        review_task_id = on_open_review(callback_state)

        updated_control["review_task_id"] = review_task_id
        updated_control["review_count"] = review_cycle
        updated_control["current_step"] = "open_review"
        return {"control": updated_control}

    def wait_review_node(state: WorkflowState) -> dict[str, Any]:
        # Side-effect-free node: restarts from the beginning on LangGraph resume.
        control = state.get("control")
        control_map = control if isinstance(control, Mapping) else {}
        review_step = str(
            control_map.get("review_step") or control_map.get("current_step") or "complaint"
        )
        review_reasons = list(control_map.get("review_reasons") or [])

        raw_resume = interrupt(
            {
                "kind": "review",
                "review_task_id": control_map.get("review_task_id"),
                "step": review_step,
                "reasons": review_reasons,
                "detail": control_map.get("review_detail"),
            }
        )
        if not isinstance(raw_resume, Mapping):
            raise ValueError("Review resume payload must be a mapping.")

        raw_decision = raw_resume.get("decision")
        if not isinstance(raw_decision, str) or raw_decision not in _VALID_REVIEW_RESUME_DECISIONS:
            raise ValueError(f"Unsupported review resume decision: {raw_decision!r}")

        raw_edits = raw_resume.get("edits")
        edits: dict[str, Any] | None = (
            deepcopy(dict(raw_edits)) if isinstance(raw_edits, Mapping) else None
        )

        updated_decisions = list(state.get("decisions") or [])
        updated_decisions.append(
            {
                "review_task_id": raw_resume.get(
                    "review_task_id", control_map.get("review_task_id")
                ),
                "step": review_step,
                "reasons": review_reasons,
                "decision": raw_decision,
                "decision_reason": raw_resume.get("decision_reason") or raw_resume.get("reason"),
                "edits": edits,
                "reviewer_id": raw_resume.get("reviewer_id"),
                "decided_at": raw_resume.get("decided_at"),
            }
        )

        updated_control = _copy_control(state)
        updated_control["current_step"] = "wait_review"
        updated_control["errors"] = []
        updated_control["review_reasons"] = []
        updated_control["review_detail"] = None
        updated_control["review_dedupe_key"] = None

        if raw_decision == "approve":
            # Approving a failed step tries it again instead of skipping it.
            updated_control["next_step"] = (
                review_step
                if "agent_failure" in review_reasons and review_step in _AGENT_RUNNERS
                else next_step_after_review(review_step)
            )
        elif raw_decision == "edit":
            updated_control["next_step"] = continuation_step_for_edits(
                edits or {}, current_step=review_step
            )
        elif raw_decision == "request_information":
            updated_control["next_step"] = "open_info"
            if isinstance(raw_resume.get("question"), str) and raw_resume["question"].strip():
                updated_control["info_question"] = raw_resume["question"].strip()
            if raw_resume.get("reviewer_id") is not None:
                updated_control["info_requested_by"] = raw_resume["reviewer_id"]
        elif raw_decision in _TERMINAL_REVIEW_DECISIONS:
            updated_control["should_stop"] = True
            updated_control["terminal_decision"] = raw_decision
            updated_control["next_step"] = _END_SENTINEL

        return {"decisions": updated_decisions, "control": updated_control}

    def open_info_node(state: WorkflowState) -> dict[str, Any]:
        updated_control = _copy_control(state)
        if not _is_complaint_active(session, state):
            updated_control["should_stop"] = True
            return {"control": updated_control}

        raw_info_count = updated_control.get("info_request_count", 0)
        info_cycle = (int(raw_info_count) if isinstance(raw_info_count, int) else 0) + 1
        _, workflow_run_id = _extract_identity_ids(state)

        verification = state.get("verification")
        verification_question = (
            verification.get("citizen_question") if isinstance(verification, Mapping) else None
        )
        raw_question = updated_control.get("info_question") or verification_question
        question = (
            str(raw_question).strip()
            if isinstance(raw_question, str) and raw_question.strip()
            else "Please provide additional details so we can process your complaint."
        )

        dedupe_key = f"info:{workflow_run_id}:{info_cycle}"
        updated_control["info_question"] = question
        updated_control["info_cycle"] = info_cycle
        updated_control["info_dedupe_key"] = dedupe_key

        callback_state: WorkflowState = {**state, "control": deepcopy(updated_control)}
        info_request_id = on_open_info_request(callback_state)

        updated_control["info_request_id"] = info_request_id
        updated_control["current_step"] = "open_info"
        return {"control": updated_control}

    def wait_info_node(state: WorkflowState) -> dict[str, Any]:
        # Side-effect-free node: restarts from the beginning on LangGraph resume.
        control = state.get("control")
        control_map = control if isinstance(control, Mapping) else {}
        raw_reply = interrupt(
            {
                "kind": "info_request",
                "info_request_id": control_map.get("info_request_id"),
                "question": control_map.get("info_question"),
                "cycle": control_map.get("info_cycle"),
            }
        )

        updated_control = _copy_control(state)
        raw_count = updated_control.get("info_request_count", 0)
        updated_control["info_request_count"] = (
            int(raw_count) if isinstance(raw_count, int) else 0
        ) + 1
        updated_control["current_step"] = "wait_info"
        updated_control["restart_from"] = "complaint"
        updated_control["errors"] = []
        updated_control["review_reasons"] = []
        updated_control["review_detail"] = None
        updated_control["info_question"] = None
        updated_control["info_dedupe_key"] = None

        updated_inputs = _merge_citizen_reply_into_inputs(state, raw_reply)
        return {"inputs": updated_inputs, "control": updated_control}

    def create_work_order_node(state: WorkflowState) -> dict[str, Any]:
        updated_control = _copy_control(state)
        updated_control["current_step"] = "create_work_order"

        if not _is_complaint_active(session, state):
            updated_control["should_stop"] = True
            return {"control": updated_control}

        work_order_id = on_create_work_order(state)
        if work_order_id is None:
            updated_control["should_stop"] = True
            updated_control["work_order_id"] = None
        else:
            updated_control["work_order_id"] = work_order_id
        return {"control": updated_control}

    builder.add_node("scoring_recalc", scoring_recalc_node)
    builder.add_node("open_review", open_review_node)
    builder.add_node("wait_review", wait_review_node)
    builder.add_node("open_info", open_info_node)
    builder.add_node("wait_info", wait_info_node)
    builder.add_node("create_work_order", create_work_order_node)

    def _edge_after_complaint(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        decision = route_after_complaint(state, _resolve_review_config(session, review_config))
        return "open_review" if decision.action == "review" else "verification"

    def _edge_after_verification(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        decision = route_after_verification(state, _resolve_review_config(session, review_config))
        if decision.action == "review":
            return "open_review"
        if decision.action == "request_info":
            return "open_info"
        return "prioritization"

    def _edge_after_prioritization(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        decision = route_after_prioritization(state, _resolve_review_config(session, review_config))
        return "open_review" if decision.action == "review" else "department"

    def _edge_after_scoring_recalc(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        return "department"

    def _edge_after_department(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        decision = route_after_department(state, _resolve_review_config(session, review_config))
        return "open_review" if decision.action == "review" else "resolution"

    def _edge_after_resolution(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        decision = route_after_resolution(state, _resolve_review_config(session, review_config))
        return "open_review" if decision.action == "review" else "create_work_order"

    def _edge_after_open_review(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        return "wait_review"

    def _edge_after_wait_review(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping):
            if control.get("should_stop"):
                return _END_SENTINEL
            next_step = control.get("next_step")
            if isinstance(next_step, str) and next_step:
                return next_step
        return _END_SENTINEL

    def _edge_after_open_info(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        return "wait_info"

    def _edge_after_wait_info(state: WorkflowState) -> str:
        control = state.get("control")
        if isinstance(control, Mapping) and control.get("should_stop"):
            return _END_SENTINEL
        return "complaint"

    builder.add_edge(START, "complaint")
    builder.add_conditional_edges(
        "complaint",
        _edge_after_complaint,
        {"open_review": "open_review", "verification": "verification", _END_SENTINEL: END},
    )
    builder.add_conditional_edges(
        "verification",
        _edge_after_verification,
        {
            "open_review": "open_review",
            "open_info": "open_info",
            "prioritization": "prioritization",
            _END_SENTINEL: END,
        },
    )
    builder.add_conditional_edges(
        "prioritization",
        _edge_after_prioritization,
        {"open_review": "open_review", "department": "department", _END_SENTINEL: END},
    )
    builder.add_conditional_edges(
        "scoring_recalc",
        _edge_after_scoring_recalc,
        {"department": "department", _END_SENTINEL: END},
    )
    builder.add_conditional_edges(
        "department",
        _edge_after_department,
        {"open_review": "open_review", "resolution": "resolution", _END_SENTINEL: END},
    )
    builder.add_conditional_edges(
        "resolution",
        _edge_after_resolution,
        {
            "open_review": "open_review",
            "create_work_order": "create_work_order",
            _END_SENTINEL: END,
        },
    )
    builder.add_conditional_edges(
        "open_review",
        _edge_after_open_review,
        {"wait_review": "wait_review", _END_SENTINEL: END},
    )
    builder.add_conditional_edges(
        "wait_review",
        _edge_after_wait_review,
        {
            "complaint": "complaint",
            "verification": "verification",
            "prioritization": "prioritization",
            "scoring_recalc": "scoring_recalc",
            "department": "department",
            "resolution": "resolution",
            "create_work_order": "create_work_order",
            "open_info": "open_info",
            _END_SENTINEL: END,
        },
    )
    builder.add_conditional_edges(
        "open_info",
        _edge_after_open_info,
        {"wait_info": "wait_info", _END_SENTINEL: END},
    )
    builder.add_conditional_edges(
        "wait_info",
        _edge_after_wait_info,
        {"complaint": "complaint", _END_SENTINEL: END},
    )
    builder.add_edge("create_work_order", END)

    return builder.compile(checkpointer=checkpointer)


__all__ = ["build_durable_graph"]
