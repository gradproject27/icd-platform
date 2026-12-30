"""Blind ratings: how well ICD's risk levels agree with the judgement of people.

A manager starts a round over stored incidents. ICD's own level is frozen and hidden, and each
rater sees the same masked facts under a number: no incident ID, no score, no reason of ICD, and
nobody else's rating. Figures exist only after the round is closed, with at least three people who
rated everything. ICD never invents a rating and never changes its method from the result.
"""

import hashlib
from collections import defaultdict
from datetime import datetime
from itertools import combinations
from math import sqrt
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assets.store import get_assets
from app.auth.access import CurrentIdentity
from app.contracts import AuditEventType, Incident, Level
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.correlation.nist import LEVELS, load_nist_config, rank
from app.correlation.risk import DEFAULT_RISK_CONFIG_PATH
from app.db import get_engine
from app.evidence.builder import build_package
from app.evidence.store import load_incident_events
from app.incidents.models import IncidentRow
from app.soc.common import Count, Line, Written, change, conflict, invalid, missing
from app.soc.models import RatingItemRow, RatingRoundRow, RatingRow

router = APIRouter()

MIN_RATERS = 3
MIN_ITEMS = 3
MAX_ITEMS = 100
ENOUGH_ITEMS = 30  # below it the figures are shown with a warning
MAX_LINES = 15  # per incident: enough to judge, short enough to read

State = Literal["open", "closed", "cancelled"]


class RatingEvent(_Contract):
    """Suspicious events that say the same, in one line."""

    at: UtcDatetime = Field(description="The first of them.")
    times: int = Field(ge=1)
    source: str | None = Field(description="Masked: the same name is the same address.")
    target: str | None
    accounts: list[NonEmptyStr]
    attack: str | None = Field(description="What the detection rule looks for.")
    found_by: list[NonEmptyStr] = Field(description="The rules that found it.")
    summary: NonEmptyStr


class RatingAsset(_Contract):
    """What people wrote about the asset. ICD's impact and tier are left out on purpose."""

    name: NonEmptyStr = Field(description="Masked, as in the events.")
    registered: bool
    business_function: str | None = None
    environment: str | None = None
    service: str | None = None
    data_class: str | None = None
    wrong_data_damage: Level | None = Field(
        default=None, description="By the business owner: the damage that wrong data would do."
    )
    max_downtime_minutes: int | None = None
    open_weaknesses: list[NonEmptyStr] = Field(
        default_factory=list, description="Verified, and used by this attack."
    )


class RatingFacts(_Contract):
    first_event_at: UtcDatetime
    last_event_at: UtcDatetime
    suspicious_events: Count
    events: list[RatingEvent]
    assets: list[RatingAsset]


class RatingItem(_Contract):
    number: int
    facts: RatingFacts
    mine: Level | None
    note: str | None


class RatingRound(_Contract):
    round_id: int
    title: NonEmptyStr
    method: NonEmptyStr = Field(description="The risk method whose levels are compared.")
    state: State
    items: Count
    started_by: NonEmptyStr
    started_at: UtcDatetime
    ended_at: UtcDatetime | None
    finished_raters: Count = Field(description="People who rated every item.")
    other_raters: Count = Field(description="People who have started but not finished.")
    rated_by_me: Count
    may_rate: bool = Field(description="False for the one who started it and saw the levels.")


class RoundList(_Contract):
    items: list[RatingRound]
    min_raters: Count
    min_items: Count
    max_items: Count
    enough_items: Count


class RatingSheet(_Contract):
    round: RatingRound
    items: list[RatingItem]


class RoundInput(_Contract):
    title: Line
    count: int = Field(
        default=ENOUGH_ITEMS, ge=MIN_ITEMS, le=MAX_ITEMS,
        description="How many incidents ICD picks: the same number of each level where possible, "
        "the newest first. Ignored when incident_ids are given.",
    )  # fmt: skip
    incident_ids: Annotated[list[Id], Field(max_length=MAX_ITEMS)] = []


class RatingInput(_Contract):
    level: Level
    note: Written | None = None


class RoundEnd(_Contract):
    action: Literal["close", "cancel"]


class RatingResult(_Contract):
    number: int
    incident_id: Id
    icd: Level
    people: Level = Field(description="Median of the raters; of two middle ones the higher.")
    votes: dict[Level, Count]
    steps: int = Field(description="ICD minus people, in levels; negative: ICD is lower.")


class RatingShare(_Contract):
    count: Count
    share: float = Field(ge=0, le=1)
    low: float = Field(ge=0, le=1, description="Lower end of the 95 % Wilson interval.")
    high: float = Field(ge=0, le=1)


class RatingResults(_Contract):
    """Agreement with people, not proof of the true risk."""

    round: RatingRound
    raters: Count
    exact: RatingShare = Field(description="ICD gives the same of the five levels.")
    within_one: RatingShare = Field(description="At most one level apart.")
    kappa: float | None = Field(
        description="Quadratic weighted kappa of ICD and the median: 1 is full agreement, 0 is "
        "chance. null when all levels are the same."
    )
    people_exact: float = Field(ge=0, le=1, description="Mean of all pairs of raters.")
    people_kappa: float | None = Field(description="Mean of all pairs that have one.")
    icd_lower: Count = Field(description="ICD is lower than people: the dangerous side.")
    icd_higher: Count
    enough_items: bool
    items: list[RatingResult] = Field(description="Largest difference first, ICD lower first.")


# ---- the figures -------------------------------------------------------------------------------


def weighted_kappa(one: list[int], other: list[int]) -> float | None:
    """Cohen's kappa with quadratic weights over the five levels."""
    n = len(one)
    seen = sum((a - b) ** 2 for a, b in zip(one, other, strict=True)) / n
    chance = sum((a - b) ** 2 for a in one for b in other) / n**2
    return None if chance == 0 else 1 - seen / chance


def median_level(ranks: list[int]) -> int:
    return sorted(ranks)[len(ranks) // 2]


def share_of(count: int, n: int) -> RatingShare:
    z = 1.959964
    p, z2 = count / n, z * z
    middle = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    low, high = max(0.0, middle - half), min(1.0, middle + half)
    return RatingShare(count=count, share=p, low=low, high=high)


# ---- reading -----------------------------------------------------------------------------------


def _rounds(session: Session, who: str, only: int | None = None) -> list[RatingRound]:
    query = select(RatingRoundRow).order_by(RatingRoundRow.round_id.desc())
    if only is not None:
        query = query.where(RatingRoundRow.round_id == only)
    sizes = dict(
        session.execute(
            select(RatingItemRow.round_id, func.count()).group_by(RatingItemRow.round_id)
        ).all()
    )
    given: dict[int, dict[str, int]] = defaultdict(dict)
    for round_id, rater, count in session.execute(
        select(RatingRow.round_id, RatingRow.rater, func.count()).group_by(
            RatingRow.round_id, RatingRow.rater
        )
    ):
        given[round_id][rater] = count
    found = []
    for row in session.scalars(query):
        size, counts = sizes[row.round_id], given[row.round_id]
        done = sum(c == size for c in counts.values())
        found.append(
            RatingRound(
                round_id=row.round_id,
                title=row.title,
                method=row.method,
                state=row.state,
                items=size,
                started_by=row.started_by,
                started_at=row.started_at,
                ended_at=row.ended_at,
                finished_raters=done,
                other_raters=len(counts) - done,
                rated_by_me=counts.get(who, 0),
                may_rate=row.state == "open" and row.started_by != who,
            )
        )
    return found


def _round(session: Session, who: str, round_id: int) -> RatingRound:
    found = _rounds(session, who, round_id)
    if not found:
        raise missing("rating round", round_id)
    return found[0]


@router.get("/rating-rounds", response_model=RoundList)
def rounds(who: CurrentIdentity) -> RoundList:
    with Session(get_engine()) as session:
        return RoundList(
            items=_rounds(session, who.user),
            min_raters=MIN_RATERS,
            min_items=MIN_ITEMS,
            max_items=MAX_ITEMS,
            enough_items=ENOUGH_ITEMS,
        )


@router.get("/rating-rounds/{round_id}", response_model=RatingSheet)
def sheet(round_id: int, who: CurrentIdentity) -> RatingSheet:
    """The facts and the reader's own ratings, nobody else's."""
    with Session(get_engine()) as session:
        mine = {
            r.number: r
            for r in session.scalars(
                select(RatingRow).where(RatingRow.round_id == round_id, RatingRow.rater == who.user)
            )
        }
        return RatingSheet(
            round=_round(session, who.user, round_id),
            items=[
                RatingItem(
                    number=item.number,
                    facts=RatingFacts.model_validate(item.facts),
                    mine=mine[item.number].level if item.number in mine else None,
                    note=mine[item.number].note if item.number in mine else None,
                )
                for item in session.scalars(
                    select(RatingItemRow)
                    .where(RatingItemRow.round_id == round_id)
                    .order_by(RatingItemRow.number)
                )
            ],
        )


@router.get("/rating-rounds/{round_id}/results", response_model=RatingResults)
def results(round_id: int, who: CurrentIdentity) -> RatingResults:
    with Session(get_engine()) as session:
        found = _round(session, who.user, round_id)
        if found.state != "closed":
            raise conflict("The results are shown after the round is closed.")
        items = session.scalars(
            select(RatingItemRow)
            .where(RatingItemRow.round_id == round_id)
            .order_by(RatingItemRow.number)
        ).all()
        given: dict[str, dict[int, int]] = defaultdict(dict)
        for row in session.scalars(select(RatingRow).where(RatingRow.round_id == round_id)):
            given[row.rater][row.number] = rank(Level(row.level))
    n = len(items)
    # Only people who rated everything count, so all pairs are over the same incidents.
    people = [[g[i.number] for i in items] for g in given.values() if len(g) == n]
    icd = [rank(Level(i.icd_level)) for i in items]
    middle = [median_level(list(votes)) for votes in zip(*people, strict=True)]
    steps = [a - b for a, b in zip(icd, middle, strict=True)]
    pairs = list(combinations(people, 2))
    kappas = [k for a, b in pairs if (k := weighted_kappa(a, b)) is not None]
    same = [sum(x == y for x, y in zip(a, b, strict=True)) / n for a, b in pairs]
    return RatingResults(
        round=found,
        raters=len(people),
        exact=share_of(sum(s == 0 for s in steps), n),
        within_one=share_of(sum(abs(s) <= 1 for s in steps), n),
        kappa=weighted_kappa(icd, middle),
        people_exact=sum(same) / len(same),
        people_kappa=sum(kappas) / len(kappas) if kappas else None,
        icd_lower=sum(s < 0 for s in steps),
        icd_higher=sum(s > 0 for s in steps),
        enough_items=n >= ENOUGH_ITEMS,
        items=sorted(
            (
                RatingResult(
                    number=item.number,
                    incident_id=item.incident_id,
                    icd=item.icd_level,
                    people=LEVELS[middle[at]],
                    votes={lv: sum(p[at] == rank(lv) for p in people) for lv in LEVELS},
                    steps=steps[at],
                )
                for at, item in enumerate(items)
            ),
            key=lambda r: (-abs(r.steps), r.steps, r.number),
        ),
    )


# ---- a round -----------------------------------------------------------------------------------


def _level(incident: Incident) -> Level | None:
    return incident.risk.nist.assets[0].risk if incident.risk and incident.risk.nist else None


def _choose(session: Session, method: str, count: int) -> list[str]:
    """One incident of each level in turn, newest first, so rare levels are not left out."""
    waiting: dict[Level, list[str]] = defaultdict(list)
    for incident_id, data in session.execute(
        select(IncidentRow.incident_id, IncidentRow.data).order_by(
            IncidentRow.created_at.desc(), IncidentRow.incident_id
        )
    ):
        incident = Incident.model_validate(data)
        level = _level(incident)
        if level is not None and incident.risk.config_version == method:
            waiting[level].append(incident_id)
    chosen: list[str] = []
    while len(chosen) < count and any(waiting.values()):
        for level in LEVELS:
            if waiting[level] and len(chosen) < count:
                chosen.append(waiting[level].pop(0))
    return chosen


def _facts(session: Session, incident_id: str, now: datetime) -> tuple[Level, RatingFacts]:
    incident, events = load_incident_events(get_engine(), incident_id)
    package, masked = build_package(incident, events, now)
    tokens = masked.masking_map.tokens
    names = {value: token for token, (_, value) in tokens.items()}
    rated = incident.risk.nist.assets
    known = {a.asset_id: a for a in get_assets(session, [r.asset_id for r in rated if r.asset_id])}
    assets = []
    for number, one in enumerate(sorted(rated, key=lambda a: names.get(a.asset, "~")), start=1):
        name = names.get(one.asset) or f"target-{number:02d}"
        asset = known.get(one.asset_id)
        if asset is None:
            assets.append(RatingAsset(name=name, registered=False))
            continue
        profile = asset.profile
        assets.append(
            RatingAsset(
                name=name,
                registered=True,
                business_function=asset.business_function,
                environment=asset.environment,
                open_weaknesses=one.weaknesses,
                **(
                    {
                        "service": profile.service,
                        "data_class": profile.data_class,
                        "wrong_data_damage": profile.integrity,
                        "max_downtime_minutes": profile.max_downtime_minutes,
                    }
                    if profile
                    else {}
                ),
            )
        )
    # Events that say the same are one line, so ten failed requests do not hide the one that worked.
    lines: dict[tuple, list] = defaultdict(list)
    for e in package.events:
        if e.role == "flagged":
            key = (e.src_ip, e.host or e.dst_ip, e.attack_type, e.summary, tuple(e.detected_by))
            lines[key].append(e)
    deciding = {a.event_id for a in rated}
    shown = sorted(
        lines.values(),
        key=lambda same: (all(e.event_id not in deciding for e in same), same[0].timestamp),
    )[:MAX_LINES]
    shown.sort(key=lambda same: (same[0].timestamp, same[0].event_id))
    return rated[0].risk, RatingFacts(
        first_event_at=incident.first_event_at,
        last_event_at=incident.last_event_at,
        suspicious_events=package.incident.flagged_event_count,
        events=[
            RatingEvent(
                at=same[0].timestamp,
                times=len(same),
                source=same[0].src_ip,
                target=same[0].host or same[0].dst_ip,
                accounts=sorted({e.user for e in same if e.user}),
                attack=same[0].attack_type,
                found_by=same[0].detected_by,
                summary=same[0].summary,
            )
            for same in shown
        ],
        assets=assets,
    )


@router.post("/rating-rounds", status_code=201, response_model=RoundList)
def start_round(body: RoundInput, who: CurrentIdentity) -> RoundList:
    method = load_nist_config(DEFAULT_RISK_CONFIG_PATH).config_version

    def work(session: Session, now: datetime):
        chosen = list(dict.fromkeys(body.incident_ids)) or _choose(session, method, body.count)
        if len(chosen) < MIN_ITEMS:
            raise invalid(f"A round needs at least {MIN_ITEMS} incidents rated with {method}.")
        for incident_id in chosen:
            data = session.scalar(
                select(IncidentRow.data).where(IncidentRow.incident_id == incident_id)
            )
            if data is None:
                raise missing("incident", incident_id)
            incident = Incident.model_validate(data)
            if _level(incident) is None or incident.risk.config_version != method:
                raise conflict(f"{incident_id} was not rated with {method}. Rate it again first.")
        row = RatingRoundRow(
            title=body.title, method=method, state="open", started_by=who.user, started_at=now
        )
        session.add(row)
        session.flush()
        # An order that says nothing about the level.
        chosen.sort(key=lambda i: hashlib.sha256(f"{row.round_id}:{i}".encode()).digest())
        for number, incident_id in enumerate(chosen, start=1):
            level, facts = _facts(session, incident_id, now)
            session.add(
                RatingItemRow(
                    round_id=row.round_id,
                    number=number,
                    incident_id=incident_id,
                    icd_level=level.value,
                    facts=facts.model_dump(mode="json"),
                )
            )
        return None, {"round_id": row.round_id, "title": body.title, "method": method,
                      "incidents": len(chosen)}  # fmt: skip

    change(who, AuditEventType.RATING_ROUND_STARTED, work)
    return rounds(who)


def _open(session: Session, round_id: int) -> RatingRoundRow:
    row = session.get(RatingRoundRow, round_id, with_for_update=True)
    if row is None:
        raise missing("rating round", round_id)
    if row.state != "open":
        raise conflict("This round has ended.")
    return row


@router.put("/rating-rounds/{round_id}/ratings/{number}", response_model=RatingSheet)
def rate_item(round_id: int, number: int, body: RatingInput, who: CurrentIdentity) -> RatingSheet:
    """A rating can be changed until the round ends."""

    def work(session: Session, now: datetime):
        row = _open(session, round_id)
        if row.started_by == who.user:
            raise conflict("You started this round and could see ICD's levels, so you cannot rate.")
        if session.get(RatingItemRow, (round_id, number)) is None:
            raise missing("item", number)
        old = session.get(RatingRow, (round_id, number, who.user))
        if old and (old.level, old.note) == (body.level.value, body.note):
            return None, None
        one = old or RatingRow(round_id=round_id, number=number, rater=who.user)
        one.level, one.note, one.rated_at = body.level.value, body.note, now
        session.add(one)
        # The level itself stays out of the trail, which others can read during the round.
        return None, {"round_id": round_id, "item": number, "changed": old is not None}

    change(who, AuditEventType.RATING_GIVEN, work)
    return sheet(round_id, who)


@router.post("/rating-rounds/{round_id}/end", response_model=RoundList)
def end_round(round_id: int, body: RoundEnd, who: CurrentIdentity) -> RoundList:
    def work(session: Session, now: datetime):
        row = _open(session, round_id)
        done = _round(session, who.user, round_id).finished_raters
        if body.action == "close" and done < MIN_RATERS:
            raise conflict(
                f"{done} of at least {MIN_RATERS} people have rated every incident. Wait for "
                "them, or cancel the round."
            )
        row.state = "closed" if body.action == "close" else "cancelled"
        row.ended_at, row.ended_by = now, who.user
        return None, {"round_id": round_id, "state": row.state, "raters": done}

    change(who, AuditEventType.RATING_ROUND_ENDED, work)
    return rounds(who)
