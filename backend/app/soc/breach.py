"""A personal data breach: who confirms it, which reports follow, and who does them (M12-03).

A breach exists only when a person has said so. ICD shows which attacked assets hold personal data,
but it never starts a clock by itself and never sends a report. The periods below are the published
ones; whether a law applies to a case is for the organisation and its lawyer to decide.
"""

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets.store import get_assets
from app.auth.access import CurrentIdentity
from app.contracts import AuditEventType, Incident
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.incidents.models import IncidentRow
from app.jobs.queue import utcnow
from app.response.models import IncidentLifecycleRow
from app.soc.common import (
    FINISHED,
    Count,
    Line,
    Short,
    Written,
    change,
    conflict,
    invalid,
    missing,
    require_incident,
)
from app.soc.models import BreachRow, CaseDeadlineRow, CsirtRoleRow

router = APIRouter()


class Law(StrEnum):
    EGYPT_PDPL = "egypt_pdpl"
    GDPR = "gdpr"
    PCI_DSS = "pci_dss"


class Role(StrEnum):
    """The incident response team (CSIRT). A person holds a role; an ICD account is not needed."""

    INCIDENT_LEAD = "incident_lead"
    TECHNICAL_LEAD = "technical_lead"
    DATA_PROTECTION_OFFICER = "data_protection_officer"
    LEGAL = "legal"
    COMMUNICATIONS = "communications"
    MANAGEMENT = "management"


# role -> (title, what it does, when it is called)
ROLES: dict[Role, tuple[str, str, str]] = {
    Role.INCIDENT_LEAD: (
        "Incident lead", "Leads the case and keeps the order of the work.",
        "Every incident with a High risk",
    ),
    Role.TECHNICAL_LEAD: (
        "Technical lead", "Contains the attack, keeps the evidence and restores the systems.",
        "Every incident with a High risk",
    ),
    Role.DATA_PROTECTION_OFFICER: (
        "Data protection officer", "Reports to the authority and keeps the breach record.",
        "A confirmed breach of personal data",
    ),
    Role.LEGAL: (
        "Legal adviser", "Says which laws and contracts apply, and checks every report.",
        "A confirmed breach of personal data",
    ),
    Role.COMMUNICATIONS: (
        "Communications", "Informs the affected people, customers and partners.",
        "A duty to inform people, or a report that is due within 24 hours",
    ),
    Role.MANAGEMENT: (
        "Management", "Decides on money, on closing a service and on what is accepted.",
        "A High risk on a critical asset, or a report that is overdue",
    ),
}  # fmt: skip
# law -> (title, what makes it apply)
LAWS: dict[Law, tuple[str, str]] = {
    Law.EGYPT_PDPL: (
        "Egypt PDPL (Law 151 of 2020, Decree 816 of 2025)",
        "Personal data of people in Egypt",
    ),
    Law.GDPR: ("GDPR", "Personal data of people in the European Union"),
    Law.PCI_DSS: ("PCI DSS", "Payment card data"),
}
PERSONAL = {
    "payment": "payment data",
    "customer_personal": "personal data of customers",
    "credentials": "accounts and passwords",
    "staff_personal": "personal data of staff",
    "limited_personal": "some personal data",
}
REPORT_HOURS = 72  # PDPL art. 7 and GDPR art. 33: from the moment of awareness
INFORM_WORKING_DAYS = 3  # PDPL art. 7 with the executive regulations: from the report to the centre
WEEKEND = (4, 5)  # Friday and Saturday
CAIRO = timezone(timedelta(hours=2))  # only decides on which day a moment falls


class Duty(_Contract):
    """One thing that a law asks for. Without a fixed period there is no clock, only the duty."""

    key: NonEmptyStr
    law: Law
    clause: NonEmptyStr
    text: NonEmptyStr
    period: NonEmptyStr
    role: Role
    deadline_id: int | None = Field(description="The running deadline; null = no clock.")
    due_at: UtcDatetime | None
    met_at: UtcDatetime | None
    met_by: str | None


class Breach(_Contract):
    what: NonEmptyStr
    laws: list[Law]
    people: int | None = Field(description="How many people; null = not known yet.")
    high_risk: bool = Field(description="A high risk for the people, by the judgement of a person.")
    aware_at: UtcDatetime = Field(description="When the organisation learned of it.")
    confirmed_by: NonEmptyStr
    confirmed_at: UtcDatetime
    withdrawn_by: str | None
    withdrawn_at: UtcDatetime | None
    withdraw_reason: str | None


class PersonalData(_Contract):
    asset_id: Id
    holds: NonEmptyStr


class CsirtRole(_Contract):
    role: Role
    title: NonEmptyStr
    duty: NonEmptyStr
    called: NonEmptyStr = Field(description="When this role is called.")
    person: str | None = Field(description="null = nobody is named.")
    deputy: str | None
    contact: str | None
    changed_by: str | None
    changed_at: UtcDatetime | None


class CsirtRoles(_Contract):
    items: list[CsirtRole]


class LawChoice(_Contract):
    law: Law
    title: NonEmptyStr
    applies: NonEmptyStr


class BreachFile(_Contract):
    """ICD sends no report to anyone."""

    incident_id: Id
    breach: Breach | None = Field(description="null: nobody confirmed that data was exposed.")
    withdrawn: list[Breach]
    personal_data: list[PersonalData] = Field(
        description="Attacked assets that hold personal data by the business profile. A reason to "
        "look, never a proof that data was exposed."
    )
    unknown_assets: Count = Field(description="Attacked assets whose data nobody has described.")
    duties: list[Duty]
    call_now: list[CsirtRole] = Field(description="By the rules of each role, at this moment.")
    laws: list[LawChoice]


class BreachInput(_Contract):
    what: Written = Field(description="Which data was exposed, and how that is known.")
    laws: list[Law] = Field(min_length=1, max_length=len(Law))
    people: int | None = Field(default=None, ge=0, le=2_000_000_000)
    high_risk: bool
    aware_at: UtcDatetime


class BreachWithdrawal(_Contract):
    reason: Written


class CsirtInput(_Contract):
    person: Short
    deputy: Short | None = None
    contact: Line = Field(description="How to reach this person at night too.")


def working_days_after(start: datetime, days: int) -> datetime:
    """The same time of day, so many working days later. Public holidays are not known to ICD."""
    due = start
    while days:
        due += timedelta(days=1)
        days -= due.astimezone(CAIRO).weekday() not in WEEKEND
    return due


def csirt_roles(session: Session) -> dict[Role, CsirtRole]:
    named = {row.role: row for row in session.scalars(select(CsirtRoleRow))}
    names = ("person", "deputy", "contact", "changed_by", "changed_at")
    return {
        role: CsirtRole(
            role=role,
            title=title,
            duty=duty,
            called=called,
            **{name: getattr(named.get(role.value), name, None) for name in names},
        )
        for role, (title, duty, called) in ROLES.items()
    }


def _duties(row: BreachRow, clocks: dict[str, CaseDeadlineRow]) -> list[Duty]:
    laws, found = set(row.laws), []

    def add(key: str, law: Law, clause: str, text: str, period: str, role: Role) -> None:
        clock = clocks.get(key)
        found.append(
            Duty(
                key=key,
                law=law,
                clause=clause,
                text=text,
                period=period,
                role=role,
                deadline_id=clock.deadline_id if clock else None,
                due_at=clock.due_at if clock else None,
                met_at=clock.met_at if clock else None,
                met_by=clock.met_by if clock else None,
            )
        )

    if Law.EGYPT_PDPL in laws:
        add(
            "pdpl_centre", Law.EGYPT_PDPL, "Article 7",
            "Report the breach to the Personal Data Protection Centre, through its portal or "
            "hotline. Every breach counts, also one with a low risk for people.",
            "72 hours from awareness; at once when national security is concerned",
            Role.DATA_PROTECTION_OFFICER,
        )  # fmt: skip
        add(
            "pdpl_people", Law.EGYPT_PDPL, "Article 7",
            "Tell the affected people what happened and what was done.",
            "3 working days from the report to the centre; public holidays are not known to ICD",
            Role.COMMUNICATIONS,
        )  # fmt: skip
    if Law.GDPR in laws:
        add(
            "gdpr_authority", Law.GDPR, "Article 33",
            "Report the breach to the supervisory authority, unless it is unlikely to be a risk "
            "for people.",
            "72 hours from awareness", Role.DATA_PROTECTION_OFFICER,
        )  # fmt: skip
        if row.high_risk:
            add(
                "gdpr_people", Law.GDPR, "Article 34",
                "Tell the affected people, because the risk for them is high.",
                "Without undue delay; the law gives no number of hours", Role.COMMUNICATIONS,
            )  # fmt: skip
        add(
            "gdpr_record", Law.GDPR, "Article 33(5)",
            "Keep a record of the breach, its effects and what was done.",
            "Always", Role.DATA_PROTECTION_OFFICER,
        )  # fmt: skip
    if Law.PCI_DSS in laws:
        add(
            "pci_brands", Law.PCI_DSS, "Requirement 12.10",
            "Follow the incident response plan and tell the acquiring bank and the card brands.",
            "As your contracts with them say", Role.LEGAL,
        )  # fmt: skip
    return found


NAMES = {
    "pdpl_centre": "Report to the Personal Data Protection Centre (Egypt PDPL)",
    "pdpl_people": "Tell the affected people (Egypt PDPL)",
    "gdpr_authority": "Report to the supervisory authority (GDPR)",
}


def _start(session: Session, incident_id: str, duty: str, start: datetime, due: datetime, by: str):
    session.add(
        CaseDeadlineRow(
            incident_id=incident_id,
            name=NAMES[duty],
            starts_at=start,
            due_at=due,
            created_by=by,
            duty=duty,
        )
    )


def duty_met(session: Session, row: CaseDeadlineRow, now: datetime, by: str) -> None:
    """The report to the centre starts the second clock of the PDPL. In the caller's transaction."""
    if row.duty == "pdpl_centre":
        due = working_days_after(now, INFORM_WORKING_DAYS)
        _start(session, row.incident_id, "pdpl_people", now, due, by)


def _attacked(session: Session, incident_id: str) -> tuple[Incident, list[PersonalData], int]:
    incident = Incident.model_validate(session.get_one(IncidentRow, incident_id).data)
    rated = incident.risk.nist.assets if incident.risk and incident.risk.nist else []
    known = {a.asset_id: a for a in get_assets(session, [r.asset_id for r in rated if r.asset_id])}
    holds, unknown = [], 0
    for one in rated:
        asset = known.get(one.asset_id)
        if asset is None or asset.profile is None:
            unknown += 1
        elif text := PERSONAL.get(asset.profile.data_class):
            holds.append(PersonalData(asset_id=asset.asset_id, holds=text))
    return incident, holds, unknown


def _call_now(
    session: Session, incident: Incident, duties: list[Duty], breach: bool, now: datetime
) -> list[CsirtRole]:
    lifecycle = session.get(IncidentLifecycleRow, incident.incident_id)
    if not breach and lifecycle is not None and lifecycle.status in FINISHED:
        return []
    high = incident.risk is not None and incident.risk.level.value == "high"
    critical = high and any(
        a.impact.value in ("high", "very_high") and a.asset_id
        for a in (incident.risk.nist.assets if incident.risk.nist else [])
    )
    left = [d.due_at - now for d in duties if d.due_at and d.met_at is None]
    soon = any(t <= timedelta(hours=24) for t in left)
    people = any(d.role == Role.COMMUNICATIONS and d.met_at is None for d in duties)
    called = {
        Role.INCIDENT_LEAD: high or breach,
        Role.TECHNICAL_LEAD: high,
        Role.DATA_PROTECTION_OFFICER: breach,
        Role.LEGAL: breach,
        Role.COMMUNICATIONS: breach and (people or soon),
        Role.MANAGEMENT: critical or any(t < timedelta(0) for t in left),
    }
    return [role for key, role in csirt_roles(session).items() if called[key]]


def breach_file(session: Session, incident_id: str, now: datetime) -> BreachFile:
    require_incident(session, incident_id)
    rows = session.scalars(
        select(BreachRow)
        .where(BreachRow.incident_id == incident_id)
        .order_by(BreachRow.breach_id.desc())
    ).all()
    current = next((r for r in rows if r.withdrawn_at is None), None)
    clocks = {
        d.duty: d
        for d in session.scalars(
            select(CaseDeadlineRow).where(
                CaseDeadlineRow.incident_id == incident_id, CaseDeadlineRow.duty.is_not(None)
            )
        )
    }
    duties = _duties(current, clocks) if current else []
    incident, holds, unknown = _attacked(session, incident_id)

    def shape(row: BreachRow) -> Breach:
        return Breach(**{name: getattr(row, name) for name in Breach.model_fields})

    return BreachFile(
        incident_id=incident_id,
        breach=shape(current) if current else None,
        withdrawn=[shape(r) for r in rows if r.withdrawn_at is not None],
        personal_data=holds,
        unknown_assets=unknown,
        duties=duties,
        call_now=_call_now(session, incident, duties, current is not None, now),
        laws=[LawChoice(law=k, title=title, applies=text) for k, (title, text) in LAWS.items()],
    )


@router.get("/incidents/{incident_id}/breach", response_model=BreachFile)
def get_breach(incident_id: str) -> BreachFile:
    with Session(get_engine()) as session:
        return breach_file(session, incident_id, utcnow())


@router.post("/incidents/{incident_id}/breach", status_code=201, response_model=BreachFile)
def confirm_breach(incident_id: str, body: BreachInput, who: CurrentIdentity) -> BreachFile:
    """The clocks count from the moment of awareness, which can be earlier than this click."""

    def work(session: Session, now: datetime):
        require_incident(session, incident_id)
        if _current(session, incident_id) is not None:
            raise conflict("The breach of this incident is confirmed already.")
        if body.aware_at > now:
            raise invalid("The moment of awareness is in the future.")
        laws = sorted(set(body.laws))
        session.add(
            BreachRow(
                incident_id=incident_id,
                **body.model_dump(exclude={"laws"}),
                laws=[law.value for law in laws],
                confirmed_by=who.user,
                confirmed_at=now,
            )
        )
        due = body.aware_at + timedelta(hours=REPORT_HOURS)
        for law, duty in ((Law.EGYPT_PDPL, "pdpl_centre"), (Law.GDPR, "gdpr_authority")):
            if law in laws:
                _start(session, incident_id, duty, body.aware_at, due, who.user)
        return None, {
            "laws": ",".join(laws), "aware_at": body.aware_at.isoformat(), "people": body.people,
            "high_risk": body.high_risk, "what": body.what,
        }  # fmt: skip

    change(who, AuditEventType.BREACH_CONFIRMED, work, incident_id)
    return get_breach(incident_id)


@router.post("/incidents/{incident_id}/breach/withdrawal", response_model=BreachFile)
def withdraw_breach(incident_id: str, body: BreachWithdrawal, who: CurrentIdentity) -> BreachFile:
    """No data was exposed after all. The record stays; the clocks that still ran are removed."""

    def work(session: Session, now: datetime):
        row = _current(session, incident_id)
        if row is None:
            raise missing("confirmed breach of incident", incident_id)
        row.withdrawn_by, row.withdrawn_at, row.withdraw_reason = who.user, now, body.reason
        stopped = []
        for clock in session.scalars(
            select(CaseDeadlineRow).where(
                CaseDeadlineRow.incident_id == incident_id, CaseDeadlineRow.duty.is_not(None)
            )
        ):
            if clock.met_at is None:
                stopped.append(clock.name)
                session.delete(clock)
            else:
                clock.duty = None  # it was done, and stays in the list of deadlines
        return None, {"reason": body.reason, "stopped_deadlines": "; ".join(stopped) or None}

    change(who, AuditEventType.BREACH_WITHDRAWN, work, incident_id)
    return get_breach(incident_id)


def _current(session: Session, incident_id: str) -> BreachRow | None:
    return session.scalar(
        select(BreachRow).where(
            BreachRow.incident_id == incident_id, BreachRow.withdrawn_at.is_(None)
        )
    )


@router.get("/csirt", response_model=CsirtRoles)
def get_roles() -> CsirtRoles:
    with Session(get_engine()) as session:
        return CsirtRoles(items=list(csirt_roles(session).values()))


@router.put("/csirt/{role}", response_model=CsirtRoles)
def set_role(role: Role, body: CsirtInput, who: CurrentIdentity) -> CsirtRoles:
    def work(session: Session, now: datetime):
        row = session.get(CsirtRoleRow, role.value) or CsirtRoleRow(role=role.value)
        values = body.model_dump()
        if all(getattr(row, name) == value for name, value in values.items()):
            return None, None
        for name, value in values.items():
            setattr(row, name, value)
        row.changed_by, row.changed_at = who.user, now
        session.add(row)
        return None, {"csirt_role": role.value, "person": body.person, "deputy": body.deputy}

    change(who, AuditEventType.CSIRT_CHANGED, work)
    return get_roles()


BreachState = Literal["none", "confirmed", "withdrawn"]


def breach_state(session: Session, incident_id: str) -> BreachState:
    rows = session.scalars(
        select(BreachRow.withdrawn_at).where(BreachRow.incident_id == incident_id)
    ).all()
    return "none" if not rows else "confirmed" if None in rows else "withdrawn"
