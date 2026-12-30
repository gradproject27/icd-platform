"""The risk register: risks from incidents and weaknesses, and what was decided about each.

Four treatments (M11-01): mitigate, transfer, avoid, accept. An acceptance waits until a second
person who is a Risk Owner signs it with a written reason and an end date (M11-03, NR-14). It ends
by itself after that day, when the risk is higher than the one that was signed, or when another
treatment is chosen. A treatment never changes a risk: only a repair or a new rating does.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Query
from pydantic import Field, model_validator
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.assets.store import get_assets
from app.audit.log import Details, append_audit, lock_audit
from app.auth.access import CurrentIdentity
from app.auth.service import Identity
from app.contracts import AuditEventType, Incident, Level
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.correlation.nist import load_nist_config, rank, text_of
from app.correlation.risk import DEFAULT_RISK_CONFIG_PATH
from app.db import get_engine
from app.incidents.models import IncidentRow
from app.incidents.projection import RiskAfterResponse, risk_after_response
from app.jobs.queue import utcnow
from app.soc.common import Count, Short, Written, change, conflict, invalid, missing
from app.soc.models import RiskRow, RiskTreatmentRow, VulnerabilityRow

router = APIRouter()

MAX_ACCEPTED_DAYS = 365  # an acceptance is looked at again within a year
Choice = Literal["mitigate", "transfer", "avoid", "accept"]
State = Literal["open", "pending", "treated", "accepted", "closed"]
STATES: tuple[State, ...] = ("pending", "open", "treated", "accepted", "closed")


class Treatment(_Contract):
    treatment_id: int
    choice: Choice
    plan: NonEmptyStr = Field(description="What will be done, or why the risk can be accepted.")
    party: str | None = Field(description="Who takes a transferred risk, such as an insurer.")
    until: date = Field(description="Done by this day; for accept, the last day it holds.")
    state: Literal["pending", "active", "refused", "ended"] = Field(
        description="Only accept starts as pending: it counts after a second person has signed."
    )
    proposed_by: NonEmptyStr
    proposed_at: UtcDatetime
    signed_by: str | None = Field(description="The second person, who signed or refused.")
    signed_at: UtcDatetime | None
    sign_reason: str | None
    accepted_level: Level | None = Field(description="The risk that was signed.")
    ended_at: UtcDatetime | None
    end_reason: str | None


class Risk(_Contract):
    risk_id: int
    source: Literal["incident", "weakness"]
    incident_id: Id | None
    vulnerability_id: int | None
    asset_id: str | None
    title: NonEmptyStr
    description: NonEmptyStr
    owner: str | None = Field(description="Business owner of the risk; null = nobody is named.")
    level: Level = Field(description="As it is now, before any response or treatment.")
    level_reason: NonEmptyStr
    after_response: RiskAfterResponse | None = Field(description="For an incident only.")
    state: State = Field(description="open: no treatment yet. pending: waits for a signature.")
    overdue: bool = Field(description="The day of the treatment has passed.")
    treatments: list[Treatment] = Field(description="Newest first.")
    created_by: NonEmptyStr
    created_at: UtcDatetime
    closed_by: str | None
    closed_at: UtcDatetime | None
    close_reason: str | None


class RiskRegister(_Contract):
    items: list[Risk] = Field(description="Highest risk first.")
    total: Count
    by_state: dict[State, Count] = Field(description="Before the filter by state.")
    max_accepted_days: Count
    limit: Count
    offset: Count


class RiskInput(_Contract):
    """An incident, or a weakness with the likelihood that a person gives it."""

    incident_id: Id | None = None
    vulnerability_id: int | None = None
    likelihood: Level | None = Field(
        default=None,
        description="For a weakness: how likely an attack uses it and does harm. The impact comes "
        "from the asset register, and Table I-2 gives the risk.",
    )
    description: Written = Field(description="What could happen; for a weakness, why so likely.")
    owner: Short | None = Field(default=None, description="Default: the owner of the asset.")

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.incident_id is None) == (self.vulnerability_id is None):
            raise ValueError("name an incident or a weakness, not both")
        if (self.vulnerability_id is None) != (self.likelihood is None):
            raise ValueError("a weakness needs a likelihood, and an incident has its own")
        return self


class TreatmentInput(_Contract):
    choice: Choice
    plan: Written
    until: date = Field(description="Done by this day; for accept, the last day it would hold.")
    party: Short | None = Field(default=None, description="Needed to transfer, and only then.")

    @model_validator(mode="after")
    def _party(self) -> Self:
        if (self.choice == "transfer") != (self.party is not None):
            raise ValueError("a transferred risk needs the one who takes it, and only that does")
        return self


class AcceptanceDecision(_Contract):
    """The signature of the second person, on exactly what that person has read."""

    treatment_id: int
    level: Level = Field(description="The risk as the person saw it; refused when it changed.")
    accept: bool
    reason: Written
    until: date | None = Field(default=None, description="Needed to accept: the last day.")


class RiskClosure(_Contract):
    treatment_id: int = Field(description="The finished treatment.")
    reason: Written = Field(description="How it was checked that the risk is gone or handled.")


def _shape(row: RiskTreatmentRow) -> Treatment:
    return Treatment(**{name: getattr(row, name) for name in Treatment.model_fields})


def _risks(session: Session, rows: Sequence[RiskRow], today: date) -> list[Risk]:
    """The entries with their level of this moment."""
    table = load_nist_config(DEFAULT_RISK_CONFIG_PATH)
    incidents = {
        i: Incident.model_validate(data)
        for i, data in session.execute(
            select(IncidentRow.incident_id, IncidentRow.data).where(
                IncidentRow.incident_id.in_([r.incident_id for r in rows if r.incident_id])
            )
        )
    }
    after = risk_after_response(session, list(incidents.values()))
    wanted = [r.vulnerability_id for r in rows if r.vulnerability_id is not None]
    weaknesses = {
        v.vulnerability_id: v
        for v in session.scalars(
            select(VulnerabilityRow).where(VulnerabilityRow.vulnerability_id.in_(wanted))
        )
    }
    asset_ids = sorted({v.asset_id for v in weaknesses.values()})
    assets = {a.asset_id: a for a in get_assets(session, asset_ids)}
    treatments = defaultdict(list)
    for t in session.scalars(
        select(RiskTreatmentRow)
        .where(RiskTreatmentRow.risk_id.in_([r.risk_id for r in rows]))
        .order_by(RiskTreatmentRow.treatment_id.desc())
    ):
        treatments[t.risk_id].append(t)

    found = []
    for row in rows:
        if row.incident_id is not None:
            incident = incidents[row.incident_id]
            top = incident.risk.nist.assets[0] if incident.risk.nist else None
            asset_id = (top.asset_id or top.asset) if top else None
            level = top.risk if top else Level(
                "moderate" if incident.risk.level == "medium" else incident.risk.level.value
            )  # fmt: skip
            why = f"Rated by ICD from the evidence, score {incident.risk.score}"
            title = incident.incident_type or incident.incident_id
        else:
            weakness = weaknesses[row.vulnerability_id]
            asset_id = weakness.asset_id
            asset = assets[asset_id]
            sure = asset.confirmation is not None and asset.profile is not None
            impact = asset.confirmation.rating.impact if sure else table.assumed_impact
            level = table.risk[Level(row.likelihood)][rank(impact)]
            why = (
                f"Likelihood {text_of(Level(row.likelihood))} by {row.created_by}, impact "
                f"{text_of(impact)} {'confirmed by the Risk Owner' if sure else 'assumed'}"
            )
            title = f"{weakness.cve}: {weakness.title}"
        mine = treatments[row.risk_id]
        active = next((t for t in mine if t.state == "active"), None)
        if row.closed_at is not None:
            state = "closed"
        elif any(t.state == "pending" for t in mine):
            state = "pending"
        elif active is None:
            state = "open"
        else:
            state = "accepted" if active.choice == "accept" else "treated"
        found.append(
            Risk(
                **{
                    name: getattr(row, name)
                    for name in (
                        "risk_id", "incident_id", "vulnerability_id", "description", "owner",
                        "created_by", "created_at", "closed_by", "closed_at", "close_reason",
                    )
                },
                source="incident" if row.incident_id is not None else "weakness",
                asset_id=asset_id,
                title=title,
                level=level,
                level_reason=why,
                after_response=after.get(row.incident_id),
                state=state,
                overdue=row.closed_at is None and active is not None and active.until < today,
                treatments=[_shape(t) for t in mine],
            )
        )  # fmt: skip
    return found


def risks_of(session: Session, today: date) -> list[Risk]:
    """The whole register, newest first, for the governance pages."""
    rows = session.scalars(select(RiskRow).order_by(RiskRow.risk_id.desc())).all()
    return _risks(session, rows, today)


def _one(session: Session, risk_id: int, today: date) -> tuple[RiskRow, Risk]:
    row = session.get(RiskRow, risk_id)
    if row is None:
        raise missing("risk", risk_id)
    return row, _risks(session, [row], today)[0]


def _open_one(session: Session, risk_id: int, today: date) -> tuple[RiskRow, Risk]:
    row, risk = _one(session, risk_id, today)
    if row.closed_at is not None:
        raise conflict("This risk is closed. Record it again if it came back.")
    return row, risk


def _details(risk: Risk, **more) -> Details:
    source = {"vulnerability_id": risk.vulnerability_id} if risk.source == "weakness" else {}
    return {"risk_id": risk.risk_id, "asset_id": risk.asset_id, "level": risk.level.value,
            **source, **more}  # fmt: skip


def _saved(risk_id: int) -> Risk:
    with Session(get_engine()) as session:
        return _one(session, risk_id, utcnow().date())[1]


@router.get("/risk-register", response_model=RiskRegister)
def risk_register(
    state: State | None = None,
    incident_id: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RiskRegister:
    """Without a state: everything that is not closed. For one incident: its closed ones too."""
    query = select(RiskRow).order_by(RiskRow.risk_id.desc())
    if incident_id is not None:
        query = query.where(RiskRow.incident_id == incident_id)
    with Session(get_engine()) as session:
        # The level is not stored, so every entry is read to sort them. A register is short.
        found = _risks(session, session.scalars(query).all(), utcnow().date())
    counts = {name: sum(r.state == name for r in found) for name in STATES}
    if state is not None:
        found = [r for r in found if r.state == state]
    elif incident_id is None:
        found = [r for r in found if r.state != "closed"]
    found.sort(key=lambda r: rank(r.level), reverse=True)  # stable: the newest first
    return RiskRegister(
        items=found[offset : offset + limit],
        total=len(found),
        by_state=counts,
        max_accepted_days=MAX_ACCEPTED_DAYS,
        limit=limit,
        offset=offset,
    )


@router.post("/risk-register", status_code=201, response_model=Risk)
def register_risk(body: RiskInput, who: CurrentIdentity) -> Risk:
    def work(session: Session, now: datetime):
        owner = body.owner
        if body.incident_id is not None:
            if session.scalar(
                select(IncidentRow.incident_id).where(IncidentRow.incident_id == body.incident_id)
            ) is None:  # fmt: skip
                raise missing("incident", body.incident_id)
            same = RiskRow.incident_id == body.incident_id
        else:
            weakness = session.get(VulnerabilityRow, body.vulnerability_id)
            if weakness is None:
                raise missing("vulnerability", body.vulnerability_id)
            if weakness.status == "fixed":
                raise conflict("This weakness is repaired, so it is no risk any more.")
            same = RiskRow.vulnerability_id == body.vulnerability_id
        if known := session.scalar(
            select(RiskRow.risk_id).where(same, RiskRow.closed_at.is_(None))
        ):
            raise conflict(f"It is on the register already, as R-{known}.")
        row = RiskRow(
            **body.model_dump(mode="json", exclude={"owner"}),
            owner=owner,
            created_by=who.user,
            created_at=now,
        )
        session.add(row)
        session.flush()
        risk = _risks(session, [row], now.date())[0]
        if owner is None and risk.asset_id is not None:
            row.owner = next((a.owner for a in get_assets(session, [risk.asset_id])), None)
        return row.risk_id, _details(risk, description=body.description, owner=row.owner)

    risk_id = change(who, AuditEventType.RISK_REGISTERED, work, incident_id=body.incident_id)
    return _saved(risk_id)


def _check_day(until: date, choice: str, today: date) -> None:
    if until < today:
        raise invalid("The day is in the past.")
    if choice == "accept" and until > today + timedelta(days=MAX_ACCEPTED_DAYS):
        raise invalid(f"A risk is accepted for at most {MAX_ACCEPTED_DAYS} days.")


def _treatment(session: Session, risk_id: int, state: str) -> RiskTreatmentRow | None:
    return session.scalar(
        select(RiskTreatmentRow).where(
            RiskTreatmentRow.risk_id == risk_id, RiskTreatmentRow.state == state
        )
    )


def _end(session: Session, row: RiskRow, treatment: RiskTreatmentRow, why: str, now, by: str):
    """End a treatment. A weakness whose acceptance ends is open again."""
    accepted = treatment.state == "active" and treatment.choice == "accept"
    treatment.state, treatment.ended_at, treatment.end_reason = "ended", now, why
    if accepted and row.vulnerability_id is not None:
        weakness = session.get(VulnerabilityRow, row.vulnerability_id)
        if weakness.status == "accepted":
            weakness.status, weakness.note = "open", f"No longer accepted: {why}"
            weakness.updated_by, weakness.updated_at = by, now
    session.flush()  # before the next one is active


@router.post("/risk-register/{risk_id}/treatments", status_code=201, response_model=Risk)
def choose_treatment(risk_id: int, body: TreatmentInput, who: CurrentIdentity) -> Risk:
    """Mitigate, transfer and avoid count at once. Accept waits for the second person, and what was
    decided before stays in force until then."""
    incident_id = _saved(risk_id).incident_id

    def work(session: Session, now: datetime):
        row, risk = _open_one(session, risk_id, now.date())
        _check_day(body.until, body.choice, now.date())
        accept = body.choice == "accept"
        for state in ("pending",) if accept else ("pending", "active"):
            if old := _treatment(session, risk_id, state):
                _end(session, row, old, f"Replaced by {who.user}: {body.choice}", now, who.user)
        session.add(
            RiskTreatmentRow(
                risk_id=risk_id,
                **body.model_dump(),
                state="pending" if accept else "active",
                proposed_by=who.user,
                proposed_at=now,
            )
        )
        return None, _details(
            risk, choice=body.choice, plan=body.plan, party=body.party,
            until=body.until.isoformat(), state="pending" if accept else "active",
        )  # fmt: skip

    change(who, AuditEventType.RISK_TREATMENT_CHOSEN, work, incident_id=incident_id)
    return _saved(risk_id)


@router.post("/risk-register/{risk_id}/acceptance", response_model=Risk)
def decide_acceptance(risk_id: int, body: AcceptanceDecision, who: CurrentIdentity) -> Risk:
    """The second signature. The person who proposed it can neither sign nor refuse it."""
    incident_id = _saved(risk_id).incident_id

    def work(session: Session, now: datetime):
        row, risk = _open_one(session, risk_id, now.date())
        waiting = _treatment(session, risk_id, "pending")
        if waiting is None or waiting.treatment_id != body.treatment_id:
            raise conflict("This proposal does not wait for a signature any more.")
        if waiting.proposed_by == who.user:
            raise conflict("You proposed this, so another Risk Owner must sign it.")
        if risk.level != body.level:
            raise conflict(f"The risk is {text_of(risk.level)} now. Read it again before you sign.")
        # The signature first: the database refuses an acceptance in force without one.
        signature = {"signed_by": who.user, "signed_at": now, "sign_reason": body.reason}
        if body.accept:
            if body.until is None:
                raise invalid("Give the last day of the acceptance.")
            _check_day(body.until, "accept", now.date())
            if old := _treatment(session, risk_id, "active"):
                _end(session, row, old, f"Replaced by {who.user}: accept", now, who.user)
            signature |= {"until": body.until, "accepted_level": risk.level.value}
            if row.vulnerability_id is not None:
                weakness = session.get(VulnerabilityRow, row.vulnerability_id)
                weakness.status = "accepted"
                weakness.note = f"Accepted until {body.until}: {body.reason}"
                weakness.updated_by, weakness.updated_at = who.user, now
        for name, value in signature.items():
            setattr(waiting, name, value)
        session.flush()
        waiting.state = "active" if body.accept else "refused"
        return None, _details(
            risk, accepted=body.accept, proposed_by=waiting.proposed_by, reason=body.reason,
            until=body.until.isoformat() if body.accept else None,
        )  # fmt: skip

    change(who, AuditEventType.RISK_ACCEPTANCE_DECIDED, work, incident_id=incident_id)
    return _saved(risk_id)


@router.post("/risk-register/{risk_id}/closure", response_model=Risk)
def close_risk(risk_id: int, body: RiskClosure, who: CurrentIdentity) -> Risk:
    """A risk leaves the register when its treatment is finished, and a second person says so.
    An accepted risk is still there, so it stays until its last day."""
    incident_id = _saved(risk_id).incident_id

    def work(session: Session, now: datetime):
        row, risk = _open_one(session, risk_id, now.date())
        done = _treatment(session, risk_id, "active")
        if done is None or done.treatment_id != body.treatment_id:
            raise conflict("Only a risk whose treatment is in force can be closed.")
        if done.choice == "accept":
            raise conflict("An accepted risk is still there, so it stays on the register.")
        if done.proposed_by == who.user:
            raise conflict("You chose this treatment, so another Risk Owner must close the risk.")
        _close(session, row, body.reason, now, who.user)
        return None, _details(risk, choice=done.choice, reason=body.reason)

    change(who, AuditEventType.RISK_CLOSED, work, incident_id=incident_id)
    return _saved(risk_id)


def _close(session: Session, row: RiskRow, why: str, now: datetime, by: str) -> None:
    for state in ("pending", "active"):
        if treatment := _treatment(session, row.risk_id, state):
            _end(session, row, treatment, "The risk was closed", now, by)
    row.closed_by, row.closed_at, row.close_reason = by, now, why


# ---- what follows from other changes -----------------------------------------------------------


def weakness_changed(session: Session, weakness: VulnerabilityRow, now: datetime, who: Identity):
    """A person repaired a weakness, or opened an accepted one again. The caller holds the audit
    lock and has set the new state."""
    row = session.scalar(
        select(RiskRow).where(
            RiskRow.vulnerability_id == weakness.vulnerability_id, RiskRow.closed_at.is_(None)
        )
    )
    if row is None:
        return
    details = {"risk_id": row.risk_id, "asset_id": weakness.asset_id,
               "vulnerability_id": weakness.vulnerability_id}  # fmt: skip
    if weakness.status == "fixed":
        why = f"The weakness was repaired on {weakness.fixed_on}."
        _close(session, row, why, now, who.user)
        event = AuditEventType.RISK_CLOSED
    else:
        active = _treatment(session, row.risk_id, "active")
        if active is None or active.choice != "accept":
            return
        why = f"{who.user} opened the weakness again"
        _end(session, row, active, why, now, who.user)
        event = AuditEventType.RISK_ACCEPTANCE_ENDED
    append_audit(session, now, event, details | {"reason": why}, actor=who.user, role=who.role)


def end_acceptances(engine: Engine, now: datetime) -> list[int]:
    """End each acceptance whose last day has passed, or whose risk is now higher than the one that
    was signed. The worker calls it every minute; a second call finds nothing left."""
    today = now.date()
    signed = (
        select(RiskRow, RiskTreatmentRow)
        .join(RiskTreatmentRow, RiskTreatmentRow.risk_id == RiskRow.risk_id)
        .where(RiskTreatmentRow.state == "active", RiskTreatmentRow.choice == "accept")
        .order_by(RiskRow.risk_id)
    )
    ended = []
    with Session(engine) as session, session.begin():
        lock_audit(session)
        found = session.execute(signed).all()
        levels = {r.risk_id: r for r in _risks(session, [row for row, _ in found], today)}
        for row, treatment in found:
            risk = levels[row.risk_id]
            if treatment.until < today:
                why = f"its last day was {treatment.until}"
            elif rank(risk.level) > rank(Level(treatment.accepted_level)):
                before = text_of(Level(treatment.accepted_level))
                why = f"the risk rose from {before} to {text_of(risk.level)}"
            else:
                continue
            _end(session, row, treatment, why, now, "system")
            append_audit(
                session, now, AuditEventType.RISK_ACCEPTANCE_ENDED,
                _details(risk, reason=why), incident_id=row.incident_id,
            )  # fmt: skip
            ended.append(row.risk_id)
    return ended
