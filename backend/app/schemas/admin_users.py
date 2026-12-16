from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.auth import UserOut

RoleName = Literal["citizen", "staff", "officer", "admin"]


class AdminUserOut(UserOut):
    is_active: bool
    created_at: datetime


class AdminUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=320)
    role: RoleName
    department_id: int | None = None


class AdminUserUpdate(BaseModel):
    """Only the fields that are sent are changed."""

    model_config = ConfigDict(extra="forbid")
    role: RoleName | None = None
    department_id: int | None = None
    is_active: bool | None = None


class ResetCodeOut(BaseModel):
    code: str
    expires_at: datetime


class AdminUserCreated(BaseModel):
    user: AdminUserOut
    reset_code: str
    reset_code_expires_at: datetime


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int
