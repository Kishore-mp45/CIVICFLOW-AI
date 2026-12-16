from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import Access, AppSettings, DbSession, require_permission
from app.core.errors import NotFoundError
from app.core.permissions import Permission
from app.repositories import users as user_repo
from app.schemas.admin_users import (
    AdminUserCreate,
    AdminUserCreated,
    AdminUserOut,
    AdminUserPage,
    AdminUserUpdate,
    ResetCodeOut,
    RoleName,
)
from app.services import admin_users

router = APIRouter(prefix="/admin/users", tags=["admin"])

ManageUsers = Annotated[Access, Depends(require_permission(Permission.MANAGE_USERS))]


@router.get("")
def list_users(
    db: DbSession,
    _access: ManageUsers,
    role: RoleName | None = None,
    is_active: bool | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Part of an email address")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AdminUserPage:
    items, total = user_repo.list_users(
        db, role=role, is_active=is_active, search=q, page=page, page_size=page_size
    )
    return AdminUserPage(
        items=[AdminUserOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(
    body: AdminUserCreate, db: DbSession, settings: AppSettings, access: ManageUsers
) -> AdminUserCreated:
    """Create an account without a password. The one-time code lets the user choose one."""
    user, code, expires_at = admin_users.create_user(
        db,
        settings,
        actor=access.user,
        email=body.email,
        role=body.role,
        department_id=body.department_id,
    )
    return AdminUserCreated(
        user=AdminUserOut.model_validate(user), reset_code=code, reset_code_expires_at=expires_at
    )


@router.get("/{user_id}")
def get_user(user_id: int, db: DbSession, _access: ManageUsers) -> AdminUserOut:
    user = user_repo.get_by_id(db, user_id)
    if user is None:
        raise NotFoundError("That user does not exist.")
    return AdminUserOut.model_validate(user)


@router.patch("/{user_id}")
def update_user(
    user_id: int, body: AdminUserUpdate, db: DbSession, access: ManageUsers
) -> AdminUserOut:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("role") is None:
        changes.pop("role", None)
    if changes.get("is_active") is None:
        changes.pop("is_active", None)
    user = admin_users.update_user(db, actor=access.user, user_id=user_id, changes=changes)
    return AdminUserOut.model_validate(user)


@router.post("/{user_id}/reset-code", status_code=status.HTTP_201_CREATED)
def issue_reset_code(
    user_id: int, db: DbSession, settings: AppSettings, access: ManageUsers
) -> ResetCodeOut:
    """Make a new single-use code for a user who forgot their password."""
    code, expires_at = admin_users.issue_reset_code(
        db, settings, actor=access.user, user_id=user_id
    )
    return ResetCodeOut(code=code, expires_at=expires_at)
