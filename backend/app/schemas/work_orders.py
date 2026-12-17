"""Pydantic schemas for work orders, resolution, feedback, reopening, and overrides (P10)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.complaints import CategoryRef

PriorityLevel = Literal["low", "medium", "high", "critical"]
NoteVisibility = Literal["internal", "public"]


class WorkOrderSummary(BaseModel):
    id: int
    reference: str
    complaint_id: int
    complaint_reference: str
    complaint_status: str
    category: CategoryRef | None = None
    department_id: int
    department_name: str
    status: str
    title: str
    summary: str
    priority_level: str
    target_date: date | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class WorkOrderPage(BaseModel):
    items: list[WorkOrderSummary]
    total: int
    page: int
    page_size: int


class WorkOrderNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    work_order_id: int
    author_id: int
    author_email: str | None = None
    author_role: str | None = None
    body: str
    visibility: str
    created_at: datetime


class WorkOrderFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    content_type: str
    media_kind: str
    size_bytes: int
    purpose: str
    work_order_id: int | None = None
    created_at: datetime


class WorkOrderCitationOut(BaseModel):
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


class WorkOrderComplaintOut(BaseModel):
    id: int
    reference: str
    status: str
    description: str | None
    category: CategoryRef | None = None
    suggested_category: CategoryRef | None = None
    latitude: float
    longitude: float
    location_source: str
    location_accuracy_m: float | None = None
    address_text: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    priority_level: str | None = None
    priority_score: float | None = None
    created_at: datetime
    updated_at: datetime


class WorkOrderPriorityAssessmentOut(BaseModel):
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


class DepartmentOption(BaseModel):
    id: int
    name: str


class WorkOrderDetail(WorkOrderSummary):
    workflow_run_id: int | None = None
    created_by: int | None = None
    recommended_actions: list[str] = Field(default_factory=list)
    resolution_note: str | None = None
    return_reason: str | None = None
    complaint: WorkOrderComplaintOut
    files: list[WorkOrderFileOut] = Field(default_factory=list)
    notes: list[WorkOrderNoteOut] = Field(default_factory=list)
    citations: list[WorkOrderCitationOut] = Field(default_factory=list)
    priority_assessment: WorkOrderPriorityAssessmentOut | None = None
    # Staff and Admin only: where this work order could be moved.
    available_departments: list[DepartmentOption] = Field(default_factory=list)


class WorkOrderNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: Annotated[str, Field(min_length=1, max_length=4000)]
    visibility: NoteVisibility = "internal"


class SiteInspectionRequest(BaseModel):
    """Factors the department checked on site, such as {"duration": "high"}."""

    model_config = ConfigDict(extra="forbid")

    ratings: Annotated[dict[str, str], Field(min_length=1, max_length=20)]


class WorkOrderReturnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, Field(min_length=1, max_length=2000)]


class ComplaintCloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: Annotated[str | None, Field(max_length=2000)] = None


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Annotated[int, Field(ge=1, le=5)]
    comment: Annotated[str | None, Field(max_length=2000)] = None


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    complaint_id: int
    citizen_id: int
    rating: int
    comment: str | None
    created_at: datetime


class ReopenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, Field(min_length=1, max_length=2000)]


class ComplaintOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: int | None = None
    priority_level: PriorityLevel | None = None
    department_id: int | None = None
    reason: Annotated[str, Field(min_length=1, max_length=2000)]


class ManualAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_id: int
    title: Annotated[str, Field(min_length=1, max_length=200)]
    summary: Annotated[str, Field(min_length=1, max_length=4000)]
    priority_level: PriorityLevel | None = None
    category_id: int | None = None
    reason: Annotated[str | None, Field(max_length=2000)] = None
