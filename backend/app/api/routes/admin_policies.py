"""Admin policy management and staff/officer/admin citation endpoints."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status

from app.api.deps import Access, AppSettings, CurrentUser, DbSession, require_permission
from app.core.errors import NotFoundError, PermissionDeniedError
from app.core.permissions import Permission, Scope, scope_for
from app.schemas.policies import (
    CitationOut,
    PolicyDocumentOut,
    PolicyUploadResponse,
    PolicyVersionOut,
)
from app.support.files.storage import FileStorage, LocalFileStorage
from app.support.files.validation import IncomingFile
from app.support.rag import ingestion

logger = logging.getLogger("app.access")

admin_router = APIRouter(prefix="/admin/policies", tags=["admin-policies"])
public_router = APIRouter(prefix="/policies", tags=["policies"])

ManagePolicies = Annotated[Access, Depends(require_permission(Permission.MANAGE_REFERENCE_DATA))]


def get_storage(settings: AppSettings) -> FileStorage:
    return LocalFileStorage(settings.file_storage_path)


Storage = Annotated[FileStorage, Depends(get_storage)]


def _require_citation_access(request: Request, user: CurrentUser) -> Access:
    for permission in (Permission.VIEW_AI_OUTPUT, Permission.MANAGE_REFERENCE_DATA):
        scope = scope_for(user.role, permission)
        if scope is not Scope.NONE:
            return Access(user=user, scope=scope)
    logger.warning(
        "access_denied",
        extra={
            "user_id": user.id,
            "role": user.role,
            "permission": Permission.VIEW_AI_OUTPUT.value,
            "path": request.url.path,
        },
    )
    raise PermissionDeniedError()


CitationAccess = Annotated[Access, Depends(_require_citation_access)]


@admin_router.get("")
def list_policies(db: DbSession, _access: ManagePolicies) -> list[PolicyDocumentOut]:
    """List all policy documents and their versions."""
    return [
        PolicyDocumentOut(
            id=doc.id,
            title=doc.title,
            created_by=doc.created_by,
            created_at=doc.created_at,
            versions=[PolicyVersionOut.model_validate(ver) for ver in versions],
        )
        for doc, versions in ingestion.list_policies(db)
    ]


@admin_router.post("", status_code=status.HTTP_201_CREATED)
def upload_policy(
    db: DbSession,
    settings: AppSettings,
    storage: Storage,
    access: ManagePolicies,
    title: Annotated[str, Form()],
    version_label: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> PolicyUploadResponse:
    """Upload a PDF or DOCX policy document version and enqueue indexing."""
    max_bytes = max(settings.max_document_mb, ingestion.POLICY_MAX_DOCUMENT_MB_FLOOR) * 1024 * 1024
    raw_data = file.file.read(max_bytes + 1)
    incoming = IncomingFile(name=file.filename or "policy", data=raw_data)
    document, version = ingestion.upload_policy_version(
        db,
        settings,
        storage,
        title=title,
        version_label=version_label,
        incoming=incoming,
        actor=access.user,
    )
    version_out = PolicyVersionOut.model_validate(version)
    return PolicyUploadResponse(
        document=PolicyDocumentOut(
            id=document.id,
            title=document.title,
            created_by=document.created_by,
            created_at=document.created_at,
            versions=[version_out],
        ),
        version=version_out,
    )


@admin_router.get("/{document_id}/versions")
def list_document_versions(
    document_id: int, db: DbSession, _access: ManagePolicies
) -> list[PolicyVersionOut]:
    """List all versions of one policy document."""
    return [
        PolicyVersionOut.model_validate(ver)
        for ver in ingestion.list_document_versions(db, document_id)
    ]


@admin_router.post("/versions/{version_id}/activate")
def activate_version(version_id: int, db: DbSession, access: ManagePolicies) -> PolicyVersionOut:
    """Activate an indexed policy version, deactivating any prior active version."""
    version = ingestion.activate_policy_version(db, version_id=version_id, actor=access.user)
    return PolicyVersionOut.model_validate(version)


@admin_router.post("/versions/{version_id}/deactivate")
def deactivate_version(version_id: int, db: DbSession, access: ManagePolicies) -> PolicyVersionOut:
    """Stop a policy version from being used in retrieval."""
    version = ingestion.deactivate_policy_version(db, version_id=version_id, actor=access.user)
    return PolicyVersionOut.model_validate(version)


@admin_router.post("/versions/{version_id}/reindex")
def reindex_version(version_id: int, db: DbSession, access: ManagePolicies) -> PolicyVersionOut:
    """Re-enqueue background indexing for a failed or uploaded policy version."""
    version = ingestion.reindex_policy_version(db, version_id=version_id, actor=access.user)
    return PolicyVersionOut.model_validate(version)


@public_router.get("/citations/{chunk_id}")
def get_citation(chunk_id: int, db: DbSession, _access: CitationAccess) -> CitationOut:
    """Fetch full passage text and source metadata for a cited policy chunk."""
    passage = ingestion.get_citation_passage(db, chunk_id)
    if passage is None:
        raise NotFoundError("That policy citation does not exist.")
    return CitationOut.model_validate(passage)
