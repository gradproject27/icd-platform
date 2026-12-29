"""The job queue in Postgres (decision D8): no broker, no extra service.

A worker claims the oldest queued job with SELECT ... FOR UPDATE SKIP LOCKED, so two workers
never take the same job. While it runs, the worker refreshes heartbeat_at. A running job whose
heartbeat is older than the lease is taken back by reap_stale: queued again while attempts are
left, failed with worker_lost after that. So no job stays running forever.

Every write after the claim names the worker (worker_id) and only succeeds while that worker
still holds the job, so a worker that was presumed dead cannot overwrite a newer attempt. Rows
written for a job (events, quarantined records) go in the same transaction as holds(), which
locks the job row, so they cannot land after the job was taken back.
"""

import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Connection, Engine, Select, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.api.schemas import (
    LIVE_SOURCES,
    ApiError,
    ErrorCode,
    Job,
    JobKind,
    JobStage,
    JobState,
)
from app.detection.models import AlertRow
from app.incidents.models import IncidentRow
from app.models import EventRow, JobRow, QuarantineRow, UploadRow


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_job(
    kind: JobKind,
    *,
    now: datetime,
    max_attempts: int,
    upload_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> JobRow:
    return JobRow(
        job_id=new_id("job"),
        kind=kind.value,
        state=JobState.QUEUED.value,
        upload_id=upload_id,
        payload=payload,
        created_at=now,
        attempts=0,
        max_attempts=max_attempts,
    )


def retry_delay(attempts: int, base: float, limit: float) -> timedelta:
    """The wait before the next attempt: base, 2 x base, 4 x base ... never more than limit."""
    return timedelta(seconds=min(base * 2 ** max(attempts - 1, 0), limit))


def claim_next(
    engine: Engine, worker_id: str, now: datetime, kinds: Iterable[JobKind] | None = None
) -> JobRow | None:
    """Take the oldest queued job that is due, or return None when there is none.

    `kinds` limits a worker to its lane (P0-04), so a long analysis never blocks an upload."""
    lane = [] if kinds is None else [JobRow.kind.in_([k.value for k in kinds])]
    with Session(engine, expire_on_commit=False) as session, session.begin():
        job = session.scalars(
            select(JobRow)
            .where(
                JobRow.state == JobState.QUEUED.value,
                or_(JobRow.not_before.is_(None), JobRow.not_before <= now),
                *lane,
            )
            # Somebody waits for the answer to a question; the rest is first come, first served.
            .order_by(JobRow.kind != JobKind.COPILOT.value, JobRow.created_at, JobRow.job_id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            return None
        job.state = JobState.RUNNING.value
        job.stage = JobStage.VALIDATING.value
        job.attempts += 1
        job.started_at = job.started_at or now
        job.worker_id = worker_id
        job.not_before = None
        job.heartbeat_at = now
        job.counts = None
        return job


def _update_owned(engine: Engine, job_id: str, owner: str, values: dict[str, Any]) -> bool:
    """Update a running job only if worker `owner` still holds it. Returns whether it did."""
    with engine.begin() as connection:
        result = connection.execute(
            update(JobRow)
            .where(
                JobRow.job_id == job_id,
                JobRow.worker_id == owner,
                JobRow.state == JobState.RUNNING.value,
            )
            .values(values)
        )
        return result.rowcount == 1


def holds(connection: Connection, job_id: str, owner: str) -> bool:
    """Lock the job row if worker `owner` still holds it, until the transaction ends."""
    held = connection.scalar(
        select(JobRow.job_id)
        .where(
            JobRow.job_id == job_id,
            JobRow.worker_id == owner,
            JobRow.state == JobState.RUNNING.value,
        )
        .with_for_update()
    )
    return held is not None


def unfinished_uploads() -> Select[tuple[str | None]]:
    """Uploads that are not read completely: waiting for another attempt, or their worker died.
    What they hold may disappear, so no other upload may rely on it."""
    return select(JobRow.upload_id).where(
        JobRow.kind == JobKind.INGEST.value,
        JobRow.state != JobState.DONE.value,
        JobRow.upload_id.is_not(None),
    )


@contextmanager
def source_turn(engine: Engine, job: JobRow) -> Iterator[None]:
    """One upload of a live source at a time, whatever the number of workers: each one compares
    itself with the uploads before it, for replays and for attacks that span two files. The lock
    belongs to the connection, so a worker that dies gives it back. The caller marks the job as
    done or failed inside it."""
    with Session(engine) as session:
        dataset = session.scalar(
            select(UploadRow.dataset_id).where(UploadRow.upload_id == job.upload_id)
        )
    if job.kind != JobKind.INGEST.value or dataset not in {s.value for s in LIVE_SOURCES}:
        yield
        return
    key = func.hashtext(f"icd-ingest:{dataset}")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(select(func.pg_advisory_lock(key)))
        try:
            yield
        finally:
            connection.execute(select(func.pg_advisory_unlock(key)))


def heartbeat(engine: Engine, job_id: str, worker_id: str, now: datetime) -> bool:
    return _update_owned(engine, job_id, worker_id, {"heartbeat_at": now})


def set_progress(
    engine: Engine,
    job_id: str,
    worker_id: str,
    now: datetime,
    stage: JobStage,
    counts: dict[str, Any] | None = None,
) -> bool:
    values: dict[str, Any] = {"stage": stage.value, "heartbeat_at": now}
    if counts is not None:
        values["counts"] = counts
    return _update_owned(engine, job_id, worker_id, values)


def finish(
    engine: Engine,
    job_id: str,
    worker_id: str,
    now: datetime,
    *,
    counts: dict[str, Any] | None = None,
    analysis: dict[str, Any] | None = None,
    follow_up: list[JobRow] | None = None,
    last_step: Callable[[Session], list[JobRow]] | None = None,
) -> bool:
    """Mark the job done. `follow_up` jobs (an ingest job's analysis jobs, decision F1) are
    queued in the same transaction, so they exist exactly when the job is done. `last_step` does
    its work in that transaction too, and returns more jobs."""
    with Session(engine) as session, session.begin():
        if not holds(session.connection(), job_id, worker_id):
            return False
        jobs = [*(follow_up or []), *(last_step(session) if last_step else [])]
        session.execute(
            update(JobRow)
            .where(JobRow.job_id == job_id)
            .values(
                state=JobState.DONE.value,
                stage=None,
                finished_at=now,
                worker_id=None,
                counts=counts,
                analysis=analysis,
            )
        )
        session.add_all(jobs)
    return True


def requeue(
    engine: Engine, job_id: str, worker_id: str, not_before: datetime | None = None
) -> bool:
    """Put a running job back in the queue for another attempt (a model that did not answer),
    not to be taken before `not_before`. The caller checks attempts < max_attempts first."""
    return _update_owned(
        engine,
        job_id,
        worker_id,
        {
            "state": JobState.QUEUED.value,
            "stage": None,
            "worker_id": None,
            "counts": None,
            "not_before": not_before,
        },
    )


def fail(
    engine: Engine,
    job_id: str,
    worker_id: str,
    now: datetime,
    code: ErrorCode,
    message: str,
    upload_id: str | None = None,
) -> bool:
    """Mark the job failed. What it stored of `upload_id` is deleted in the same transaction, so
    a worker that stops here cannot leave rows of a failed job behind."""
    with engine.begin() as connection:
        if not holds(connection, job_id, worker_id):
            return False
        connection.execute(
            update(JobRow)
            .where(JobRow.job_id == job_id)
            .values(
                state=JobState.FAILED.value,
                stage=None,
                finished_at=now,
                worker_id=None,
                error_code=code.value,
                error_message=message,
                counts=None,
            )
        )
        if upload_id is not None:
            delete_upload_rows(connection, upload_id)
    return True


def delete_upload_rows(connection: Connection | Session, upload_id: str) -> None:
    """Delete everything stored from one unfinished upload: its alerts, incidents (with their event
    links), events and quarantined records. No incident of another upload links its events: those
    join in the transaction that marks the job as done (incidents/growth.py)."""
    for model in (AlertRow, IncidentRow, EventRow, QuarantineRow):
        connection.execute(delete(model).where(model.upload_id == upload_id))


def clear_upload_rows(engine: Engine, upload_id: str) -> None:
    """Remove what an earlier or failed attempt stored, so a retry starts clean."""
    with engine.begin() as connection:
        delete_upload_rows(connection, upload_id)


def reap_stale(engine: Engine, now: datetime, lease_seconds: float) -> list[str]:
    """Take back running jobs whose worker stopped sending heartbeats. Returns their IDs."""
    cutoff = now - timedelta(seconds=lease_seconds)
    reaped: list[str] = []
    with Session(engine) as session, session.begin():
        stale = session.scalars(
            select(JobRow)
            .where(JobRow.state == JobState.RUNNING.value, JobRow.heartbeat_at < cutoff)
            .with_for_update(skip_locked=True)
        ).all()
        for job in stale:
            reaped.append(job.job_id)
            job.stage = None
            job.worker_id = None
            job.counts = None
            if job.attempts < job.max_attempts:
                job.state = JobState.QUEUED.value
                continue
            job.state = JobState.FAILED.value
            job.finished_at = now
            job.error_code = ErrorCode.WORKER_LOST.value
            job.error_message = (
                f"The worker stopped during the job {job.attempts} times. "
                "Nothing from this job was kept."
            )
            if job.upload_id is not None:
                delete_upload_rows(session, job.upload_id)
    return reaped


def to_api(job: JobRow) -> Job:
    error = None
    if job.error_code is not None:
        error = ApiError(code=ErrorCode(job.error_code), message=job.error_message or "Failed.")
    return Job(
        job_id=job.job_id,
        kind=JobKind(job.kind),
        state=JobState(job.state),
        stage=JobStage(job.stage) if job.stage else None,
        upload_id=job.upload_id,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        error=error,
        counts=job.counts,
        analysis=job.analysis,
    )
