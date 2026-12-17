"""Pydantic response schemas for Phase 11 analytics, notifications, audit trail, and geo map."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class StatusCountOut(BaseModel):
    status: str
    count: int


class CategoryCountOut(BaseModel):
    category_id: int | None
    category_name: str
    count: int


class PriorityCountOut(BaseModel):
    priority_level: str
    count: int


class DailyCountOut(BaseModel):
    date: str
    count: int


class AgentOverrideCountOut(BaseModel):
    agent: str
    count: int  # complaints where staff changed this agent's result
    rate: float


class DepartmentCountOut(BaseModel):
    department_id: int | None
    department_name: str
    count: int


class AiOversightOut(BaseModel):
    total_runs: int
    review_rate: float
    override_count: int
    override_rate: float
    overrides_by_agent: list[AgentOverrideCountOut]
    returned_work_orders: int


class DashboardAnalyticsOut(BaseModel):
    total_complaints: int
    open_backlog: int
    by_status: list[StatusCountOut]
    by_category: list[CategoryCountOut]
    by_priority: list[PriorityCountOut]
    by_department: list[DepartmentCountOut]
    daily_counts: list[DailyCountOut]
    median_assignment_hours: float | None
    median_resolution_hours: float | None
    ai_oversight: AiOversightOut


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    complaint_id: int | None
    event_type: str
    message: str
    read_at: datetime | None
    created_at: datetime


class NotificationPageOut(BaseModel):
    items: list[NotificationOut]
    total: int
    page: int
    page_size: int


class UnreadCountOut(BaseModel):
    unread_count: int


class MarkAllReadOut(BaseModel):
    updated: int


class AuditLogOut(BaseModel):
    id: int
    created_at: datetime
    actor_id: int | None
    actor_email: str | None = None
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    reason: str | None
    request_id: str | None


class AuditLogPageOut(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


class GeoJsonPointOut(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: list[float]


class ComplaintMapPropertiesOut(BaseModel):
    id: int
    reference: str
    status: str
    category_id: int | None
    category_name: str | None
    priority_level: str | None
    area_id: int | None
    area_name: str | None
    created_at: datetime


class ComplaintGeoJsonFeatureOut(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: int
    geometry: GeoJsonPointOut
    properties: ComplaintMapPropertiesOut


class ComplaintGeoJsonCollectionOut(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[ComplaintGeoJsonFeatureOut]
    truncated: bool = False
