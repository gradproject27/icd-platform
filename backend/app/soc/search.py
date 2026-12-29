"""Search over stored events (Hunt), and the quick search of the console.

The query language is small and is translated to bound SQL parameters here, never to SQL text:
`user:root src_ip:10.0.0.0/8 -host:web-01 type:login_failed "sudo su"`. A word without a field is
looked for in the summary and in the source's own fields.
"""

import ipaddress
import re
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import ColumnElement, String, and_, case, cast, func, literal, or_, select, text
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.schemas import DatasetSource
from app.assets.models import AssetIdentifierRow, AssetRow
from app.auth.access import CurrentIdentity, audit_raw_view
from app.auth.permissions import Permission, allowed
from app.contracts import Event
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.detection.models import AlertRow
from app.detection.rules import active_rules
from app.incidents.models import IncidentEventRow, IncidentRow
from app.models import EventRow
from app.soc.common import Count, Hours, invalid, since
from app.soc.models import IndicatorRow, PlaybookRow

router = APIRouter()

MAX_TERMS = 12
SEARCH_SECONDS = 20
QUERY_CANCELED = "57014"  # PostgreSQL's code for a statement that ran into its time limit
MAX_TOTAL = 10_000  # counted up to here; "more than" after that
_TERM = re.compile(r'(-?)(?:([A-Za-z_]+):)?(?:"([^"]*)"|(\S+))')
_COLUMNS = {
    "host": EventRow.host,
    "user": EventRow.user,
    "type": EventRow.event_type,
    "source": EventRow.dataset_id,
}
_ADDRESSES = {
    "src_ip": (EventRow.src_ip,),
    "dst_ip": (EventRow.dst_ip,),
    "ip": (EventRow.src_ip, EventRow.dst_ip),
}


@contextmanager
def _bounded() -> Iterator[Session]:
    """A session whose statements stop after a while: one wide search must not hold the database."""
    with Session(get_engine()) as session:
        session.execute(text(f"SET LOCAL statement_timeout = '{SEARCH_SECONDS}s'"))
        try:
            yield session
        except OperationalError as error:
            if getattr(error.orig, "sqlstate", None) != QUERY_CANCELED:
                raise
            raise invalid(
                f"The search took longer than {SEARCH_SECONDS} seconds. Choose a shorter time "
                "range, or name a field such as host: or src_ip:."
            ) from None


FIELDS = [*_COLUMNS, *_ADDRESSES, "port", "suspicious"]
FACETS = {
    "host": EventRow.host,
    "user": EventRow.user,
    "src_ip": EventRow.src_ip,
    "dst_ip": EventRow.dst_ip,
    "event_type": EventRow.event_type,
    "dataset_id": EventRow.dataset_id,
}


class FoundEvent(_Contract):
    upload_id: Id
    event: Event
    suspicious: bool
    incident_ids: list[Id] = Field(description="Incidents that hold this event.")


class EventSearch(_Contract):
    items: list[FoundEvent]
    total: Count
    capped: bool = Field(description="There are more matches than `total`.")
    limit: Count
    offset: Count


class FacetValue(_Contract):
    value: str
    count: Count


class EventFacets(_Contract):
    total: Count
    capped: bool = Field(description="Counted over the newest events only.")
    fields: dict[str, list[FacetValue]] = Field(description="The most frequent values.")
    first_event_at: UtcDatetime | None
    last_event_at: UtcDatetime | None


def _address(columns: tuple, value: str) -> ColumnElement[bool]:
    try:
        network = ipaddress.ip_network(value, strict=False)
    except ValueError:
        raise invalid(
            f'"{value}" is not an address or a network, for example 10.0.0.0/8.'
        ) from None
    if network.num_addresses == 1:
        return or_(*(column == str(network.network_address) for column in columns))
    inside = cast(literal(str(network)), INET)
    # The column holds canonical addresses that the parser has checked; CASE keeps NULL out.
    return or_(
        *(case((column.is_not(None), cast(column, INET).op("<<=")(inside)), else_=False)
          for column in columns)
    )  # fmt: skip


def _term(field: str | None, value: str) -> ColumnElement[bool]:
    if field is None:
        text = cast(EventRow.data["extra_fields"], String)
        summary = EventRow.data["summary"].astext
        return or_(
            summary.icontains(value, autoescape=True),
            text.icontains(value, autoescape=True),
            EventRow.host == value,
            EventRow.user == value,
        )
    if field in _ADDRESSES:
        return _address(_ADDRESSES[field], value)
    if field == "port":
        if not value.isdigit():
            raise invalid(f'"{value}" is not a port number.')
        return or_(
            EventRow.data["src_port"].astext == value, EventRow.data["dst_port"].astext == value
        )
    if field == "suspicious":
        if value.lower() not in ("yes", "no"):
            raise invalid("suspicious is yes or no.")
        return EventRow.suspicious.is_(value.lower() == "yes")
    column = _COLUMNS[field]
    if "*" in value:
        return column.ilike(
            value.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_").replace("*", "%"),
            escape="\\",
        )
    return func.lower(column) == value.lower()


def conditions(text: str) -> list[ColumnElement[bool]]:
    """The query as conditions that must all hold."""
    found = []
    for minus, field, quoted, bare in _TERM.findall(text):
        value = (quoted or bare).strip()
        name = field.lower() or None
        if name is not None and name not in FIELDS:
            raise invalid(f"Unknown field {field}. Known fields: {', '.join(FIELDS)}.")
        if not value:
            continue
        condition = _term(name, value)
        found.append(~func.coalesce(condition, False) if minus else condition)
    if len(found) > MAX_TERMS:
        raise invalid(f"At most {MAX_TERMS} conditions.")
    return found


def _wanted(
    q: str, dataset_id: DatasetSource | None, hours: int | None,
    start: datetime | None, end: datetime | None,
) -> list[ColumnElement[bool]]:  # fmt: skip
    found = conditions(q)
    if dataset_id is not None:
        found.append(EventRow.dataset_id == dataset_id.value)
    if (first := start or since(hours)) is not None:
        found.append(EventRow.timestamp >= first)
    if end is not None:
        found.append(EventRow.timestamp <= end)
    return found


Q = Annotated[str, Query(max_length=1000, description="See docs/console.md, section Hunt.")]


@router.get("/events/search", response_model=EventSearch)
def search_events(
    who: CurrentIdentity,
    q: Q = "",
    dataset_id: DatasetSource | None = None,
    hours: Hours = None,
    start: datetime | None = None,
    end: datetime | None = None,
    order: Literal["newest", "oldest"] = "newest",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_TOTAL)] = 0,
) -> EventSearch:
    """Newest first. The answer holds raw log text, so every page of it is an audit record."""
    where = _wanted(q, dataset_id, hours, start, end)
    by_time = EventRow.timestamp.desc() if order == "newest" else EventRow.timestamp.asc()
    with _bounded() as session:
        some = select(EventRow.event_id).where(*where).limit(MAX_TOTAL + 1).subquery()
        total = session.scalar(select(func.count()).select_from(some)) or 0
        rows = session.execute(
            select(EventRow.upload_id, EventRow.event_id, EventRow.data, EventRow.suspicious)
            .where(*where)
            .order_by(by_time, EventRow.event_id)
            .limit(limit)
            .offset(offset)
        ).all()
        homes: dict[tuple[str, str], list[str]] = {}
        if rows:
            for upload_id, event_id, incident_id in session.execute(
                select(
                    IncidentEventRow.upload_id,
                    IncidentEventRow.event_id,
                    IncidentEventRow.incident_id,
                ).where(
                    IncidentEventRow.event_id.in_([r.event_id for r in rows]),
                    IncidentEventRow.upload_id.in_({r.upload_id for r in rows}),
                )
            ):
                homes.setdefault((upload_id, event_id), []).append(incident_id)
    if rows:
        audit_raw_view(who, {"search": q[:200] or "all events", "events": len(rows)})
    return EventSearch(
        items=[
            FoundEvent(
                upload_id=row.upload_id,
                event=Event.model_validate(row.data),
                suspicious=row.suspicious,
                incident_ids=sorted(homes.get((row.upload_id, row.event_id), [])),
            )
            for row in rows
        ],
        total=min(total, MAX_TOTAL),
        capped=total > MAX_TOTAL,
        limit=limit,
        offset=offset,
    )


@router.get("/events/facets", response_model=EventFacets)
def event_facets(
    q: Q = "",
    dataset_id: DatasetSource | None = None,
    hours: Hours = None,
    start: datetime | None = None,
    end: datetime | None = None,
    top: Annotated[int, Query(ge=1, le=25)] = 8,
) -> EventFacets:
    """What the matching events have in common. Values only, no log text."""
    where = _wanted(q, dataset_id, hours, start, end)
    newest = (
        select(*(column.label(name) for name, column in FACETS.items()), EventRow.timestamp)
        .where(*where)
        .order_by(EventRow.timestamp.desc())
        .limit(MAX_TOTAL + 1)
    )
    counts: dict[str, Counter[str]] = {name: Counter() for name in FACETS}
    first = last = None
    total = 0
    with _bounded() as session:
        for row in session.execute(newest):
            total += 1
            last = last or row.timestamp
            first = row.timestamp
            for name in FACETS:
                if (value := getattr(row, name)) is not None:
                    counts[name][value] += 1
    return EventFacets(
        total=min(total, MAX_TOTAL),
        capped=total > MAX_TOTAL,
        fields={
            name: [FacetValue(value=v, count=n) for v, n in counter.most_common(top)]
            for name, counter in counts.items()
        },
        first_event_at=first,
        last_event_at=last,
    )


# ---- quick search ----------------------------------------------------------------------------

PER_KIND = 5


class SearchHit(_Contract):
    kind: Literal["incident", "alert", "asset", "rule", "indicator", "playbook"]
    id: NonEmptyStr
    title: NonEmptyStr
    detail: str


class SearchResults(_Contract):
    items: list[SearchHit]


@router.get("/search", response_model=SearchResults)
def quick_search(
    who: CurrentIdentity, q: Annotated[str, Query(min_length=2, max_length=200)]
) -> SearchResults:
    """A few of each kind whose ID or name holds the text, of the kinds that the role may open."""
    wanted = q.strip()
    if len(wanted) < 2:
        raise invalid("Write at least two characters.")
    hits: list[SearchHit] = []

    def like(*columns) -> ColumnElement[bool]:
        return or_(*(column.icontains(wanted, autoescape=True) for column in columns))

    with Session(get_engine()) as session:
        if allowed(who.role, Permission.READ_INCIDENTS):
            about = (
                select(IncidentEventRow.incident_id)
                .join(
                    EventRow,
                    and_(
                        EventRow.upload_id == IncidentEventRow.upload_id,
                        EventRow.event_id == IncidentEventRow.event_id,
                    ),
                )
                .where(
                    EventRow.suspicious,
                    or_(
                        EventRow.host == wanted, EventRow.src_ip == wanted, EventRow.user == wanted
                    ),
                )
            )
            for row in session.scalars(
                select(IncidentRow)
                .where(
                    or_(
                        like(IncidentRow.incident_id, IncidentRow.incident_type),
                        IncidentRow.incident_id.in_(about),
                    )
                )
                .order_by(IncidentRow.last_event_at.desc())
                .limit(PER_KIND)
            ):
                hits.append(
                    SearchHit(
                        kind="incident",
                        id=row.incident_id,
                        title=row.incident_type or row.incident_id,
                        detail=f"{row.incident_id}, risk {row.risk_level or 'not scored'}",
                    )
                )
            entities = [AlertRow.entities[name].astext for name in ("host", "src_ip", "user")]
            for row in session.scalars(
                select(AlertRow)
                .where(like(AlertRow.title, AlertRow.alert_id, *entities))
                .order_by(AlertRow.last_event_at.desc())
                .limit(PER_KIND)
            ):
                detail = ", ".join(str(v) for v in row.entities.values() if v) or row.severity
                hits.append(
                    SearchHit(kind="alert", id=row.alert_id, title=row.title, detail=detail)
                )
            for row in session.scalars(
                select(IndicatorRow)
                .where(like(IndicatorRow.value), IndicatorRow.active)
                .order_by(IndicatorRow.indicator_id)
                .limit(PER_KIND)
            ):
                hits.append(
                    SearchHit(
                        kind="indicator",
                        id=row.value,
                        title=row.value,
                        detail="Honeytoken" if row.purpose == "decoy" else f"From {row.source}",
                    )
                )
        if allowed(who.role, Permission.READ_ASSETS):
            named = select(AssetIdentifierRow.asset_id).where(like(AssetIdentifierRow.value))
            for row in session.scalars(
                select(AssetRow)
                .where(or_(like(AssetRow.asset_id, AssetRow.owner), AssetRow.asset_id.in_(named)))
                .order_by(AssetRow.asset_id)
                .limit(PER_KIND)
            ):
                hits.append(
                    SearchHit(
                        kind="asset",
                        id=row.asset_id,
                        title=row.asset_id,
                        detail=f"Tier {row.criticality_tier}, {row.business_function}",
                    )
                )
        for row in session.scalars(
            select(PlaybookRow)
            .where(like(PlaybookRow.name))
            .order_by(PlaybookRow.name)
            .limit(PER_KIND)
        ):
            hits.append(
                SearchHit(
                    kind="playbook",
                    id=row.playbook_id,
                    title=row.name,
                    detail=f"{len(row.steps)} steps",
                )
            )
    said = wanted.casefold()
    rules = [
        r for r in active_rules().rules
        if said in r.title.casefold() or said in r.id.casefold() or said == r.technique.lower()  # noqa: E501
    ]  # fmt: skip
    hits += [
        SearchHit(kind="rule", id=r.id, title=r.title, detail=r.technique) for r in rules[:PER_KIND]
    ]
    return SearchResults(items=hits)
