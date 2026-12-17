"""Turning a complaint's files into the unified input (FR-12 to FR-17, EC-01 to EC-04).

Runs in the worker, before any agent. It is safe to run twice: a file that already has a result
is skipped, so a retry after a crash only does the remaining work.
"""

import logging
import re
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import request_id_var
from app.db.models import (
    Category,
    Complaint,
    ComplaintFile,
    FileExtraction,
    InformationRequest,
    ReviewTask,
    WorkflowRun,
)
from app.jobs import queue
from app.processing import schemas as s
from app.processing.images import ImageProblemError, prepare_photo
from app.processing.sarvam_client import SarvamAPI, SarvamBadOutputError, SarvamRejectedError
from app.processing.text import normalize_text
from app.services import lifecycle
from app.support.files import audio
from app.support.files.storage import FileStorage
from app.support.gis.coordinates import GeoPoint
from app.support.gis.jurisdiction import lookup_jurisdiction

logger = logging.getLogger("app.pipeline")
MIN_TRANSCRIPT_WORDS = 3
MAX_TEXT_FILE_CHARS = 20_000
_PLAIN_TEXT = frozenset({"text/plain", "text/markdown"})
_LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")  # such as ta-IN; anything else is not usable
MIN_LANGUAGE_CONFIDENCE = 0.6
_AUDIO_READERS = {
    "audio/wav": audio.wav_duration,
    "audio/mpeg": audio.mp3_duration,
    "audio/mp4": audio.mp4_duration,
    "audio/webm": audio.webm_duration,
}
_DEAD_ENDS = lifecycle.TERMINAL


def build_unified_input(session: Session, complaint: Complaint) -> s.UnifiedComplaintInput:
    """The complaint as the agents will read it: typed text plus what each file contained."""
    parts: list[s.UnifiedPart] = []
    if complaint.description and complaint.description.strip():
        parts.append(s.UnifiedPart(kind="text", content=complaint.description, processor="citizen"))
    rows = session.execute(
        select(FileExtraction)
        .join(ComplaintFile, ComplaintFile.id == FileExtraction.file_id)
        .where(ComplaintFile.complaint_id == complaint.id)
        .order_by(FileExtraction.id)
    ).scalars()
    for row in rows:
        parts.append(
            s.UnifiedPart(
                kind=row.kind,
                file_id=row.file_id,
                content=row.content or "",
                data=row.data,
                language=row.language,
                quality_flags=list(row.quality_flags or []),
                processor=row.processor,
            )
        )
    return s.UnifiedComplaintInput(
        complaint_id=complaint.id, reference=complaint.reference, parts=parts
    )


def process_complaint(
    session: Session,
    *,
    complaint_id: int,
    settings: Settings,
    storage: FileStorage,
    sarvam: SarvamAPI,
) -> str:
    """Read every file of a complaint. Returns what happened: skipped, processed or needs_review."""
    complaint = session.get(Complaint, complaint_id)
    if complaint is None or complaint.status in _DEAD_ENDS:
        return "skipped"
    if complaint.status == "SUBMITTED":
        lifecycle.change_status(
            session, complaint_id=complaint_id, to_status="PROCESSING", actor=None
        )
        session.refresh(complaint)

    _assign_jurisdiction(session, complaint)

    categories = list(
        session.scalars(
            select(Category.name)
            .where(Category.is_active.is_(True))
            .order_by(Category.sort_order, Category.name)
        )
    )
    done = set(
        session.scalars(
            select(FileExtraction.file_id)
            .join(ComplaintFile)
            .where(ComplaintFile.complaint_id == complaint_id)
        )
    )
    files = session.scalars(
        select(ComplaintFile)
        .where(ComplaintFile.complaint_id == complaint_id)
        .order_by(ComplaintFile.id)
    ).all()

    for file in files:
        if file.id in done:
            continue
        session.refresh(complaint)
        if complaint.status in _DEAD_ENDS:  # withdrawn while we were working (EC-22)
            return "skipped"
        try:
            extraction = _read_file(file, storage, sarvam, [c.lower() for c in categories])
        except (SarvamRejectedError, SarvamBadOutputError, ImageProblemError) as problem:
            # This file cannot be read. The others still can, so record it and carry on.
            extraction = FileExtraction(
                file_id=file.id,
                kind=_KIND[file.media_kind],
                content="",
                processor="none",
                quality_flags=[s.FLAG_FAILED],
                data={"error": str(problem)[:300]},
            )
        session.add(extraction)
        session.commit()

    unified = build_unified_input(session, complaint)
    if not unified.has_usable_content:
        _send_to_review(session, complaint, "no_usable_content")
        return "needs_review"
    _enqueue_workflow_handoff(session, complaint.id)
    return "processed"


_KIND = {"image": "image_findings", "audio": "transcript", "document": "document_text"}


def _read_file(
    file: ComplaintFile, storage: FileStorage, sarvam: SarvamAPI, categories: Sequence[str]
) -> FileExtraction:
    data = storage.read(file.storage_key)
    if file.media_kind == "image":
        result = sarvam.describe_photo(prepare_photo(data).jpeg, categories=categories)
        found = result.findings
        flags = [
            flag
            for flag, on in (
                (s.FLAG_BLURRED, found.blurred),
                (s.FLAG_DARK, found.dark),
                (s.FLAG_PEOPLE, found.people_visible),
                (s.FLAG_UNRELATED, found.issue_category == "not_a_civic_issue"),
            )
            if on
        ]
        text = found.summary + (
            f"\nText in the photo: {found.visible_text}" if found.visible_text else ""
        )
        return FileExtraction(
            file_id=file.id,
            kind="image_findings",
            content=text,
            quality_flags=flags,
            data={**found.model_dump(), "usage": result.usage.model_dump(exclude_none=True)},
            processor=f"sarvam:{result.usage.model}",
        )
    if file.media_kind == "audio":
        duration = _AUDIO_READERS[file.content_type](data)
        spoken = sarvam.transcribe(
            data,
            filename=file.original_name,
            content_type=file.content_type,
            duration_seconds=duration,
        )
        words = len(spoken.transcript.split())
        flags = []
        if not spoken.transcript:
            flags.append(s.FLAG_EMPTY_TRANSCRIPT)
        elif words < MIN_TRANSCRIPT_WORDS:
            flags.append(s.FLAG_SHORT_TRANSCRIPT)
        if spoken.language_code and spoken.language_code not in s.SUPPORTED_LANGUAGES:
            flags.append(s.FLAG_UNSUPPORTED_LANGUAGE)
        if (
            spoken.language_probability is not None
            and spoken.language_probability < MIN_LANGUAGE_CONFIDENCE
        ):
            flags.append(s.FLAG_LOW_LANGUAGE_CONFIDENCE)
        return FileExtraction(
            file_id=file.id,
            kind="transcript",
            content=normalize_text(spoken.transcript),
            language=spoken.language_code,
            quality_flags=flags,
            data={
                "language_probability": spoken.language_probability,
                "usage": spoken.usage.model_dump(exclude_none=True),
            },
            processor=f"sarvam:{spoken.usage.model}",
        )
    if file.content_type in _PLAIN_TEXT:  # already text: nothing to send anywhere
        text = normalize_text(data.decode("utf-8-sig"))[:MAX_TEXT_FILE_CHARS]
        return FileExtraction(
            file_id=file.id,
            kind="document_text",
            content=text,
            quality_flags=[] if text else [s.FLAG_NO_TEXT],
            data={},
            processor="local:text",
        )
    parsed = sarvam.parse_document(
        data, filename=file.original_name, content_type=file.content_type
    )
    flags = ([s.FLAG_NO_TEXT] if not parsed.text.strip() else []) + (
        [s.FLAG_PARTIAL] if parsed.pages_failed else []
    )
    return FileExtraction(
        file_id=file.id,
        kind="document_text",
        content=normalize_text(parsed.text),
        language=parsed.language
        if parsed.language and _LANGUAGE_CODE.match(parsed.language)
        else None,
        quality_flags=flags,
        data={"pages": parsed.page_count, "usage": parsed.usage.model_dump(exclude_none=True)},
        processor="sarvam:document-ai",
    )


def _send_to_review(session: Session, complaint: Complaint, reason: str) -> None:
    """Hand the complaint to staff. Safe to repeat: the same reason is only recorded once."""
    session.add(
        ReviewTask(
            complaint_id=complaint.id,
            step="processing",
            reasons=[reason],
            dedupe_key=f"process:{complaint.id}:{reason}",
            detail="Nothing readable could be taken from this complaint.",
        )
    )
    try:
        session.flush()
    except Exception:  # an identical task already exists
        session.rollback()
        return
    if complaint.status == "PROCESSING":
        lifecycle.change_status(
            session, complaint_id=complaint.id, to_status="UNDER_REVIEW", actor=None, commit=False
        )
    session.commit()


def send_failed_complaint_to_review(session: Session, complaint_id: int, reason: str) -> None:
    """Used by the worker when processing keeps failing, so the complaint is never lost."""
    complaint = session.get(Complaint, complaint_id)
    if complaint is not None and complaint.status not in _DEAD_ENDS:
        _send_to_review(session, complaint, reason)


def _latest_reply_id(session: Session, complaint_id: int) -> int:
    latest = session.scalar(
        select(func.max(InformationRequest.id)).where(
            InformationRequest.complaint_id == complaint_id,
            InformationRequest.status == "answered",
        )
    )
    return latest or 0


def _enqueue_workflow_handoff(session: Session, complaint_id: int) -> None:
    """Hand a processed complaint off to the durable LangGraph workflow (P9-T07)."""
    waiting_run = session.scalars(
        select(WorkflowRun)
        .where(
            WorkflowRun.complaint_id == complaint_id,
            WorkflowRun.status == "waiting",
        )
        .order_by(WorkflowRun.id.desc())
        .limit(1)
    ).first()
    if waiting_run is not None:
        latest_answered = session.scalars(
            select(InformationRequest)
            .where(
                InformationRequest.complaint_id == complaint_id,
                InformationRequest.status == "answered",
            )
            .order_by(
                InformationRequest.replied_at.desc().nulls_last(),
                InformationRequest.id.desc(),
            )
            .limit(1)
        ).first()
        reply_token = (
            f"info:{latest_answered.id}"
            if latest_answered is not None
            else f"step:{waiting_run.current_step or 'waiting'}"
        )
        queue.enqueue(
            session,
            "resume_workflow",
            {
                "complaint_id": complaint_id,
                "workflow_run_id": waiting_run.id,
                "request_id": request_id_var.get(),
            },
            dedupe_key=f"resume_workflow:{waiting_run.id}:{reply_token}",
        )
    else:
        queue.enqueue(
            session,
            "run_workflow",
            {
                "complaint_id": complaint_id,
                "request_id": request_id_var.get(),
            },
            # A reply after a failed or missing run must be able to start a new one.
            dedupe_key=f"run_workflow:{complaint_id}:{_latest_reply_id(session, complaint_id)}",
        )
    session.commit()


def _assign_jurisdiction(session: Session, complaint: Complaint) -> None:
    """Resolve and persist ``complaint.area_id`` when PostGIS finds one clear area."""
    if complaint.latitude is None or complaint.longitude is None:
        return
    accuracy = (
        float(complaint.location_accuracy_m) if complaint.location_accuracy_m is not None else None
    )
    jurisdiction = lookup_jurisdiction(
        session,
        GeoPoint(latitude=float(complaint.latitude), longitude=float(complaint.longitude)),
        accuracy_m=accuracy,
    )
    complaint.area_id = jurisdiction.area_id if jurisdiction.status == "found" else None
    session.commit()
