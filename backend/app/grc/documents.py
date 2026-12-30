"""A regulation that ICD has never seen (M08-02), the three tiers of policies (M08-03) and the
register of AI models (M08-04)."""

import hashlib
import re
from datetime import datetime
from pathlib import PurePath
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.models import AnalysisReportRow
from app.auth.access import CurrentIdentity
from app.contracts import AuditEventType
from app.contracts.common import NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.grc.controls import clause_ref, clause_titles, control_named
from app.grc.library import load_library
from app.grc.models import (
    AiModelRow,
    ClauseLinkRow,
    ClauseMappingRow,
    PolicyRow,
    RegulationClauseRow,
    RegulationRow,
)
from app.grc.pdf import MAX_BYTES, Unreadable, read_regulation
from app.soc.common import Count, Line, Short, Written, change, conflict, invalid, missing

router = APIRouter()
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]


# ---- regulations -------------------------------------------------------------------------------


class RegulationDuty(_Contract):
    kind: Literal["must", "must_not"]
    text: NonEmptyStr


class RegulationClause(_Contract):
    clause_id: int
    clause: NonEmptyStr = Field(description='Its name for links and mappings: "doc1:Article 7".')
    ref: NonEmptyStr
    page: int = Field(description="Page of the PDF on which it starts.")
    text: NonEmptyStr
    duties: list[RegulationDuty] = Field(description="Sentences with a word such as shall.")
    state: Literal["found", "confirmed", "rejected"]
    reviewed_by: str | None


class Regulation(_Contract):
    regulation_id: int
    title: NonEmptyStr
    issuer: str | None
    filename: NonEmptyStr
    sha256: NonEmptyStr
    pages: Count
    added_by: NonEmptyStr
    added_at: UtcDatetime
    clauses: Count
    duties: Count
    waiting: Count = Field(description="Articles that no person has looked at.")


class RegulationList(_Contract):
    items: list[Regulation]


class RegulationText(_Contract):
    regulation: Regulation
    clauses: list[RegulationClause]


class ClauseReview(_Contract):
    clause_ids: list[int] = Field(min_length=1, max_length=1000)
    confirm: bool


def _regulations(session: Session, only: int | None = None) -> list[Regulation]:
    query = select(RegulationRow).order_by(RegulationRow.regulation_id.desc())
    if only is not None:
        query = query.where(RegulationRow.regulation_id == only)
    figures = {
        key: (clauses, duties, waiting)
        for key, clauses, duties, waiting in session.execute(
            select(
                RegulationClauseRow.regulation_id,
                func.count(),
                func.sum(func.jsonb_array_length(RegulationClauseRow.duties)),
                func.count().filter(RegulationClauseRow.state == "found"),
            ).group_by(RegulationClauseRow.regulation_id)
        )
    }
    names = ("regulation_id", "title", "issuer", "filename", "sha256", "pages", "added_by",
             "added_at")  # fmt: skip
    return [
        Regulation(
            **{name: getattr(row, name) for name in names},
            clauses=figures[row.regulation_id][0],
            duties=figures[row.regulation_id][1],
            waiting=figures[row.regulation_id][2],
        )
        for row in session.scalars(query)
    ]


@router.get("/governance/regulations", response_model=RegulationList)
def regulations() -> RegulationList:
    with Session(get_engine()) as session:
        return RegulationList(items=_regulations(session))


@router.get("/governance/regulations/{regulation_id}", response_model=RegulationText)
def regulation(regulation_id: int) -> RegulationText:
    with Session(get_engine()) as session:
        found = _regulations(session, regulation_id)
        if not found:
            raise missing("regulation", regulation_id)
        rows = session.scalars(
            select(RegulationClauseRow)
            .where(RegulationClauseRow.regulation_id == regulation_id)
            .order_by(RegulationClauseRow.position)
        ).all()
        names = ("clause_id", "ref", "page", "text", "duties", "state", "reviewed_by")
        return RegulationText(
            regulation=found[0],
            clauses=[
                RegulationClause(
                    clause=clause_ref(row), **{name: getattr(row, name) for name in names}
                )
                for row in rows
            ],
        )


@router.post("/governance/regulations", status_code=201, response_model=RegulationText)
async def add_regulation(
    file: Annotated[UploadFile, File(description="A PDF with text, not a scan.")],
    title: Annotated[str, Form(min_length=1, max_length=200)],
    who: CurrentIdentity,
    issuer: Annotated[str | None, Form(max_length=200)] = None,
) -> RegulationText:
    content = await file.read(MAX_BYTES + 1)
    return await run_in_threadpool(_store, content, file.filename, title, issuer, who)


def _store(content: bytes, filename: str | None, title: str, issuer: str | None, who):
    try:
        read = read_regulation(content)
    except Unreadable as exc:
        raise invalid(str(exc)) from exc
    sha256 = hashlib.sha256(content).hexdigest()

    def work(session: Session, now: datetime):
        if same := session.scalar(select(RegulationRow).where(RegulationRow.sha256 == sha256)):
            raise conflict(f"This file is there already: {same.title}.")
        row = RegulationRow(
            title=title.strip() or "Regulation",
            issuer=(issuer or "").strip() or None,
            filename=PurePath((filename or "regulation.pdf").replace("\\", "/")).name[:255],
            sha256=sha256,
            pages=read["pages"],
            added_by=who.user,
            added_at=now,
        )
        session.add(row)
        session.flush()
        for position, clause in enumerate(read["clauses"]):
            session.add(
                RegulationClauseRow(
                    regulation_id=row.regulation_id, position=position, state="found", **clause
                )
            )
        return row.regulation_id, {
            "regulation_id": row.regulation_id, "title": row.title, "filename": row.filename,
            "sha256": sha256, "pages": row.pages, "clauses": len(read["clauses"]),
        }  # fmt: skip

    return regulation(change(who, AuditEventType.GOVERNANCE_REGULATION_ADDED, work))


@router.post("/governance/regulations/{regulation_id}/review", response_model=RegulationText)
def review_clauses(regulation_id: int, body: ClauseReview, who: CurrentIdentity) -> RegulationText:
    """Only a confirmed article can be linked to a control or mapped to a standard."""

    def work(session: Session, now: datetime):
        rows = session.scalars(
            select(RegulationClauseRow).where(
                RegulationClauseRow.regulation_id == regulation_id,
                RegulationClauseRow.clause_id.in_(body.clause_ids),
            )
        ).all()
        if len(rows) != len(set(body.clause_ids)):
            raise missing("article of regulation", regulation_id)
        if not body.confirm:
            names = [clause_ref(r) for r in rows]
            linked = session.scalar(
                select(ClauseLinkRow.clause).where(ClauseLinkRow.clause.in_(names)).limit(1)
            ) or session.scalar(
                select(ClauseMappingRow.source)
                .where(ClauseMappingRow.source.in_(names) | ClauseMappingRow.target.in_(names))
                .limit(1)
            )
            if linked:
                raise conflict(f"{linked} is linked or mapped, so it cannot be rejected.")
        for row in rows:
            row.state = "confirmed" if body.confirm else "rejected"
            row.reviewed_by, row.reviewed_at = who.user, now
        return None, {
            "regulation_id": regulation_id, "articles": len(rows), "confirmed": body.confirm,
        }  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_CLAUSES_REVIEWED, work)
    return regulation(regulation_id)


# ---- policies in three tiers -------------------------------------------------------------------

Tier = Literal["policy", "standard", "procedure"]


class PolicyClause(_Contract):
    clause: NonEmptyStr
    title: NonEmptyStr


class PolicyDocument(_Contract):
    policy_id: int
    control: NonEmptyStr
    control_title: NonEmptyStr
    tier: Tier
    title: NonEmptyStr
    body: NonEmptyStr
    clauses: list[PolicyClause] = Field(description="Where the document comes from.")
    version: int
    written_by: NonEmptyStr
    written_at: UtcDatetime
    approved_by: str | None
    approved_at: UtcDatetime | None


class PolicyList(_Contract):
    items: list[PolicyDocument]
    without: list[PolicyClause] = Field(description="Controls that have no documents yet.")


class PolicyDraft(_Contract):
    control: Short


class PolicyChange(_Contract):
    title: Line
    body: Body
    version: int = Field(ge=1, description="The version that was read.")


class VersionApproval(_Contract):
    version: int = Field(ge=1, description="The version that was read.")


@router.get("/governance/policies", response_model=PolicyList)
def policies() -> PolicyList:
    controls = load_library().controls
    with Session(get_engine()) as session:
        titles = clause_titles(session)
        rows = session.scalars(select(PolicyRow).order_by(PolicyRow.policy_id)).all()
    names = ("policy_id", "control", "tier", "title", "body", "version", "written_by",
             "written_at", "approved_by", "approved_at")  # fmt: skip
    return PolicyList(
        items=[
            PolicyDocument(
                control_title=controls[row.control].title,
                clauses=[PolicyClause(clause=c, title=titles.get(c, c)) for c in row.clauses],
                **{name: getattr(row, name) for name in names},
            )
            for row in rows
            if row.control in controls
        ],
        without=[
            PolicyClause(clause=c.key, title=c.title)
            for c in controls.values()
            if c.key not in {r.control for r in rows}
        ],
    )


def _bodies(control) -> dict[str, tuple[str, str]]:
    lines = "\n".join(f"{n}. {text}" for n, text in enumerate(control.standard, start=1))
    steps = "\n".join(f"{n}. {text}" for n, text in enumerate(control.procedure, start=1))
    title = control.title
    return {
        "policy": (
            f"Policy: {title}",
            f"Principle\n{control.policy}\n\nWho it concerns\nEverybody who works for the company "
            "or for one of its suppliers.\n\nWho answers for it\nThe Risk Owner approves this "
            "policy. An exception goes on the risk register with a signature and an end date.",
        ),
        "standard": (
            f"Standard: {title}",
            f"What must be true\n{lines}\n\nHow it is checked\nICD shows the state of this control "
            "on the page Governance. What ICD cannot see is checked by the auditor.",
        ),
        "procedure": (
            f"Procedure: {title}",
            f"Steps\n{steps}\n\nWhen a step is not possible\nStop, tell the Security Manager and "
            "write down why.",
        ),
    }


@router.post("/governance/policies", status_code=201, response_model=PolicyList)
def draft_policies(body: PolicyDraft, who: CurrentIdentity) -> PolicyList:
    """The three documents of one control, from ICD's own texts. No AI writes them."""
    control = control_named(body.control)

    def work(session: Session, now: datetime):
        if session.scalar(select(PolicyRow.policy_id).where(PolicyRow.control == control.key)):
            raise conflict("This control has its documents already. Change them instead.")
        linked = session.scalars(
            select(ClauseLinkRow.clause).where(ClauseLinkRow.control == control.key)
        ).all()
        clauses = [*control.clauses, *linked]
        for tier, (title, text) in _bodies(control).items():
            session.add(
                PolicyRow(
                    control=control.key,
                    tier=tier,
                    title=title,
                    body=text,
                    clauses=clauses,
                    version=1,
                    written_by=who.user,
                    written_at=now,
                )
            )
        return None, {"control": control.key, "change": "drafted", "clauses": len(clauses)}

    change(who, AuditEventType.GOVERNANCE_POLICY_CHANGED, work)
    return policies()


def _read(session: Session, policy_id: int, version: int) -> PolicyRow:
    row = session.get(PolicyRow, policy_id, with_for_update=True)
    if row is None:
        raise missing("policy", policy_id)
    if row.version != version:
        raise conflict("Somebody else changed this document. Read it again first.")
    return row


@router.put("/governance/policies/{policy_id}", response_model=PolicyList)
def change_policy(policy_id: int, body: PolicyChange, who: CurrentIdentity) -> PolicyList:
    """A changed document needs a new approval."""

    def work(session: Session, now: datetime):
        row = _read(session, policy_id, body.version)
        if (row.title, row.body) == (body.title, body.body):
            return None, None
        row.approved_by = row.approved_at = None
        row.title, row.body, row.version = body.title, body.body, body.version + 1
        row.written_by, row.written_at = who.user, now
        return None, {
            "policy_id": policy_id, "control": row.control, "tier": row.tier,
            "change": "changed", "version": row.version,
        }  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_POLICY_CHANGED, work)
    return policies()


@router.post("/governance/policies/{policy_id}/approval", response_model=PolicyList)
def approve_policy(policy_id: int, body: VersionApproval, who: CurrentIdentity) -> PolicyList:
    def work(session: Session, now: datetime):
        row = _read(session, policy_id, body.version)
        if row.approved_by is not None:
            raise conflict(f"{row.approved_by} approved this version already.")
        if row.written_by == who.user:
            raise conflict("You wrote this version, so another person must approve it.")
        row.approved_by, row.approved_at = who.user, now
        return None, {
            "policy_id": policy_id, "control": row.control, "tier": row.tier,
            "version": row.version, "written_by": row.written_by,
            "sha256": hashlib.sha256(row.body.encode()).hexdigest(),
        }  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_POLICY_APPROVED, work)
    return policies()


# ---- AI models ---------------------------------------------------------------------------------


class AiModelText(_Contract):
    owner: Short = Field(description="The person who answers for the model.")
    purpose: Written
    data: Written = Field(description="Which data it gets, and how that is kept small.")
    limits: Written = Field(description="What it may never do by itself.")
    injection: Written = Field(description="What protects it from instructions in the data.")
    laws: Written = Field(description="What the laws on personal data ask here.")


class AiModel(_Contract):
    model_id: NonEmptyStr
    in_use: bool = Field(description="It has written at least one stored report.")
    reports: Count
    prompt_versions: list[NonEmptyStr]
    last_used_at: UtcDatetime | None
    text: AiModelText | None = Field(description="null: nobody has described this model.")
    prompt_version: str | None = Field(description="The prompt that was approved with it.")
    version: int = Field(description="0: not described.")
    written_by: str | None
    approved_by: str | None
    approved_at: UtcDatetime | None
    problem: str | None = Field(description="Why somebody should look at it.")


class AiModels(_Contract):
    items: list[AiModel]
    suggestion: AiModelText = Field(description="What is true of every model in ICD, by its code.")


class AiModelInput(AiModelText):
    model_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    version: int = Field(default=0, ge=0)


class AiModelApproval(_Contract):
    model_id: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    version: int = Field(ge=1)


SUGGESTION = AiModelText(
    owner="Name of the person",
    purpose="Writes a draft report about an incident, and answers questions about one incident.",
    data="The masked evidence of one incident only. Hosts, accounts and addresses are replaced by "
    "tokens before the model sees them, and no other data is sent.",
    limits="It cannot set or change a risk, approve or start a response, close an incident or read "
    "anything else. It has no tools. A person reads every report.",
    injection="Log lines are fenced as data. Every answer must fit a fixed form and cite events "
    "that exist; an answer that names something else is refused.",
    laws="Egypt PDPL and GDPR: masked data, no decision about a person by the model alone. Write "
    "here where the model runs, and whether data leaves the country.",
)


@router.get("/governance/ai-models", response_model=AiModels)
def ai_models() -> AiModels:
    with Session(get_engine()) as session:
        used = {
            model: (count, sorted(p for p in prompts if p), last)
            for model, count, prompts, last in session.execute(
                select(
                    AnalysisReportRow.model_id,
                    func.count(),
                    func.array_agg(AnalysisReportRow.prompt_version.distinct()),
                    func.max(AnalysisReportRow.created_at),
                )
                .where(AnalysisReportRow.model_id.is_not(None))
                .group_by(AnalysisReportRow.model_id)
            )
        }
        rows = {r.model_id: r for r in session.scalars(select(AiModelRow))}
        latest = {model: _latest_prompt(session, model) for model in used}
    found = []
    for model in sorted(set(used) | set(rows)):
        row = rows.get(model)
        count, prompts, last = used.get(model, (0, [], None))
        if row is None:
            problem = "It is in use, and nobody has described it."
        elif row.approved_by is None:
            problem = "It waits for an approval." + (" It is in use already." if count else "")
        elif count and row.prompt_version != latest[model]:
            problem = "It is used with another prompt than the one that was approved."
        else:
            problem = None
        found.append(
            AiModel(
                model_id=model,
                in_use=count > 0,
                reports=count,
                prompt_versions=prompts,
                last_used_at=last,
                text=AiModelText(**{n: getattr(row, n) for n in AiModelText.model_fields})
                if row
                else None,
                prompt_version=row.prompt_version if row else None,
                version=row.version if row else 0,
                written_by=row.written_by if row else None,
                approved_by=row.approved_by if row else None,
                approved_at=row.approved_at if row else None,
                problem=problem,
            )
        )
    return AiModels(items=found, suggestion=SUGGESTION)


def _latest_prompt(session: Session, model_id: str) -> str | None:
    return session.scalar(
        select(AnalysisReportRow.prompt_version)
        .where(AnalysisReportRow.model_id == model_id)
        .order_by(AnalysisReportRow.created_at.desc())
        .limit(1)
    )


@router.put("/governance/ai-models", response_model=AiModels)
def describe_model(body: AiModelInput, who: CurrentIdentity) -> AiModels:
    if re.fullmatch(r"name of the person", body.owner, re.IGNORECASE):
        raise invalid("Name the person who answers for this model.")

    def work(session: Session, now: datetime):
        row = session.get(AiModelRow, body.model_id)
        if (row.version if row else 0) != body.version:
            raise conflict("Somebody else changed this entry. Read it again first.")
        row = row or AiModelRow(model_id=body.model_id)
        for name in AiModelText.model_fields:
            setattr(row, name, getattr(body, name))
        row.approved_by = row.approved_at = None
        row.prompt_version = _latest_prompt(session, body.model_id)
        row.version, row.written_by, row.written_at = body.version + 1, who.user, now
        session.add(row)
        return None, {"model_id": body.model_id, "owner": body.owner, "version": row.version,
                      "prompt_version": row.prompt_version}  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_MODEL_DESCRIBED, work)
    return ai_models()


@router.post("/governance/ai-models/approval", response_model=AiModels)
def approve_model(body: AiModelApproval, who: CurrentIdentity) -> AiModels:
    """Approval records who answered for the model. It does not switch a model on or off."""

    def work(session: Session, now: datetime):
        row = session.get(AiModelRow, body.model_id)
        if row is None:
            raise missing("described model", body.model_id)
        if row.version != body.version:
            raise conflict("Somebody else changed this entry. Read it again first.")
        if row.approved_by is not None:
            raise conflict(f"{row.approved_by} approved this version already.")
        if row.written_by == who.user:
            raise conflict("You described this model, so another person must approve it.")
        row.prompt_version = _latest_prompt(session, body.model_id)
        row.approved_by, row.approved_at = who.user, now
        return None, {"model_id": body.model_id, "version": row.version,
                      "prompt_version": row.prompt_version}  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_MODEL_APPROVED, work)
    return ai_models()
