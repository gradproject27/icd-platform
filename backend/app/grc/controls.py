"""Standards, mappings, and the chain clause, control, policy, evidence, risk (M08-01, M09-01..04).

Everything here is worked out from stored records and from library.toml. A mapping or a link always
carries a reason in words; ICD never makes one from the likeness of two texts. What ICD proposes
stays a proposal until a person decides it, and two rules that disagree are shown to a person.
"""

from collections import defaultdict
from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.models import AnalysisReportRow
from app.assets.models import AssetRow
from app.assets.store import overview
from app.auth.access import CurrentIdentity
from app.contracts import AuditEventType, Incident, Level
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.grc.library import Control, load_library
from app.grc.models import (
    AiModelRow,
    ClauseLinkRow,
    ClauseMappingRow,
    PolicyRow,
    RegulationClauseRow,
    RegulationRow,
)
from app.incidents.models import IncidentRow
from app.jobs.queue import utcnow
from app.response.models import IncidentLifecycleRow
from app.soc.breach import csirt_roles
from app.soc.common import FINISHED, Count, Short, Written, change, conflict, invalid, missing
from app.soc.models import IncidentReviewRow, VulnerabilityRow
from app.soc.posture import State, compliance
from app.soc.risks import Risk, risks_of

router = APIRouter()

Relation = Literal["equivalent", "overlapping", "partial", "conflicting"]
MappingState = Literal["proposed", "approved", "rejected"]


# ---- clauses: the library, and what people read from a PDF -------------------------------------


def clause_ref(row: RegulationClauseRow) -> str:
    return f"doc{row.regulation_id}:{row.ref}"


def clause_titles(session: Session) -> dict[str, str]:
    """Every clause that a mapping or a link may name. An article counts after a person confirmed
    it."""
    found = {
        f"{standard.key}:{clause}": title
        for standard in load_library().standards.values()
        for clause, title in standard.clauses.items()
    }
    for row in session.scalars(
        select(RegulationClauseRow).where(RegulationClauseRow.state == "confirmed")
    ):
        found[clause_ref(row)] = row.text[:200]
    return found


# ---- evidence of the controls ------------------------------------------------------------------


class ControlEvidence(_Contract):
    state: State = Field(description="unknown: ICD cannot see it, so a person must check.")
    finding: NonEmptyStr


def _own_evidence(session: Session, now: datetime) -> dict[str, ControlEvidence]:
    def say(good: bool | None, text: str) -> ControlEvidence:
        state = "unknown" if good is None else "ok" if good else "attention"
        return ControlEvidence(state=state, finding=text)

    def count(query) -> int:
        return session.scalar(select(func.count()).select_from(query.subquery())) or 0

    approved = count(select(PolicyRow).where(PolicyRow.approved_by.is_not(None)))
    wanted = 3 * len(load_library().controls)
    roles = csirt_roles(session).values()
    unnamed = sum(r.person is None for r in roles)
    ended = select(IncidentRow.incident_id).join(
        IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
    ).where(
        IncidentLifecycleRow.status.in_(FINISHED), IncidentRow.risk_level == "high"
    )  # fmt: skip
    high = count(ended)
    open_reviews = count(
        ended.outerjoin(IncidentReviewRow, IncidentReviewRow.incident_id == IncidentRow.incident_id)
        .where(IncidentReviewRow.approved_by.is_(None))
    )  # fmt: skip
    profile = overview(get_engine())
    described = sum(len(s.assets) for s in profile.services)
    assets = session.scalar(select(func.count()).select_from(AssetRow)) or 0
    risks = [r for r in risks_of(session, now.date()) if r.state != "closed"]
    late = sum(r.overdue for r in risks)
    waiting = sum(r.state in ("open", "pending") for r in risks)
    used = set(session.scalars(select(AnalysisReportRow.model_id).distinct())) - {None}
    good_models = set(
        session.scalars(select(AiModelRow.model_id).where(AiModelRow.approved_by.is_not(None)))
    )
    unapproved = len(used - good_models)
    return {
        "policies": say(approved == wanted, f"Approved documents: {approved} of {wanted}."),
        "breach": say(
            unnamed == 0,
            "All six roles of the response team have a person."
            if unnamed == 0
            else f"Roles of the response team without a person: {unnamed} of 6.",
        ),
        "review": say(
            None if high == 0 else open_reviews == 0,
            "No incident with a High risk has ended yet."
            if high == 0
            else f"Ended incidents with a High risk without an approved review: {open_reviews} "
            f"of {high}.",
        ),
        "recovery": say(
            None if assets == 0 else described == assets,
            "No asset is registered."
            if assets == 0
            else f"Assets with recovery times that were checked: {described} of {assets}.",
        ),
        "risk": say(
            None if not risks else late == 0 and waiting == 0,
            "The risk register is empty, so nothing can be said."
            if not risks
            else f"Risks without a decision: {waiting}. Overdue treatments: {late}.",
        ),
        "ai-register": say(
            None if not used else unapproved == 0,
            "No model has written a report yet."
            if not used
            else f"Models in use without an approval: {unapproved} of {len(used)}.",
        ),
    }


BY_HAND = "ICD cannot see this from inside. A person must check it."


def evidence_of(session: Session, now: datetime) -> dict[str, ControlEvidence]:
    checks = {
        c.key: ControlEvidence(state=c.state, finding=c.finding) for c in compliance().controls
    } | _own_evidence(session, now)
    return {
        key: checks.get(key) or ControlEvidence(state="unknown", finding=BY_HAND)
        for key in load_library().controls
    }


# ---- controls with their whole chain -----------------------------------------------------------


class ClauseLink(_Contract):
    clause: NonEmptyStr = Field(description='For example "pci:6.3.3" or "doc1:Article 7".')
    title: NonEmptyStr
    reason: str | None = Field(description="null: from ICD's library.")
    linked_by: str | None


class PolicyMark(_Contract):
    policy_id: int
    tier: Literal["policy", "standard", "procedure"]
    approved: bool


class Drift(_Contract):
    """An attack that this control should have stopped, and that worked (M09-03)."""

    incident_id: Id
    attack: NonEmptyStr
    asset: NonEmptyStr


class RiskMark(_Contract):
    risk_id: int
    title: NonEmptyStr
    level: Level
    state: NonEmptyStr


class GovernanceControl(_Contract):
    key: NonEmptyStr
    title: NonEmptyStr
    clauses: list[ClauseLink]
    policies: list[PolicyMark]
    evidence: ControlEvidence
    drift: list[Drift] = Field(
        description="Until the incident has ended and its review is approved."
    )
    risks: list[RiskMark] = Field(description="Risks on the register from the same attacks.")
    result: Literal["holds", "attention", "drift", "unknown"]


class ClauseState(_Contract):
    clause: NonEmptyStr
    title: NonEmptyStr
    controls: list[NonEmptyStr]
    result: Literal["holds", "attention", "drift", "unknown", "gap"] = Field(
        description="gap: no control helps to meet it. Otherwise its worst control."
    )


class StandardState(_Contract):
    key: NonEmptyStr
    title: NonEmptyStr
    about: NonEmptyStr
    kind: Literal["law", "standard", "guide", "uploaded"]
    url: str | None
    clauses: list[ClauseState]


class Governance(_Contract):
    """ControlEvidence for a person's own judgement. ICD certifies nothing."""

    library_version: NonEmptyStr
    checked_at: UtcDatetime
    controls: list[GovernanceControl]
    standards: list[StandardState]


def _drift(session: Session) -> list[Drift]:
    """Confirmed successes. An ended incident with an approved review is
    learned from, so it does not count any more."""
    found = []
    learned = select(IncidentReviewRow.incident_id).join(
        IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentReviewRow.incident_id
    ).where(IncidentReviewRow.approved_by.is_not(None),
            IncidentLifecycleRow.status.in_(FINISHED))  # fmt: skip
    for row in session.scalars(
        select(IncidentRow)
        .where(IncidentRow.incident_id.not_in(learned), IncidentRow.risk_level.is_not(None))
        .order_by(IncidentRow.created_at.desc(), IncidentRow.incident_id)
    ):
        incident = Incident.model_validate(row.data)
        for asset in incident.risk.nist.assets if incident.risk and incident.risk.nist else []:
            if asset.outcome == "confirmed" and asset.attack_type:
                name = asset.asset_id or asset.asset or "a target without a name"
                found.append(
                    Drift(incident_id=row.incident_id, attack=asset.attack_type, asset=name)
                )
    return found


def _risk_attacks(session: Session, risks: list[Risk]) -> dict[int, set[str]]:
    """The attack types behind each risk: of its incident, or of the weakness it names."""
    from app.detection.rules import active_rules

    rules = active_rules()
    names = {r.id: rules.techniques[r.technique] for r in rules.rules}
    found: dict[int, set[str]] = {}
    for risk in risks:
        if risk.incident_id:
            data = session.scalar(
                select(IncidentRow.data).where(IncidentRow.incident_id == risk.incident_id)
            )
            incident = Incident.model_validate(data) if data else None
            rated = incident.risk.nist.assets if incident and incident.risk.nist else []
            found[risk.risk_id] = {a.attack_type for a in rated if a.attack_type}
        else:
            weakness = session.get(VulnerabilityRow, risk.vulnerability_id)
            found[risk.risk_id] = {names.get(a, a) for a in weakness.attacks or []}
    return found


def _controls(session: Session, now: datetime) -> list[GovernanceControl]:
    library = load_library()
    titles = clause_titles(session)
    evidence = evidence_of(session, now)
    links: dict[str, list[ClauseLink]] = defaultdict(list)
    for control in library.controls.values():
        for ref in control.clauses:
            links[control.key].append(
                ClauseLink(clause=ref, title=titles[ref], reason=None, linked_by=None)
            )
    for row in session.scalars(select(ClauseLinkRow).order_by(ClauseLinkRow.linked_at)):
        if row.clause in titles and row.control in library.controls:
            links[row.control].append(
                ClauseLink(
                    clause=row.clause,
                    title=titles[row.clause],
                    reason=row.reason,
                    linked_by=row.linked_by,
                )
            )
    policies: dict[str, list[PolicyMark]] = defaultdict(list)
    for row in session.scalars(select(PolicyRow).order_by(PolicyRow.policy_id)):
        policies[row.control].append(
            PolicyMark(policy_id=row.policy_id, tier=row.tier, approved=row.approved_by is not None)
        )
    drifts = _drift(session)
    risks = [r for r in risks_of(session, now.date()) if r.state != "closed"]
    attacks = _risk_attacks(session, risks)
    found = []
    for control in library.controls.values():
        drift = [d for d in drifts if d.attack in control.attacks]
        proof = evidence[control.key]
        found.append(
            GovernanceControl(
                key=control.key,
                title=control.title,
                clauses=links[control.key],
                policies=policies[control.key],
                evidence=proof,
                drift=drift[:20],
                risks=[
                    RiskMark(risk_id=r.risk_id, title=r.title, level=r.level, state=r.state)
                    for r in risks
                    if attacks[r.risk_id] & set(control.attacks)
                ],
                result="drift" if drift else "holds" if proof.state == "ok" else proof.state,
            )
        )
    return found


WORST = ("drift", "attention", "unknown", "holds")


def _standards(session: Session, controls: list[GovernanceControl]) -> list[StandardState]:
    by_clause: dict[str, list[GovernanceControl]] = defaultdict(list)
    for control in controls:
        for link in control.clauses:
            by_clause[link.clause].append(control)

    def state(ref: str, title: str) -> ClauseState:
        mine = by_clause.get(ref, [])
        results = {c.result for c in mine}
        worst = next((r for r in WORST if r in results), "gap")
        return ClauseState(clause=ref, title=title, controls=[c.key for c in mine], result=worst)

    found = [
        StandardState(
            key=s.key,
            title=s.title,
            about=s.about,
            kind=s.kind,
            url=s.url,
            clauses=[state(f"{s.key}:{clause}", title) for clause, title in s.clauses.items()],
        )
        for s in load_library().standards.values()
    ]
    clauses: dict[int, list[RegulationClauseRow]] = defaultdict(list)
    for row in session.scalars(
        select(RegulationClauseRow)
        .where(RegulationClauseRow.state == "confirmed")
        .order_by(RegulationClauseRow.position)
    ):
        clauses[row.regulation_id].append(row)
    for row in session.scalars(select(RegulationRow).order_by(RegulationRow.regulation_id)):
        if mine := clauses.get(row.regulation_id):
            found.append(
                StandardState(
                    key=f"doc{row.regulation_id}",
                    title=row.title,
                    about=f"Read from {row.filename} by {row.added_by}",
                    kind="uploaded",
                    url=None,
                    clauses=[state(clause_ref(c), c.text[:200]) for c in mine],
                )
            )
    return found


@router.get("/governance", response_model=Governance)
def governance() -> Governance:
    now = utcnow()
    with Session(get_engine()) as session:
        controls = _controls(session, now)
        return Governance(
            library_version=load_library().version,
            checked_at=now,
            controls=controls,
            standards=_standards(session, controls),
        )


class ClauseLinkInput(_Contract):
    clause: Short
    control: Short
    reason: Written = Field(description="Why this control helps to meet the clause.")


def control_named(key: str) -> Control:
    control = load_library().controls.get(key)
    if control is None:
        raise missing("control", key)
    return control


@router.post("/governance/links", status_code=201, response_model=Governance)
def link_clause(body: ClauseLinkInput, who: CurrentIdentity) -> Governance:
    control = control_named(body.control)

    def work(session: Session, now: datetime):
        if body.clause not in clause_titles(session):
            raise missing("clause", body.clause)
        if body.clause in control.clauses or session.get(
            ClauseLinkRow, (body.clause, body.control)
        ):
            raise conflict("This control is linked to the clause already.")
        session.add(ClauseLinkRow(**body.model_dump(), linked_by=who.user, linked_at=now))
        return None, body.model_dump()

    change(who, AuditEventType.GOVERNANCE_LINK_ADDED, work)
    return governance()


# ---- mappings between standards ----------------------------------------------------------------


class ClauseMapping(_Contract):
    source: NonEmptyStr
    source_title: NonEmptyStr
    target: NonEmptyStr
    target_title: NonEmptyStr
    relation: Relation = Field(description="partial: a control for one is not enough for both.")
    reason: NonEmptyStr = Field(description="Why they belong together.")
    difference: str | None = Field(description="What one asks and the other does not.")
    proposed_by: str | None = Field(description="null: ICD's library, never the AI.")
    state: MappingState
    decided_by: str | None
    decided_at: UtcDatetime | None
    decision: str | None = Field(description="Of a conflict: how the company handles it.")


class Specific(_Contract):
    clause: NonEmptyStr
    title: NonEmptyStr


class Mappings(_Contract):
    items: list[ClauseMapping] = Field(
        description="Undecided conflicts first, then other proposals."
    )
    open_conflicts: Count
    specific: list[Specific] = Field(
        description="Clauses that no approved mapping connects to another standard."
    )


class MappingInput(_Contract):
    source: Short
    target: Short
    relation: Relation
    reason: Written
    difference: Written | None = None


class MappingDecision(_Contract):
    source: Short
    target: Short
    approve: bool
    decision: Written = Field(description="For a conflict: how the company will handle it.")


def _mappings(session: Session) -> list[ClauseMapping]:
    titles = clause_titles(session)
    stored = {(r.source, r.target): r for r in session.scalars(select(ClauseMappingRow))}
    found = []
    for one in load_library().mappings:
        if (one.source, one.target) not in stored:
            found.append(
                ClauseMapping(
                    source=one.source,
                    source_title=titles[one.source],
                    target=one.target,
                    target_title=titles[one.target],
                    relation=one.relation,
                    reason=one.reason,
                    difference=one.difference or None,
                    proposed_by=None,
                    state="proposed",
                    decided_by=None,
                    decided_at=None,
                    decision=None,
                )
            )
    names = ("source", "target", "relation", "reason", "difference", "proposed_by", "state",
             "decided_by", "decided_at", "decision")  # fmt: skip
    for (source, target), row in stored.items():
        if source in titles and target in titles:
            found.append(
                ClauseMapping(
                    source_title=titles[source],
                    target_title=titles[target],
                    **{name: getattr(row, name) for name in names},
                )
            )
    order = {"proposed": 0, "approved": 1, "rejected": 2}
    found.sort(key=lambda m: (order[m.state], m.relation != "conflicting", m.source, m.target))
    return found


@router.get("/governance/mappings", response_model=Mappings)
def mappings() -> Mappings:
    with Session(get_engine()) as session:
        items = _mappings(session)
        titles = clause_titles(session)
    joined = {
        ref
        for m in items
        if m.state == "approved" and m.relation != "conflicting"
        for ref in (m.source, m.target)
    }
    return Mappings(
        items=items,
        open_conflicts=sum(m.state == "proposed" and m.relation == "conflicting" for m in items),
        specific=[Specific(clause=r, title=t) for r, t in titles.items() if r not in joined],
    )


def _pair(session: Session, one: str, other: str) -> ClauseMapping | None:
    return next((m for m in _mappings(session) if {m.source, m.target} == {one, other}), None)


@router.post("/governance/mappings", status_code=201, response_model=Mappings)
def propose_mapping(body: MappingInput, who: CurrentIdentity) -> Mappings:
    if (body.relation == "equivalent") == (body.difference is not None):
        raise invalid("Say what is different, or call them equivalent.")
    if body.source.split(":")[0] == body.target.split(":")[0]:
        raise invalid("Both clauses are of the same standard.")

    def work(session: Session, now: datetime):
        titles = clause_titles(session)
        for ref in (body.source, body.target):
            if ref not in titles:
                raise missing("clause", ref)
        old = _pair(session, body.source, body.target)
        if old is not None and old.state != "rejected":
            raise conflict("These two clauses are mapped already.")
        if old is not None:  # a rejected one is replaced; the audit trail keeps it
            if row := session.get(ClauseMappingRow, (old.source, old.target)):
                session.delete(row)
                session.flush()
        session.add(
            ClauseMappingRow(
                **body.model_dump(), proposed_by=who.user, proposed_at=now, state="proposed"
            )
        )
        return None, body.model_dump()

    change(who, AuditEventType.GOVERNANCE_MAPPING_PROPOSED, work)
    return mappings()


@router.post("/governance/mappings/decision", response_model=Mappings)
def decide_mapping(body: MappingDecision, who: CurrentIdentity) -> Mappings:
    def work(session: Session, now: datetime):
        one = _pair(session, body.source, body.target)
        if one is None:
            raise missing("mapping", f"{body.source} to {body.target}")
        if one.state != "proposed":
            raise conflict(f"{one.decided_by} decided this already.")
        if one.proposed_by == who.user:
            raise conflict("You proposed this mapping, so another person must decide it.")
        row = session.get(ClauseMappingRow, (one.source, one.target)) or ClauseMappingRow(
            source=one.source,
            target=one.target,
            relation=one.relation,
            reason=one.reason,
            difference=one.difference,
        )
        row.state = "approved" if body.approve else "rejected"
        row.decided_by, row.decided_at, row.decision = who.user, now, body.decision
        session.add(row)
        return None, {
            "source": one.source, "target": one.target, "relation": one.relation,
            "approved": body.approve, "decision": body.decision,
        }  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_MAPPING_DECIDED, work)
    return mappings()
