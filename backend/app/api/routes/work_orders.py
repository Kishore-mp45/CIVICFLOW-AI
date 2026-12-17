"""Work order lifecycle, feedback, reopening, override, and manual assignment routes (P10)."""

from __future__ import annotations

import logging
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Access, AppSettings, CurrentUser, DbSession, require_permission
from app.core.errors import NotFoundError, PermissionDeniedError
from app.core.permissions import Permission, Scope, scope_for
from app.db.models import Category, Complaint, InformationRequest
from app.repositories import complaints as complaints_repo
from app.repositories.scope import ScopeContext
from app.schemas.complaints import (
    CategoryRef,
    ComplaintOut,
    FileOut,
    OpenInfoRequestOut,
    PrimaryComplaintProgressOut,
)
from app.schemas.work_orders import (
    ComplaintCloseRequest,
    ComplaintOverrideRequest,
    FeedbackCreate,
    FeedbackOut,
    ManualAssignRequest,
    ReopenRequest,
    SiteInspectionRequest,
    WorkOrderDetail,
    WorkOrderNoteCreate,
    WorkOrderNoteOut,
    WorkOrderPage,
    WorkOrderReturnRequest,
    WorkOrderSummary,
)
from app.services import feedback as feedback_service
from app.services import work_order as service
from app.support.files.storage import FileStorage, LocalFileStorage
from app.support.files.validation import IncomingFile

logger = logging.getLogger("app.access")

router = APIRouter(tags=["work-orders"])

ViewWorkOrders = Annotated[Access, Depends(require_permission(Permission.VIEW_WORK_ORDERS))]
UpdateWorkOrders = Annotated[Access, Depends(require_permission(Permission.UPDATE_WORK_ORDERS))]
CloseComplaint = Annotated[Access, Depends(require_permission(Permission.CLOSE_COMPLAINT))]
GiveFeedback = Annotated[Access, Depends(require_permission(Permission.GIVE_FEEDBACK))]
ViewComplaints = Annotated[Access, Depends(require_permission(Permission.VIEW_COMPLAINTS))]
OverrideFields = Annotated[Access, Depends(require_permission(Permission.CHANGE_COMPLAINT_FIELDS))]
ManualAssign = Annotated[Access, Depends(require_permission(Permission.DECIDE_REVIEW_TASKS))]


def _require_note_access(request: Request, user: CurrentUser) -> Access:
    for permission in (Permission.UPDATE_WORK_ORDERS, Permission.VIEW_INTERNAL_NOTES):
        scope = scope_for(user.role, permission)
        if scope is not Scope.NONE:
            return Access(user=user, scope=scope)
    logger.warning(
        "access_denied",
        extra={
            "user_id": user.id,
            "role": user.role,
            "permission": Permission.UPDATE_WORK_ORDERS.value,
            "path": request.url.path,
        },
    )
    raise PermissionDeniedError()


NoteAccess = Annotated[Access, Depends(_require_note_access)]


def get_storage(settings: AppSettings) -> FileStorage:
    return LocalFileStorage(settings.file_storage_path)


Storage = Annotated[FileStorage, Depends(get_storage)]


def _complaint_out(db: Session, complaint: Complaint, access: Access) -> ComplaintOut:
    sees_ai = scope_for(access.user.role, Permission.VIEW_AI_OUTPUT) is not Scope.NONE
    cat_ids = {
        cid for cid in (complaint.category_id, complaint.suggested_category_id) if cid is not None
    }
    category_names: dict[int, str] = {}
    if cat_ids:
        category_names = {
            c.id: c.name for c in db.scalars(select(Category).where(Category.id.in_(cat_ids)))
        }

    def _cat_ref(cid: int | None) -> CategoryRef | None:
        return CategoryRef(id=cid, name=category_names.get(cid, "")) if cid is not None else None

    files = complaints_repo.files(db, access.context, complaint.id) or []
    open_info = db.scalars(
        select(InformationRequest)
        .where(
            InformationRequest.complaint_id == complaint.id,
            InformationRequest.status == "open",
        )
        .order_by(InformationRequest.id.desc())
        .limit(1)
    ).first()
    primary = (
        db.get(Complaint, complaint.primary_complaint_id)
        if complaint.primary_complaint_id is not None
        else None
    )
    return ComplaintOut(
        id=complaint.id,
        reference=complaint.reference,
        status=complaint.status,
        description=complaint.description,
        category=_cat_ref(complaint.category_id),
        created_at=complaint.created_at,
        updated_at=complaint.updated_at,
        priority_level=complaint.priority_level if sees_ai else None,
        suggested_category=_cat_ref(complaint.suggested_category_id),
        latitude=complaint.latitude,
        longitude=complaint.longitude,
        location_source=complaint.location_source,
        location_accuracy_m=(
            float(complaint.location_accuracy_m)
            if complaint.location_accuracy_m is not None
            else None
        ),
        address_text=complaint.address_text,
        files=[FileOut.model_validate(f) for f in files],
        priority_score=(
            float(complaint.priority_score)
            if sees_ai and complaint.priority_score is not None
            else None
        ),
        open_information_request=(
            OpenInfoRequestOut.model_validate(open_info) if open_info is not None else None
        ),
        primary_complaint=(
            PrimaryComplaintProgressOut.model_validate(primary) if primary is not None else None
        ),
    )


@router.get("/work-orders")
def list_work_orders(
    db: DbSession,
    access: ViewWorkOrders,
    status_: Annotated[list[str] | None, Query(alias="status")] = None,
    department_id: int | None = None,
    complaint_id: int | None = None,
    priority_level: str | None = None,
    sort: Literal["newest", "oldest", "priority"] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> WorkOrderPage:
    """List work orders scoped to the caller's role and department."""
    result = service.list_work_orders_scoped(
        db,
        access.context,
        statuses=status_,
        department_id=department_id,
        complaint_id=complaint_id,
        priority_level=priority_level,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return WorkOrderPage(
        items=[WorkOrderSummary(**item) for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.get("/work-orders/{work_order_id}")
def get_work_order_detail(
    work_order_id: int,
    db: DbSession,
    access: ViewWorkOrders,
) -> WorkOrderDetail:
    """Return a scoped work order with linked complaint, location, files, notes, and citations."""
    detail = service.get_work_order_detail(db, access.context, work_order_id)
    return WorkOrderDetail(**detail)


@router.post("/work-orders/{work_order_id}/start")
def start_work_order(
    work_order_id: int,
    db: DbSession,
    access: UpdateWorkOrders,
) -> WorkOrderDetail:
    """Officer starts work on an OPEN work order (OPEN -> IN_PROGRESS)."""
    wo = service.start_work_order(
        db,
        access.context,
        work_order_id=work_order_id,
        actor=access.user,
    )
    return WorkOrderDetail(**service.get_work_order_detail(db, access.context, wo.id))


@router.post("/work-orders/{work_order_id}/notes", status_code=status.HTTP_201_CREATED)
def add_work_order_note(
    work_order_id: int,
    body: WorkOrderNoteCreate,
    db: DbSession,
    access: NoteAccess,
) -> WorkOrderNoteOut:
    """Add an internal or public note to a work order."""
    note = service.add_work_order_note(
        db,
        access.context,
        work_order_id=work_order_id,
        actor=access.user,
        body=body.body,
        visibility=body.visibility,
    )
    return WorkOrderNoteOut(
        id=note.id,
        work_order_id=note.work_order_id,
        author_id=note.author_id,
        author_email=access.user.email,
        author_role=access.user.role,
        body=note.body,
        visibility=note.visibility,
        created_at=note.created_at,
    )


@router.post("/work-orders/{work_order_id}/complete")
def complete_work_order(
    work_order_id: int,
    db: DbSession,
    settings: AppSettings,
    storage: Storage,
    access: UpdateWorkOrders,
    resolution_note: Annotated[str, Form()] = "",
    photo: Annotated[UploadFile | None, File()] = None,
) -> WorkOrderDetail:
    """Officer completes an IN_PROGRESS work order with a resolution note and optional photo."""
    photo_file: IncomingFile | None = None
    if photo is not None:
        max_bytes = settings.max_image_mb * 1024 * 1024
        raw = photo.file.read(max_bytes + 1)
        if raw or photo.filename:
            photo_file = IncomingFile(photo.filename or "completion_photo", raw)

    wo = service.complete_work_order(
        db,
        access.context,
        settings,
        storage,
        work_order_id=work_order_id,
        actor=access.user,
        resolution_note=resolution_note,
        photo_file=photo_file,
    )
    return WorkOrderDetail(**service.get_work_order_detail(db, access.context, wo.id))


@router.post("/work-orders/{work_order_id}/inspection")
def record_site_inspection(
    work_order_id: int,
    body: SiteInspectionRequest,
    db: DbSession,
    access: UpdateWorkOrders,
) -> WorkOrderDetail:
    """Officer records unknown priority factors after checking the site."""
    wo = service.record_site_inspection(
        db,
        access.context,
        work_order_id=work_order_id,
        actor=access.user,
        ratings=body.ratings,
    )
    return WorkOrderDetail(**service.get_work_order_detail(db, access.context, wo.id))


@router.post("/work-orders/{work_order_id}/return")
def return_work_order(
    work_order_id: int,
    body: WorkOrderReturnRequest,
    db: DbSession,
    access: UpdateWorkOrders,
) -> WorkOrderDetail:
    """Officer returns a work order with a reason, cancelling it and opening staff review."""
    wo = service.return_work_order(
        db,
        access.context,
        work_order_id=work_order_id,
        actor=access.user,
        reason=body.reason,
    )
    return WorkOrderDetail(**service.get_work_order_detail(db, access.context, wo.id))


@router.post("/complaints/{complaint_id}/close")
def close_complaint(
    complaint_id: int,
    db: DbSession,
    access: CloseComplaint,
    body: Annotated[ComplaintCloseRequest | None, Body()] = None,
) -> ComplaintOut:
    """Close a resolved complaint (citizen confirmation or staff/admin closure)."""
    complaint = service.close_complaint(
        db,
        access.context,
        complaint_id=complaint_id,
        actor=access.user,
        note=body.note if body is not None else None,
    )
    return _complaint_out(db, complaint, access)


@router.post("/complaints/{complaint_id}/reopen")
def reopen_complaint(
    complaint_id: int,
    body: ReopenRequest,
    db: DbSession,
    access: GiveFeedback,
) -> ComplaintOut:
    """Citizen requests reopening of a resolved complaint with a mandatory reason."""
    complaint = service.reopen_complaint(
        db,
        access.context,
        complaint_id=complaint_id,
        citizen=access.user,
        reason=body.reason,
    )
    return _complaint_out(db, complaint, access)


@router.post("/complaints/{complaint_id}/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    complaint_id: int,
    body: FeedbackCreate,
    db: DbSession,
    access: GiveFeedback,
) -> FeedbackOut:
    """Citizen submits a single 1-5 rating with optional comment on a resolved/closed complaint."""
    if complaints_repo.get(db, access.context, complaint_id) is None:
        raise NotFoundError("That complaint does not exist.")
    fb = feedback_service.submit_feedback(
        db,
        complaint_id=complaint_id,
        citizen=access.user,
        rating=body.rating,
        comment=body.comment,
    )
    return FeedbackOut.model_validate(fb)


@router.get("/complaints/{complaint_id}/feedback")
def get_feedback(
    complaint_id: int,
    db: DbSession,
    access: ViewComplaints,
) -> FeedbackOut | None:
    """Return the citizen feedback submitted for a visible complaint, if any."""
    if complaints_repo.get(db, access.context, complaint_id) is None:
        raise NotFoundError("That complaint does not exist.")
    fb = feedback_service.get_feedback_for_complaint(db, complaint_id)
    return FeedbackOut.model_validate(fb) if fb is not None else None


@router.post("/complaints/{complaint_id}/override")
def override_complaint(
    complaint_id: int,
    body: ComplaintOverrideRequest,
    db: DbSession,
    access: OverrideFields,
) -> ComplaintOut:
    """Staff or Admin overrides category, priority level, or active department with a reason."""
    complaint = service.override_complaint_fields(
        db,
        complaint_id=complaint_id,
        actor=access.user,
        category_id=body.category_id,
        priority_level=body.priority_level,
        department_id=body.department_id,
        reason=body.reason,
    )
    return _complaint_out(db, complaint, access)


@router.post("/complaints/{complaint_id}/manual-assign", status_code=status.HTTP_201_CREATED)
def manual_assign(
    complaint_id: int,
    body: ManualAssignRequest,
    db: DbSession,
    access: ManualAssign,
) -> WorkOrderDetail:
    """Staff or Admin manually assigns a complaint under review to a department."""
    wo = service.manual_assign_complaint(
        db,
        complaint_id=complaint_id,
        department_id=body.department_id,
        title=body.title,
        summary=body.summary,
        priority_level=body.priority_level,
        category_id=body.category_id,
        actor=access.user,
        reason=body.reason,
    )
    detail_context = ScopeContext(
        scope=Scope.ALL,
        user_id=access.user.id,
        department_id=access.user.department_id,
    )
    return WorkOrderDetail(**service.get_work_order_detail(db, detail_context, wo.id))
