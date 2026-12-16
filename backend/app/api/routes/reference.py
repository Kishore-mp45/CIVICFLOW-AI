from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import Access, AppSettings, CurrentUser, DbSession, require_permission  # noqa: F401
from app.core.permissions import Permission
from app.schemas.configuration import ConfigPublish, ConfigVersionOut
from app.schemas.reference import (
    CategoryCreate,
    CategoryOut,
    CategoryPublic,
    CategoryUpdate,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    ResponsibilityCreate,
    ResponsibilityOut,
    ResponsibilityUpdate,
)
from app.services import configuration, reference_data

ManageReference = Annotated[Access, Depends(require_permission(Permission.MANAGE_REFERENCE_DATA))]

public_router = APIRouter(tags=["reference"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])


@public_router.get("/categories")
def list_active_categories(db: DbSession, _user: CurrentUser) -> list[CategoryPublic]:
    """The categories a complaint can be filed under. Any signed-in user may read them."""
    return [
        CategoryPublic.model_validate(c)
        for c in reference_data.list_categories(db, active_only=True)
    ]


# ----- categories -----------------------------------------------------------------------------


@admin_router.get("/categories")
def admin_list_categories(db: DbSession, _a: ManageReference) -> list[CategoryOut]:
    return [
        CategoryOut.model_validate(c) for c in reference_data.list_categories(db, active_only=False)
    ]


@admin_router.post("/categories", status_code=status.HTTP_201_CREATED)
def admin_create_category(
    body: CategoryCreate, db: DbSession, access: ManageReference
) -> CategoryOut:
    row = reference_data.create_category(
        db,
        actor=access.user,
        name=body.name,
        description=body.description,
        sort_order=body.sort_order,
    )
    return CategoryOut.model_validate(row)


@admin_router.patch("/categories/{category_id}")
def admin_update_category(
    category_id: int, body: CategoryUpdate, db: DbSession, access: ManageReference
) -> CategoryOut:
    changes = body.model_dump(exclude_unset=True)
    # The description may be cleared by sending null. The other fields cannot be null.
    for key in ("name", "sort_order", "is_active"):
        if key in changes and changes[key] is None:
            del changes[key]
    row = reference_data.update_category(
        db, actor=access.user, category_id=category_id, changes=changes
    )
    return CategoryOut.model_validate(row)


# ----- departments ----------------------------------------------------------------------------


@admin_router.get("/departments")
def admin_list_departments(db: DbSession, _a: ManageReference) -> list[DepartmentOut]:
    return [DepartmentOut.model_validate(d) for d in reference_data.list_departments(db)]


@admin_router.post("/departments", status_code=status.HTTP_201_CREATED)
def admin_create_department(
    body: DepartmentCreate, db: DbSession, access: ManageReference
) -> DepartmentOut:
    return DepartmentOut.model_validate(
        reference_data.create_department(db, actor=access.user, name=body.name)
    )


@admin_router.patch("/departments/{department_id}")
def admin_update_department(
    department_id: int, body: DepartmentUpdate, db: DbSession, access: ManageReference
) -> DepartmentOut:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    row = reference_data.update_department(
        db, actor=access.user, department_id=department_id, changes=changes
    )
    return DepartmentOut.model_validate(row)


# ----- responsibilities -----------------------------------------------------------------------


@admin_router.get("/department-responsibilities")
def admin_list_responsibilities(
    db: DbSession,
    _a: ManageReference,
    category_id: int | None = None,
    department_id: int | None = None,
    include_inactive: Annotated[bool, Query()] = False,
) -> list[ResponsibilityOut]:
    rows = reference_data.list_responsibilities(
        db, category_id=category_id, department_id=department_id, include_inactive=include_inactive
    )
    return [ResponsibilityOut.model_validate(r) for r in rows]


@admin_router.post("/department-responsibilities", status_code=status.HTTP_201_CREATED)
def admin_create_responsibility(
    body: ResponsibilityCreate, db: DbSession, access: ManageReference
) -> ResponsibilityOut:
    row = reference_data.create_responsibility(
        db,
        actor=access.user,
        category_id=body.category_id,
        department_id=body.department_id,
        area_id=body.area_id,
    )
    return ResponsibilityOut.model_validate(row)


@admin_router.patch("/department-responsibilities/{responsibility_id}")
def admin_update_responsibility(
    responsibility_id: int, body: ResponsibilityUpdate, db: DbSession, access: ManageReference
) -> ResponsibilityOut:
    row = reference_data.set_responsibility_active(
        db, actor=access.user, responsibility_id=responsibility_id, is_active=body.is_active
    )
    return ResponsibilityOut.model_validate(row)


# ----- configuration --------------------------------------------------------------------------


@admin_router.get("/config")
def admin_active_config(db: DbSession, _a: ManageReference) -> dict[str, ConfigVersionOut | None]:
    """The active version of each kind of configuration (null where none is set yet)."""
    from app.db.models.constants import CONFIG_KINDS

    result: dict[str, ConfigVersionOut | None] = {}
    for kind in CONFIG_KINDS:
        row = configuration.get_active(db, kind)
        result[kind] = ConfigVersionOut.model_validate(row) if row else None
    return result


@admin_router.get("/config/{kind}/versions")
def admin_config_history(kind: str, db: DbSession, _a: ManageReference) -> list[ConfigVersionOut]:
    return [ConfigVersionOut.model_validate(v) for v in configuration.list_versions(db, kind)]


@admin_router.post("/config/{kind}", status_code=status.HTTP_201_CREATED)
def admin_publish_config(
    kind: str, body: ConfigPublish, db: DbSession, access: ManageReference
) -> ConfigVersionOut:
    """Save new values as the next version. Earlier versions are kept and unchanged."""
    row = configuration.publish(
        db, kind=kind, content=body.content, actor=access.user, note=body.note
    )
    return ConfigVersionOut.model_validate(row)
