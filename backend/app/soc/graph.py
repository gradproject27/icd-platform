"""How incidents hang together: the attack graph and campaigns, both from stored events only.

A campaign is a group of incidents whose suspicious events share a source address or an account.
A shared target host alone does not make one: a busy server would join everything.
"""

from collections import Counter, defaultdict
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.contracts import IncidentStatus, RiskLevel
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.incidents.models import IncidentEventRow, IncidentRow
from app.models import EventRow
from app.response.models import IncidentLifecycleRow
from app.soc.common import FINISHED, Count, Hours, since

router = APIRouter()

MAX_INCIDENTS = 400
COMMON_SHARE = 0.5  # a value in more than half of many incidents says nothing about any of them
COMMON_LEAST = 10
EntityKind = Literal["src_ip", "user", "host", "dst_ip"]


class GraphIncident(_Contract):
    incident_id: Id
    incident_type: str | None
    level: RiskLevel | None
    score: int | None
    status: IncidentStatus
    first_event_at: UtcDatetime
    last_event_at: UtcDatetime


class GraphEntity(_Contract):
    kind: EntityKind
    value: NonEmptyStr
    incidents: Count


class GraphLink(_Contract):
    incident_id: Id
    kind: EntityKind
    value: NonEmptyStr
    events: Count


class AttackGraph(_Contract):
    incidents: list[GraphIncident]
    entities: list[GraphEntity]
    links: list[GraphLink]
    total: Count = Field(description="Incidents in the window; the graph shows the riskiest.")


class Campaign(_Contract):
    """The ID is that of its earliest incident, so it stays while the campaign grows."""

    campaign_id: Id
    incidents: list[GraphIncident] = Field(description="Earliest first.")
    shared: list[GraphEntity] = Field(description="What joins them.")
    targets: list[NonEmptyStr] = Field(description="Hosts in their suspicious events.")
    first_event_at: UtcDatetime
    last_event_at: UtcDatetime


class CampaignList(_Contract):
    items: list[Campaign]
    incidents: Count = Field(description="Incidents that were compared.")
    ignored: list[GraphEntity] = Field(description="Values too common to join anything.")


def _incidents(session: Session, hours: int | None, open_only: bool, limit: int):
    status = func.coalesce(IncidentLifecycleRow.status, IncidentStatus.NEW.value)
    query = select(IncidentRow, status).outerjoin(
        IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
    )
    if open_only:
        query = query.where(status.not_in(FINISHED))
    if (first := since(hours)) is not None:
        query = query.where(IncidentRow.last_event_at >= first)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(
            IncidentRow.risk_score.desc().nulls_last(), IncidentRow.last_event_at.desc()
        ).limit(limit)
    ).all()
    return total, {
        row.incident_id: GraphIncident(
            incident_id=row.incident_id,
            incident_type=row.incident_type,
            level=row.risk_level,
            score=row.risk_score,
            status=state,
            first_event_at=row.first_event_at,
            last_event_at=row.last_event_at,
        )
        for row, state in rows
    }


def _links(session: Session, incident_ids: list[str]) -> list[GraphLink]:
    found: list[GraphLink] = []
    if not incident_ids:
        return found
    for kind in ("src_ip", "user", "host", "dst_ip"):
        column = getattr(EventRow, kind)
        found += [
            GraphLink(incident_id=incident_id, kind=kind, value=value, events=count)
            for incident_id, value, count in session.execute(
                select(IncidentEventRow.incident_id, column, func.count())
                .join(
                    EventRow,
                    (EventRow.upload_id == IncidentEventRow.upload_id)
                    & (EventRow.event_id == IncidentEventRow.event_id),
                )
                .where(
                    IncidentEventRow.incident_id.in_(incident_ids),
                    EventRow.suspicious,
                    column.is_not(None),
                    column != "",
                )
                .group_by(IncidentEventRow.incident_id, column)
            )
        ]
    return found


@router.get("/attack-graph", response_model=AttackGraph)
def attack_graph(
    hours: Hours = None,
    open_only: bool = True,
    limit: Annotated[int, Query(ge=1, le=60)] = 20,
) -> AttackGraph:
    with Session(get_engine()) as session:
        total, incidents = _incidents(session, hours, open_only, limit)
        links = _links(session, list(incidents))
    # The strongest few of each incident; a scan of 5,000 hosts must stay readable.
    shown: list[GraphLink] = []
    per: dict[tuple[str, str], list[GraphLink]] = defaultdict(list)
    degree = Counter((link.kind, link.value) for link in links)
    for link in links:
        per[(link.incident_id, link.kind)].append(link)
    for group in per.values():
        group.sort(key=lambda x: (-degree[(x.kind, x.value)], -x.events, x.value))
        shown += group[:4]
    drawn = Counter((link.kind, link.value) for link in shown)
    return AttackGraph(
        incidents=list(incidents.values()),
        entities=[
            GraphEntity(kind=kind, value=value, incidents=n)
            for (kind, value), n in sorted(drawn.items(), key=lambda i: (-i[1], i[0]))
        ],
        links=shown,
        total=total,
    )


@router.get("/campaigns", response_model=CampaignList)
def campaigns(hours: Hours = None) -> CampaignList:
    with Session(get_engine()) as session:
        _, incidents = _incidents(session, hours, False, MAX_INCIDENTS)
        links = _links(session, list(incidents))
    held: dict[tuple[str, str], set[str]] = defaultdict(set)
    hosts: dict[str, set[str]] = defaultdict(set)
    for link in links:
        if link.kind in ("src_ip", "user"):
            held[(link.kind, link.value)].add(link.incident_id)
        else:
            hosts[link.incident_id].add(link.value)
    limit = max(COMMON_LEAST, int(len(incidents) * COMMON_SHARE))
    common = {key: ids for key, ids in held.items() if len(ids) > limit}
    joins = {key: ids for key, ids in held.items() if len(ids) > 1 and key not in common}

    parent = {i: i for i in incidents}

    def root(item: str) -> str:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for ids in joins.values():
        first, *rest = sorted(ids)
        for other in rest:
            parent[root(other)] = root(first)
    groups: dict[str, list[GraphIncident]] = defaultdict(list)
    for incident_id, incident in incidents.items():
        groups[root(incident_id)].append(incident)

    def entity(key: tuple[str, str], ids: set[str]) -> GraphEntity:
        return GraphEntity(kind=key[0], value=key[1], incidents=len(ids))

    items = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda i: (i.first_event_at, i.incident_id))
        names = {m.incident_id for m in members}
        shared = [entity(key, ids) for key, ids in joins.items() if ids <= names]
        items.append(
            Campaign(
                campaign_id=members[0].incident_id,
                incidents=members,
                shared=sorted(shared, key=lambda e: (-e.incidents, e.kind, e.value))[:20],
                targets=sorted({h for m in members for h in hosts[m.incident_id]})[:20],
                first_event_at=members[0].first_event_at,
                last_event_at=max(m.last_event_at for m in members),
            )
        )
    items.sort(key=lambda c: (-len(c.incidents), c.campaign_id))
    return CampaignList(
        items=items,
        incidents=len(incidents),
        ignored=[entity(key, ids) for key, ids in sorted(common.items())],
    )
