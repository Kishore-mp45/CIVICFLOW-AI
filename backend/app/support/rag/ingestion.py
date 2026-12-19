"""Policy upload, page-preserving PDF splitting, indexing, and activation (P7-T01/02/07)."""

from __future__ import annotations

import contextlib
import io
import re
from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.logging import request_id_var
from app.db.models import Job, PolicyChunk, PolicyDocument, PolicyVersion, User
from app.jobs import queue
from app.processing.sarvam_client import SarvamAPI
from app.processing.schemas import DocumentResult
from app.services import audit
from app.support.files.storage import FileStorage, new_storage_key, sha256_hex
from app.support.files.validation import (
    _ACTIVE_PDF,
    _EXTENSIONS,
    DOCX,
    PDF,
    CheckedFile,
    IncomingFile,
    UploadProblemError,
    _check_docx,
    sniff,
)
from app.support.rag.chunking import ChunkDraft, PageContent, chunk_pages

if TYPE_CHECKING:
    from app.support.rag.embeddings import EmbeddingModelAPI
    from app.support.rag.vector_store import VectorStoreAPI

POLICY_MAX_DOCUMENT_MB_FLOOR = 100
POLICY_DOCUMENT_TITLE_MAX = 300
POLICY_VERSION_LABEL_MAX = 50


@dataclass(frozen=True)
class CitationSource:
    """Resolved policy chunk joined with its version and parent document."""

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


def validate_policy_file(incoming: IncomingFile, settings: Settings) -> CheckedFile:
    """Validate a policy upload (PDF or DOCX) without rejecting PDFs over 20 pages."""
    name = incoming.name.replace("\\", "/").rsplit("/", 1)[-1][:120] or "file"
    data = incoming.data
    if not data:
        raise UploadProblemError(f"{name} is empty.", code="empty_file")

    kind = sniff(data)
    if kind not in (PDF, DOCX):
        raise UploadProblemError(
            f"{name} must be a PDF or Word (.docx) document.",
            code="unsupported_type",
        )

    extension = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    claimed = _EXTENSIONS.get(extension)
    if claimed is not None and claimed is not kind:
        raise UploadProblemError(
            f"{name} does not look like the type its name says.",
            code="type_mismatch",
        )

    max_mb = max(settings.max_document_mb, POLICY_MAX_DOCUMENT_MB_FLOOR)
    if len(data) > max_mb * 1024 * 1024:
        raise UploadProblemError(f"{name} is larger than {max_mb} MB.", code="too_large")

    pages: int | None = None
    if kind is PDF:
        if _ACTIVE_PDF.search(data):
            raise UploadProblemError(
                f"{name} contains active content, which is not allowed.",
                code="active_content",
            )
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise UploadProblemError(
                    f"{name} is password protected. Please remove the password.",
                    code="encrypted",
                )
            pages = len(reader.pages)
        except UploadProblemError:
            raise
        except (PyPdfError, ValueError, KeyError, OSError, RecursionError) as error:
            raise UploadProblemError(
                f"{name} is damaged and could not be opened.",
                code="corrupt_file",
            ) from error
        if pages == 0:
            raise UploadProblemError(f"{name} has no pages.", code="empty_file")
    else:
        _check_docx(name, data)

    return CheckedFile(name=name, data=data, type=kind, page_count=pages)


def split_pdf_pages(pdf_bytes: bytes, *, batch_size: int = 20) -> list[tuple[int, int, bytes]]:
    """Split a PDF into slices of at most `batch_size` pages, preserving 1-based page bounds."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    reader = PdfReader(io.BytesIO(pdf_bytes))
    total_pages = len(reader.pages)
    if total_pages == 0:
        return []

    batches: list[tuple[int, int, bytes]] = []
    for start_idx in range(0, total_pages, batch_size):
        end_idx = min(start_idx + batch_size, total_pages)
        writer = PdfWriter()
        for page_idx in range(start_idx, end_idx):
            writer.add_page(reader.pages[page_idx])
        buffer = io.BytesIO()
        writer.write(buffer)
        batches.append((start_idx + 1, end_idx, buffer.getvalue()))
    return batches


# Sarvam writes a description under every photograph in a PDF ("The image shows a road with...").
# That is its own wording, not the document's, so it must never be indexed or cited.
_PICTURE_DESCRIPTION = re.compile(
    r"\b(?:The|This) (?:image|photo|photograph|picture) "
    r"(?:shows|depicts|captures|features)\b.*"
)


def strip_picture_descriptions(markdown: str) -> str:
    """Remove model-written photo descriptions, from where one starts to the end of its line."""
    lines = [_PICTURE_DESCRIPTION.sub("", line).rstrip() for line in markdown.split("\n")]
    return "\n".join(lines)


def chunk_page_runs(pages: list[PageContent]) -> list[ChunkDraft]:
    """Chunk each run of consecutive pages on its own.

    When only some pages are indexed, a chunk must not join the end of one section to the start
    of a distant one: its page range would then claim pages that were never read.
    """
    runs: list[list[PageContent]] = []
    for page in pages:
        previous = runs[-1][-1].page_number if runs else None
        adjacent = bool(runs) and (
            (previous is None and page.page_number is None)  # unnumbered text stays together
            or (
                previous is not None
                and page.page_number is not None
                and page.page_number == previous + 1
            )
        )
        if adjacent:
            runs[-1].append(page)
        else:
            runs.append([page])
    drafts: list[ChunkDraft] = []
    for run in runs:
        for draft in chunk_pages(run):
            drafts.append(replace(draft, chunk_index=len(drafts)))
    return drafts


def split_selected_pages(
    pdf_bytes: bytes, pages: Collection[int], *, batch_size: int = 20
) -> list[tuple[list[int], bytes]]:
    """Cut only the chosen 1-based pages into slices of at most `batch_size` pages.

    Each slice comes with the original page numbers it holds, in order, so a citation still
    names the page of the source document even though other pages were left out.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    reader = PdfReader(io.BytesIO(pdf_bytes))
    total_pages = len(reader.pages)
    wanted = sorted(set(pages))
    outside = [number for number in wanted if number < 1 or number > total_pages]
    if outside:
        raise ValueError(f"Page(s) {outside} are not in this {total_pages}-page document.")

    slices: list[tuple[list[int], bytes]] = []
    for start in range(0, len(wanted), batch_size):
        numbers = wanted[start : start + batch_size]
        writer = PdfWriter()
        for number in numbers:
            writer.add_page(reader.pages[number - 1])
        buffer = io.BytesIO()
        writer.write(buffer)
        slices.append((numbers, buffer.getvalue()))
    return slices


def upload_policy_version(
    session: Session,
    settings: Settings,
    storage: FileStorage,
    *,
    title: str,
    version_label: str,
    incoming: IncomingFile,
    actor: User,
) -> tuple[PolicyDocument, PolicyVersion]:
    """Validate, store, and register a new policy document version and enqueue indexing."""
    clean_title = title.strip()
    clean_label = version_label.strip()
    fields: dict[str, str] = {}
    if not clean_title:
        fields["title"] = "Enter a policy document title."
    elif len(clean_title) > POLICY_DOCUMENT_TITLE_MAX:
        fields["title"] = f"Use no more than {POLICY_DOCUMENT_TITLE_MAX} characters."
    if not clean_label:
        fields["version_label"] = "Enter a version label."
    elif len(clean_label) > POLICY_VERSION_LABEL_MAX:
        fields["version_label"] = f"Use no more than {POLICY_VERSION_LABEL_MAX} characters."
    if fields:
        raise ValidationFailedError(fields=fields)

    try:
        checked = validate_policy_file(incoming, settings)
    except UploadProblemError as problem:
        raise ValidationFailedError(
            problem.message, code=problem.code, fields={"file": problem.message}
        ) from problem

    existing_doc = session.scalars(
        select(PolicyDocument).where(PolicyDocument.title == clean_title)
    ).first()
    if existing_doc is not None:
        duplicate_version = session.scalars(
            select(PolicyVersion.id).where(
                PolicyVersion.document_id == existing_doc.id,
                PolicyVersion.version_label == clean_label,
            )
        ).first()
        if duplicate_version is not None:
            raise ConflictError(
                "A version with this label already exists for this policy document.",
                code="version_exists",
                fields={"version_label": "This version label already exists for this document."},
            )

    key = new_storage_key("policies", checked.type.extension)
    storage.save(key, checked.data)

    try:
        document = existing_doc
        if document is None:
            document = PolicyDocument(title=clean_title, created_by=actor.id)
            session.add(document)
            session.flush()

        version = PolicyVersion(
            document_id=document.id,
            version_label=clean_label,
            storage_key=key,
            content_type=checked.type.content_type,
            size_bytes=len(checked.data),
            checksum_sha256=sha256_hex(checked.data),
            status="uploaded",
            is_active=False,
            uploaded_by=actor.id,
        )
        session.add(version)
        try:
            session.flush()
        except IntegrityError as error:
            raise ConflictError(
                "A version with this label already exists for this policy document.",
                code="version_exists",
                fields={"version_label": "This version label already exists for this document."},
            ) from error

        audit.record(
            session,
            action="policy_version.upload",
            entity_type="policy_version",
            entity_id=version.id,
            actor=actor,
            after={
                "document_id": document.id,
                "title": document.title,
                "version_label": version.version_label,
                "status": version.status,
                "size_bytes": version.size_bytes,
                "checksum_sha256": version.checksum_sha256,
            },
        )
        queue.enqueue(
            session,
            "index_policy_version",
            {"version_id": version.id, "request_id": request_id_var.get()},
            dedupe_key=f"index_policy:{version.id}",
        )
        session.commit()
    except Exception:
        session.rollback()
        storage.delete(key)
        raise

    session.refresh(document)
    session.refresh(version)
    return document, version


def _require_every_page(parsed: DocumentResult) -> None:
    """A policy with missing pages must not be searchable as if it were complete."""
    if parsed.pages_failed:
        raise ValueError(f"{parsed.pages_failed} page(s) could not be read. Upload a clearer copy.")


def index_policy_version(
    session: Session,
    *,
    version_id: int,
    settings: Settings,
    storage: FileStorage,
    sarvam: SarvamAPI,
    embedder: EmbeddingModelAPI | None = None,
    vector_store: VectorStoreAPI | None = None,
    auto_activate: bool = False,
    include_pages: Collection[int] | None = None,
) -> PolicyVersion:
    """Extract, chunk, embed, and index one PolicyVersion into PostgreSQL and the vector store.

    `include_pages` (PDF only) limits indexing to those 1-based pages, so covers, photographs,
    statistics and sections that have nothing to do with complaints are never read, chunked or
    embedded. Page numbers in citations stay those of the original document.
    """
    version = session.get(PolicyVersion, version_id)
    if version is None:
        raise NotFoundError("That policy version does not exist.")
    if version.is_active:
        raise ConflictError(
            "An active policy version cannot be reindexed directly; upload a new version instead.",
            code="version_active",
        )

    if embedder is None:
        from app.support.rag.embeddings import get_embedding_model

        embedder = get_embedding_model(settings)
    if vector_store is None:
        from app.support.rag.vector_store import get_vector_store

        vector_store = get_vector_store(settings)
    from app.support.rag.vector_store import VectorChunk

    version.status = "indexing"
    version.error = None
    session.commit()

    try:
        session.execute(delete(PolicyChunk).where(PolicyChunk.version_id == version_id))
        session.flush()
        vector_store.delete_version(version_id)

        raw_bytes = storage.read(version.storage_key)
        pages: list[PageContent] = []
        if version.content_type == PDF.content_type or version.storage_key.endswith(".pdf"):
            batch_size = max(1, settings.max_document_pages)
            if include_pages is not None:
                slices = split_selected_pages(raw_bytes, include_pages, batch_size=batch_size)
            else:
                slices = [
                    (list(range(start, end + 1)), data)
                    for start, end, data in split_pdf_pages(raw_bytes, batch_size=batch_size)
                ]
            for numbers, slice_bytes in slices:
                parsed = sarvam.parse_document(
                    slice_bytes,
                    filename=f"policy_{version.id}_p{numbers[0]}_{numbers[-1]}.pdf",
                    content_type=PDF.content_type,
                )
                _require_every_page(parsed)
                if parsed.pages and len(parsed.pages) == len(numbers):
                    pages.extend(
                        PageContent(
                            page_number=number, markdown=strip_picture_descriptions(markdown)
                        )
                        for number, markdown in zip(numbers, parsed.pages, strict=True)
                    )
                else:  # no usable page data: only name a page when the slice has exactly one
                    number = numbers[0] if len(numbers) == 1 else None
                    pages.append(
                        PageContent(
                            page_number=number, markdown=strip_picture_descriptions(parsed.text)
                        )
                    )
        else:
            parsed = sarvam.parse_document(
                raw_bytes,
                filename=f"policy_{version.id}.docx",
                content_type=version.content_type,
            )
            _require_every_page(parsed)
            pages.append(PageContent(page_number=None, markdown=parsed.text))

        drafts = chunk_page_runs(pages)
        if not drafts:
            raise ValueError("No text could be extracted from this policy document.")

        chunk_rows: list[PolicyChunk] = []
        for draft in drafts:
            row = PolicyChunk(
                version_id=version.id,
                chunk_index=draft.chunk_index,
                text=draft.text,
                heading_path=draft.heading_path,
                section=draft.section[:200] if draft.section else None,
                page_start=draft.page_start,
                page_end=draft.page_end,
                token_count=draft.token_count,
            )
            session.add(row)
            chunk_rows.append(row)
        session.flush()

        embeddings = embedder.embed_documents([row.text for row in chunk_rows])
        if len(embeddings) != len(chunk_rows):
            raise RuntimeError(
                f"Embedding count mismatch: expected {len(chunk_rows)}, got {len(embeddings)}"
            )

        vector_chunks = [
            VectorChunk(
                chunk_id=row.id,
                document_id=version.document_id,
                version_id=version.id,
                chunk_index=row.chunk_index,
            )
            for row in chunk_rows
        ]
        vector_store.upsert_chunks(vector_chunks, embeddings)

        version.status = "indexed"
        version.embedding_model = embedder.model_name[:100]
        version.indexed_at = datetime.now(UTC)
        version.error = None

        if auto_activate:
            activate_policy_version(session, version_id=version.id, actor=None, commit=False)

        session.commit()
    except Exception as exc:
        session.rollback()
        with contextlib.suppress(Exception):
            vector_store.delete_version(version_id)
        failed_version = session.get(PolicyVersion, version_id)
        if failed_version is not None:
            failed_version.status = "failed"
            failed_version.is_active = False
            failed_version.error = str(exc)[:500]
            session.commit()
        raise

    session.refresh(version)
    return version


def activate_policy_version(
    session: Session,
    *,
    version_id: int,
    actor: User | None = None,
    commit: bool = True,
) -> PolicyVersion:
    """Atomically activate an indexed PolicyVersion, deactivating any prior active version."""
    version = session.get(PolicyVersion, version_id, with_for_update=True)
    if version is None:
        raise NotFoundError("That policy version does not exist.")
    if version.status != "indexed":
        raise ConflictError(
            "Only an indexed policy version can be activated.",
            code="version_not_indexed",
        )

    previous_active = list(
        session.scalars(
            select(PolicyVersion)
            .where(
                PolicyVersion.document_id == version.document_id,
                PolicyVersion.is_active.is_(True),
                PolicyVersion.id != version.id,
            )
            .with_for_update()
        )
    )
    deactivated_ids = [prev.id for prev in previous_active]
    for prev in previous_active:
        prev.is_active = False
    # Flush deactivation before setting is_active=True so ux_policy_versions_one_active holds.
    session.flush()

    was_active = version.is_active
    version.is_active = True

    if not was_active or deactivated_ids:
        audit.record(
            session,
            action="policy_version.activate",
            entity_type="policy_version",
            entity_id=version.id,
            actor=actor,
            before={"is_active": was_active, "deactivated_version_ids": deactivated_ids},
            after={"is_active": True, "document_id": version.document_id},
        )

    if commit:
        session.commit()
        session.refresh(version)
    return version


def deactivate_policy_version(session: Session, *, version_id: int, actor: User) -> PolicyVersion:
    """Withdraw a policy from retrieval. Its passages stay readable for existing citations."""
    version = session.get(PolicyVersion, version_id, with_for_update=True)
    if version is None:
        raise NotFoundError("That policy version does not exist.")
    if not version.is_active:
        raise ConflictError("That policy version is not active.", code="version_not_active")
    version.is_active = False
    audit.record(
        session,
        action="policy_version.deactivate",
        entity_type="policy_version",
        entity_id=version.id,
        actor=actor,
        before={"is_active": True},
        after={"is_active": False, "document_id": version.document_id},
    )
    session.commit()
    session.refresh(version)
    return version


def reindex_policy_version(
    session: Session,
    *,
    version_id: int,
    actor: User,
) -> PolicyVersion:
    """Reset a failed/uploaded version to uploaded and re-enqueue its indexing job."""
    version = session.get(PolicyVersion, version_id, with_for_update=True)
    if version is None:
        raise NotFoundError("That policy version does not exist.")
    if version.is_active:
        raise ConflictError(
            "Cannot reindex an active policy version.",
            code="version_active",
        )
    if version.status not in ("failed", "uploaded"):
        raise ConflictError(
            "Only uploaded or failed policy versions can be reindexed.",
            code="invalid_status",
        )

    previous_status = version.status
    version.status = "uploaded"
    version.error = None

    dedupe_key = f"index_policy:{version.id}"
    payload = {"version_id": version.id, "request_id": request_id_var.get()}
    existing_job = session.scalars(
        select(Job).where(Job.dedupe_key == dedupe_key).with_for_update()
    ).first()
    if existing_job is not None:
        if existing_job.status in ("failed", "succeeded"):
            existing_job.status = "queued"
            existing_job.attempts = 0
            existing_job.run_after = func.clock_timestamp()
            existing_job.locked_at = None
            existing_job.locked_by = None
            existing_job.last_error = None
            existing_job.finished_at = None
            existing_job.payload = payload
    else:
        queue.enqueue(session, "index_policy_version", payload, dedupe_key=dedupe_key)

    audit.record(
        session,
        action="policy_version.reindex",
        entity_type="policy_version",
        entity_id=version.id,
        actor=actor,
        before={"status": previous_status},
        after={"status": version.status},
    )
    session.commit()
    session.refresh(version)
    return version


def list_policies(session: Session) -> list[tuple[PolicyDocument, list[PolicyVersion]]]:
    """Return every PolicyDocument paired with its PolicyVersions (newest first)."""
    documents = list(
        session.scalars(select(PolicyDocument).order_by(PolicyDocument.title, PolicyDocument.id))
    )
    if not documents:
        return []

    versions = list(
        session.scalars(
            select(PolicyVersion).order_by(
                PolicyVersion.created_at.desc(),
                PolicyVersion.id.desc(),
            )
        )
    )
    by_doc: dict[int, list[PolicyVersion]] = {doc.id: [] for doc in documents}
    for ver in versions:
        if ver.document_id in by_doc:
            by_doc[ver.document_id].append(ver)
    return [(doc, by_doc[doc.id]) for doc in documents]


def list_document_versions(session: Session, document_id: int) -> list[PolicyVersion]:
    """Return all versions for one PolicyDocument (newest first)."""
    document = session.get(PolicyDocument, document_id)
    if document is None:
        raise NotFoundError("That policy document does not exist.")
    return list(
        session.scalars(
            select(PolicyVersion)
            .where(PolicyVersion.document_id == document_id)
            .order_by(PolicyVersion.created_at.desc(), PolicyVersion.id.desc())
        )
    )


def get_citation_passage(session: Session, chunk_id: int) -> CitationSource | None:
    """Look up a PolicyChunk and its parent version/document metadata for citation viewing."""
    row = session.execute(
        select(PolicyChunk, PolicyVersion, PolicyDocument)
        .join(PolicyVersion, PolicyChunk.version_id == PolicyVersion.id)
        .join(PolicyDocument, PolicyVersion.document_id == PolicyDocument.id)
        .where(PolicyChunk.id == chunk_id)
    ).first()
    if row is None:
        return None
    chunk, version, document = row
    return CitationSource(
        chunk_id=chunk.id,
        document_id=document.id,
        document_title=document.title,
        version_id=version.id,
        version_label=version.version_label,
        chunk_index=chunk.chunk_index,
        text=chunk.text,
        heading_path=chunk.heading_path,
        section=chunk.section,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
    )
