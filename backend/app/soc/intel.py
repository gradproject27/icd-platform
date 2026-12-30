"""Values to look out for: threat indicators and honeytokens, and where they were seen.

ICD never fetches anything from the internet by itself. A person adds a value or imports a list,
and names its source. A sighting is a fact about stored events; it raises no alert and changes no
risk score, so that a poor list cannot decide anything.
"""

import csv
import ipaddress
import re
from collections.abc import Iterable
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import Field
from sqlalchemy import ColumnElement, case, cast, func, literal, or_, select
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Session

from app.assets.models import AssetIdentifierRow
from app.assets.schemas import ImportProblem
from app.auth.access import CurrentIdentity
from app.auth.service import Identity
from app.contracts import AuditEventType, Severity
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.incidents.models import IncidentEventRow
from app.jobs.queue import utcnow
from app.models import EventRow
from app.soc.common import Count, Short, change, conflict, invalid, missing, require_incident
from app.soc.models import IndicatorRow, VulnerabilityRow

router = APIRouter()

MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 20_000
MAX_NETWORK = 65_536  # addresses; a bigger "indicator" would match half of the internet
Kind = Literal["ip", "network", "host", "user", "domain", "hash", "url"]
KINDS: tuple[Kind, ...] = ("ip", "network", "host", "user", "domain", "hash", "url")
Purpose = Literal["threat", "decoy"]
_DOMAIN = re.compile(r"(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}")
_HASH = re.compile(r"[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}")
# These have a column of their own; the others stand inside the log text and are looked for in Hunt.
COLUMN_KINDS = frozenset({"ip", "network", "host", "user"})


class Indicator(_Contract):
    indicator_id: int
    purpose: Purpose
    kind: Kind
    value: NonEmptyStr
    severity: Severity
    source: NonEmptyStr
    note: str | None
    active: bool
    valid_until: UtcDatetime | None
    created_by: NonEmptyStr
    created_at: UtcDatetime
    sightings: Count | None = Field(
        description="Stored events that hold it. Null for a domain, hash or URL: search in Hunt."
    )
    last_seen_at: UtcDatetime | None


class IndicatorPage(_Contract):
    items: list[Indicator]
    total: Count
    active: Count
    seen: Count = Field(description="Of this page: values with a sighting.")
    limit: Count
    offset: Count


class IndicatorInput(_Contract):
    purpose: Purpose = "threat"
    kind: Kind
    value: Annotated[str, Field(min_length=1, max_length=512)]
    severity: Severity = Severity.MEDIUM
    source: Short
    note: Annotated[str, Field(max_length=2000)] | None = None
    valid_until: UtcDatetime | None = None


class IndicatorState(_Contract):
    active: bool


class IndicatorImport(_Contract):
    """All or nothing: with a problem, nothing is written."""

    applied: bool
    created: Count
    known: Count = Field(description="Were on the list already.")
    problems: list[ImportProblem]


def clean_value(kind: str, value: str) -> str:
    """The value as it is compared, or ValueError with what is wrong."""
    text = value.strip()
    if kind == "ip":
        try:
            return str(ipaddress.ip_address(text))
        except ValueError:
            raise ValueError(f'"{text}" is not an IP address') from None
    if kind == "network":
        try:
            network = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise ValueError(f'"{text}" is not a network such as 198.51.100.0/24') from None
        if network.version == 4 and network.num_addresses > MAX_NETWORK:
            raise ValueError(f"{network} is too wide; a /16 is the widest")
        if network.version == 6 and network.prefixlen < 32:
            raise ValueError(f"{network} is too wide; a /32 is the widest for IPv6")
        return str(network)
    if kind == "domain":
        text = text.lower().rstrip(".").replace("[.]", ".")
        if not _DOMAIN.fullmatch(text):
            raise ValueError(f'"{value.strip()}" is not a domain name')
        return text
    if kind == "hash":
        text = text.lower()
        if not _HASH.fullmatch(text):
            raise ValueError("a hash is MD5, SHA-1 or SHA-256 in hexadecimal")
        return text
    if kind == "url" and not re.match(r"https?://\S+$", text, re.IGNORECASE):
        raise ValueError("a URL starts with http:// or https:// and has no spaces")
    if not text:
        raise ValueError("the value is empty")
    return text.lower() if kind == "host" else text


def _seen(row: IndicatorRow) -> ColumnElement[bool] | None:
    if row.kind == "ip":
        return or_(EventRow.src_ip == row.value, EventRow.dst_ip == row.value)
    if row.kind == "network":
        inside = cast(literal(row.value), INET)
        return or_(
            *(
                case((c.is_not(None), cast(c, INET).op("<<=")(inside)), else_=False)
                for c in (EventRow.src_ip, EventRow.dst_ip)
            )
        )
    if row.kind == "host":
        return func.lower(EventRow.host) == row.value
    if row.kind == "user":
        return EventRow.user == row.value
    return None


def _indicator(session: Session, row: IndicatorRow) -> Indicator:
    names = set(Indicator.model_fields) - {"sightings", "last_seen_at"}
    count, last = None, None
    if (condition := _seen(row)) is not None:
        count, last = session.execute(
            select(func.count(), func.max(EventRow.timestamp)).where(condition)
        ).one()
    return Indicator(
        **{name: getattr(row, name) for name in names}, sightings=count, last_seen_at=last
    )


@router.get("/indicators", response_model=IndicatorPage)
def list_indicators(
    purpose: Purpose = "threat",
    kind: Kind | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    active_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IndicatorPage:
    mine = IndicatorRow.purpose == purpose
    query = select(IndicatorRow).where(mine)
    if kind is not None:
        query = query.where(IndicatorRow.kind == kind)
    if q and (text := q.strip()):
        query = query.where(
            or_(
                IndicatorRow.value.icontains(text, autoescape=True),
                IndicatorRow.source.icontains(text, autoescape=True),
            )
        )
    if active_only:
        query = query.where(IndicatorRow.active)
    with Session(get_engine()) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        active = session.scalar(
            select(func.count()).select_from(IndicatorRow).where(mine, IndicatorRow.active)
        )
        rows = session.scalars(
            query.order_by(IndicatorRow.indicator_id.desc()).limit(limit).offset(offset)
        ).all()
        items = [_indicator(session, row) for row in rows]
    return IndicatorPage(
        items=items,
        total=total,
        active=active or 0,
        seen=sum(1 for i in items if i.sightings),
        limit=limit,
        offset=offset,
    )


def _new_row(body: IndicatorInput, value: str, now, who: Identity) -> IndicatorRow:
    return IndicatorRow(
        purpose=body.purpose,
        kind=body.kind,
        value=value,
        severity=body.severity.value,
        source=body.source,
        note=body.note,
        active=True,
        valid_until=body.valid_until,
        created_by=who.user,
        created_at=now,
        updated_at=now,
    )


@router.post("/indicators", status_code=201, response_model=Indicator)
def add_indicator(body: IndicatorInput, who: CurrentIdentity) -> Indicator:
    try:
        value = clean_value(body.kind, body.value)
    except ValueError as exc:
        text = str(exc)
        raise invalid(text[:1].upper() + text[1:] + ".") from None

    def work(session: Session, now):
        if session.scalar(
            select(IndicatorRow.indicator_id).where(
                IndicatorRow.purpose == body.purpose,
                IndicatorRow.kind == body.kind,
                IndicatorRow.value == value,
            )
        ):
            raise conflict("This value is on the list already.")
        row = _new_row(body, value, now, who)
        session.add(row)
        session.flush()
        details = {
            "indicator_id": row.indicator_id,
            "purpose": body.purpose,
            "kind": body.kind,
            "value": value,
            "source": body.source,
        }
        return row, details

    row = change(who, AuditEventType.INDICATOR_CREATED, work)
    with Session(get_engine()) as session:
        return _indicator(session, row)


@router.patch("/indicators/{indicator_id}", response_model=Indicator)
def switch_indicator(indicator_id: int, body: IndicatorState, who: CurrentIdentity) -> Indicator:
    """An indicator is retired, never deleted: old sightings must stay explainable."""

    def work(session: Session, now):
        row = session.get(IndicatorRow, indicator_id, with_for_update=True)
        if row is None:
            raise missing("indicator", indicator_id)
        if row.active == body.active:
            return row, None
        row.active, row.updated_at = body.active, now
        return row, {"indicator_id": indicator_id, "value": row.value, "active": body.active}

    row = change(who, AuditEventType.INDICATOR_UPDATED, work)
    with Session(get_engine()) as session:
        return _indicator(session, row)


def _guess_kind(value: str) -> str:
    for kind in ("ip", "network", "hash", "url", "domain"):
        try:
            clean_value(kind, value)
        except ValueError:
            continue
        return kind
    raise ValueError(f'cannot tell what "{value}" is; add a kind column')


def parse_list(content: bytes) -> tuple[list[tuple[str, str, Severity, str | None]], list]:
    """A CSV with a header (value, and optionally kind, severity, note), or one value per line."""
    problems: list[ImportProblem] = []
    if len(content) > MAX_IMPORT_BYTES:
        return [], [ImportProblem(line=0, message="The file is larger than 2 MB.")]
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], [ImportProblem(line=0, message="The file is not UTF-8 text.")]
    lines = text.splitlines()
    header = [name.strip().lower() for name in next(csv.reader(lines[:1]), [])]
    plain = "value" not in header
    rows: Iterable = csv.reader(lines) if plain else csv.reader(lines[1:])
    known = {"value", "kind", "severity", "note"}
    if not plain and (unknown := sorted(set(header) - known)):
        return [], [ImportProblem(line=1, message=f"Unknown column {', '.join(unknown)}.")]
    found = []
    seen: set[tuple[str, str]] = set()
    for number, cells in enumerate(rows, start=1 if plain else 2):
        if not cells or not cells[0].strip() or cells[0].lstrip().startswith("#"):
            continue
        row = {"value": cells[0]} if plain else dict(zip(header, cells, strict=False))
        try:
            value = row.get("value", "").strip()
            kind = row.get("kind", "").strip().lower() or _guess_kind(value)
            if kind not in KINDS:
                raise ValueError(f"unknown kind {kind}")
            severity = Severity(row.get("severity", "").strip().lower() or "medium")
            value = clean_value(kind, value)
        except ValueError as exc:
            problems.append(ImportProblem(line=number, message=str(exc)))
            continue
        if len(value) > 512:
            problems.append(ImportProblem(line=number, message="the value is too long"))
        elif (kind, value) not in seen:
            seen.add((kind, value))
            found.append((kind, value, severity, row.get("note", "").strip()[:2000] or None))
    if len(found) > MAX_IMPORT_ROWS:
        problems.append(ImportProblem(line=0, message=f"More than {MAX_IMPORT_ROWS} values."))
    if not found and not problems:
        problems.append(ImportProblem(line=0, message="The file holds no value."))
    return found, problems[:50]


def import_list(content: bytes, source: str, who: Identity, dry_run: bool) -> IndicatorImport:
    found, problems = parse_list(content)
    if problems:
        return IndicatorImport(applied=False, created=0, known=0, problems=problems)

    def work(session: Session, now):
        have = set(
            session.execute(
                select(IndicatorRow.kind, IndicatorRow.value).where(
                    IndicatorRow.purpose == "threat"
                )
            ).tuples()
        )
        new = [item for item in found if (item[0], item[1]) not in have]
        result = IndicatorImport(
            applied=not dry_run, created=len(new), known=len(found) - len(new), problems=[]
        )
        if dry_run or not new:
            return result, None
        session.add_all(
            _new_row(
                IndicatorInput(kind=kind, value=value, severity=severity, source=source, note=note),
                value,
                now,
                who,
            )
            for kind, value, severity, note in new
        )
        return result, {"source": source, "created": len(new), "known": result.known}

    return change(who, AuditEventType.INDICATORS_IMPORTED, work)


@router.post("/indicators/import", response_model=IndicatorImport)
async def import_indicators(
    who: CurrentIdentity,
    file: Annotated[UploadFile, File(description="CSV with a value column, or one per line.")],
    source: Annotated[str, Query(min_length=1, max_length=120)],
    dry_run: Annotated[bool, Query(description="Check the file and change nothing.")] = False,
) -> IndicatorImport:
    content = await file.read(MAX_IMPORT_BYTES + 1)
    return await run_in_threadpool(import_list, content, source.strip() or "import", who, dry_run)


# ---- what is known about one incident ---------------------------------------------------------


class KnownValue(_Contract):
    indicator_id: int
    purpose: Purpose
    kind: Kind
    value: NonEmptyStr
    severity: Severity
    source: NonEmptyStr
    note: str | None
    events: Count = Field(description="Events of this incident that hold the value.")


class KnownWeakness(_Contract):
    vulnerability_id: int
    asset_id: Id
    cve: NonEmptyStr
    title: NonEmptyStr
    severity: Severity
    cvss: float | None
    epss: float | None
    epss_on: date | None
    status: Literal["open", "accepted"]
    verified: bool = Field(description="Only a verified one can raise the harm in a risk.")


class IncidentKnowledge(_Contract):
    """What ICD knows about the values of an incident, for the reader. The risk has already used
    the verified weaknesses that the attack uses, and nothing else of this."""

    incident_id: Id
    indicators: list[KnownValue]
    weaknesses: list[KnownWeakness] = Field(
        description="Not repaired, of the assets involved; verified ones first."
    )
    no_information: list[Id] = Field(
        description="Registered assets of the incident for which no weakness was ever recorded."
    )


@router.get("/incidents/{incident_id}/context", response_model=IncidentKnowledge)
def incident_context(incident_id: str) -> IncidentKnowledge:
    now = utcnow()
    mine = (
        select(EventRow.host, EventRow.src_ip, EventRow.dst_ip, EventRow.user)
        .join(
            IncidentEventRow,
            (IncidentEventRow.upload_id == EventRow.upload_id)
            & (IncidentEventRow.event_id == EventRow.event_id),
        )
        .where(IncidentEventRow.incident_id == incident_id)
    )
    with Session(get_engine()) as session:
        require_incident(session, incident_id)
        events = session.execute(mine).all()
        listed = session.scalars(
            select(IndicatorRow).where(
                IndicatorRow.active,
                or_(IndicatorRow.valid_until.is_(None), IndicatorRow.valid_until > now),
                or_(
                    IndicatorRow.kind == "network",
                    (IndicatorRow.kind == "ip")
                    & IndicatorRow.value.in_({ip for e in events for ip in e[1:3] if ip}),
                    (IndicatorRow.kind == "host")
                    & IndicatorRow.value.in_({e.host.lower() for e in events if e.host}),
                    (IndicatorRow.kind == "user")
                    & IndicatorRow.value.in_({e.user for e in events if e.user}),
                ),
            )
        ).all()
        found = []
        for row in listed:
            count = sum(1 for e in events if _holds(row, e))
            if count:
                names = set(KnownValue.model_fields) - {"events"}
                found.append(KnownValue(**{n: getattr(row, n) for n in names}, events=count))
        values = {v.lower() for e in events for v in (e.host, e.src_ip, e.dst_ip) if v}
        assets = set(
            session.scalars(
                select(AssetIdentifierRow.asset_id).where(
                    AssetIdentifierRow.value.in_(values), AssetIdentifierRow.valid_to.is_(None)
                )
            )
        )
        listed_assets = set(
            session.scalars(
                select(VulnerabilityRow.asset_id).where(VulnerabilityRow.asset_id.in_(assets))
            )
        )
        weak = session.scalars(
            select(VulnerabilityRow)
            .where(VulnerabilityRow.asset_id.in_(assets), VulnerabilityRow.status != "fixed")
            .order_by(
                VulnerabilityRow.verified_at.is_(None),
                VulnerabilityRow.cvss.desc().nulls_last(),
                VulnerabilityRow.cve,
            )
            .limit(50)
        ).all()
    return IncidentKnowledge(
        incident_id=incident_id,
        indicators=sorted(found, key=lambda i: (i.purpose, -i.events)),
        weaknesses=[
            KnownWeakness(
                **{n: getattr(w, n) for n in set(KnownWeakness.model_fields) - {"verified"}},
                verified=w.verified_at is not None,
            )
            for w in weak
        ],
        no_information=sorted(assets - listed_assets),
    )


def _holds(row: IndicatorRow, event) -> bool:
    if row.kind == "ip":
        return row.value in (event.src_ip, event.dst_ip)
    if row.kind == "network":
        network = ipaddress.ip_network(row.value)
        return any(
            ip is not None and ipaddress.ip_address(ip) in network
            for ip in (event.src_ip, event.dst_ip)
        )
    if row.kind == "host":
        return event.host is not None and event.host.lower() == row.value
    return event.user == row.value
