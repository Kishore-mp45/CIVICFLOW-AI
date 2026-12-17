"""The background worker. Start it with:  uv run python -m app.worker

It claims jobs from the queue and runs them. It stops cleanly on Ctrl+C or a stop signal,
after finishing the job it is working on.
"""

import logging
import os
import signal
import socket
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, request_id_var
from app.db.models import ComplaintFile, PolicyVersion
from app.db.session import get_engine
from app.jobs import queue
from app.llm.client import LLMClientAPI
from app.processing.pipeline import process_complaint, send_failed_complaint_to_review
from app.processing.sarvam_client import (
    SarvamAPI,
    SarvamAuthError,
    SarvamClient,
    SarvamCreditsExhaustedError,
)
from app.support.files.storage import FileStorage, LocalFileStorage
from app.support.rag.ingestion import index_policy_version
from app.workflow.runner import resume_complaint_workflow, run_complaint_workflow

logger = logging.getLogger("app.worker")
ORPHAN_AFTER_SECONDS = 3600
CLEANUP_EVERY_SECONDS = 600
# Only folders that hold uploads are cleaned. The storage root can hold other things, such as
# the ChromaDB data in `storage/chroma`, which no upload record refers to.
UPLOAD_FOLDERS = ("complaints/", "work_orders/", "policies/")


def cleanup_orphan_files(
    session: Session, storage: FileStorage, *, older_than_seconds: int = ORPHAN_AFTER_SECONDS
) -> int:
    """Delete stored files that no record refers to (left behind by a failed upload)."""
    known = set(session.scalars(select(ComplaintFile.storage_key))) | set(
        session.scalars(select(PolicyVersion.storage_key))
    )
    cutoff = datetime.now(UTC).timestamp() - older_than_seconds
    removed = 0
    for key, modified in list(storage.keys()):
        if key.startswith(UPLOAD_FOLDERS) and key not in known and modified < cutoff:
            storage.delete(key)
            removed += 1
    return removed


class Worker:
    def __init__(
        self,
        settings: Settings,
        storage: FileStorage,
        sarvam: SarvamAPI,
        session_factory: Callable[[], AbstractContextManager[Session]],
        worker_id: str | None = None,
        llm_client: LLMClientAPI | None = None,
    ) -> None:
        self.settings, self.storage, self.sarvam = settings, storage, sarvam
        self._new_session = session_factory
        self.worker_id = worker_id or f"{socket.gethostname()}:{os.getpid()}"
        self.llm_client = llm_client
        self.handlers: dict[str, Callable[[Session, dict[str, Any]], None]] = {
            "process_complaint": self._process_complaint,
            "index_policy_version": self._index_policy_version,
            "run_workflow": self._run_workflow,
            "resume_workflow": self._resume_workflow,
        }

    def _process_complaint(self, session: Session, payload: dict[str, Any]) -> None:
        process_complaint(
            session,
            complaint_id=int(payload["complaint_id"]),
            settings=self.settings,
            storage=self.storage,
            sarvam=self.sarvam,
        )

    def _index_policy_version(self, session: Session, payload: dict[str, Any]) -> None:
        index_policy_version(
            session,
            version_id=int(payload["version_id"]),
            settings=self.settings,
            storage=self.storage,
            sarvam=self.sarvam,
        )

    def _run_workflow(self, session: Session, payload: dict[str, Any]) -> None:
        run_complaint_workflow(
            session,
            complaint_id=int(payload["complaint_id"]),
            settings=self.settings,
            llm_client=self.llm_client,
        )

    def _resume_workflow(self, session: Session, payload: dict[str, Any]) -> None:
        raw_review_id = payload.get("review_task_id", payload.get("review_id"))
        review_id = int(raw_review_id) if raw_review_id is not None else None
        resume_complaint_workflow(
            session,
            workflow_run_id=int(payload["workflow_run_id"]),
            review_id=review_id,
            settings=self.settings,
            llm_client=self.llm_client,
        )

    def run_once(self) -> bool:
        """Run one job if there is one. Returns whether a job was found."""
        with self._new_session() as session:
            job = queue.claim(session, self.worker_id, self.settings)
            if job is None:
                return False
            job_id, job_type, payload = job.id, job.job_type, dict(job.payload)
            token = request_id_var.set(str(payload.get("request_id") or f"job-{job_id}"))
            try:
                handler = self.handlers.get(job_type)
                if handler is None:
                    raise ValueError(f"No handler for job type {job_type}")
                handler(session, payload)
                queue.complete(session, job_id)
                logger.info("job_done", extra={"job_id": job_id, "job_type": job_type})
            except Exception as error:
                session.rollback()
                # Out of credits or a bad key cannot be fixed by trying again soon.
                stop_retrying = isinstance(error, SarvamCreditsExhaustedError | SarvamAuthError)
                retrying = queue.fail(
                    session, job_id, f"{type(error).__name__}: {error}", retry=not stop_retrying
                )
                logger.error(
                    "job_failed",
                    extra={
                        "job_id": job_id,
                        "job_type": job_type,
                        "will_retry": retrying,
                        "error": type(error).__name__,
                    },
                )
                if not retrying and job_type == "process_complaint":
                    send_failed_complaint_to_review(
                        session, int(payload["complaint_id"]), "processing_failed"
                    )
                elif not retrying and job_type in ("run_workflow", "resume_workflow"):
                    raw_cid = payload.get("complaint_id")
                    if raw_cid is not None:
                        send_failed_complaint_to_review(session, int(raw_cid), "workflow_error")
            finally:
                request_id_var.reset(token)
            return True

    def run_forever(self, stop: threading.Event) -> None:
        last_cleanup = 0.0
        while not stop.is_set():
            if time.monotonic() - last_cleanup > CLEANUP_EVERY_SECONDS:
                with self._new_session() as session:
                    removed = cleanup_orphan_files(session, self.storage)
                if removed:
                    logger.info("orphan_files_removed", extra={"count": removed})
                last_cleanup = time.monotonic()
            if not self.run_once():
                stop.wait(self.settings.worker_poll_seconds)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.sarvam_api_key is None:
        raise SystemExit("SARVAM_API_KEY is not set in .env, so the worker cannot read files.")
    worker = Worker(
        settings,
        LocalFileStorage(settings.file_storage_path),
        SarvamClient(settings),
        lambda: Session(get_engine()),
    )
    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM"):
        signal.signal(getattr(signal, name), lambda *_: stop.set())
    logger.info("worker_started", extra={"worker_id": worker.worker_id})
    worker.run_forever(stop)
    logger.info("worker_stopped")


if __name__ == "__main__":
    main()
