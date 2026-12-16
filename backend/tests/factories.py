"""Small helpers that create valid rows for tests. Each flushes so the row has an id."""

from typing import Any

from geoalchemy2 import WKTElement
from sqlalchemy.orm import Session

from app.db.models import (
    AdministrativeArea,
    Category,
    Complaint,
    ConfigVersion,
    PolicyChunk,
    PolicyDocument,
    PolicyVersion,
    User,
    WorkflowRun,
    WorkOrder,
)

SQUARE = "MULTIPOLYGON(((78.0 20.0, 78.1 20.0, 78.1 20.1, 78.0 20.1, 78.0 20.0)))"


def point(lon: float = 78.05, lat: float = 20.05) -> WKTElement:
    """A map point. Longitude comes first, like GeoJSON and PostGIS."""
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


def add(db: Session, row: Any) -> Any:
    db.add(row)
    db.flush()
    return row


def make_category(db: Session, name: str = "Pothole") -> Category:
    return add(db, Category(name=name))


def make_area(
    db: Session,
    name: str = "Ward 1",
    area_type: str = "ward",
    wkt: str = SQUARE,
    parent: Any = None,
) -> AdministrativeArea:
    return add(
        db,
        AdministrativeArea(
            name=name,
            area_type=area_type,
            boundary=WKTElement(wkt, srid=4326),
            parent_id=parent.id if parent else None,
        ),
    )


def make_complaint(db: Session, citizen: User, **overrides: Any) -> Complaint:
    values: dict[str, Any] = {
        "citizen_id": citizen.id,
        "description": "A large pothole near the market",
        "location": point(),
        "location_source": "map_pin",
    }
    values.update(overrides)
    return add(db, Complaint(**values))


def make_run(db: Session, complaint: Complaint, **overrides: Any) -> WorkflowRun:
    values: dict[str, Any] = {"complaint_id": complaint.id, "graph_version": "1"}
    values.update(overrides)
    return add(db, WorkflowRun(**values))


def make_work_order(
    db: Session, complaint: Complaint, department_id: int, **overrides: Any
) -> WorkOrder:
    values: dict[str, Any] = {
        "complaint_id": complaint.id,
        "department_id": department_id,
        "title": "Repair pothole",
        "summary": "Fill and level the pothole.",
        "priority_level": "medium",
    }
    values.update(overrides)
    return add(db, WorkOrder(**values))


def make_config(
    db: Session, kind: str = "scoring", version: int = 1, **overrides: Any
) -> ConfigVersion:
    values: dict[str, Any] = {"kind": kind, "version": version, "content": {"x": 1}}
    values.update(overrides)
    return add(db, ConfigVersion(**values))


def make_policy_version(
    db: Session, label: str = "v1", title: str = "Road repair policy", **overrides: Any
) -> PolicyVersion:
    document = add(db, PolicyDocument(title=title))
    values: dict[str, Any] = {
        "document_id": document.id,
        "version_label": label,
        "storage_key": f"policies/{title}-{label}",
        "content_type": "application/pdf",
        "size_bytes": 1000,
        "checksum_sha256": "0" * 64,
    }
    values.update(overrides)
    return add(db, PolicyVersion(**values))


def make_chunk(db: Session, version: PolicyVersion, index: int = 0) -> PolicyChunk:
    return add(
        db,
        PolicyChunk(
            version_id=version.id, chunk_index=index, text="Fill potholes within the set time."
        ),
    )
