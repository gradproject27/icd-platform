"""Take in one log file: check it, store it and queue its job. The same way for the upload page and
for a push connector, so that a connector can do nothing that a person could not."""

import re
from collections.abc import Callable
from datetime import datetime
from pathlib import PurePosixPath

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.duplicates import DuplicateUpload, lock_and_find_duplicate
from app.api.errors import ApiException
from app.api.schemas import (
    ACCEPTED_EXTENSIONS,
    NEEDS_SOURCE_HOST,
    DatasetSource,
    ErrorCode,
    JobKind,
    UploadAccepted,
)
from app.audit.log import Details
from app.db import get_engine
from app.jobs.queue import new_id, new_job, utcnow
from app.models import UploadRow
from app.settings import get_settings
from app.storage import AsyncReadable, TooLarge, delete_stored, save_stream

HOST_NAME = re.compile(r"[a-z0-9](?:[a-z0-9._:-]{0,251}[a-z0-9])?")


def display_name(raw: str | None) -> str:
    """The base name of the user's file, for display only. Never used as a path."""
    name = PurePosixPath((raw or "").replace("\\", "/")).name.strip()
    return name[:255] or "upload"


async def take_in(
    source: AsyncReadable,
    name: str | None,
    dataset_id: str,
    source_host: str | None,
    record: Callable[[Session, datetime, Details], object],
) -> UploadAccepted:
    """`record` writes the audit record, in the transaction that stores the upload."""
    settings = get_settings()
    try:
        dataset = DatasetSource(dataset_id)
    except ValueError:
        raise ApiException(
            422, ErrorCode.DATASET_UNKNOWN, f'dataset_id "{dataset_id}" is not a known dataset.'
        ) from None
    source_host = (source_host or "").strip().lower() or None
    if source_host is None and dataset in NEEDS_SOURCE_HOST:
        raise ApiException(
            422,
            ErrorCode.VALIDATION_ERROR,
            "This log does not say which server wrote it. Give the server's name (source_host).",
        )
    if source_host is not None and not HOST_NAME.fullmatch(source_host):
        raise ApiException(
            422, ErrorCode.VALIDATION_ERROR, "source_host must be a host name or an address."
        )
    filename = display_name(name)
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in ACCEPTED_EXTENSIONS:
        shown = f"Files ending in {suffix}" if suffix else "Files without an extension"
        raise ApiException(
            415,
            ErrorCode.FORMAT_NOT_ACCEPTED,
            f"{shown} are not accepted. Accepted: {', '.join(ACCEPTED_EXTENSIONS)}.",
        )

    upload_id = new_id("upl")
    limit_mb = settings.max_upload_bytes // (1024 * 1024)
    try:
        size, sha256 = await save_stream(
            source, settings.upload_dir, upload_id, settings.max_upload_bytes
        )
    except TooLarge:
        raise ApiException(
            413, ErrorCode.FILE_TOO_LARGE, f"The file is larger than the {limit_mb} MB limit."
        ) from None
    if size == 0:
        delete_stored(settings.upload_dir, upload_id)
        raise ApiException(400, ErrorCode.FILE_EMPTY, "The file is empty.")

    now = utcnow()
    job = new_job(
        JobKind.INGEST, now=now, max_attempts=settings.job_max_attempts, upload_id=upload_id
    )
    upload = UploadRow(
        upload_id=upload_id,
        dataset_id=dataset.value,
        filename=filename,
        size_bytes=size,
        sha256=sha256,
        received_at=now,
        source_host=source_host,
    )

    def store() -> None:
        with Session(get_engine(), expire_on_commit=False) as session, session.begin():
            earlier = lock_and_find_duplicate(session, sha256, dataset.value, source_host)
            if earlier is not None:
                raise DuplicateUpload(earlier)
            session.add(upload)
            session.flush()
            session.add(job)
            record(
                session,
                now,
                {"upload_id": upload_id, "dataset_id": dataset.value, "sha256": sha256},
            )

    try:
        await run_in_threadpool(store)
    except DuplicateUpload as duplicate:
        delete_stored(settings.upload_dir, upload_id)
        earlier_url = f"/uploads/{duplicate.upload_id}"
        raise ApiException(
            409,
            ErrorCode.DUPLICATE_UPLOAD,
            f"This file was already uploaded for this dataset as {duplicate.upload_id}. "
            "Open that upload instead.",
            headers={"Location": earlier_url},
        ) from None
    except Exception:
        delete_stored(settings.upload_dir, upload_id)
        raise
    return UploadAccepted(upload_id=upload_id, job_id=job.job_id, status_url=f"/jobs/{job.job_id}")
