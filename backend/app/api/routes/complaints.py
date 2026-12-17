import re
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Access, AppSettings, DbSession, require_permission
from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.permissions import Permission, Scope, scope_for
from app.db.models import Category, Complaint, Department, InformationRequest, User
from app.repositories import complaints as repo
from app.schemas.complaints import (
    CategoryRef,
    ComplaintOut,
    ComplaintPage,
    ComplaintSummary,
    EventOut,
    FileOut,
    OpenInfoRequestOut,
    PrimaryComplaintProgressOut,
)
from app.services import complaint as service
from app.services import lifecycle, review
from app.services import work_order as work_order_service
from app.support.files.storage import FileStorage, LocalFileStorage
from app.support.files.validation import CheckedFile, IncomingFile, UploadProblemError, check_files

router = APIRouter(tags=["complaints"])
_KEY = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

Submit = Annotated[Access, Depends(require_permission(Permission.SUBMIT_COMPLAINT))]
View = Annotated[Access, Depends(require_permission(Permission.VIEW_COMPLAINTS))]
Withdraw = Annotated[Access, Depends(require_permission(Permission.WITHDRAW_COMPLAINT))]
AnswerInfo = Annotated[Access, Depends(require_permission(Permission.ANSWER_INFORMATION_REQUESTS))]


def get_storage(settings: AppSettings) -> FileStorage:
    return LocalFileStorage(settings.file_storage_path)


Storage = Annotated[FileStorage, Depends(get_storage)]


def _category_names(db: Session) -> dict[int, str]:
    return {c.id: c.name for c in db.scalars(select(Category))}


def _ref(names: dict[int, str], category_id: int | None) -> CategoryRef | None:
    return CategoryRef(id=category_id, name=names.get(category_id, "")) if category_id else None


def _summary(c: Complaint, names: dict[int, str], sees_ai: bool) -> dict[str, object]:
    return {
        "id": c.id,
        "reference": c.reference,
        "status": c.status,
        "description": c.description,
        "category": _ref(names, c.category_id),
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "priority_level": c.priority_level if sees_ai else None,
    }


def _sees_ai(user_role: str) -> bool:
    return scope_for(user_role, Permission.VIEW_AI_OUTPUT) is not Scope.NONE


def _read_and_check_files(
    files: list[UploadFile] | None,
    settings: Settings,
) -> tuple[list[IncomingFile], list[CheckedFile]]:
    biggest = (
        max(settings.max_image_mb, settings.max_audio_mb, settings.max_document_mb) * 1024 * 1024
    )
    incoming = [
        IncomingFile(f.filename or "file", f.file.read(biggest + 1))
        for f in (files or [])
        if f.filename
    ]
    try:
        checked = check_files(incoming, settings)
    except UploadProblemError as problem:
        raise ValidationFailedError(
            problem.message, code=problem.code, fields={"files": problem.message}
        ) from problem
    return incoming, checked


def _detail(db: Session, c: Complaint, access: Access) -> ComplaintOut:
    names, sees_ai = _category_names(db), _sees_ai(access.user.role)
    files = repo.files(db, access.context, c.id) or []
    open_info = db.scalars(
        select(InformationRequest)
        .where(
            InformationRequest.complaint_id == c.id,
            InformationRequest.status == "open",
        )
        .order_by(InformationRequest.id.desc())
        .limit(1)
    ).first()
    primary = (
        db.get(Complaint, c.primary_complaint_id) if c.primary_complaint_id is not None else None
    )
    return ComplaintOut(
        **_summary(c, names, sees_ai),
        suggested_category=_ref(names, c.suggested_category_id),
        latitude=c.latitude,
        longitude=c.longitude,
        location_source=c.location_source,
        location_accuracy_m=float(c.location_accuracy_m)
        if c.location_accuracy_m is not None
        else None,
        address_text=c.address_text,
        files=[FileOut.model_validate(f) for f in files],
        priority_score=float(c.priority_score)
        if sees_ai and c.priority_score is not None
        else None,
        open_information_request=(
            OpenInfoRequestOut.model_validate(open_info) if open_info is not None else None
        ),
        primary_complaint=(
            PrimaryComplaintProgressOut.model_validate(primary) if primary is not None else None
        ),
    )


@router.post("/complaints", status_code=status.HTTP_201_CREATED)
def submit(
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    storage: Storage,
    access: Submit,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    description: Annotated[str | None, Form()] = None,
    latitude: Annotated[float | None, Form()] = None,
    longitude: Annotated[float | None, Form()] = None,
    location_source: Annotated[Literal["map_pin", "device", "geocoded"], Form()] = "map_pin",
    location_accuracy_m: Annotated[float | None, Form()] = None,
    address_text: Annotated[str | None, Form()] = None,
    suggested_category_id: Annotated[int | None, Form()] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    privacy_consent: Annotated[bool, Form()] = False,
) -> ComplaintOut:
    """Send a new complaint. Processing happens afterwards, so this answers straight away."""
    if idempotency_key is None or not _KEY.match(idempotency_key):
        raise ValidationFailedError(
            fields={"idempotency_key": "Send a unique Idempotency-Key header (8 to 64 characters)."}
        )
    if latitude is None or longitude is None:
        raise ValidationFailedError(fields={"location": "Choose a location on the map."})
    if not privacy_consent:
        raise ValidationFailedError(
            fields={"privacy_consent": "Agree to the privacy notice before sending."}
        )

    _, checked = _read_and_check_files(files, settings)

    complaint, created = service.submit_complaint(
        db,
        settings,
        storage,
        citizen=access.user,
        idempotency_key=idempotency_key,
        files=checked,
        data=service.NewComplaint(
            description=description,
            latitude=latitude,
            longitude=longitude,
            location_source=location_source,
            location_accuracy_m=location_accuracy_m,
            address_text=address_text,
            suggested_category_id=suggested_category_id,
        ),
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return _detail(db, complaint, access)


@router.get("/complaints")
def list_complaints(
    db: DbSession,
    access: View,
    status_: Annotated[list[str] | None, Query(alias="status")] = None,
    category_id: int | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ComplaintPage:
    result = repo.list_complaints(
        db,
        access.context,
        statuses=status_,
        category_id=category_id,
        search=q,
        page=page,
        page_size=page_size,
    )
    names, sees_ai = _category_names(db), _sees_ai(access.user.role)
    return ComplaintPage(
        items=[ComplaintSummary(**_summary(c, names, sees_ai)) for c in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.get("/complaints/{complaint_id}")
def get_complaint(complaint_id: int, db: DbSession, access: View) -> ComplaintOut:
    complaint = repo.get(db, access.context, complaint_id)
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    return _detail(db, complaint, access)


@router.get("/complaints/{complaint_id}/timeline")
def get_timeline(complaint_id: int, db: DbSession, access: View) -> list[EventOut]:
    events = repo.timeline(db, access.context, complaint_id)
    if events is None:
        raise NotFoundError("That complaint does not exist.")
    actor_ids = {e.actor_id for e in events if e.actor_id is not None}
    actors: dict[int, tuple[str, str | None]] = {}
    if actor_ids:
        rows = db.execute(
            select(User.id, User.role, Department.name)
            .outerjoin(Department, Department.id == User.department_id)
            .where(User.id.in_(actor_ids))
        )
        actors = {user_id: (role, department) for user_id, role, department in rows}
    out: list[EventOut] = []
    for event in events:
        item = EventOut.model_validate(event)
        role, department = actors.get(event.actor_id or 0, (None, None))
        item.actor_role = role
        item.actor_department = department
        out.append(item)
    return out


@router.post("/complaints/{complaint_id}/information-reply")
def submit_information_reply(
    complaint_id: int,
    db: DbSession,
    settings: AppSettings,
    storage: Storage,
    access: AnswerInfo,
    reply: Annotated[str, Form()] = "",
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> ComplaintOut:
    """Record a citizen's reply to an open information request and resume workflow processing."""
    if repo.get(db, access.context, complaint_id) is None:
        raise NotFoundError("That complaint does not exist.")
    incoming, _ = _read_and_check_files(files, settings)
    complaint = review.submit_information_reply(
        db,
        settings,
        storage,
        complaint_id=complaint_id,
        citizen=access.user,
        reply_text=reply,
        incoming_files=incoming,
    )
    return _detail(db, complaint, access)


@router.post("/complaints/{complaint_id}/withdraw")
def withdraw(complaint_id: int, db: DbSession, access: Withdraw) -> ComplaintOut:
    """The citizen takes the complaint back. Not possible once work has been assigned."""
    if repo.get(db, access.context, complaint_id) is None:
        raise NotFoundError("That complaint does not exist.")
    complaint = lifecycle.change_status(
        db,
        complaint_id=complaint_id,
        to_status="WITHDRAWN",
        actor=access.user,
        commit=False,
    )
    review.cancel_active_workflow_for_withdrawal(db, complaint_id, commit=False)
    work_order_service.handle_duplicate_cascade(
        db, primary_complaint_id=complaint_id, actor=access.user, commit=False
    )
    db.commit()
    db.refresh(complaint)
    return _detail(db, complaint, access)


@router.get("/files/{file_id}")
def download_file(file_id: int, db: DbSession, storage: Storage, access: View) -> StreamingResponse:
    """A file, only if its complaint is visible to the user. The type comes from our own record."""
    file = repo.get_file(db, access.context, file_id)
    if file is None:
        raise NotFoundError("That file does not exist.")
    try:
        content = storage.open(file.storage_key)
    except FileNotFoundError as missing:
        raise NotFoundError("That file was removed after the retention period.") from missing
    safe_name = quote(file.original_name)
    disposition = "inline" if file.media_kind == "image" else "attachment"
    return StreamingResponse(
        content,
        media_type=file.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{safe_name}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
            "Content-Length": str(file.size_bytes),
        },
    )
