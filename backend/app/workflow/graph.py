"""Sequential Phase 8 LangGraph workflow connecting the five agents (P8-T11).

Phase 9 extends this graph with conditional HITL routing, interrupts, and
PostgreSQL checkpointing. In-memory checkpointing via
``create_memory_checkpointer`` is for tests and evaluation only.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any, Protocol, cast
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.orm import Session

from app.agents.complaint.agent import run_complaint_agent
from app.agents.department.agent import run_department_agent
from app.agents.prioritization.agent import run_prioritization_agent
from app.agents.resolution.agent import run_resolution_agent
from app.agents.verification.agent import run_verification_agent
from app.core.config import Settings
from app.llm.client import LLMClientAPI
from app.workflow.state import WorkflowState, effective_department_id

GRAPH_VERSION = "1.0.0"

_NODE_ORDER: tuple[tuple[str, str | None], ...] = (
    ("complaint", None),
    ("verification", "complaint"),
    ("prioritization", "verification"),
    ("department", "prioritization"),
    ("resolution", "department"),
)


class _AgentRunner(Protocol):
    """Signature shared by the five Phase 8 agent node entrypoints."""

    def __call__(
        self,
        state: WorkflowState,
        *,
        session: Session,
        settings: Settings,
        llm_client: LLMClientAPI,
    ) -> dict[str, Any]: ...


class _GraphNode(Protocol):
    """LangGraph node callable matching ``StateGraph.add_node`` signature."""

    def __call__(self, state: WorkflowState) -> dict[str, Any]: ...


_AGENT_RUNNERS: dict[str, _AgentRunner] = {
    "complaint": run_complaint_agent,
    "verification": run_verification_agent,
    "prioritization": run_prioritization_agent,
    "department": run_department_agent,
    "resolution": run_resolution_agent,
}


def create_memory_checkpointer() -> MemorySaver:
    """Return an in-memory LangGraph checkpointer for tests and evaluation only."""
    return MemorySaver()


def _should_skip_node(
    state: WorkflowState,
    *,
    node_name: str,
    required_section: str | None,
) -> bool:
    """Return True when prior failure or missing department requires clean pass-through."""
    control = state.get("control")
    if isinstance(control, Mapping):
        if control.get("should_stop"):
            return True
        if control.get("errors"):
            return True

    if required_section is not None and state.get(required_section) is None:
        return True

    return node_name == "resolution" and effective_department_id(state) is None


def _make_agent_node(
    *,
    node_name: str,
    runner: _AgentRunner,
    required_section: str | None,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
) -> _GraphNode:
    """Wrap an agent runner so upstream failures or unexpected errors pass through cleanly."""

    def _node(state: WorkflowState) -> dict[str, Any]:
        if _should_skip_node(
            state,
            node_name=node_name,
            required_section=required_section,
        ):
            return {node_name: None}

        try:
            return runner(
                state,
                session=session,
                settings=settings,
                llm_client=llm_client,
            )
        except Exception as exc:
            raw_control = state.get("control")
            updated_control = (
                deepcopy(dict(raw_control)) if isinstance(raw_control, Mapping) else {}
            )
            updated_control["current_step"] = node_name
            errors = list(updated_control.get("errors") or [])
            errors.append(
                {
                    "agent": node_name,
                    "step": node_name,
                    "error": str(exc) or type(exc).__name__,
                }
            )
            updated_control["errors"] = errors
            return {node_name: None, "control": updated_control}

    return _node


def build_sequential_graph(
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]:
    """Compile the Phase 8 sequential LangGraph connecting all five agents."""
    builder = StateGraph(WorkflowState)

    for node_name, required_section in _NODE_ORDER:
        builder.add_node(
            node_name,
            _make_agent_node(
                node_name=node_name,
                runner=_AGENT_RUNNERS[node_name],
                required_section=required_section,
                session=session,
                settings=settings,
                llm_client=llm_client,
            ),
        )

    builder.add_edge(START, "complaint")
    builder.add_edge("complaint", "verification")
    builder.add_edge("verification", "prioritization")
    builder.add_edge("prioritization", "department")
    builder.add_edge("department", "resolution")
    builder.add_edge("resolution", END)

    return builder.compile(checkpointer=checkpointer)


def _build_run_config(
    state: WorkflowState,
    checkpointer: BaseCheckpointSaver[Any] | None,
) -> RunnableConfig | None:
    if checkpointer is None:
        return None
    identity = state.get("identity")
    raw_thread_id = identity.get("thread_id") if isinstance(identity, Mapping) else None
    thread_id = (
        raw_thread_id.strip()
        if isinstance(raw_thread_id, str) and raw_thread_id.strip()
        else f"sequential-{uuid4().hex}"
    )
    return {"configurable": {"thread_id": thread_id}}


def run_sequential_workflow(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> WorkflowState:
    """Execute the sequential five-agent workflow and return the resulting ``WorkflowState``."""
    compiled = build_sequential_graph(
        session=session,
        settings=settings,
        llm_client=llm_client,
        checkpointer=checkpointer,
    )
    config = _build_run_config(state, checkpointer)
    result = compiled.invoke(state, config=config)
    return cast(WorkflowState, result)


__all__ = [
    "GRAPH_VERSION",
    "build_sequential_graph",
    "create_memory_checkpointer",
    "run_sequential_workflow",
]
