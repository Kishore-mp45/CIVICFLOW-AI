"""The background job queue, kept in PostgreSQL (decision AD-01).

A job is a row. Workers claim rows with `FOR UPDATE SKIP LOCKED`, so two workers never take the
same job. A worker that dies leaves its job "running"; once its lock is old enough another worker
takes the job over. Failures are retried with a growing delay, up to the job's attempt limit.
"""

from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import Job

RETRY_BASE_SECONDS = 30


def enqueue(
    session: Session,
    job_type: str,
    payload: dict[str, Any],
    *,
    dedupe_key: str | None = None,
    max_attempts: int | None = None,
) -> bool:
    """Queue a job. Returns False if a job with the same `dedupe_key` already exists.
    The caller commits, so the job is saved together with whatever caused it."""
    values: dict[str, Any] = {"job_type": job_type, "payload": payload, "dedupe_key": dedupe_key}
    if max_attempts is not None:
        values["max_attempts"] = max_attempts
    statement = insert(Job).values(**values).on_conflict_do_nothing(index_elements=["dedupe_key"])
    result = session.execute(statement.returning(Job.id))
    return result.first() is not None


def claim(session: Session, worker_id: str, settings: Settings) -> Job | None:
    """Take the next job that is ready, or None. Commits."""
    now = func.clock_timestamp()
    stale = now - timedelta(seconds=settings.job_lock_seconds)
    while True:
        job = session.scalars(
            select(Job)
            .where(
                or_(
                    and_(Job.status == "queued", Job.run_after <= now),
                    and_(Job.status == "running", Job.locked_at < stale),
                )
            )
            .order_by(Job.run_after, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            session.rollback()
            return None
        if job.attempts >= job.max_attempts:  # it keeps killing its worker
            job.status, job.finished_at = "failed", func.clock_timestamp()
            job.last_error = "The worker stopped before finishing this job too many times."
            session.commit()
            continue
        job.status, job.attempts = "running", job.attempts + 1
        job.locked_at, job.locked_by = func.clock_timestamp(), worker_id
        session.commit()
        session.refresh(job)
        return job


def complete(session: Session, job_id: int) -> None:
    job = session.get(Job, job_id, with_for_update=True)
    if job is not None:
        job.status, job.finished_at = "succeeded", func.clock_timestamp()
        job.locked_at = job.locked_by = None
        session.commit()


def fail(session: Session, job_id: int, error: str, *, retry: bool = True) -> bool:
    """Record a failure. Returns True if the job will be tried again, False if it is finished."""
    job = session.get(Job, job_id, with_for_update=True)
    if job is None:
        return False
    job.last_error = error[:1000]
    job.locked_at = job.locked_by = None
    will_retry = retry and job.attempts < job.max_attempts
    if will_retry:
        delay = RETRY_BASE_SECONDS * 2 ** (job.attempts - 1)
        job.status, job.run_after = "queued", func.clock_timestamp() + timedelta(seconds=delay)
    else:
        job.status, job.finished_at = "failed", func.clock_timestamp()
    session.commit()
    return will_retry
