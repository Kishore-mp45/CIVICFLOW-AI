"""Pydantic schemas for the staff HITL review queue, detail, and decision APIs (P9-T08)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.workflow import AgentActivityOut


class ReviewCategoryRef(BaseModel):
    id: int
    name: str


class ReviewCategoryOption(BaseModel):
    id: int
    name: str
    description: str | None = None


class ReviewDepartmentOption(BaseModel):
    id: int
    name: str


class ReviewTaskOut(BaseModel):
    id: int
    complaint_id: int
    workflow_run_id: int | None
    step: str | None
    reasons: list[str]
    is_hazard: bool
    detail: str | None
    status: str
    decision: str | None
    decision_reason: str | None
    edits: dict[str, Any] | None
    reviewer_id: int | None
    decided_at: datetime | None
    created_at: datetime


class ReviewSummaryOut(BaseModel):
    id: int
    complaint_id: int
    complaint_reference: str
    complaint_status: str
    complaint_description: str | None
    category: ReviewCategoryRef | None
    priority_level: str | None
    workflow_run_id: int | None
    step: str | None
    reasons: list[str]
    is_hazard: bool
    detail: str | None
    status: str
    decision: str | None
    reviewer_id: int | None
    decided_at: datetime | None
    created_at: datetime


class ReviewPageOut(BaseModel):
    items: list[ReviewSummaryOut]
    total: int
    page: int
    page_size: int


class ReviewComplaintOut(BaseModel):
    id: int
    reference: str
    status: str
    description: str | None
    suggested_category: ReviewCategoryRef | None
    category: ReviewCategoryRef | None
    latitude: float
    longitude: float
    location_source: str
    location_accuracy_m: float | None
    address_text: str | None
    area_id: int | None
    area_name: str | None
    priority_level: str | None
    priority_score: float | None
    primary_complaint_id: int | None
    created_at: datetime
    updated_at: datetime


class ReviewFileOut(BaseModel):
    id: int
    original_name: str
    content_type: str
    media_kind: str
    size_bytes: int
    purpose: str


class ReviewExtractionOut(BaseModel):
    id: int
    file_id: int
    kind: str
    content: str | None
    data: dict[str, Any] | None
    language: str | None
    quality_flags: list[str]
    processor: str
    created_at: datetime


class ReviewAgentRunOut(BaseModel):
    id: int
    workflow_run_id: int
    agent: str
    attempt: int
    model: str | None
    prompt_version: str | None
    duration_ms: int | None
    outcome: str
    input_tokens: int | None
    output_tokens: int | None
    output: dict[str, Any] | None
    error: str | None
    activity: AgentActivityOut | None
    created_at: datetime


class ReviewCitationOut(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    version_id: int
    version_label: str
    section: str | None
    heading_path: str | None
    page_start: int | None
    page_end: int | None
    excerpt: str


class ReviewPriorityAssessmentOut(BaseModel):
    id: int
    complaint_id: int
    workflow_run_id: int | None
    config_version_id: int
    factors: dict[str, Any]
    score: float
    level: str
    is_current: bool
    override_level: str | None
    override_reason: str | None
    overridden_by: int | None
    overridden_at: datetime | None
    created_at: datetime


class ReviewDuplicateCandidateOut(BaseModel):
    id: int
    complaint_id: int
    candidate_id: int
    candidate_reference: str
    candidate_status: str
    candidate_description: str | None
    candidate_category_name: str | None
    candidate_address_text: str | None
    candidate_created_at: datetime | None
    distance_m: float | None
    candidate_is_open: bool
    comparison: str | None
    decision: str
    decided_by: int | None
    decided_at: datetime | None


class ReviewNearbyMatchOut(BaseModel):
    complaint_id: int
    reference: str
    status: str
    category_id: int | None
    category_name: str | None
    distance_m: float
    address_text: str | None
    description: str | None
    created_at: datetime | None


class ReviewNearbyContextOut(BaseModel):
    open: list[ReviewNearbyMatchOut]
    closed: list[ReviewNearbyMatchOut]


class ReviewInfoRequestOut(BaseModel):
    id: int
    question: str
    status: str
    reply: str | None
    replied_at: datetime | None
    created_at: datetime


class ReviewDetailOut(BaseModel):
    can_resume: bool
    review: ReviewTaskOut
    complaint: ReviewComplaintOut
    files: list[ReviewFileOut]
    extractions: list[ReviewExtractionOut]
    agent_runs: list[ReviewAgentRunOut]
    agent_outputs: dict[str, dict[str, Any]]
    citations: list[ReviewCitationOut]
    priority_assessment: ReviewPriorityAssessmentOut | None
    duplicate_candidates: list[ReviewDuplicateCandidateOut]
    nearby_context: ReviewNearbyContextOut
    information_requests: list[ReviewInfoRequestOut]
    available_categories: list[ReviewCategoryOption]
    available_departments: list[ReviewDepartmentOption]


class ReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal[
        "approve",
        "edit",
        "reject",
        "confirm_duplicate",
        "request_information",
        "assign_manually",
        "decline_reopen",
    ]
    reason: Annotated[str | None, Field(max_length=2000)] = None
    edits: dict[str, Any] | None = None
    primary_complaint_id: int | None = None
    question: Annotated[str | None, Field(max_length=2000)] = None
    department_id: int | None = None
    work_order_title: Annotated[str | None, Field(max_length=200)] = None
    work_order_summary: Annotated[str | None, Field(max_length=4000)] = None
