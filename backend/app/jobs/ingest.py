"""Ingest job: run the dataset's parser over the stored file and store what it yields.

Every record the parser yields is counted and stored, either as an Event or as a quarantined
record, so the intake summary always matches the tables (docs/api-upload-jobs.md section 4).
A duplicate event_id within one upload is quarantined, never dropped.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Engine, func, insert, select
from sqlalchemy.orm import Session

from app.api.schemas import LIVE_SOURCES, DatasetSource, ErrorCode, IntakeCounts, JobStage
from app.confidence.handoff import pending
from app.contracts import Event
from app.detection.store import detect_upload, link_alerts
from app.incidents.growth import Growth
from app.incidents.store import IncidentConflict, MissingEvents, correlate_upload
from app.ingest.interface import IntakeContext, ParseError, Parser, Quarantined
from app.ingest.registry import PARSERS
from app.jobs.analysis import analysis_jobs_for
from app.jobs.errors import JobFailure, JobLost
from app.jobs.queue import delete_upload_rows, holds, set_progress, unfinished_uploads
from app.models import EventRow, JobRow, QuarantineRow, UploadRow
from app.response.clock import DatabaseClock
from app.response.engine import ResponseEngine
from app.settings import Settings

BATCH_SIZE = 1000


def _event_row(upload_id: str, event: Event) -> dict[str, Any]:
    return {
        "upload_id": upload_id,
        "event_id": event.event_id,
        "dataset_id": event.provenance.dataset_id,
        "timestamp": event.timestamp,
        "label_status": event.label.status.value,
        "suspicious": event.suspicious,
        "event_type": event.event_type,
        "host": event.host,
        "src_ip": str(event.src_ip) if event.src_ip is not None else None,
        "dst_ip": str(event.dst_ip) if event.dst_ip is not None else None,
        "user": event.user,
        "data": event.model_dump(mode="json"),
    }


def _unstorable(value: Any) -> tuple[str, str] | None:
    """Reason code and reason when PostgreSQL text or JSONB cannot hold a text of the record."""
    if isinstance(value, str):
        if "\x00" in value:
            return "nul_character", "The record contains a NUL character, which cannot be stored."
        if any("\ud800" <= c <= "\udfff" for c in value):
            return "broken_unicode", "The record contains half a character, which cannot be stored."
        return None
    if isinstance(value, dict):
        value = [*value.keys(), *value.values()]
    if isinstance(value, list | tuple):
        return next((found for item in value if (found := _unstorable(item))), None)
    return None


class _Intake:
    def __init__(self, upload_id: str, job_id: str, worker_id: str) -> None:
        self.upload_id = upload_id
        self.job_id = job_id
        self.worker_id = worker_id
        self.records_read = 0
        self.labels: Counter[str] = Counter()
        self.reasons: Counter[str] = Counter()
        self.seen: set[str] = set()
        self.events: list[dict[str, Any]] = []
        self.places: dict[str, tuple[int, str]] = {}  # waiting event -> (seq, record_ref)
        self.alerts: int | None = None
        self.quarantine: list[dict[str, Any]] = []

    def add(self, item: Event | Quarantined) -> None:
        self.records_read += 1
        if isinstance(item, Event) and (problem := _unstorable(item.model_dump())) is not None:
            # One such record must not fail the job.
            item = Quarantined(item.provenance.record_ref, *problem)
        if isinstance(item, Event) and item.event_id in self.seen:
            item = Quarantined(
                record_ref=item.provenance.record_ref,
                reason_code="duplicate_event_id",
                reason=f"event_id {item.event_id} appeared earlier in this file.",
            )
        if isinstance(item, Event):
            self.seen.add(item.event_id)
            self.labels[item.label.status.value] += 1
            self.events.append(_event_row(self.upload_id, item))
            self.places[item.event_id] = (self.records_read, item.provenance.record_ref)
        elif isinstance(item, Quarantined):
            self.reasons[item.reason_code] += 1
            self.quarantine.append(
                {
                    "upload_id": self.upload_id,
                    "seq": self.records_read,
                    "record_ref": item.record_ref,
                    "reason_code": item.reason_code,
                    "reason": item.reason,
                    "raw_excerpt": item.raw_excerpt,
                }
            )
        else:
            raise JobFailure(
                ErrorCode.PARSE_FAILED,
                f"The parser returned a {type(item).__name__}, not an Event or a quarantined "
                "record.",
            )

    def pending(self) -> int:
        return len(self.events) + len(self.quarantine)

    def clear(self, engine: Engine) -> None:
        """Remove what an earlier attempt stored, so this attempt starts clean."""
        with engine.begin() as connection:
            if not holds(connection, self.job_id, self.worker_id):
                raise JobLost
            delete_upload_rows(connection, self.upload_id)

    def refuse_replays(self, engine: Engine, dataset_id: str) -> None:
        """Quarantine waiting events of a live source that an earlier upload already stored.

        A repeat that is real (the same line, in the same second, in a different file) looks the
        same, so the reason tells the person what to check."""
        with engine.connect() as connection:
            known = set(
                connection.scalars(
                    select(EventRow.event_id).where(
                        EventRow.dataset_id == dataset_id,
                        EventRow.upload_id != self.upload_id,
                        EventRow.event_id.in_(list(self.places)),
                        EventRow.upload_id.not_in(unfinished_uploads()),
                    )
                )
            )
        if not known:
            return
        for row in self.events:
            if row["event_id"] in known:
                seq, record_ref = self.places[row["event_id"]]
                self.labels[row["label_status"]] -= 1
                self.reasons["already_ingested"] += 1
                self.quarantine.append(
                    {
                        "upload_id": self.upload_id,
                        "seq": seq,
                        "record_ref": record_ref,
                        "reason_code": "already_ingested",
                        "reason": "The same line with the same time is already stored from "
                        "an earlier upload, so it is not counted again. If this is a different "
                        "file and not a longer copy, ICD counts such repeats too low.",
                        "raw_excerpt": None,
                    }
                )
        self.events = [row for row in self.events if row["event_id"] not in known]

    def flush(self, engine: Engine) -> None:
        with engine.begin() as connection:
            if not holds(connection, self.job_id, self.worker_id):
                raise JobLost
            if self.events:
                connection.execute(insert(EventRow), self.events)
            if self.quarantine:
                connection.execute(insert(QuarantineRow), self.quarantine)
        self.events.clear()
        self.quarantine.clear()
        self.places.clear()

    def counts(self) -> dict[str, Any]:
        stored = sum(self.labels.values())
        return {
            "records_read": self.records_read,
            "events_stored": stored,
            "flagged": self.labels["flagged"],
            "unflagged": self.labels["unflagged"],
            "unlabelled": self.labels["unlabelled"],
            "quarantined": sum(self.reasons.values()),
            "quarantined_by_reason": dict(sorted(self.reasons.items())),
            **({} if self.alerts is None else {"alerts": self.alerts}),
        }


@dataclass(frozen=True)
class IngestResult:
    """`last_step` is for the transaction that marks the job as done (queue.finish); None when the
    incidents are stored already."""

    counts: dict[str, Any]
    last_step: Callable[[Session], list[JobRow]] | None = None


def run_ingest(
    engine: Engine,
    job: JobRow,
    worker_id: str,
    settings: Settings,
    clock: Callable[[], datetime],
    parsers: dict[DatasetSource, Parser] = PARSERS,
    confidence_pending: bool = False,
) -> IngestResult:
    """Process one upload, or raise JobFailure or JobLost."""
    assert job.upload_id is not None
    with Session(engine) as session:
        upload = session.get(UploadRow, job.upload_id)
    if upload is None:
        raise JobFailure(ErrorCode.STORAGE_FAILED, "The upload record is missing.")

    def progress(stage: JobStage, counts: dict[str, Any] | None = None) -> None:
        if not set_progress(engine, job.job_id, worker_id, clock(), stage, counts):
            raise JobLost

    intake = _Intake(upload.upload_id, job.job_id, worker_id)
    intake.clear(engine)
    path = settings.upload_dir / upload.upload_id
    if not path.is_file():
        raise JobFailure(ErrorCode.STORAGE_FAILED, "The stored file is missing.")
    parser = parsers.get(DatasetSource(upload.dataset_id))
    if parser is None:
        raise JobFailure(
            ErrorCode.NO_PARSER,
            f"No parser is available for dataset {upload.dataset_id} yet. "
            "The file is stored; nothing was ingested.",
        )

    progress(JobStage.PARSING)
    context = IntakeContext(
        upload_id=upload.upload_id,
        dataset_id=upload.dataset_id,
        source_file=upload.filename,
        ingested_at=clock(),
        source_host=upload.source_host,
    )
    live = DatasetSource(upload.dataset_id) in LIVE_SOURCES

    def store() -> None:
        if live:
            intake.refuse_replays(engine, upload.dataset_id)
        intake.flush(engine)

    try:
        for item in parser(path, context):
            intake.add(item)
            if intake.pending() >= BATCH_SIZE:
                store()
                progress(JobStage.STORING, intake.counts())
    except ParseError as exc:
        raise JobFailure(ErrorCode.PARSE_FAILED, str(exc)) from exc
    progress(JobStage.STORING)
    store()

    counts = intake.counts()
    try:
        IntakeCounts.model_validate(counts)
    except ValidationError as exc:
        raise JobFailure(ErrorCode.COUNTS_MISMATCH, "The intake counts do not add up.") from exc
    with Session(engine) as session:
        stored = session.scalar(
            select(func.count()).select_from(EventRow).where(EventRow.upload_id == upload.upload_id)
        )
        quarantined = session.scalar(
            select(func.count())
            .select_from(QuarantineRow)
            .where(QuarantineRow.upload_id == upload.upload_id)
        )
    if (stored, quarantined) != (counts["events_stored"], counts["quarantined"]):
        raise JobFailure(
            ErrorCode.COUNTS_MISMATCH,
            f"Counted {counts['events_stored']} events and {counts['quarantined']} quarantined "
            f"records, but the database holds {stored} and {quarantined}.",
        )

    progress(JobStage.DETECTING, counts)
    owner = (job.job_id, worker_id)
    alerts = detect_upload(engine, upload.upload_id, upload.dataset_id, clock(), owner)
    if live or alerts:
        intake.alerts = alerts
        counts = intake.counts()

    # Decision D3 (docs/incident-storage.md): the job is done only once its incidents are stored.
    progress(JobStage.CORRELATING, counts)
    if live:
        # Its events can join incidents of other uploads, so nothing is stored before the job ends.
        with Session(engine) as session:
            growth = Growth(
                session, upload.upload_id, upload.dataset_id, clock(),
                ResponseEngine(engine, DatabaseClock(engine)),
            )  # fmt: skip

        def last_step(session: Session) -> list[JobRow]:
            changed = growth.apply(session)
            if alerts:
                link_alerts(session, upload.upload_id, changed)
            return analysis_jobs_for(session, changed, clock(), settings.job_max_attempts)

        return IngestResult(counts, last_step)
    try:
        correlate_upload(
            engine, upload.upload_id, clock(), owner=owner,
            confidences=pending() if confidence_pending else None,
        )  # fmt: skip
    except (IncidentConflict, MissingEvents, ValueError) as exc:
        raise JobFailure(ErrorCode.CORRELATION_FAILED, f"Correlation failed: {exc}") from exc
    if alerts:
        with Session(engine) as session, session.begin():
            link_alerts(session, upload.upload_id)
    return IngestResult(counts)
