"""Submitting a complaint (FR-05 to FR-10).

The order matters for safety: files are stored first, then the database records are saved in one
transaction together with the job that will process them. If anything fails, the stored files are
deleted again, so no half-made complaint is left behind (EC-26). A repeated request with the same
idempotency key returns the original complaint instead of making a second one (FR-10).
"""

from dataclasses import dataclass

from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ValidationFailedError
from app.core.logging import request_id_var
from app.db.models import Category, Complaint, ComplaintFile, User
from app.jobs import queue
from app.processing.text import normalize_text
from app.services import audit, lifecycle, rate_limit
from app.support.files.storage import FileStorage, new_storage_key, sha256_hex
from app.support.files.validation import CheckedFile

LOCATION_SOURCES = ("map_pin", "device", "geocoded")


@dataclass(frozen=True)
class NewComplaint:
    description: str | None
    latitude: float
    longitude: float
    location_source: str
    location_accuracy_m: float | None = None
    address_text: str | None = None
    suggested_category_id: int | None = None


def validate_new_complaint(
    session: Session, settings: Settings, data: NewComplaint, file_count: int
) -> str | None:
    """Check the form. Returns the cleaned description. Raises with a message for each bad field."""
    fields: dict[str, str] = {}
    description = normalize_text(data.description) if data.description else None
    if description and len(description) > settings.max_description_chars:
        fields["description"] = f"Use no more than {settings.max_description_chars} characters."
    if not description and file_count == 0:
        fields["description"] = "Describe the problem, or add a photo, recording or document."
    if not (-90 <= data.latitude <= 90 and -180 <= data.longitude <= 180):
        fields["location"] = "Choose a location on the map."
    if data.location_source not in LOCATION_SOURCES:
        fields["location_source"] = "Choose how the location was set."
    if data.location_accuracy_m is not None and not (0 <= data.location_accuracy_m <= 1_000_000):
        fields["location_accuracy_m"] = "The accuracy value is not valid."
    if data.suggested_category_id is not None:
        category = session.get(Category, data.suggested_category_id)
        if category is None or not category.is_active:
            fields["suggested_category_id"] = "Choose a category from the list."
    if fields:
        raise ValidationFailedError(fields=fields)
    return description


PRIVACY_NOTICE_VERSION = "2026-12-17"


def submit_complaint(
    session: Session,
    settings: Settings,
    storage: FileStorage,
    *,
    citizen: User,
    data: NewComplaint,
    files: list[CheckedFile],
    idempotency_key: str,
) -> tuple[Complaint, bool]:
    """Returns the complaint and whether it was newly made (False for a repeated request)."""
    existing = _find(session, citizen.id, idempotency_key)
    if existing is not None:
        return existing, False
    description = validate_new_complaint(session, settings, data, len(files))
    # Counted after the repeat check above, so retrying one request costs nothing.
    rate_limit.enforce(
        session, settings, f"complaint:user:{citizen.id}", settings.complaint_rate_limit_per_user
    )

    stored: list[str] = []
    try:
        rows: list[ComplaintFile] = []
        for item in files:
            key = new_storage_key("complaints", item.type.extension)
            storage.save(key, item.data)
            stored.append(key)
            rows.append(
                ComplaintFile(
                    uploaded_by=citizen.id,
                    storage_key=key,
                    original_name=item.name,
                    content_type=item.type.content_type,
                    media_kind=item.type.media_kind,
                    size_bytes=len(item.data),
                    checksum_sha256=sha256_hex(item.data),
                    purpose="complaint",
                )
            )

        complaint = Complaint(
            citizen_id=citizen.id,
            description=description,
            status="SUBMITTED",
            suggested_category_id=data.suggested_category_id,
            location=WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326),
            location_source=data.location_source,
            location_accuracy_m=data.location_accuracy_m,
            address_text=normalize_text(data.address_text)[:500] if data.address_text else None,
            idempotency_key=idempotency_key,
        )
        session.add(complaint)
        session.flush()
        for row in rows:
            row.complaint_id = complaint.id
            session.add(row)
        lifecycle.record_created(session, complaint, citizen)
        audit.record(
            session,
            action="complaint.privacy_consent",
            entity_type="complaint",
            entity_id=complaint.id,
            actor=citizen,
            after={"notice_version": PRIVACY_NOTICE_VERSION},
        )
        queue.enqueue(
            session,
            "process_complaint",
            {"complaint_id": complaint.id, "request_id": request_id_var.get()},
            dedupe_key=f"process_complaint:{complaint.id}",
        )
        session.commit()
    except IntegrityError:
        # The same request arrived twice at once and the other one won.
        session.rollback()
        _delete(storage, stored)
        winner = _find(session, citizen.id, idempotency_key)
        if winner is None:
            raise
        return winner, False
    except Exception:
        session.rollback()
        _delete(storage, stored)
        raise
    session.refresh(complaint)
    return complaint, True


def _find(session: Session, citizen_id: int, key: str) -> Complaint | None:
    return session.scalars(
        select(Complaint).where(
            Complaint.citizen_id == citizen_id, Complaint.idempotency_key == key
        )
    ).first()


def _delete(storage: FileStorage, keys: list[str]) -> None:
    for key in keys:
        storage.delete(key)
