"""Pydantic schemas for the 5-agent sequential workflow trace."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AgentNameLiteral = Literal[
    "complaint",
    "verification",
    "prioritization",
    "department",
    "resolution",
]

StageStatusLiteral = Literal[
    "completed",
    "running",
    "waiting",
    "failed",
    "pending",
]


class ActivityRead(BaseModel):
    """Something the agent was given, masked and shortened."""

    label: str
    text: str
    # Set when the text came from an uploaded file, so it can be removed with that file.
    file_id: int | None = None


class ActivityCheck(BaseModel):
    """One lookup the agent ran, and what came back."""

    label: str
    result: str


class ActivityDecision(BaseModel):
    result: str
    reason: str | None = None


class ActivityNext(BaseModel):
    """Where the routing rules sent the complaint after this agent."""

    action: Literal["continue", "request_info", "review", "create_work_order"]
    reasons: list[str] = Field(default_factory=list)
    detail: str | None = None


class AgentActivityOut(BaseModel):
    """What one agent did for one complaint."""

    read: list[ActivityRead] = Field(default_factory=list)
    checked: list[ActivityCheck] = Field(default_factory=list)
    decided: ActivityDecision | None = None
    next: ActivityNext | None = None


class AgentStageOut(BaseModel):
    """Single stage in the ordered 5-agent sequential workflow trace."""

    agent: AgentNameLiteral
    step_number: int = Field(ge=1, le=5)
    title: str
    description: str
    status: StageStatusLiteral
    attempt: int | None = None
    model: str | None = None
    prompt_version: str | None = None
    duration_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    output: dict[str, Any] | None = None
    error: str | None = None
    # Empty for runs from before the steps were recorded.
    activity: AgentActivityOut | None = None
    created_at: datetime | None = None


class WorkflowRunSummaryOut(BaseModel):
    """Summary of a workflow run joined with its complaint and category."""

    id: int
    complaint_id: int
    complaint_reference: str
    complaint_status: str
    category_name: str | None = None
    priority_level: str | None = None
    status: str
    current_step: str | None = None
    graph_version: str
    completed_agents: int = Field(ge=0, le=5)
    created_at: datetime
    finished_at: datetime | None = None


class ComplaintPipelineTraceOut(BaseModel):
    """Full 5-stage sequential AI pipeline trace for a single complaint."""

    complaint_id: int
    complaint_reference: str
    complaint_status: str
    description: str | None = None
    workflow_run_id: int | None = None
    thread_id: str | None = None
    run_status: str | None = None
    current_step: str | None = None
    graph_version: str | None = None
    stages: list[AgentStageOut]
    priority_score: float | None = None
    priority_level: str | None = None
    review_reasons: list[str] = Field(default_factory=list)
