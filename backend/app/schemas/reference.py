from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Names are trimmed. Blank or whitespace-only names are refused.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
DepartmentName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None
    is_active: bool
    sort_order: int


class CategoryPublic(BaseModel):
    """What any signed-in user needs to pick a category."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    description: Annotated[str | None, Field(max_length=500)] = None
    sort_order: Annotated[int, Field(ge=0, le=10_000)] = 0


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    description: Annotated[str | None, Field(max_length=500)] = None
    sort_order: Annotated[int | None, Field(ge=0, le=10_000)] = None
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    is_active: bool


class DepartmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: DepartmentName


class DepartmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: DepartmentName | None = None
    is_active: bool | None = None


class ResponsibilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: int
    department_id: int
    area_id: int | None
    is_active: bool


class ResponsibilityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: int
    department_id: int
    area_id: int | None = None


class ResponsibilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool
