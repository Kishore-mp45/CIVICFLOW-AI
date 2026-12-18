"""Delete attached files once a finished complaint is older than the retention period."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import AgentRun, Complaint, ComplaintFile, FileExtraction, WorkflowRun
from app.services import audit, lifecycle
from app.support.files.storage import FileStorage


def expired_files(
    session: Session, storage: FileStorage, days: int, *, now: datetime | None = None
) -> list[ComplaintFile]:
    """Citizen files due for deletion. Completion photos are municipal records and are kept."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    files = session.scalars(
        select(ComplaintFile)
        .join(Complaint, Complaint.id == ComplaintFile.complaint_id)
        .where(
            ComplaintFile.purpose == "complaint",
            Complaint.status.in_(sorted(lifecycle.TERMINAL)),
            # The last change, so anything touched since closing waits longer.
            Complaint.updated_at < cutoff,
        )
        .order_by(ComplaintFile.id)
    ).all()
    stored = storage.keys()  # (key, modified) pairs; storage is not a dict
    present = {key for key, _ in stored}
    return [file for file in files if file.storage_key in present]


def _forget_in_activity(session: Session, file: ComplaintFile) -> None:
    """Blank the copies of this file's text in the record of what each agent read."""
    runs = session.scalars(
        select(AgentRun)
        .join(WorkflowRun, WorkflowRun.id == AgentRun.workflow_run_id)
        .where(WorkflowRun.complaint_id == file.complaint_id, AgentRun.activity.is_not(None))
    )
    for run in runs:
        activity = run.activity or {}
        read = [
            {**item, "text": "Deleted after the retention period."}
            if item.get("file_id") == file.id
            else item
            for item in activity.get("read", [])
        ]
        run.activity = {**activity, "read": read}


def delete_files(session: Session, storage: FileStorage, files: list[ComplaintFile]) -> int:
    """Remove the stored files and the text read from them. The record that they existed stays."""
    for file in files:
        session.execute(
            update(FileExtraction)
            .where(FileExtraction.file_id == file.id)
            .values(content="", data={"removed": "retention"})
        )
        _forget_in_activity(session, file)
        audit.record(
            session,
            action="file.retention_delete",
            entity_type="complaint_file",
            entity_id=file.id,
            actor=None,
            after={"complaint_id": file.complaint_id},
        )
        session.commit()
        # After the commit: if this fails, the file is still there and the next run retries.
        storage.delete(file.storage_key)
    return len(files)
