"""What the platform can say about itself: set-up, blind spots, and the controls it can prove.

Every line is worked out from the database when it is read. What ICD cannot see from inside, such
as a backup on another machine, is "unknown" and says who has to check it; it is never "ok".
"""

from collections import Counter
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.models import AnalysisReportRow
from app.api.schemas import LIVE_SOURCES
from app.assets.models import AssetIdentifierRow, AssetRow
from app.audit.verify import verify
from app.auth.access import CurrentIdentity, auth_mode
from app.auth.models import SessionRow, UserRow
from app.auth.permissions import Permission, allowed
from app.contracts import AuditEventType, UserRole
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.db import get_engine
from app.detection.rules import active_rules
from app.incidents.models import IncidentRow
from app.ingest.registry import DATASET_NAMES
from app.jobs.queue import utcnow
from app.models import EventRow, UploadRow
from app.response.models import AuditRow, IncidentLifecycleRow, ResponseActionRow
from app.soc.common import FINISHED, Written, change, invalid, missing
from app.soc.detections import disabled_rules
from app.soc.models import (
    AccessReviewRow,
    ConnectorRow,
    IndicatorRow,
    PlaybookRow,
    VulnerabilityRow,
)

router = APIRouter()

State = Literal["ok", "attention", "unknown"]
STALE_ACCOUNT_DAYS = 45
REVIEW_EVERY_DAYS = 90
QUIET_SOURCE_DAYS = 2


class SetupStep(_Contract):
    key: NonEmptyStr
    title: NonEmptyStr
    done: bool
    detail: NonEmptyStr
    page: NonEmptyStr = Field(description="Where to do it.")


class Setup(_Contract):
    steps: list[SetupStep]


def _n(count: int, one: str, many: str = "") -> str:
    """A count with its noun: `1 asset is`, `2 assets are`."""
    return f"{count} {one if count == 1 else many or one + 's'}"


@router.get("/setup", response_model=Setup)
def setup() -> Setup:
    with Session(get_engine()) as session:

        def count(model, *where) -> int:
            return session.scalar(select(func.count()).select_from(model).where(*where)) or 0

        roles = Counter(session.scalars(select(UserRow.role).where(~UserRow.disabled)))
        assets, live = (
            count(AssetRow),
            count(UploadRow, UploadRow.dataset_id.in_([s.value for s in LIVE_SOURCES])),
        )
        push = count(ConnectorRow, ConnectorRow.kind == "push", ConnectorRow.enabled)
        out = count(ConnectorRow, ConnectorRow.kind == "webhook", ConnectorRow.enabled)
        model = count(AnalysisReportRow, AnalysisReportRow.generated_by.in_(("local", "hpc")))
        playbooks = count(PlaybookRow, PlaybookRow.enabled)
    analysts = roles[UserRole.SOC_ANALYST.value]
    return Setup(
        steps=[
            SetupStep(
                key="accounts",
                title="Create accounts for the team",
                done=analysts > 0,
                detail=f"{_n(sum(roles.values()), 'active account')}, "
                f"{_n(analysts, 'Security Analyst')}. "
                "Only a Security Analyst can approve a response.",
                page="/users",
            ),
            SetupStep(
                key="assets",
                title="Register your servers and computers",
                done=assets > 0,
                detail=f"{_n(assets, 'asset')}. Without them every response waits for a person, "
                "and the risk score cannot tell a test machine from a payment server.",
                page="/assets",
            ),
            SetupStep(
                key="logs",
                title="Send the first log",
                done=live > 0,
                detail=f"{_n(live, 'upload')} of a live log source.",
                page="/upload",
            ),
            SetupStep(
                key="push",
                title="Let servers send their logs by themselves",
                done=push > 0,
                detail=f"{_n(push, 'push connector is', 'push connectors are')} switched on.",
                page="/connectors",
            ),
            SetupStep(
                key="model",
                title="Connect a language model",
                done=model > 0,
                detail=f"{_n(model, 'report was', 'reports were')} written by a real model."
                if model
                else "No report was written by a real model yet. ICD detects, scores and "
                "correlates without one.",
                page="/ai-analysis",
            ),
            SetupStep(
                key="playbooks",
                title="Write down how you respond",
                done=playbooks > 0,
                detail=f"{_n(playbooks, 'playbook is', 'playbooks are')} in use.",
                page="/playbooks",
            ),
            SetupStep(
                key="webhook",
                title="Send notifications to your chat",
                done=out > 0,
                detail=f"{_n(out, 'webhook is', 'webhooks are')} switched on.",
                page="/connectors",
            ),
        ]
    )


# ---- coverage advisor ------------------------------------------------------------------------


class Advice(_Contract):
    key: NonEmptyStr
    severity: Literal["high", "medium", "low"]
    title: NonEmptyStr
    detail: NonEmptyStr
    page: NonEmptyStr


class AdviceList(_Contract):
    items: list[Advice] = Field(description="Most important first. Empty: nothing was found.")
    checked: list[NonEmptyStr] = Field(description="What was looked at.")


@router.get("/advice", response_model=AdviceList)
def advice(who: CurrentIdentity) -> AdviceList:
    names_shown = allowed(who.role, Permission.READ_INCIDENTS)
    now = utcnow()
    rules = active_rules()
    live = sorted(s.value for s in LIVE_SOURCES)
    names = {source.value: name for source, name in DATASET_NAMES.items()}
    found: list[Advice] = []
    with Session(get_engine()) as session:
        last = dict(
            session.execute(
                select(UploadRow.dataset_id, func.max(UploadRow.received_at))
                .where(UploadRow.dataset_id.in_(live))
                .group_by(UploadRow.dataset_id)
            ).all()
        )
        for source in live:
            looks = [r for r in rules.rules if source in r.sources]
            what = _n(len(looks), "rule reads", "rules read") if looks else "ICD reads"
            if source not in last:
                found.append(
                    Advice(
                        key=f"missing-{source}",
                        severity="high" if looks else "medium",
                        title=f"No {names[source]} has ever arrived",
                        detail=f"{what} this log, so what they look for cannot be seen.",
                        page="/connectors",
                    )
                )
            elif last[source] < now - timedelta(days=QUIET_SOURCE_DAYS):
                found.append(
                    Advice(
                        key=f"quiet-{source}",
                        severity="medium",
                        title=f"{names[source]} has gone quiet",
                        detail=f"The last one arrived on {last[source]:%Y-%m-%d %H:%M} UTC.",
                        page="/connectors",
                    )
                )
        known = select(func.lower(AssetIdentifierRow.value)).where(
            AssetIdentifierRow.valid_to.is_(None)
        )
        unknown = session.execute(
            select(EventRow.host, func.count())
            .where(
                EventRow.suspicious,
                EventRow.host.is_not(None),
                EventRow.dataset_id.in_(live),
                func.lower(EventRow.host).not_in(known),
            )
            .group_by(EventRow.host)
            .order_by(func.count().desc())
            .limit(6)
        ).all()
        if unknown:
            more = " and more" if len(unknown) > 5 else ""
            shown = (  # names from the logs are for those who may read incidents
                ", ".join(host for host, _ in unknown[:5])
                if names_shown
                else _n(min(len(unknown), 5), "host")
            )
            found.append(
                Advice(
                    key="unregistered-hosts",
                    severity="high",
                    title="Suspicious activity on hosts that are not registered",
                    detail=f"{shown}{more}. Their importance is unknown, so the risk score takes "
                    "the careful value and no response can run by itself.",
                    page="/assets",
                )
            )
        for rule_id in sorted(disabled_rules(session)):
            rule = next((r for r in rules.rules if r.id == rule_id), None)
            if rule is not None:
                found.append(
                    Advice(
                        key=f"off-{rule_id}",
                        severity="medium",
                        title=f'The rule "{rule.title}" is switched off',
                        detail="What it looks for raises no alert.",
                        page="/rules",
                    )
                )
        weak = session.scalar(
            select(func.count(func.distinct(VulnerabilityRow.asset_id)))
            .join(AssetRow, AssetRow.asset_id == VulnerabilityRow.asset_id)
            .where(
                VulnerabilityRow.status == "open",
                VulnerabilityRow.severity.in_(("critical", "high")),
                AssetRow.criticality_tier <= 2,
            )
        )
        if weak:
            found.append(
                Advice(
                    key="weak-critical",
                    severity="high",
                    title=f"{_n(weak, 'important asset has', 'important assets have')} a "
                    "serious open vulnerability",
                    detail="Tier 1 or 2 with a critical or high one that is neither fixed nor "
                    "accepted.",
                    page="/vulnerabilities",
                )
            )
        old = session.scalar(
            select(func.count())
            .select_from(IndicatorRow)
            .where(IndicatorRow.active, IndicatorRow.valid_until < now)
        )
        if old:
            found.append(
                Advice(
                    key="old-indicators",
                    severity="low",
                    title=f"{_n(old, 'indicator is', 'indicators are')} past the end date",
                    detail="They no longer mark incidents. Retire or renew them.",
                    page="/threat-intel",
                )
            )
    order = {"high": 0, "medium": 1, "low": 2}
    return AdviceList(
        items=sorted(found, key=lambda a: (order[a.severity], a.key)),
        checked=[
            "Which live log sources arrive, and how recently",
            "Suspicious hosts that are not in the asset register",
            "Detection rules that are switched off",
            "Serious vulnerabilities on tier 1 and 2 assets",
            "Indicators past their date",
        ],
    )


# ---- compliance ------------------------------------------------------------------------------


class Control(_Contract):
    key: NonEmptyStr
    title: NonEmptyStr
    state: State
    finding: NonEmptyStr
    iso_27001: list[NonEmptyStr] = Field(description="Related Annex A controls, 2022 edition.")
    nist_csf: list[NonEmptyStr] = Field(description="Related CSF 2.0 categories.")


class Compliance(_Contract):
    """Evidence for an auditor's own judgement. ICD certifies nothing."""

    checked_at: UtcDatetime
    controls: list[Control]


@router.get("/compliance", response_model=Compliance)
def compliance() -> Compliance:
    engine, now = get_engine(), utcnow()
    chain = verify(engine)
    controls: list[Control] = []

    def add(key, title, good: bool | None, finding, iso, csf) -> None:
        state: State = "unknown" if good is None else "ok" if good else "attention"
        controls.append(
            Control(key=key, title=title, state=state, finding=finding, iso_27001=iso, nist_csf=csf)
        )

    with Session(engine) as session:

        def count(model, *where) -> int:
            return session.scalar(select(func.count()).select_from(model).where(*where)) or 0

        session_mode = auth_mode() == "session"
        add(
            "login", "Everybody signs in with their own account", session_mode,
            "Sign-in is required and five roles separate the duties."
            if session_mode
            else "Development mode: there is no sign-in.",
            ["A.5.15", "A.8.5"], ["PR.AA"],
        )  # fmt: skip
        add(
            "mfa", "A second factor at sign-in", False,
            "ICD has no second factor yet. Protect the address with your VPN or reverse proxy.",
            ["A.8.5"], ["PR.AA"],
        )  # fmt: skip
        stale = [a for a in _accounts(session, now) if a.attention]
        add(
            "access-review", "Accounts are reviewed", not stale,
            f"Unused, or without a review in the last {REVIEW_EVERY_DAYS} days: "
            f"{_n(len(stale), 'active account')}."
            if stale
            else f"Every active account was reviewed in the last {REVIEW_EVERY_DAYS} days.",
            ["A.5.18"], ["PR.AA"],
        )  # fmt: skip
        add(
            "audit", "The audit trail is complete and unchanged", chain.ok,
            f"{_n(chain.checked, 'record')} checked just now; the chain of hashes holds."
            if chain.ok
            else f"The chain of hashes is broken: {_n(len(chain.problems), 'problem')}.",
            ["A.8.15", "A.5.28"], ["PR.PS", "RS.AN"],
        )  # fmt: skip
        views = count(AuditRow, AuditRow.event_type == AuditEventType.RAW_RECORD_VIEWED.value)
        add(
            "raw", "Reading log lines leaves a trace", True,
            f"Only three roles may read log lines. Recorded so far: {_n(views, 'reading')}.",
            ["A.5.33", "A.8.11"], ["PR.DS"],
        )  # fmt: skip
        assets = count(AssetRow)
        add(
            "assets", "Assets are registered with an owner", assets > 0,
            f"{_n(assets, 'asset is', 'assets are')} registered, "
            "each with an owner and a criticality.",
            ["A.5.9"], ["ID.AM"],
        )  # fmt: skip
        recent = count(
            UploadRow,
            UploadRow.dataset_id.in_([s.value for s in LIVE_SOURCES]),
            UploadRow.received_at > now - timedelta(days=QUIET_SOURCE_DAYS),
        )
        add(
            "monitoring", "Logs arrive and are checked", recent > 0,
            f"{_n(recent, 'live log file')} arrived "
            f"in the last {QUIET_SOURCE_DAYS} days.",
            ["A.8.16"], ["DE.CM", "DE.AE"],
        )  # fmt: skip
        still = session.scalar(
            select(func.count())
            .select_from(IncidentRow)
            .outerjoin(
                IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
            )
            .where(
                IncidentRow.created_at < now - timedelta(days=7),
                func.coalesce(IncidentLifecycleRow.status, "new").not_in(FINISHED),
            )
        ) or 0  # fmt: skip
        add(
            "incidents", "Incidents are decided and closed", still == 0,
            f"Open for more than 7 days: {_n(still, 'incident')}.",
            ["A.5.25", "A.5.26"], ["RS.MA"],
        )  # fmt: skip
        real = count(ResponseActionRow, ~ResponseActionRow.simulated)
        add(
            "response", "No action runs without a person or a written rule", real == 0,
            f"{_n(count(ResponseActionRow), 'action is', 'actions are')} recorded, "
            f"{real} of them not simulated. ICD itself changes no real system.",
            ["A.5.26"], ["RS.MI"],
        )  # fmt: skip
        serious = count(
            VulnerabilityRow,
            VulnerabilityRow.status == "open",
            VulnerabilityRow.severity.in_(("critical", "high")),
        )
        listed = count(VulnerabilityRow)
        add(
            "vulnerabilities", "Known weaknesses are handled", None if not listed else serious == 0,
            f"Open and critical or high: {serious}."
            if listed
            else "No vulnerability was ever entered or imported, so nothing can be said.",
            ["A.8.8"], ["ID.RA"],
        )  # fmt: skip
        threats = count(IndicatorRow, IndicatorRow.purpose == "threat", IndicatorRow.active)
        add(
            "intel", "Threat intelligence is used", threats > 0,
            f"{_n(threats, 'indicator is', 'indicators are')} compared with the logs.",
            ["A.5.7"], ["ID.RA"],
        )  # fmt: skip
    add(
        "backup", "Backups exist and can be restored", None,
        "ICD cannot see your backups from inside. The administrator checks them with "
        "docs/deployment.md.",
        ["A.8.13"], ["PR.DS", "RC.RP"],
    )  # fmt: skip
    return Compliance(checked_at=now, controls=controls)


# ---- access review ---------------------------------------------------------------------------


class ReviewedAccount(_Contract):
    username: NonEmptyStr
    role: UserRole
    disabled: bool
    created_at: UtcDatetime
    last_seen_at: UtcDatetime | None = Field(description="Of the sessions that ICD still holds.")
    reviewed_at: UtcDatetime | None
    reviewed_by: str | None
    outcome: Literal["keep", "change"] | None
    note: str | None
    attention: list[NonEmptyStr] = Field(description="Why somebody should look at it.")


class AccessReview(_Contract):
    items: list[ReviewedAccount]


class AccessReviewInput(_Contract):
    username: Id
    outcome: Literal["keep", "change"]
    note: Written | None = None


def _accounts(session: Session, now) -> list[ReviewedAccount]:
    seen = dict(
        session.execute(
            select(SessionRow.username, func.max(SessionRow.last_seen_at)).group_by(
                SessionRow.username
            )
        ).all()
    )
    reviews: dict[str, AccessReviewRow] = {}
    for row in session.scalars(select(AccessReviewRow).order_by(AccessReviewRow.review_id)):
        reviews[row.username] = row
    found = []
    for user in session.scalars(select(UserRow).order_by(UserRow.username)):
        review, last = reviews.get(user.username), seen.get(user.username)
        why: list[str] = []
        if not user.disabled:
            if (last or user.created_at) < now - timedelta(days=STALE_ACCOUNT_DAYS):
                why.append(f"Not used for more than {STALE_ACCOUNT_DAYS} days")
            if review is None:
                why.append("Never reviewed")
            elif review.reviewed_at < now - timedelta(days=REVIEW_EVERY_DAYS):
                why.append(f"Last review is older than {REVIEW_EVERY_DAYS} days")
            elif review.role != user.role:
                why.append("The role changed after the last review")
            elif review.outcome == "change":
                why.append("The last review asked for a change")
        found.append(
            ReviewedAccount(
                username=user.username,
                role=user.role,
                disabled=user.disabled,
                created_at=user.created_at,
                last_seen_at=last,
                reviewed_at=review.reviewed_at if review else None,
                reviewed_by=review.reviewed_by if review else None,
                outcome=review.outcome if review else None,
                note=review.note if review else None,
                attention=why,
            )
        )
    return found


@router.get("/access-review", response_model=AccessReview)
def access_review() -> AccessReview:
    with Session(get_engine()) as session:
        return AccessReview(items=_accounts(session, utcnow()))


@router.post("/access-review", status_code=201, response_model=AccessReview)
def record_review(body: AccessReviewInput, who: CurrentIdentity) -> AccessReview:
    """Records the judgement. The account itself is changed on the Users page."""
    if body.outcome == "change" and body.note is None:
        raise invalid("Say what has to change.")

    def work(session: Session, now):
        user = session.get(UserRow, body.username)
        if user is None:
            raise missing("account", body.username)
        session.add(
            AccessReviewRow(
                username=user.username,
                role=user.role,
                outcome=body.outcome,
                note=body.note,
                reviewed_by=who.user,
                reviewed_at=now,
            )
        )
        details = {"username": user.username, "role": user.role, "outcome": body.outcome}
        return None, {**details, "note": body.note}

    change(who, AuditEventType.ACCESS_REVIEWED, work)
    return access_review()
