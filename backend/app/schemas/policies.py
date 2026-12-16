"""Pydantic response schemas for municipal policy documents, versions, and citations."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PolicyVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    version_label: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    status: str
    is_active: bool
    embedding_model: str | None
    indexed_at: datetime | None
    error: str | None
    uploaded_by: int | None
    created_at: datetime


class PolicyDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_by: int | None
    created_at: datetime
    versions: list[PolicyVersionOut] = Field(default_factory=list)


class PolicyUploadResponse(BaseModel):
    document: PolicyDocumentOut
    version: PolicyVersionOut


class CitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id: int
    document_id: int
    document_title: str
    version_id: int
    version_label: str
    chunk_index: int
    text: str
    heading_path: str | None
    section: str | None
    page_start: int | None
    page_end: int | None
