from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CategoryRef(BaseModel):
    id: int
    name: str


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    original_name: str
    content_type: str
    media_kind: str
    size_bytes: int
    purpose: str


class ComplaintSummary(BaseModel):
    id: int
    reference: str
    status: str
    description: str | None
    category: CategoryRef | None
    created_at: datetime
    updated_at: datetime
    # Only for roles allowed to see AI results (staff, officers, admin). Never for citizens.
    priority_level: str | None = None


class OpenInfoRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    question: str
    created_at: datetime


class PrimaryComplaintProgressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reference: str
    status: str
    updated_at: datetime


class ComplaintOut(ComplaintSummary):
    suggested_category: CategoryRef | None
    latitude: float
    longitude: float
    location_source: str
    location_accuracy_m: float | None
    address_text: str | None
    files: list[FileOut]
    priority_score: float | None = None
    open_information_request: OpenInfoRequestOut | None = None
    primary_complaint: PrimaryComplaintProgressOut | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    event_type: str
    from_status: str | None
    to_status: str | None
    message: str | None
    visibility: str
    created_at: datetime
    # Who acted: only the role and department, never a name or an email address.
    actor_role: str | None = None
    actor_department: str | None = None


class ComplaintPage(BaseModel):
    items: list[ComplaintSummary]
    total: int
    page: int
    page_size: int


class WithdrawRequest(BaseModel):
    pass
