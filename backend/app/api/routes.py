"""Upload, job and stored-data endpoints (docs/api-upload-jobs.md). Week 2, C1 steps 1 and 2.

POST /uploads stores the file and queues a job, then answers 202 at once: the HTTP request
never waits for processing. The worker does the rest.
"""

import json
import re
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiException
from app.api.intake import take_in
from app.api.schemas import (
    ACCEPTED_EXTENSIONS,
    NEEDS_SOURCE_HOST,
    Dataset,
    DatasetList,
    DatasetSource,
    ErrorCode,
    EventPage,
    Job,
    QuarantinedRecord,
    QuarantinePage,
    Upload,
    UploadAccepted,
)
from app.audit.log import append_audit
from app.auth.access import CurrentIdentity, RawReader, audit_raw_view
from app.contracts import AuditEventType, Event, LabelStatus
from app.correlation.tactics import load_tactics_config
from app.db import get_engine
from app.ingest.ecs_export import to_ecs
from app.ingest.registry import DATASET_NAMES, PARSERS
from app.jobs.queue import to_api
from app.models import EventRow, JobRow, QuarantineRow, UploadRow
from app.settings import get_settings

router = APIRouter()

MAX_PAGE = 500


def _not_found(what: str, item_id: str) -> ApiException:
    return ApiException(404, ErrorCode.NOT_FOUND, f"No {what} with ID {item_id} exists.")


@router.get("/datasets", response_model=DatasetList)
def list_datasets() -> DatasetList:
    return DatasetList(
        items=[
            Dataset(
                dataset_id=source,
                name=DATASET_NAMES[source],
                parser_available=source in PARSERS,
            )
            for source in DatasetSource
        ],
        accepted_extensions=list(ACCEPTED_EXTENSIONS),
        max_upload_bytes=get_settings().max_upload_bytes,
        needs_source_host=sorted(NEEDS_SOURCE_HOST),
    )


@router.post("/uploads", status_code=202, response_model=UploadAccepted)
async def create_upload(
    response: Response,
    file: Annotated[UploadFile, File(description="The log or dataset file.")],
    who: CurrentIdentity,
    dataset_id: Annotated[str, Form(description="One of the dataset IDs from GET /datasets.")],
    source_host: Annotated[
        str | None, Form(description="The server that wrote the log, for logs that do not say.")
    ] = None,
) -> UploadAccepted:
    accepted = await take_in(
        file,
        file.filename,
        dataset_id,
        source_host,
        lambda session, now, details: append_audit(
            session,
            now,
            AuditEventType.DATASET_UPLOADED,
            details,
            actor=who.user,
            role=who.role,
        ),
    )
    response.headers["Location"] = accepted.status_url
    return accepted


@router.get("/uploads/{upload_id}", response_model=Upload)
def get_upload(upload_id: str) -> Upload:
    with Session(get_engine()) as session:
        row = session.execute(
            select(UploadRow, JobRow.job_id)
            .join(JobRow, JobRow.upload_id == UploadRow.upload_id)
            .where(UploadRow.upload_id == upload_id)
        ).first()
    if row is None:
        raise _not_found("upload", upload_id)
    upload, job_id = row
    return Upload(
        upload_id=upload.upload_id,
        dataset_id=DatasetSource(upload.dataset_id),
        filename=upload.filename,
        size_bytes=upload.size_bytes,
        sha256=upload.sha256,
        received_at=upload.received_at,
        source_host=upload.source_host,
        job_id=job_id,
    )


@router.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str) -> Job:
    with Session(get_engine()) as session:
        job = session.get(JobRow, job_id)
    if job is None:
        raise _not_found("job", job_id)
    return to_api(job)


def _require_upload(session: Session, upload_id: str) -> None:
    if session.get(UploadRow, upload_id) is None:
        raise _not_found("upload", upload_id)


@router.get("/uploads/{upload_id}/events", response_model=EventPage)
def list_events(
    upload_id: str,
    who: CurrentIdentity,
    label_status: LabelStatus | None = None,
    suspicious: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
    after: str | None = None,
) -> EventPage:
    with Session(get_engine()) as session:
        _require_upload(session, upload_id)
        query = select(EventRow.event_id, EventRow.data).where(EventRow.upload_id == upload_id)
        if label_status is not None:
            query = query.where(EventRow.label_status == label_status.value)
        if suspicious is not None:
            query = query.where(EventRow.suspicious == suspicious)
        if after is not None:
            query = query.where(EventRow.event_id > after)
        rows = session.execute(query.order_by(EventRow.event_id).limit(limit + 1)).all()
    page = rows[:limit]
    if page:
        audit_raw_view(who, {"upload_id": upload_id, "events": len(page)})
    return EventPage(
        items=[Event.model_validate(data) for _, data in page],
        next_after=page[-1].event_id if len(rows) > limit else None,
    )


ECS_BATCH = 500


@router.get(
    "/uploads/{upload_id}/ecs",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/x-ndjson": {}}}},
)
def export_ecs(upload_id: str, who: CurrentIdentity) -> StreamingResponse:
    """P7: the upload's events as ECS 9.5.0 documents, one JSON object per line, oldest first.
    An export view: the stored events and the Event contract are unchanged."""
    with Session(get_engine()) as session:
        _require_upload(session, upload_id)
    audit_raw_view(who, {"upload_id": upload_id, "export": "ecs"})
    tactics = load_tactics_config()

    def lines():
        with Session(get_engine()) as session:
            rows = session.execute(
                select(EventRow.data)
                .where(EventRow.upload_id == upload_id)
                .order_by(EventRow.timestamp, EventRow.event_id)
                .execution_options(yield_per=ECS_BATCH)
            )
            for (data,) in rows:
                event = Event.model_validate(data)
                yield json.dumps(to_ecs(event, tactics), ensure_ascii=False) + "\n"

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="{upload_id}-ecs.ndjson"'},
    )


def _reason_without_values(reason: str) -> str:
    """A reason can quote the line it is about ("'root' is not a date")."""
    return re.sub(r"""['"].*['"]""", "(value)", reason, flags=re.DOTALL)


@router.get("/uploads/{upload_id}/quarantine", response_model=QuarantinePage)
def list_quarantine(
    upload_id: str,
    raw_reader: RawReader,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
    after: Annotated[int | None, Query(ge=0)] = None,
) -> QuarantinePage:
    with Session(get_engine()) as session:
        _require_upload(session, upload_id)
        query = select(QuarantineRow).where(QuarantineRow.upload_id == upload_id)
        if after is not None:
            query = query.where(QuarantineRow.seq > after)
        rows = session.scalars(query.order_by(QuarantineRow.seq).limit(limit + 1)).all()
    page = rows[:limit]
    if raw_reader is not None and page:
        audit_raw_view(raw_reader, {"upload_id": upload_id, "quarantined": len(page)})
    return QuarantinePage(
        items=[
            QuarantinedRecord(
                seq=row.seq,
                record_ref=row.record_ref,
                reason_code=row.reason_code,
                reason=row.reason if raw_reader is not None else _reason_without_values(row.reason),
                raw_excerpt=row.raw_excerpt if raw_reader is not None else None,
            )
            for row in page
        ],
        next_after=page[-1].seq if len(rows) > limit else None,
    )
