"""Known weaknesses of registered assets, typed in or imported from a scanner's CSV.

They are context for people. The risk score does not use them: that would be a change of the
approved risk method, not of this list.
"""

import csv
import re
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import Field, StringConstraints
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.assets.models import AssetIdentifierRow, AssetRow
from app.assets.schemas import ImportProblem
from app.auth.access import CurrentIdentity
from app.auth.service import Identity
from app.contracts import AuditEventType, Severity
from app.contracts.common import Id, NonEmptyStr, UtcDatetime, _Contract
from app.contracts.event import SEVERITY_ORDER
from app.db import get_engine
from app.soc.common import Count, Line, Short, change, conflict, invalid, missing
from app.soc.models import VulnerabilityRow

router = APIRouter()

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 20_000
CVE = re.compile(r"CVE-\d{4}-\d{4,7}")
Cve = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"(?i)^CVE-\d{4}-\d{4,7}$")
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
    status: Status
    note: str | None
    source: NonEmptyStr
    found_on: date
    updated_by: NonEmptyStr
    updated_at: UtcDatetime


class VulnerabilityPage(_Contract):
    items: list[Vulnerability]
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
    source: Short
    found_on: date | None = None


class VulnerabilityChange(_Contract):
    status: Status
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class VulnerabilityImport(_Contract):
    """All or nothing: with a problem, nothing is written. A fixed one that is found again is
    open again; an accepted one stays accepted."""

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
    vulnerability_id: int, body: VulnerabilityChange, who: CurrentIdentity
) -> Vulnerability:
    def work(session: Session, now):
        row = session.get(VulnerabilityRow, vulnerability_id, with_for_update=True)
        if row is None:
            raise missing("vulnerability", vulnerability_id)
        note = body.note or None
        if body.status == "accepted" and note is None:
            raise invalid("Say why the risk is accepted.")
        if (row.status, row.note) == (body.status, note):
            return None, None
        previous = row.status
        row.status, row.note = body.status, note
        row.updated_by, row.updated_at = who.user, now
        return None, {
            "vulnerability_id": vulnerability_id,
            "asset_id": row.asset_id,
            "cve": row.cve,
            "previous": previous,
            "status": body.status,
            "note": note,
        }

    change(who, AuditEventType.VULNERABILITY_CHANGED, work)
    return _one(vulnerability_id)


def parse_scan(content: bytes) -> tuple[list[tuple[int, dict]], list[ImportProblem]]:
    """Columns: asset (ID, host name or address), cve, title, and severity or cvss."""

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
                raise ValueError(f'"{cells["cve"]}" is not a CVE ID')
            if not cells["asset"]:
                raise ValueError("the asset is empty")
            cvss = float(cells["cvss"]) if cells.get("cvss") else None
            if cvss is not None and not 0 <= cvss <= 10:
                raise ValueError("cvss is from 0 to 10")
            named = cells.get("severity", "").lower()
            if not named and cvss is None:
                raise ValueError("no severity and no cvss")
            severity = Severity(named) if named else severity_of(cvss or 0)
        except ValueError as exc:
            problems.append(ImportProblem(line=line, message=str(exc)))
            continue
        title = cells.get("title", "")[:300] or cve
        found.append((line, {"asset": cells["asset"], "cve": cve, "title": title,
                             "severity": severity.value, "cvss": cvss}))  # fmt: skip
    if len(found) > MAX_IMPORT_ROWS:
        return stop(f"More than {MAX_IMPORT_ROWS} rows.")
    if not found and not problems:
        return stop("The file holds no row.")
    return found, problems


def import_scan(content: bytes, source: str, who: Identity, dry_run: bool) -> VulnerabilityImport:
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
        for line, item in found:
            ids = homes.get(item["asset"]) or homes.get(item["asset"].lower()) or set()
            if len(ids) != 1:
                text = "is not in the asset register" if not ids else "names more than one asset"
                problems.append(ImportProblem(line=line, message=f'"{item["asset"]}" {text}'))
                continue
            values = {k: v for k, v in item.items() if k != "asset"}
            key = (next(iter(ids)), item["cve"])
            row = rows.get(key)
            if row is None:
                created += 1
                row = rows[key] = VulnerabilityRow(
                    asset_id=key[0], found_on=now.date(), status="open", source=source,
                    updated_by=who.user, updated_at=now, **values,
                )  # fmt: skip
                if not dry_run:
                    session.add(row)
            elif row.status == "fixed" or any(getattr(row, k) != v for k, v in values.items()):
                updated += 1
                if not dry_run:
                    for name, value in values.items():
                        setattr(row, name, value)
                    row.status = "open" if row.status == "fixed" else row.status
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
        return result, None if dry_run or not (created or updated) else details

    if not found:
        return VulnerabilityImport(
            applied=False, created=0, updated=0, unchanged=0, problems=problems[:50]
        )
    return change(who, AuditEventType.VULNERABILITIES_IMPORTED, work)


@router.post("/vulnerabilities/import", response_model=VulnerabilityImport)
async def import_vulnerabilities(
    who: CurrentIdentity,
    file: Annotated[UploadFile, File(description="CSV: asset, cve, title, severity, cvss.")],
    source: Annotated[str, Query(min_length=1, max_length=120)],
    dry_run: Annotated[bool, Query(description="Check the file and change nothing.")] = False,
) -> VulnerabilityImport:
    content = await file.read(MAX_IMPORT_BYTES + 1)
    return await run_in_threadpool(import_scan, content, source.strip() or "scan", who, dry_run)
