"""Spending inside a budget (M11-02), the recovery site (M12-02) and vague words in a contract.

All three are fixed rules without AI. The costs and the effect of each option are typed in by
people: exact maths on a guess is still a guess, and the page says so.
"""

import re
from bisect import bisect_right
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assets.models import AssetRow
from app.assets.store import get_assets
from app.auth.access import CurrentIdentity
from app.contracts import AuditEventType, Level
from app.contracts.common import Id, NonEmptyStr, _Contract
from app.correlation.nist import NistConfig, load_nist_config, rank, text_of
from app.correlation.risk import DEFAULT_RISK_CONFIG_PATH
from app.db import get_engine
from app.grc.models import ControlOptionRow
from app.jobs.queue import utcnow
from app.soc.common import Count, Line, Written, change, conflict, invalid, missing
from app.soc.risks import Risk, risks_of

router = APIRouter()

# ---- the budget --------------------------------------------------------------------------------

MAX_OPTIONS = 16  # every combination is tried, so the answer is the best one and not a guess
MAX_COST = 1_000_000_000
Cost = Annotated[int, Field(ge=0, le=MAX_COST)]


class Effect(_Contract):
    risk_id: int
    level_after: Level = Field(description="The level that a person expects after the option.")


class OptionInput(_Contract):
    title: Line
    cost: Cost
    effects: list[Effect] = Field(min_length=1, max_length=100)
    reason: Written = Field(description="Why the level would fall that far.")


class BudgetOption(OptionInput):
    option_id: int
    added_by: NonEmptyStr
    chosen: bool
    saved: Count = Field(description="Points of risk it takes away when it is the only one.")


class PlanRisk(_Contract):
    risk_id: int
    title: NonEmptyStr
    asset_id: str | None
    before: Level
    after: Level


class BudgetPlan(_Contract):
    """The combination with the largest fall of risk inside the budget; the cheapest one of them.
    Points are the scores of the five levels (0, 20, 50, 80, 100). Projected, never achieved."""

    budget: Cost
    options: list[BudgetOption]
    spent: Cost
    points_before: Count
    points_after: Count
    risks: list[PlanRisk] = Field(description="The open risks on the register.")
    max_options: Count


def best_choice(
    budget: int, costs: list[int], effects: list[dict[int, int]], before: dict[int, int]
) -> tuple[int, ...]:
    """Indices of the best options: the most points saved, then the lowest cost, then the first
    ones. `effects` gives the points left for each risk; two options on one risk do not add up,
    the lower result counts."""
    best: tuple[tuple[int, int], tuple[int, ...]] = ((0, 0), ())
    states: list[tuple[int, dict[int, int], tuple[int, ...]]] = [(0, {}, ())]
    for index, (cost, effect) in enumerate(zip(costs, effects, strict=True)):
        grown = []
        for spent, left, chosen in states:
            if spent + cost > budget:
                continue
            merged = dict(left)
            for risk, points in effect.items():
                merged[risk] = min(points, merged.get(risk, before[risk]))
            grown.append((spent + cost, merged, (*chosen, index)))
        for spent, left, chosen in grown:
            saved = sum(before[risk] - points for risk, points in left.items())
            if (saved, -spent) > best[0]:
                best = ((saved, -spent), chosen)
        states += grown
    return best[1]


def _open_risks(session: Session) -> dict[int, Risk]:
    today = utcnow().date()
    return {r.risk_id: r for r in risks_of(session, today) if r.state != "closed"}


def _plan(session: Session, budget: int) -> BudgetPlan:
    table: NistConfig = load_nist_config(DEFAULT_RISK_CONFIG_PATH)
    score = table.scores
    risks = _open_risks(session)
    before = {key: score[r.level] for key, r in risks.items()}
    rows = session.scalars(select(ControlOptionRow).order_by(ControlOptionRow.option_id)).all()
    # A risk that was closed or has fallen since cannot be saved again.
    effects = [
        {
            e["risk_id"]: score[Level(e["level_after"])]
            for e in row.effects
            if e["risk_id"] in before and score[Level(e["level_after"])] < before[e["risk_id"]]
        }
        for row in rows
    ]
    chosen = best_choice(budget, [r.cost for r in rows], effects, before)
    after = {key: r.level for key, r in risks.items()}
    for index in chosen:
        for effect in rows[index].effects:
            risk, level = effect["risk_id"], Level(effect["level_after"])
            if risk in after and rank(level) < rank(after[risk]):
                after[risk] = level
    return BudgetPlan(
        budget=budget,
        options=[
            BudgetOption(
                option_id=row.option_id,
                title=row.title,
                cost=row.cost,
                effects=[Effect(**e) for e in row.effects],
                reason=row.reason,
                added_by=row.added_by,
                chosen=index in chosen,
                saved=sum(before[risk] - left for risk, left in effects[index].items()),
            )
            for index, row in enumerate(rows)
        ],
        spent=sum(rows[index].cost for index in chosen),
        points_before=sum(before.values()),
        points_after=sum(score[level] for level in after.values()),
        risks=[
            PlanRisk(
                risk_id=key, title=r.title, asset_id=r.asset_id, before=r.level, after=after[key]
            )
            for key, r in sorted(risks.items(), key=lambda i: (-rank(i[1].level), i[0]))
        ],
        max_options=MAX_OPTIONS,
    )


@router.get("/governance/budget", response_model=BudgetPlan)
def budget_plan(budget: Annotated[int, Query(ge=0, le=MAX_COST)] = 0) -> BudgetPlan:
    with Session(get_engine()) as session:
        return _plan(session, budget)


@router.post("/governance/options", status_code=201, response_model=BudgetPlan)
def add_option(body: OptionInput, who: CurrentIdentity) -> BudgetPlan:
    def work(session: Session, now: datetime):
        rows = session.scalars(select(ControlOptionRow)).all()
        if len(rows) >= MAX_OPTIONS:
            raise conflict(f"At most {MAX_OPTIONS} options are compared. Remove one first.")
        risks = _open_risks(session)
        seen = set()
        for effect in body.effects:
            risk = risks.get(effect.risk_id)
            if risk is None:
                raise missing("open risk", f"R-{effect.risk_id}")
            if effect.risk_id in seen:
                raise invalid(f"R-{effect.risk_id} is named twice.")
            seen.add(effect.risk_id)
            if rank(effect.level_after) >= rank(risk.level):
                raise invalid(
                    f"R-{effect.risk_id} is {text_of(risk.level)} now, so the option must bring it "
                    "lower."
                )
        row = ControlOptionRow(**body.model_dump(mode="json"), added_by=who.user, added_at=now)
        session.add(row)
        session.flush()
        return None, {"option_id": row.option_id, "title": body.title, "cost": body.cost,
                      "change": "added"}  # fmt: skip

    change(who, AuditEventType.GOVERNANCE_OPTION_CHANGED, work)
    return budget_plan()


@router.delete("/governance/options/{option_id}", response_model=BudgetPlan)
def remove_option(option_id: int, who: CurrentIdentity) -> BudgetPlan:
    def work(session: Session, now: datetime):
        row = session.get(ControlOptionRow, option_id)
        if row is None:
            raise missing("option", option_id)
        session.delete(row)
        return None, {"option_id": option_id, "title": row.title, "change": "removed"}

    change(who, AuditEventType.GOVERNANCE_OPTION_CHANGED, work)
    return budget_plan()


# ---- the recovery site -------------------------------------------------------------------------

Site = Literal["cold", "warm", "hot", "mirrored"]
SITES: tuple[Site, ...] = ("cold", "warm", "hot", "mirrored")  # cheapest first
SITE_TEXT: dict[Site, str] = {
    "cold": "An empty room with power and lines. Machines and data are brought there: days.",
    "warm": "Machines wait there, the data is restored from a copy: hours to a day.",
    "hot": "A running copy with fresh data that takes over: minutes to a few hours.",
    "mirrored": "Two places work at the same time, so one can stop at any moment.",
}
# The slowest site that still fits: maximum downtime in minutes, from this value upwards.
# Our own limits, made from the usual meaning of the four kinds; a supplier's offer can differ.
FITS: tuple[tuple[int, Site], ...] = ((4321, "cold"), (1440, "warm"), (61, "hot"), (0, "mirrored"))


class SiteAdvice(_Contract):
    asset_id: Id
    business_function: NonEmptyStr
    max_downtime_minutes: int
    recovery_point_minutes: int | None
    site: Site
    reason: NonEmptyStr
    shared: bool = Field(description="A place shared with other companies is enough.")
    affordable: bool
    problem: str | None = Field(description="What follows when the budget does not reach it.")


class RecoverySites(_Contract):
    """By fixed limits on the maximum downtime and the recovery point; the prices are not ICD's."""

    limit: Site = Field(description="The most expensive kind that the budget allows.")
    sites: dict[Site, NonEmptyStr]
    items: list[SiteAdvice]
    without_profile: list[NonEmptyStr]


def site_for(max_downtime: int, recovery_point: int | None) -> tuple[Site, str]:
    site = next(site for least, site in FITS if max_downtime >= least)
    reason = f"It may be down for {max_downtime} minutes."
    if recovery_point is not None and recovery_point <= 15 and SITES.index(site) < 2:
        site = "hot"
        reason += f" Only {recovery_point} minutes of data may be lost, so the copy must be live."
    return site, reason


@router.get("/governance/recovery-sites", response_model=RecoverySites)
def recovery_sites(limit: Site = "mirrored") -> RecoverySites:
    with Session(get_engine()) as session:
        ids = session.scalars(select(AssetRow.asset_id).order_by(AssetRow.asset_id)).all()
        assets = get_assets(session, ids)
    items = []
    for asset in assets:
        if asset.profile is None:
            continue
        downtime = asset.profile.max_downtime_minutes
        site, reason = site_for(downtime, asset.recovery_point_minutes)
        affordable = SITES.index(site) <= SITES.index(limit)
        items.append(
            SiteAdvice(
                asset_id=asset.asset_id,
                business_function=asset.business_function,
                max_downtime_minutes=downtime,
                recovery_point_minutes=asset.recovery_point_minutes,
                site=site,
                reason=reason,
                shared=site == "cold" and asset.environment != "production",
                affordable=affordable,
                problem=None
                if affordable
                else f"A {limit} site is too slow for it. Raise the budget, or let the business "
                "owner accept a longer downtime and the Risk Owner sign the risk.",
            )
        )
    items.sort(key=lambda i: (-SITES.index(i.site), i.max_downtime_minutes, i.asset_id))
    return RecoverySites(
        limit=limit,
        sites=SITE_TEXT,
        items=items,
        without_profile=[a.asset_id for a in assets if a.profile is None],
    )


# ---- the contract of a supplier ----------------------------------------------------------------

# (words, why it cannot be enforced, what to ask for); \s+ is put in for every space
VAGUE = (
    (("(?:commercially )?reasonable (?:efforts?|endeavou?rs|measures|steps)",
      "best (?:efforts?|endeavou?rs)"),
     "Nobody can prove that an effort was not made.", "A number that is reached or missed."),
    (("as soon as (?:reasonably |practicably )?(?:possible|practicable)", "promptly",
      "without undue delay", "in a timely (?:manner|fashion)", "timely"),
     "It names no time.", "A number of minutes or hours."),
    (("(?:where|if|when|to the extent|as far as) (?:(?:reasonably|commercially) )?"
      "(?:possible|practicable|feasible)",),
     "The supplier decides alone when it applies.", "Say in which cases it does not apply."),
    (("from time to time", "periodic(?:ally)?", "regular(?:ly)?"),
     "It does not say how often.", "An interval, such as every month."),
    (("high availability", "highly available", "industry[- ]standard", "state[- ]of[- ]the[- ]art",
      "adequate", "appropriate (?:security|measures|safeguards)", "sufficient"),
     "It has no measure.", "The figure or the standard, with its version."),
    (("(?:at|in) its (?:sole )?(?:discretion|choice)",
      "reserves? the right to (?:change|modify|suspend)"),
     "The supplier can change the promise alone.", "A change needs your written consent."),
    (("(?:shall be|are|is) (?:the |your )?(?:sole|only|exclusive)(?: and exclusive)? "
      "remed(?:y|ies)",
      "no liability", "not (?:be )?liable"),
     "Your loss is not covered.", "A penalty that fits the loss, and the right to leave."),
    (("target(?:s|ed)? (?:uptime|availability|response)", "aims? to", "strives? to",
      "intends? to"),
     "A target is not a promise.", "The word shall, with a number."),
)  # fmt: skip
TIME = r"\d+\s*(?:minutes?|hours?|days?)"
# (what must be there, how it is recognised, why)
NEEDED = (
    ("Uptime as a number", r"\d{2}(?:[.,]\d+)?\s*%",
     "Without a number no outage is a breach of the contract."),
    ("Recovery time", rf"recovery time|RTO\b|restore[^.]{{0,60}}{TIME}",
     "It must be shorter than your maximum downtime."),
    ("Recovery point", rf"recovery point|RPO\b|data loss[^.]{{0,60}}{TIME}",
     "It says how much data can be lost."),
    ("Time to report a security incident",
     rf"(?:breach|incident)[^.]{{0,120}}{TIME}|{TIME}[^.]{{0,120}}(?:breach|incident)",
     "You have 72 hours for your own report, so the supplier needs fewer."),
    ("Penalty when a promise is missed", r"penalt(?:y|ies)|service credits?|liquidated damages",
     "A promise without a result is a wish."),
    ("Right to check the supplier", r"right to audit|audit rights?|may audit|inspect",
     "You must be able to look, not only to believe."),
    ("Rules for the supplier's own suppliers", r"sub-?contract|sub-?processor",
     "Your data can end with a company you do not know."),
    ("Return and deletion of data at the end",
     r"(?:return|delet|destr|eras)[^.]{0,80}data|data[^.]{0,80}(?:return|delet|destr|eras)",
     "Otherwise your data stays there after the contract."),
)  # fmt: skip
_VAGUE = [
    (re.compile(rf"\b(?:{'|'.join(words)})\b".replace(" ", r"\s+"), re.IGNORECASE), why, better)
    for words, why, better in VAGUE
]
_NEEDED = [(name, re.compile(p, re.IGNORECASE), why) for name, p, why in NEEDED]


class ContractInput(_Contract):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200_000)]


class VagueClause(_Contract):
    line: int
    words: NonEmptyStr
    sentence: NonEmptyStr
    why: NonEmptyStr
    better: NonEmptyStr


class MissingClause(_Contract):
    what: NonEmptyStr
    why: NonEmptyStr


class ContractCheck(_Contract):
    """Fixed rules for English texts. The text is not stored. It is no legal advice."""

    vague: list[VagueClause] = Field(max_length=200)
    missing: list[MissingClause]
    found: list[NonEmptyStr]


def check_contract(text: str) -> ContractCheck:
    joined = " ".join(text.split())
    vague = []
    starts = [0, *(m.end() for m in re.finditer("\n", text))]
    for pattern, why, better in _VAGUE:
        for match in pattern.finditer(text):
            line = bisect_right(starts, match.start())
            left = max(text.rfind(".", 0, match.start()) + 1, match.start() - 200)
            right = text.find(".", match.end())
            right = min(len(text) if right < 0 else right + 1, match.end() + 200)
            vague.append(
                VagueClause(
                    line=line,
                    words=" ".join(match.group().split()),
                    sentence=" ".join(text[left:right].split()),
                    why=why,
                    better=better,
                )
            )
    vague.sort(key=lambda v: v.line)
    there = {name for name, pattern, _ in _NEEDED if pattern.search(joined)}
    return ContractCheck(
        vague=vague[:200],
        missing=[MissingClause(what=n, why=why) for n, _, why in _NEEDED if n not in there],
        found=[name for name, _, _ in _NEEDED if name in there],
    )


@router.post("/governance/contract-check", response_model=ContractCheck)
def contract_check(body: ContractInput) -> ContractCheck:
    return check_contract(body.text)
