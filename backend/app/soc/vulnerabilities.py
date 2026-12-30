"""Known weaknesses of registered assets, typed in or imported from a scanner's CSV.

Only a verified one can change a risk: a person checked that it is real and wrote down how, and the
attack uses it (app/assets/weakness.py). Then the undecided incidents of the asset are rated again
in the same transaction. CVSS and EPSS are shown and never used.
"""

import csv
import re
from collections.abc import Iterable
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import Field, StringConstraints
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.api.incidents import EngineDep
from app.assets.models import AssetIdentifierRow, AssetRow
from app.assets.schemas import ImportProblem
from app.assets.store import get_assets
from app.auth.access import CurrentIdentity
from app.auth.service import Identity
from app.contracts import AuditEventType, Severity
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.contracts.event import SEVERITY_ORDER
from app.db import get_engine
from app.incidents.rerate import rerate_asset
from app.response.engine import ResponseEngine
from app.settings import get_settings
from app.soc.common import Count, Line, Short, Written, change, conflict, invalid, missing
from app.soc.models import VulnerabilityRow
from app.soc.risks import weakness_changed
from app.soc.weaknesses import attack_options

router = APIRouter()

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 20_000
# A flaw in the company's own code has no CVE, so its CWE class names it.
_ID = r"(?:CVE-\d{4}-\d{4,7}|CWE-\d{1,5})"
CVE = re.compile(_ID)
Cve = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=rf"(?i)^{_ID}$")
]
Attacks = Annotated[
    list[Short],
    Field(max_length=30, description="IDs from `attack_options`: the attacks that use it."),
]
Status = Literal["open", "accepted", "fixed"]


class Vulnerability(_Contract):
    vulnerability_id: int
    asset_id: Id
    criticality_tier: int
    cve: NonEmptyStr
    title: NonEmptyStr
    severity: Severity
    cvss: float | None
    epss: float | None = Field(
        description="Chance of exploitation in 30 days, by FIRST. Shown only."
    )
    epss_on: date | None
    status: Status
    note: str | None
    source: NonEmptyStr
    found_on: date
    fixed_on: date | None
    attacks: list[str] = Field(description="Detection rules or techniques that use it.")
    evidence: str | None = Field(description="How a person checked that it is real.")
    verified_by: str | None = Field(description="Null: reported, not checked; it changes no risk.")
    verified_at: UtcDatetime | None
    updated_by: NonEmptyStr
    updated_at: UtcDatetime


class AttackOption(_Contract):
    id: NonEmptyStr
    title: NonEmptyStr


class VulnerabilityPage(_Contract):
    items: list[Vulnerability]
    attack_options: list[AttackOption]
    total: Count
    open_by_severity: dict[Severity, Count]
    open_critical_assets: Count = Field(description="Tier 1 and 2 assets with an open one.")
    limit: Count
    offset: Count


class VulnerabilityInput(_Contract):
    asset_id: Id
    cve: Cve
    title: Line
    severity: Severity
    cvss: float | None = Field(default=None, ge=0, le=10)
    epss: float | None = Field(default=None, ge=0, le=1)
    source: Short
    found_on: date | None = None


class Verification(_Contract):
    """`verified` false takes it back."""

    verified: bool
    evidence: Written | None = Field(default=None, description="Needed to verify.")
    attacks: Attacks = []


class VulnerabilityChange(_Contract):
    status: Status
    fixed_on: date | None = Field(
        default=None, description="Day of the repair; default today. Earlier attacks still count."
    )
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class VulnerabilityImport(_Contract):
    """All or nothing: with a problem, nothing is written. A fixed one that is found again is
    open again and has to be verified again; an accepted one stays accepted. A file without the
    columns verified, evidence and attacks leaves what a person verified as it is."""

    applied: bool
    created: Count
    updated: Count
    unchanged: Count
    problems: list[ImportProblem]


def severity_of(cvss: float) -> Severity:
    """The CVSS v3.1 rating scale."""
    for least, severity in ((9.0, "critical"), (7.0, "high"), (4.0, "medium"), (0.1, "low")):
        if cvss >= least:
            return Severity(severity)
    return Severity.INFO


def _shape(row: VulnerabilityRow, tier: int) -> Vulnerability:
    names = set(Vulnerability.model_fields) - {"criticality_tier"}
    return Vulnerability(**{n: getattr(row, n) for n in names}, criticality_tier=tier)


_WITH_TIER = select(VulnerabilityRow, AssetRow.criticality_tier).join(
    AssetRow, AssetRow.asset_id == VulnerabilityRow.asset_id
)


@router.get("/vulnerabilities", response_model=VulnerabilityPage)
def list_vulnerabilities(
    status: Status | None = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    verified: Annotated[bool | None, Query(description="Only checked, or only unchecked.")] = None,
    asset_id: Annotated[str | None, Query(max_length=128)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> VulnerabilityPage:
    """The most serious first, and among equals the most critical asset first."""
    query = _WITH_TIER
    if status is not None:
        query = query.where(VulnerabilityRow.status == status)
    if severity:
        query = query.where(VulnerabilityRow.severity.in_([s.value for s in severity]))
    if verified is not None:
        query = query.where(VulnerabilityRow.verified_at.is_not(None) == verified)
    if asset_id is not None:
        query = query.where(VulnerabilityRow.asset_id == asset_id)
    if q and (text := q.strip()):
        query = query.where(
            or_(
                VulnerabilityRow.cve.icontains(text, autoescape=True),
                VulnerabilityRow.title.icontains(text, autoescape=True),
                VulnerabilityRow.asset_id.icontains(text, autoescape=True),
            )
        )
    rank = case({s.value: n for n, s in enumerate(SEVERITY_ORDER)}, value=VulnerabilityRow.severity)
    is_open = VulnerabilityRow.status == "open"
    with Session(get_engine()) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = session.execute(
            query.order_by(rank, AssetRow.criticality_tier, VulnerabilityRow.vulnerability_id)
            .limit(limit)
            .offset(offset)
        ).all()
        counts = dict(
            session.execute(
                select(VulnerabilityRow.severity, func.count())
                .where(is_open)
                .group_by(VulnerabilityRow.severity)
            ).all()
        )
        critical = session.scalar(
            select(func.count(func.distinct(VulnerabilityRow.asset_id)))
            .join(AssetRow, AssetRow.asset_id == VulnerabilityRow.asset_id)
            .where(is_open, AssetRow.criticality_tier <= 2)
        )
    return VulnerabilityPage(
        items=[_shape(row, tier) for row, tier in rows],
        attack_options=[AttackOption(id=i, title=t) for i, t in attack_options().items()],
        total=total,
        open_by_severity={s: counts.get(s.value, 0) for s in SEVERITY_ORDER},
        open_critical_assets=critical or 0,
        limit=limit,
        offset=offset,
    )


def _one(vulnerability_id: int) -> Vulnerability:
    with Session(get_engine()) as session:
        row, tier = session.execute(
            _WITH_TIER.where(VulnerabilityRow.vulnerability_id == vulnerability_id)
        ).one()
        return _shape(row, tier)


def _rate_again(
    session: Session, asset_ids: Iterable[str], now: datetime, response: ResponseEngine, why: str
) -> None:
    attempts = get_settings().job_max_attempts
    for asset in get_assets(session, sorted(asset_ids)):
        rerate_asset(session, asset, now, response, attempts, change=why)


def _known_attacks(attacks: Iterable[str]) -> list[str]:
    wanted = sorted(set(attacks))
    if unknown := [a for a in wanted if a not in attack_options()]:
        raise ValueError(f'"{unknown[0]}" is not a rule or technique that can use a weakness')
    return wanted


@router.post("/vulnerabilities", status_code=201, response_model=Vulnerability)
def add_vulnerability(body: VulnerabilityInput, who: CurrentIdentity) -> Vulnerability:
    def work(session: Session, now):
        if session.get(AssetRow, body.asset_id) is None:
            raise invalid(f"No asset with ID {body.asset_id} is in the register.")
        if session.scalar(
            select(VulnerabilityRow.vulnerability_id).where(
                VulnerabilityRow.asset_id == body.asset_id, VulnerabilityRow.cve == body.cve
            )
        ):
            raise conflict(f"{body.cve} is on the list for {body.asset_id} already.")
        values = body.model_dump(exclude={"found_on", "severity"})
        row = VulnerabilityRow(
            **values,
            severity=body.severity.value,
            found_on=body.found_on or now.date(),
            epss_on=None if body.epss is None else now.date(),
            attacks=[],
            status="open",
            updated_by=who.user,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        return row.vulnerability_id, {
            "vulnerability_id": row.vulnerability_id,
            "asset_id": body.asset_id,
            "cve": body.cve,
            "status": "open",
        }

    return _one(change(who, AuditEventType.VULNERABILITY_CHANGED, work))


@router.put("/vulnerabilities/{vulnerability_id}", response_model=Vulnerability)
def change_vulnerability(
    vulnerability_id: int, body: VulnerabilityChange, who: CurrentIdentity, response: EngineDep
) -> Vulnerability:
    def work(session: Session, now):
        row = session.get(VulnerabilityRow, vulnerability_id, with_for_update=True)
        if row is None:
            raise missing("vulnerability", vulnerability_id)
        note = body.note or None
        if body.status == "accepted" and row.status != "accepted":
            raise conflict(
                "Accept a weakness on the risk register: a second person who is a Risk Owner signs "
                "it, with a reason and an end date."
            )
        fixed_on = None
        if body.status == "fixed":
            fixed_on = body.fixed_on or row.fixed_on or now.date()
            if fixed_on > now.date():
                raise invalid("The day of the repair is in the future.")
        elif body.fixed_on is not None:
            raise invalid("Only a fixed one has a day of repair.")
        if (row.status, row.note, row.fixed_on) == (body.status, note, fixed_on):
            return None, None
        previous = row.status
        repaired = row.fixed_on != fixed_on
        row.status, row.note, row.fixed_on = body.status, note, fixed_on
        row.updated_by, row.updated_at = who.user, now
        session.flush()
        if previous != body.status:
            weakness_changed(session, row, now, who)
        if repaired and row.verified_at is not None:
            _rate_again(session, [row.asset_id], now, response, f"repair of {row.cve} changed")
        return None, {
            "vulnerability_id": vulnerability_id,
            "asset_id": row.asset_id,
            "cve": row.cve,
            "previous": previous,
            "status": body.status,
            "fixed_on": None if fixed_on is None else fixed_on.isoformat(),
            "note": note,
        }

    change(who, AuditEventType.VULNERABILITY_CHANGED, work)
    return _one(vulnerability_id)


@router.put("/vulnerabilities/{vulnerability_id}/verification", response_model=Vulnerability)
def verify_vulnerability(
    vulnerability_id: int, body: Verification, who: CurrentIdentity, response: EngineDep
) -> Vulnerability:
    """A person checked that the weakness is real on this asset, and says which attacks use it.
    The undecided incidents on the asset are rated again."""

    def work(session: Session, now):
        row = session.get(VulnerabilityRow, vulnerability_id, with_for_update=True)
        if row is None:
            raise missing("vulnerability", vulnerability_id)
        if body.verified and body.evidence is None:
            raise invalid("Say how it was checked.")
        try:
            attacks = _known_attacks(body.attacks) if body.verified else []
        except ValueError as exc:
            raise invalid(f"{exc}.") from None
        evidence = body.evidence if body.verified else None
        if (row.verified_at is not None, row.evidence, row.attacks) == (
            body.verified, evidence, attacks,
        ):  # fmt: skip
            return None, None
        row.evidence, row.attacks = evidence, attacks
        row.verified_by = who.user if body.verified else None
        row.verified_at = now if body.verified else None
        row.updated_by, row.updated_at = who.user, now
        session.flush()
        word = "verified" if body.verified else "no longer verified"
        _rate_again(session, [row.asset_id], now, response, f"{row.cve} {word}")
        return None, {
            "vulnerability_id": vulnerability_id,
            "asset_id": row.asset_id,
            "cve": row.cve,
            "verified": body.verified,
            "evidence": evidence,
            "attacks": ", ".join(attacks) or None,
        }

    change(who, AuditEventType.VULNERABILITY_CHANGED, work)
    return _one(vulnerability_id)


def _share(cell: str | None, name: str, most: float) -> float | None:
    value = float(cell) if cell else None
    if value is not None and not 0 <= value <= most:
        raise ValueError(f"{name} is from 0 to {most:g}")
    return value


def _verified(cells: dict[str, str]) -> dict:
    """What the file says about the check of one row; empty when it says nothing."""
    said = cells.get("verified", "").lower()
    if said not in ("", "yes", "no", "true", "false"):
        raise ValueError("verified is yes or no")
    if said not in ("yes", "true"):
        return {}
    if not cells.get("evidence"):
        raise ValueError("a verified one needs evidence: how it was checked")
    attacks = [a.strip() for a in cells.get("attacks", "").split(";") if a.strip()]
    return {"evidence": cells["evidence"][:2000], "attacks": _known_attacks(attacks)}


def parse_scan(content: bytes) -> tuple[list[tuple[int, dict]], list[ImportProblem]]:
    """Columns: asset (ID, host name or address), cve, title, and severity or cvss. Optional: epss,
    and verified (yes) with evidence and attacks (separated by semicolons)."""

    def stop(message: str, line: int = 0):
        return [], [ImportProblem(line=line, message=message)]

    if len(content) > MAX_IMPORT_BYTES:
        return stop("The file is larger than 5 MB.")
    try:
        lines = content.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        return stop("The file is not UTF-8 text.")
    reader = csv.DictReader(lines, restval="")
    names = [n.strip().lower() for n in reader.fieldnames or []]
    reader.fieldnames = names
    if absent := {"asset", "cve"} - set(names):
        return stop(f"Missing column {', '.join(sorted(absent))}.", 1)
    if not {"severity", "cvss"} & set(names):
        return stop("Give a severity or a cvss column.", 1)
    found: list[tuple[int, dict]] = []
    problems: list[ImportProblem] = []
    for row in reader:
        line = reader.line_num
        cells = {k: (v or "").strip() for k, v in row.items() if isinstance(v, str | None) and k}
        try:
            cve = cells["cve"].upper()
            if not CVE.fullmatch(cve):
                raise ValueError(f'"{cells["cve"]}" is not a CVE or CWE ID')
            if not cells["asset"]:
                raise ValueError("the asset is empty")
            cvss = _share(cells.get("cvss"), "cvss", 10)
            epss = _share(cells.get("epss"), "epss", 1)
            checked = _verified(cells)
            named = cells.get("severity", "").lower()
            if not named and cvss is None:
                raise ValueError("no severity and no cvss")
            severity = Severity(named) if named else severity_of(cvss or 0)
        except ValueError as exc:
            problems.append(ImportProblem(line=line, message=str(exc)))
            continue
        title = cells.get("title", "")[:300] or cve
        item = {"asset": cells["asset"], "cve": cve, "title": title,
                "severity": severity.value, "cvss": cvss} | checked  # fmt: skip
        if epss is not None:
            item["epss"] = epss
        found.append((line, item))
    if len(found) > MAX_IMPORT_ROWS:
        return stop(f"More than {MAX_IMPORT_ROWS} rows.")
    if not found and not problems:
        return stop("The file holds no row.")
    return found, problems


def import_scan(
    content: bytes, source: str, who: Identity, dry_run: bool, response: ResponseEngine
) -> VulnerabilityImport:
    found, problems = parse_scan(content)

    def work(session: Session, now):
        names = {item["asset"] for _, item in found} | {i["asset"].lower() for _, i in found}
        homes: dict[str, set[str]] = {
            a: {a} for a in session.scalars(select(AssetRow.asset_id).where(
                AssetRow.asset_id.in_(names)))
        }  # fmt: skip
        for value, asset_id in session.execute(
            select(AssetIdentifierRow.value, AssetIdentifierRow.asset_id).where(
                AssetIdentifierRow.value.in_(names),
                or_(AssetIdentifierRow.valid_to.is_(None), AssetIdentifierRow.valid_to > now),
            )
        ):
            homes.setdefault(value, set()).add(asset_id)
        rows = {
            (r.asset_id, r.cve): r
            for r in session.scalars(
                select(VulnerabilityRow).where(
                    VulnerabilityRow.asset_id.in_({a for ids in homes.values() for a in ids})
                )
            )
        }
        created = updated = unchanged = 0
        touched: set[str] = set()  # assets whose verified weaknesses changed
        for line, item in found:
            ids = homes.get(item["asset"]) or homes.get(item["asset"].lower()) or set()
            if len(ids) != 1:
                text = "is not in the asset register" if not ids else "names more than one asset"
                problems.append(ImportProblem(line=line, message=f'"{item["asset"]}" {text}'))
                continue
            values = {k: v for k, v in item.items() if k != "asset"}
            key = (next(iter(ids)), item["cve"])
            checked = "evidence" in values
            row = rows.get(key)
            if row is None:
                created += 1
                row = rows[key] = VulnerabilityRow(
                    asset_id=key[0], found_on=now.date(), status="open", source=source,
                    updated_by=who.user, updated_at=now,
                    epss_on=now.date() if "epss" in values else None,
                    verified_by=who.user if checked else None,
                    verified_at=now if checked else None,
                    **{"attacks": [], **values},
                )  # fmt: skip
                if not dry_run:
                    session.add(row)
                    touched |= {key[0]} if checked else set()
            elif row.status == "fixed" or any(getattr(row, k) != v for k, v in values.items()):
                updated += 1
                if not dry_run:
                    was_verified = row.verified_at is not None
                    if row.status == "fixed":
                        row.status, row.fixed_on = "open", None
                        row.verified_by = row.verified_at = row.evidence = None
                        row.attacks = []
                    if "epss" in values and row.epss != values["epss"]:
                        row.epss_on = now.date()
                    for name, value in values.items():
                        setattr(row, name, value)
                    if checked:
                        row.verified_by, row.verified_at = who.user, now
                    touched |= {key[0]} if checked or was_verified else set()
                    row.source, row.updated_by, row.updated_at = source, who.user, now
            else:
                unchanged += 1
        if problems:
            session.expunge_all()  # nothing of this file is written
            return VulnerabilityImport(
                applied=False, created=0, updated=0, unchanged=0, problems=problems[:50]
            ), None
        result = VulnerabilityImport(
            applied=not dry_run, created=created, updated=updated, unchanged=unchanged, problems=[]
        )
        details = {"source": source, "created": created, "updated": updated}
        if touched:
            session.flush()
            _rate_again(session, touched, now, response, f"verified weaknesses from {source}")
        return result, None if dry_run or not (created or updated) else details

    if not found:
        return VulnerabilityImport(
            applied=False, created=0, updated=0, unchanged=0, problems=problems[:50]
        )
    return change(who, AuditEventType.VULNERABILITIES_IMPORTED, work)


@router.post("/vulnerabilities/import", response_model=VulnerabilityImport)
async def import_vulnerabilities(
    who: CurrentIdentity,
    response: EngineDep,
    file: Annotated[
        UploadFile,
        File(
            description="CSV: asset, cve, title, severity, cvss, epss, verified, evidence, attacks."
        ),
    ],
    source: Annotated[str, Query(min_length=1, max_length=120)],
    dry_run: Annotated[bool, Query(description="Check the file and change nothing.")] = False,
) -> VulnerabilityImport:
    content = await file.read(MAX_IMPORT_BYTES + 1)
    return await run_in_threadpool(
        import_scan, content, source.strip() or "scan", who, dry_run, response
    )
