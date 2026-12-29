"""The background worker: takes jobs from the Postgres queue and runs them.

One job at a time per worker process. While a job runs, a heartbeat thread refreshes the
job's lease, so a crashed worker's job is taken back by reap_stale (any worker runs it) and
retried or failed with worker_lost. A job always ends done or failed, never stays running.
"""

import logging
import os
import socket
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from app.api.schemas import ErrorCode, JobKind
from app.jobs.analysis import (
    analysis_jobs_for_upload,
    escalate_unfinished,
    run_analysis_job,
)
from app.jobs.confidence import (
    confidence_job_for_upload,
    queue_missed_analyses,
    run_confidence_job,
)
from app.jobs.errors import JobFailure, JobLost, JobRetry
from app.jobs.ingest import run_ingest
from app.jobs.queue import (
    claim_next,
    fail,
    finish,
    heartbeat,
    reap_stale,
    requeue,
    retry_delay,
    source_turn,
)
from app.models import JobRow
from app.settings import Settings

log = logging.getLogger("icd.worker")

HEARTBEAT_FILE = Path("/tmp/worker-heartbeat")

# A runner returns the job's result: {"counts": ...} or {"analysis": ...}, and optionally
# "follow_up": jobs queued in the same transaction that marks this one done, and "last_step": work
# done in it.
Runner = Callable[[Engine, JobRow, str, Settings, Callable[[], datetime]], dict[str, Any]]


def _ingest(engine, job, worker_id, settings, clock) -> dict[str, Any]:
    confidence = uses_confidence_job(job.upload_id, engine)
    result = run_ingest(engine, job, worker_id, settings, clock, confidence_pending=confidence)
    if result.last_step is not None:  # a live source: its incidents are stored with the job's end
        return {"counts": result.counts, "last_step": result.last_step}
    if confidence:  # risk-v1 (RV1-D17): phase 2 on HPC first; it queues the analysis jobs
        follow_up = [confidence_job_for_upload(job.upload_id, clock(), settings.job_max_attempts)]
    else:  # Decision F1: one analysis job per stored incident, queued when the upload is done.
        follow_up = analysis_jobs_for_upload(
            engine, job.upload_id, clock(), settings.job_max_attempts
        )
    return {"counts": result.counts, "follow_up": follow_up}


def uses_confidence_job(upload_id: str | None, engine) -> bool:
    """The confidence job runs for NetFlow v3 uploads when ICD_CONFIDENCE_BACKEND=hpc_batch."""
    from sqlalchemy.orm import Session

    from app.confidence.features import DATASETS
    from app.confidence.hpc import enabled
    from app.models import UploadRow

    if upload_id is None or not enabled(os.environ):
        return False
    with Session(engine) as session:
        upload = session.get(UploadRow, upload_id)
    return upload is not None and upload.dataset_id in DATASETS


def _confidence(engine, job, worker_id, settings, clock) -> dict[str, Any]:
    return run_confidence_job(engine, job, worker_id, settings, clock)


def _analysis(engine, job, worker_id, settings, clock) -> dict[str, Any]:
    return run_analysis_job(engine, job, worker_id, settings, clock)


def _copilot(engine, job, worker_id, settings, clock) -> dict[str, Any]:
    from app.soc.copilot import run_copilot_job

    return run_copilot_job(engine, job, worker_id, settings, clock)


RUNNERS: dict[JobKind, Runner] = {
    JobKind.INGEST: _ingest,
    JobKind.ANALYSIS: _analysis,
    JobKind.CONFIDENCE: _confidence,
    JobKind.COPILOT: _copilot,
}


# Lanes (P0-04): what one worker process takes. Ingest is short and people wait for it; analysis
# and confidence wait for a model, for minutes or hours. Without ICD_WORKER_LANES a worker takes
# every kind.
LANES: dict[str, tuple[JobKind, ...]] = {
    "ingest": (JobKind.INGEST,),
    "ai": (JobKind.ANALYSIS, JobKind.CONFIDENCE, JobKind.COPILOT),
}


def lanes_from_env(environ=os.environ) -> tuple[JobKind, ...] | None:
    """The job kinds of ICD_WORKER_LANES (comma-separated lane names); None means every kind."""
    names = [n.strip() for n in environ.get("ICD_WORKER_LANES", "").split(",") if n.strip()]
    if not names:
        return None
    unknown = sorted(set(names) - set(LANES))
    if unknown:
        raise ValueError(f"ICD_WORKER_LANES: unknown lane {unknown}; use {sorted(LANES)}")
    return tuple(kind for name in dict.fromkeys(names) for kind in LANES[name])


def new_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


def touch_heartbeat_file() -> None:
    HEARTBEAT_FILE.touch()


def stop_process() -> None:
    """Leave at once. A thread stuck in a job cannot be stopped from outside, only its process;
    the service manager starts a new worker and the job's lease runs out."""
    os._exit(75)


class _Heartbeat(threading.Thread):
    """Refreshes the job's lease every few seconds until stopped.

    A job that runs longer than job_max_runtime_seconds is stuck: its lease is no longer
    refreshed and the worker process ends, so the job is taken back like that of a crashed
    worker and its attempts stay bounded."""

    def __init__(
        self,
        engine: Engine,
        job_id: str,
        worker_id: str,
        settings: Settings,
        clock,
        on_stuck: Callable[[], None] = stop_process,
    ):
        super().__init__(daemon=True, name=f"heartbeat-{job_id}")
        self.engine, self.job_id, self.worker_id = engine, job_id, worker_id
        self.interval, self.clock = settings.heartbeat_seconds, clock
        self.done = threading.Event()
        self.max_runtime, self.on_stuck = settings.job_max_runtime_seconds, on_stuck

    def run(self) -> None:
        started = time.monotonic()
        while not self.done.wait(self.interval):
            if time.monotonic() - started > self.max_runtime:
                log.critical("job %s ran longer than %.0f s; stopping this worker", self.job_id,
                             self.max_runtime)  # fmt: skip
                self.on_stuck()
                return
            touch_heartbeat_file()
            try:
                if not heartbeat(self.engine, self.job_id, self.worker_id, self.clock()):
                    return
            except Exception:  # the next beat retries; the lease covers short outages
                log.warning("heartbeat for %s failed", self.job_id, exc_info=True)


def run_job(
    engine: Engine,
    job: JobRow,
    worker_id: str,
    settings: Settings,
    clock: Callable[[], datetime],
    runners: dict[JobKind, Runner] = RUNNERS,
) -> None:
    """Run one claimed job to done or failed."""
    beat = _Heartbeat(engine, job.job_id, worker_id, settings, clock)
    beat.start()
    try:
        runner = runners.get(JobKind(job.kind))
        if runner is None:
            raise JobFailure(ErrorCode.INTERNAL_ERROR, f"No runner for {job.kind} jobs.")
        with source_turn(engine, job):
            result = runner(engine, job, worker_id, settings, clock)
            finished = finish(engine, job.job_id, worker_id, clock(), **result)
        if finished:
            log.info("job %s done", job.job_id)
        else:
            log.warning("job %s was taken back before it finished", job.job_id)
    except JobLost:
        log.warning("job %s was taken back from this worker; stopping it", job.job_id)
    except JobRetry as retry:
        wait = retry_delay(job.attempts, settings.retry_base_seconds, settings.retry_max_seconds)
        log.info("job %s will be tried again in %.0f s (attempt %d of %d): %s", job.job_id,
                 wait.total_seconds(), job.attempts, job.max_attempts, retry.message)  # fmt: skip
        requeue(engine, job.job_id, worker_id, clock() + wait)
    except Exception as exc:
        if isinstance(exc, JobFailure):
            code, message = exc.code, exc.message
            log.info("job %s failed: %s %s", job.job_id, code.value, message)
        else:
            code, message = ErrorCode.INTERNAL_ERROR, "Unexpected error; see the worker log."
            log.exception("job %s crashed", job.job_id)
        # Only the worker that still holds the job may clean up after it.
        fail(engine, job.job_id, worker_id, clock(), code, message, upload_id=job.upload_id)
    finally:
        beat.done.set()
        beat.join()


def run_once(
    engine: Engine,
    worker_id: str,
    settings: Settings,
    clock: Callable[[], datetime],
    runners: dict[JobKind, Runner] = RUNNERS,
    kinds: Iterable[JobKind] | None = None,
) -> bool:
    """Reap stale jobs, look after what failed jobs left behind, then run the next queued job of
    this worker's lanes. Returns whether a job ran."""
    for job_id in reap_stale(engine, clock(), settings.lease_seconds):
        log.warning("job %s lost its worker; taken back", job_id)
    for upload_id in queue_missed_analyses(engine, clock(), settings.job_max_attempts):
        log.warning("upload %s: confidence job failed; analysis jobs queued", upload_id)
    for incident_id in escalate_unfinished(engine, clock):
        log.warning("incident %s: analysis ended without a result; escalated", incident_id)
    job = claim_next(engine, worker_id, clock(), kinds)
    if job is None:
        return False
    log.info("job %s (%s) claimed, attempt %d", job.job_id, job.kind, job.attempts)
    run_job(engine, job, worker_id, settings, clock, runners)
    return True


def run_forever(
    engine: Engine, settings: Settings, clock: Callable[[], datetime], stop: threading.Event
) -> None:
    worker_id, kinds = new_worker_id(), lanes_from_env()
    log.info("worker %s started for %s jobs", worker_id,
             ", ".join(k.value for k in kinds) if kinds else "all")  # fmt: skip
    while not stop.is_set():
        touch_heartbeat_file()
        try:
            ran = run_once(engine, worker_id, settings, clock, kinds=kinds)
        except Exception:  # database down: keep the process alive and try again
            log.exception("worker loop error")
            ran = False
        if not ran:
            stop.wait(settings.worker_poll_seconds)
