"""Connectors: logs pushed in over HTTP, and messages sent out to a webhook.

A push connector takes the same files as the upload page and nothing else: its token opens one
route. A webhook gets the notifications that ICD already makes (docs/console.md): the incident ID,
the reason and the time, never a host, an account, an address or a log line.
"""

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import threading
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import Field
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from starlette.requests import ClientDisconnect

from app.api.errors import ApiException
from app.api.intake import HOST_NAME, take_in
from app.api.schemas import (
    LIVE_SOURCES,
    NEEDS_SOURCE_HOST,
    DatasetSource,
    ErrorCode,
    JobKind,
    JobState,
    UploadAccepted,
)
from app.audit.log import append_audit
from app.auth.access import CurrentIdentity
from app.contracts import AuditEventType
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.jobs.queue import utcnow
from app.models import JobRow
from app.response.models import AuditRow
from app.soc.common import Count, Short, change, conflict, invalid, missing
from app.soc.models import ConnectorRow

log = logging.getLogger("icd.connectors")
router = APIRouter()

MAX_WAITING_UPLOADS = 200
SEND_TIMEOUT_SECONDS = 10
SEND_EVERY_SECONDS = 5
MAX_WAIT_SECONDS = 900
BATCH = 50
Format = Literal["json", "text"]


class Connector(_Contract):
    connector_id: Id
    kind: Literal["push", "webhook"]
    name: NonEmptyStr
    dataset_id: DatasetSource | None = Field(description="Push: the kind of log it takes.")
    source_host: str | None
    target: str | None = Field(description="Webhook: scheme and host only; the path is secret.")
    format: Format | None
    enabled: bool
    created_by: NonEmptyStr
    created_at: UtcDatetime
    last_ok_at: UtcDatetime | None = Field(description="Last file taken, or message delivered.")
    last_error: str | None
    last_error_at: UtcDatetime | None
    delivered: Count
    test_waiting: bool = Field(description="A test message was asked for and is not sent yet.")


class ConnectorList(_Contract):
    items: list[Connector]


class ConnectorInput(_Contract):
    kind: Literal["push", "webhook"]
    name: Short
    dataset_id: DatasetSource | None = None
    source_host: Annotated[str, Field(max_length=253)] | None = None
    url: Annotated[str, Field(max_length=2000)] | None = None
    format: Format = "json"


class ConnectorCreated(_Contract):
    connector: Connector
    token: str | None = Field(description="Push: shown once. ICD keeps only its hash.")


class ConnectorSwitch(_Contract):
    enabled: bool


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_url(url: str) -> str:
    """An address of the organisation or of a chat service; never the machine's own metadata."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise invalid("The address starts with http:// or https://.")
    if parts.username or parts.password:
        raise invalid("Do not write a password in the address.")
    try:
        address = ipaddress.ip_address(parts.hostname)
    except ValueError:
        address = None
    if address is not None and (
        address.is_link_local or address.is_multicast or address.is_unspecified
    ):
        raise invalid("This address cannot be a webhook.")
    return url.strip()


def _shape(row: ConnectorRow) -> Connector:
    names = {
        "connector_id", "kind", "name", "enabled", "created_by", "created_at",
        "last_ok_at", "last_error", "last_error_at", "delivered",
    }  # fmt: skip
    url = row.config.get("url")
    parts = urlsplit(url) if url else None
    return Connector(
        **{n: getattr(row, n) for n in names},
        dataset_id=row.config.get("dataset_id"),
        source_host=row.config.get("source_host"),
        target=f"{parts.scheme}://{parts.netloc}" if parts else None,
        format=row.config.get("format"),
        test_waiting=bool(row.config.get("test")),
    )


@router.get("/connectors", response_model=ConnectorList)
def list_connectors() -> ConnectorList:
    with Session(get_engine()) as session:
        rows = session.scalars(select(ConnectorRow).order_by(ConnectorRow.name)).all()
    return ConnectorList(items=[_shape(row) for row in rows])


@router.post("/connectors", status_code=201, response_model=ConnectorCreated)
def create_connector(body: ConnectorInput, who: CurrentIdentity) -> ConnectorCreated:
    token = None
    if body.kind == "push":
        if body.dataset_id not in LIVE_SOURCES:
            raise invalid("Choose the kind of log that will be sent.")
        host = (body.source_host or "").strip().lower() or None
        if host is None and body.dataset_id in NEEDS_SOURCE_HOST:
            raise invalid("This log does not say which server wrote it. Give the server's name.")
        if host is not None and not HOST_NAME.fullmatch(host):
            raise invalid("The server is a host name or an address.")
        token = f"icd_{secrets.token_urlsafe(32)}"
        config = {"dataset_id": body.dataset_id.value, "source_host": host}
    else:
        config = {"url": check_url(body.url or ""), "format": body.format}

    def work(session: Session, now):
        if session.scalar(
            select(ConnectorRow.connector_id).where(
                func.lower(ConnectorRow.name) == body.name.lower()
            )
        ):
            raise conflict("There is a connector with this name already.")
        row = ConnectorRow(
            connector_id=f"con-{uuid.uuid4().hex[:12]}",
            kind=body.kind,
            name=body.name,
            config=config,
            token_hash=_digest(token) if token else None,
            enabled=True,
            created_by=who.user,
            created_at=now,
            failures=0,
            delivered=0,
            # Only what happens from now on is sent.
            cursor=session.scalar(select(func.max(AuditRow.seq))) or 0,
        )
        session.add(row)
        return row, {
            "connector_id": row.connector_id,
            "kind": body.kind,
            "name": body.name,
            "enabled": True,
            "target": urlsplit(config["url"]).hostname if "url" in config else None,
            "dataset_id": config.get("dataset_id"),
        }

    row = change(who, AuditEventType.CONNECTOR_CHANGED, work)
    return ConnectorCreated(connector=_shape(row), token=token)


def _changed(connector_id: str, who, edit: Callable[[Session, ConnectorRow], dict | None]):
    def work(session: Session, now):
        row = session.get(ConnectorRow, connector_id, with_for_update=True)
        if row is None:
            raise missing("connector", connector_id)
        details = edit(session, row)
        base = {"connector_id": connector_id, "name": row.name}
        return row, None if details is None else {**base, **details}

    return change(who, AuditEventType.CONNECTOR_CHANGED, work)


@router.patch("/connectors/{connector_id}", response_model=Connector)
def switch_connector(connector_id: str, body: ConnectorSwitch, who: CurrentIdentity) -> Connector:
    """A webhook that is switched on again starts with what happens from then on."""

    def edit(session: Session, row: ConnectorRow):
        if row.enabled == body.enabled:
            return None
        row.enabled = body.enabled
        if body.enabled:
            row.failures, row.last_error, row.last_error_at = 0, None, None
            row.cursor = session.scalar(select(func.max(AuditRow.seq))) or 0
        return {"enabled": body.enabled}

    return _shape(_changed(connector_id, who, edit))


@router.post("/connectors/{connector_id}/token", response_model=ConnectorCreated)
def renew_token(connector_id: str, who: CurrentIdentity) -> ConnectorCreated:
    """The old token stops working at once."""
    token = f"icd_{secrets.token_urlsafe(32)}"

    def edit(session: Session, row: ConnectorRow):
        if row.kind != "push":
            raise invalid("Only a push connector has a token.")
        row.token_hash = _digest(token)
        return {"token_renewed": True}

    return ConnectorCreated(connector=_shape(_changed(connector_id, who, edit)), token=token)


@router.post("/connectors/{connector_id}/test", response_model=Connector)
def test_connector(connector_id: str, who: CurrentIdentity) -> Connector:
    """Asks the worker for one test message: the API itself has no way out of the network."""

    def edit(session: Session, row: ConnectorRow):
        if row.kind != "webhook" or not row.enabled:
            raise invalid("Only a webhook that is switched on can be tested.")
        row.config = {**row.config, "test": True}
        row.failures = 0  # do not wait for the next retry
        return {"test": True}

    return _shape(_changed(connector_id, who, edit))


# ---- logs in ---------------------------------------------------------------------------------


class _Body:
    """The request body with the read() that storage expects of a file."""

    def __init__(self, request: Request) -> None:
        self._chunks = request.stream()

    async def read(self, size: int = -1) -> bytes:
        async for chunk in self._chunks:
            if chunk:
                return chunk
        return b""


def _authorized(connector_id: str, header: str | None) -> ConnectorRow:
    """The same answer for an unknown connector and a wrong token."""
    scheme, _, token = (header or "").partition(" ")
    with Session(get_engine(), expire_on_commit=False) as session:
        row = session.get(ConnectorRow, connector_id)
        waiting = session.scalar(
            select(func.count())
            .select_from(JobRow)
            .where(JobRow.kind == JobKind.INGEST.value, JobRow.state == JobState.QUEUED.value)
        )
    right = hmac.compare_digest((row and row.token_hash) or "", _digest(token.strip()))
    if row is None or scheme.lower() != "bearer" or not right:
        raise ApiException(401, ErrorCode.NOT_AUTHENTICATED, "The connector or token is unknown.")
    if not row.enabled:
        raise ApiException(403, ErrorCode.NOT_AUTHORIZED, "This connector is switched off.")
    if (waiting or 0) >= MAX_WAITING_UPLOADS:
        raise ApiException(
            429, ErrorCode.CONFLICT, "Too many files are waiting. Send this one again later."
        )
    return row


@router.post("/ingest/{connector_id}", status_code=202, response_model=UploadAccepted)
async def push_logs(connector_id: str, request: Request) -> UploadAccepted:
    """The body is the log itself: whole lines, as the program wrote them (docs/console.md)."""
    row = await run_in_threadpool(_authorized, connector_id, request.headers.get("authorization"))

    def record(session: Session, now: datetime, details: dict) -> None:
        held = session.get(ConnectorRow, connector_id)
        assert held is not None
        held.last_ok_at, held.last_error, held.last_error_at = now, None, None
        held.delivered = (held.delivered or 0) + 1
        append_audit(
            session, now, AuditEventType.DATASET_UPLOADED,
            {**details, "connector_id": connector_id},
        )  # fmt: skip

    try:
        return await take_in(
            _Body(request),
            f"{connector_id}-{utcnow():%Y%m%dT%H%M%S}.log",
            row.config["dataset_id"],
            row.config.get("source_host"),
            record,
        )
    except ClientDisconnect:
        raise ApiException(400, ErrorCode.FILE_EMPTY, "The sender went away.") from None


# ---- messages out ----------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
Send = Callable[[str, bytes], None]


def send(url: str, body: bytes) -> None:
    request = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with _opener.open(request, timeout=SEND_TIMEOUT_SECONDS) as answer:
        answer.read(1024)


def message(record: AuditRow | None, form: Format, now: datetime) -> bytes:
    """What leaves ICD. The reason is one of ICD's own words (docs/response-workflow-spec.md)."""
    if record is None:
        text = "ICD test message. This webhook works."
        payload: dict = {"source": "ICD", "event": "test", "occurred_at": now.isoformat()}
    else:
        reason = str(record.details.get("reason", "notification"))
        text = f"ICD: {reason.replace('_', ' ')}. Incident {record.incident_id or '-'}."
        payload = {
            "source": "ICD",
            "event": "notification",
            "record_id": record.record_id,
            "incident_id": record.incident_id,
            "reason": reason,
            "occurred_at": record.occurred_at.isoformat(),
        }
    return json.dumps({"text": text} if form == "text" else {**payload, "text": text}).encode()


def _problem(exc: Exception) -> str:
    """Without the address: a chat webhook's path is its password."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"The receiver answered HTTP {exc.code}."
    if isinstance(exc, TimeoutError):
        return f"No answer within {SEND_TIMEOUT_SECONDS} seconds."
    reason = getattr(exc, "reason", None)
    return f"The receiver cannot be reached ({type(reason or exc).__name__})."


def deliver(
    engine: Engine, clock: Callable[[], datetime] = utcnow, sender: Send | None = None
) -> int:
    """Send what is waiting, oldest first. At least once: a message whose answer was lost is sent
    again, with the same record_id. Returns how many messages were delivered."""
    sender = sender or send
    sent = 0
    with Session(engine) as session:
        ids = session.scalars(
            select(ConnectorRow.connector_id).where(
                ConnectorRow.kind == "webhook", ConnectorRow.enabled
            )
        ).all()
    for connector_id in ids:
        with Session(engine) as session, session.begin():
            row = session.scalars(
                select(ConnectorRow)
                .where(ConnectorRow.connector_id == connector_id, ConnectorRow.enabled)
                .with_for_update(skip_locked=True)
            ).first()
            now = clock()
            if row is None or _still_waits(row, now):
                continue
            waiting: list[AuditRow | None] = [None] if row.config.get("test") else []
            waiting += session.scalars(
                select(AuditRow)
                .where(
                    AuditRow.seq > row.cursor,
                    AuditRow.event_type == AuditEventType.NOTIFICATION_SENT.value,
                )
                .order_by(AuditRow.seq)
                .limit(BATCH)
            ).all()
            for record in waiting:
                try:
                    sender(row.config["url"], message(record, row.config["format"], now))
                except (OSError, ValueError) as exc:  # URLError and TimeoutError are OSErrors
                    row.failures += 1
                    row.last_error, row.last_error_at = _problem(exc), now
                    log.warning("connector %s: %s", connector_id, row.last_error)
                    break
                sent += 1
                row.delivered += 1
                row.failures, row.last_ok_at = 0, now
                row.last_error, row.last_error_at = None, None
                if record is None:
                    row.config = {k: v for k, v in row.config.items() if k != "test"}
                else:
                    row.cursor = record.seq
    return sent


def _still_waits(row: ConnectorRow, now: datetime) -> bool:
    if not row.failures or row.last_error_at is None:
        return False
    wait = min(SEND_EVERY_SECONDS * 2 ** min(row.failures, 10), MAX_WAIT_SECONDS)
    return now < row.last_error_at + timedelta(seconds=wait)


def start_delivery_thread(engine: Engine, stop: threading.Event) -> threading.Thread:
    """Its own thread, so that a model that answers slowly never delays a message."""

    def loop() -> None:
        while not stop.wait(SEND_EVERY_SECONDS):
            try:
                deliver(engine)
            except Exception:  # database down: try again
                log.exception("delivery loop error")

    thread = threading.Thread(target=loop, name="connector-delivery", daemon=True)
    thread.start()
    return thread
