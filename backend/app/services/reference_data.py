"""Categories, departments and who handles what. Items are deactivated, never deleted."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.db.models import (
    AdministrativeArea,
    Category,
    Department,
    DepartmentResponsibility,
    User,
)
from app.repositories import work_orders
from app.services import audit


def _name_taken(
    session: Session,
    model: type[Category] | type[Department],
    name: str,
    except_id: int | None = None,
) -> bool:
    query = select(model.id).where(func.lower(model.name) == name.lower())
    if except_id is not None:
        query = query.where(model.id != except_id)
    return session.scalar(query) is not None


def _taken_error(what: str) -> ConflictError:
    message = f"A {what} with this name already exists."
    return ConflictError(message, code="name_taken", fields={"name": message})


def _snapshot(row: Any, *fields: str) -> dict[str, Any]:
    return {field: getattr(row, field) for field in fields}


# ----- categories -----------------------------------------------------------------------------

CATEGORY_FIELDS = ("name", "description", "sort_order", "is_active")


def list_categories(session: Session, *, active_only: bool) -> list[Category]:
    query = select(Category).order_by(Category.sort_order, Category.name)
    if active_only:
        query = query.where(Category.is_active.is_(True))
    return list(session.scalars(query))


def create_category(
    session: Session, *, actor: User, name: str, description: str | None, sort_order: int
) -> Category:
    if _name_taken(session, Category, name):
        raise _taken_error("category")
    row = Category(name=name, description=description, sort_order=sort_order)
    session.add(row)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise _taken_error("category") from error
    audit.record(
        session,
        action="category.create",
        entity_type="category",
        entity_id=row.id,
        actor=actor,
        after=_snapshot(row, *CATEGORY_FIELDS),
    )
    session.commit()
    return row


def update_category(
    session: Session, *, actor: User, category_id: int, changes: dict[str, Any]
) -> Category:
    row = session.get(Category, category_id, with_for_update=True)
    if row is None:
        raise NotFoundError("That category does not exist.")
    if "name" in changes and _name_taken(session, Category, changes["name"], except_id=row.id):
        raise _taken_error("category")
    before = _snapshot(row, *CATEGORY_FIELDS)
    for key, value in changes.items():
        setattr(row, key, value)
    after = _snapshot(row, *CATEGORY_FIELDS)
    if after != before:
        audit.record(
            session,
            action="category.update",
            entity_type="category",
            entity_id=row.id,
            actor=actor,
            before=before,
            after=after,
        )
        session.commit()
    return row


# ----- departments ----------------------------------------------------------------------------

DEPARTMENT_FIELDS = ("name", "is_active")


def list_departments(session: Session, *, active_only: bool = False) -> list[Department]:
    query = select(Department).order_by(Department.name)
    if active_only:
        query = query.where(Department.is_active.is_(True))
    return list(session.scalars(query))


def create_department(session: Session, *, actor: User, name: str) -> Department:
    if _name_taken(session, Department, name):
        raise _taken_error("department")
    row = Department(name=name)
    session.add(row)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise _taken_error("department") from error
    audit.record(
        session,
        action="department.create",
        entity_type="department",
        entity_id=row.id,
        actor=actor,
        after=_snapshot(row, *DEPARTMENT_FIELDS),
    )
    session.commit()
    return row


def update_department(
    session: Session, *, actor: User, department_id: int, changes: dict[str, Any]
) -> Department:
    row = session.get(Department, department_id, with_for_update=True)
    if row is None:
        raise NotFoundError("That department does not exist.")
    if "name" in changes and _name_taken(session, Department, changes["name"], except_id=row.id):
        raise _taken_error("department")
    if changes.get("is_active") is False and row.is_active:
        # EC-15: work in progress must be reassigned first.
        open_orders = work_orders.count_active_for_department(session, row.id)
        if open_orders:
            raise ConflictError(
                f"This department has {open_orders} open work "
                f"order{'s' if open_orders != 1 else ''}. "
                "Reassign them before deactivating it.",
                code="department_in_use",
            )
    before = _snapshot(row, *DEPARTMENT_FIELDS)
    for key, value in changes.items():
        setattr(row, key, value)
    after = _snapshot(row, *DEPARTMENT_FIELDS)
    if after != before:
        audit.record(
            session,
            action="department.update",
            entity_type="department",
            entity_id=row.id,
            actor=actor,
            before=before,
            after=after,
        )
        session.commit()
    return row


# ----- responsibilities -----------------------------------------------------------------------


def list_responsibilities(
    session: Session, *, category_id: int | None, department_id: int | None, include_inactive: bool
) -> list[DepartmentResponsibility]:
    query = select(DepartmentResponsibility).order_by(
        DepartmentResponsibility.category_id,
        DepartmentResponsibility.department_id,
        DepartmentResponsibility.id,
    )
    if category_id is not None:
        query = query.where(DepartmentResponsibility.category_id == category_id)
    if department_id is not None:
        query = query.where(DepartmentResponsibility.department_id == department_id)
    if not include_inactive:
        query = query.where(DepartmentResponsibility.is_active.is_(True))
    return list(session.scalars(query))


def create_responsibility(
    session: Session, *, actor: User, category_id: int, department_id: int, area_id: int | None
) -> DepartmentResponsibility:
    category = session.get(Category, category_id)
    department = session.get(Department, department_id)
    fields: dict[str, str] = {}
    if category is None or not category.is_active:
        fields["category_id"] = "Choose a category that exists and is active."
    if department is None or not department.is_active:
        fields["department_id"] = "Choose a department that exists and is active."
    if area_id is not None:
        area = session.get(AdministrativeArea, area_id)
        if area is None or not area.is_active:
            fields["area_id"] = "Choose an area that exists and is active."
    if fields:
        raise ValidationFailedError(fields=fields)

    row = DepartmentResponsibility(
        category_id=category_id, department_id=department_id, area_id=area_id
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError(
            "This department already handles this category here.", code="responsibility_exists"
        ) from error
    audit.record(
        session,
        action="responsibility.create",
        entity_type="responsibility",
        entity_id=row.id,
        actor=actor,
        after=_snapshot(row, "category_id", "department_id", "area_id", "is_active"),
    )
    session.commit()
    return row


def set_responsibility_active(
    session: Session, *, actor: User, responsibility_id: int, is_active: bool
) -> DepartmentResponsibility:
    row = session.get(DepartmentResponsibility, responsibility_id, with_for_update=True)
    if row is None:
        raise NotFoundError("That responsibility does not exist.")
    if row.is_active != is_active:
        before = {"is_active": row.is_active}
        row.is_active = is_active
        audit.record(
            session,
            action="responsibility.update",
            entity_type="responsibility",
            entity_id=row.id,
            actor=actor,
            before=before,
            after={"is_active": is_active},
        )
        session.commit()
    return row
