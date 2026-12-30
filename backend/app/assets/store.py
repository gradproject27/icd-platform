"""Read and change the asset register (P0-07). Every change is a new version: the old one stays in
asset_revisions, and the change is audited in the same transaction."""

import csv
import io
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy import Engine, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.assets.matching import AssetIndex
from app.assets.models import AssetIdentifierRow, AssetRevisionRow, AssetRow, CompanyRow
from app.assets.profile import LEVELS, BusinessProfile, broken_dependencies, rate, stopped_by
from app.assets.schemas import (
    Asset,
    AssetCreate,
    AssetIdentifier,
    AssetInput,
    AssetProfiles,
    AssetRevision,
    BusinessOverview,
    Company,
    CompanyInput,
    Confirmation,
    ImportProblem,
    ImportResult,
    ProfileEntry,
    ServiceAsset,
    ServiceSummary,
    normalize_hostname,
)
from app.audit.log import append_audit, lock_audit
from app.contracts import AuditEventType, UserRole

MAX_IMPORT_ROWS = 5_000
MAX_IMPORT_BYTES = 2 * 1024 * 1024
FIELDS = (
    "owner",
    "business_function",
    "criticality_tier",
    "environment",
    "protected",
    "recovery_time_minutes",
    "recovery_point_minutes",
)
PROFILE_COLUMNS = (
    "service",
    "data_class",
    "integrity",
    "catch_up_minutes",
    "max_downtime_minutes",
    "copy_interval_minutes",
    "depends_on",
    "standards",
)
CSV_COLUMNS = ("asset_id", *FIELDS, *PROFILE_COLUMNS, "hostnames", "fixed_ips", "dynamic_ips")
OPTIONAL_COLUMNS = {
    "protected",
    "recovery_time_minutes",
    "recovery_point_minutes",
    "hostnames",
    "fixed_ips",
    "dynamic_ips",
    *PROFILE_COLUMNS,
}


class AssetNotFound(LookupError):
    pass


class AssetExists(ValueError):
    pass


class StaleVersion(ValueError):
    """Someone else changed the asset since it was read."""


class BrokenDependency(ValueError):
    """An asset would depend on one that is missing or may stay down longer than itself."""


class NothingToConfirm(ValueError):
    pass


class IdentifierTaken(ValueError):
    """Another asset holds this host name or address at an overlapping time."""


_VALUES = 1_000  # in one IN (...) list; PostgreSQL takes at most 65,535 parameters


def _chunks(ids: Sequence[str]) -> Iterator[Sequence[str]]:
    for start in range(0, len(ids), _VALUES):
        yield ids[start : start + _VALUES]


def _rows(session: Session, ids: Sequence[str]) -> list[AssetRow]:
    return [
        row
        for chunk in _chunks(ids)
        for row in session.scalars(select(AssetRow).where(AssetRow.asset_id.in_(chunk)))
    ]


def _identifiers(session: Session, ids: Sequence[str]) -> dict[str, list[AssetIdentifier]]:
    found: dict[str, list[AssetIdentifier]] = {i: [] for i in ids}
    rows = (
        row
        for chunk in _chunks(ids)
        for row in session.scalars(
            select(AssetIdentifierRow)
            .where(AssetIdentifierRow.asset_id.in_(chunk))
            .order_by(
                AssetIdentifierRow.kind, AssetIdentifierRow.value, AssetIdentifierRow.valid_from
            )
        )
    )
    for row in rows:
        found[row.asset_id].append(
            AssetIdentifier(
                kind=row.kind,
                value=row.value,
                fixed=row.fixed,
                valid_from=row.valid_from,
                valid_to=row.valid_to,
            )
        )
    return found


def _rating(row: AssetRow) -> dict:
    """The rating of the stored profile, and whether it is the one the Risk Owner confirmed."""
    rating = rate(BusinessProfile.model_validate(row.profile)) if row.profile else None
    confirmation = Confirmation.model_validate(row.confirmation) if row.confirmation else None
    if rating is None:
        status = "none"
    elif confirmation is None:
        status = "unconfirmed"
    else:
        status = "confirmed" if confirmation.rating == rating else "changed"
    return {"rating": rating, "rating_status": status, "confirmation": confirmation}


def _assets(session: Session, rows: Sequence[AssetRow]) -> list[Asset]:
    identifiers = _identifiers(session, [r.asset_id for r in rows])
    return [
        Asset(
            asset_id=r.asset_id,
            **{name: getattr(r, name) for name in FIELDS},
            profile=r.profile,
            **_rating(r),
            identifiers=identifiers[r.asset_id],
            version=r.version,
            created_at=r.created_at,
            updated_at=r.updated_at,
            updated_by=r.updated_by,
        )
        for r in rows
    ]


def get_asset(engine: Engine, asset_id: str) -> Asset:
    with Session(engine) as session:
        row = session.get(AssetRow, asset_id)
        if row is None:
            raise AssetNotFound(asset_id)
        return _assets(session, [row])[0]


def get_assets(session: Session, asset_ids: Sequence[str]) -> list[Asset]:
    return _assets(session, _rows(session, asset_ids))


def list_assets(
    engine: Engine, *, search: str | None = None, tier: int | None = None, limit=100, offset=0
) -> tuple[list[Asset], int]:
    """One page of assets by ID, and how many match in all."""
    query = select(AssetRow)
    if tier is not None:
        query = query.where(AssetRow.criticality_tier == tier)
    if search:
        like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        named = select(AssetIdentifierRow.asset_id).where(AssetIdentifierRow.value.ilike(like))
        query = query.where(
            or_(
                AssetRow.asset_id.ilike(like),
                AssetRow.owner.ilike(like),
                AssetRow.business_function.ilike(like),
                AssetRow.profile["service"].astext.ilike(like),
                AssetRow.asset_id.in_(named),
            )
        )
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        rows = session.scalars(query.order_by(AssetRow.asset_id).limit(limit).offset(offset)).all()
        return _assets(session, rows), total or 0


def index_for(session: Session, names: Iterable[object | None]) -> AssetIndex:
    """The part of the register that holds any of these host names or addresses."""
    wanted = sorted({normalize_hostname(str(n)) for n in names if n is not None})
    held: set[str] = set()
    for chunk in _chunks(wanted):
        held.update(
            session.scalars(
                select(AssetIdentifierRow.asset_id).where(AssetIdentifierRow.value.in_(chunk))
            )
        )
    if not held:
        return AssetIndex()
    return AssetIndex.build(_assets(session, _rows(session, sorted(held))))


def history(engine: Engine, asset_id: str) -> list[AssetRevision]:
    with Session(engine) as session:
        rows = session.scalars(
            select(AssetRevisionRow)
            .where(AssetRevisionRow.asset_id == asset_id)
            .order_by(AssetRevisionRow.version)
        ).all()
    if not rows:
        raise AssetNotFound(asset_id)
    return [
        AssetRevision(
            version=r.version,
            source=r.source,
            changed_by=r.changed_by,
            changed_at=r.changed_at,
            asset=r.data,
        )
        for r in rows
    ]


def _settle(session: Session, asset_id: str, wanted: AssetIdentifier) -> AssetIdentifier:
    """The identifier with its start settled, or IdentifierTaken when another asset holds it."""
    others = session.scalars(
        select(AssetIdentifierRow).where(
            AssetIdentifierRow.asset_id != asset_id,
            AssetIdentifierRow.kind == wanted.kind,
            AssetIdentifierRow.value == wanted.value,
        )
    ).all()
    start = wanted.valid_from
    if start is None:
        # The name moved here: it starts when the last holder's time ended.
        start = max((o.valid_to for o in others if o.valid_to is not None), default=None)
    for other in others:
        before = other.valid_to is not None and start is not None and other.valid_to <= start
        after = (
            wanted.valid_to is not None
            and other.valid_from is not None
            and wanted.valid_to <= other.valid_from
        )
        if not before and not after:
            raise IdentifierTaken(f"{wanted.value} belongs to {other.asset_id} at that time")
    return wanted.model_copy(update={"valid_from": start})


def _content(asset: AssetInput) -> dict:
    data = asset.model_dump(mode="json", include={*FIELDS, "profile", "identifiers"})
    data["identifiers"].sort(key=lambda i: (i["kind"], i["value"], i["valid_from"] or ""))
    return data


def _keep_revision(session: Session, row: AssetRow, source: str) -> Asset:
    [asset] = _assets(session, [row])
    session.add(
        AssetRevisionRow(
            asset_id=row.asset_id,
            version=row.version,
            source=source,
            changed_by=row.updated_by,
            changed_at=row.updated_at,
            data=asset.model_dump(mode="json"),
        )
    )
    return asset


def _profiles(session: Session) -> dict[str, BusinessProfile | None]:
    return {
        asset_id: BusinessProfile.model_validate(profile) if profile else None
        for asset_id, profile in session.execute(
            select(AssetRow.asset_id, AssetRow.profile).order_by(AssetRow.asset_id)
        )
    }


def _check_dependencies(session: Session, asset_id: str) -> None:
    if broken := broken_dependencies(_profiles(session), [asset_id]):
        raise BrokenDependency("; ".join(text for _, _, text in broken))


def _write(
    session: Session,
    asset_id: str,
    wanted: AssetInput,
    *,
    now: datetime,
    actor: str,
    role: UserRole,
    source: str,
) -> Asset:
    """Store a new or changed asset. The caller holds the audit lock, so writes never overlap."""
    row = session.get(AssetRow, asset_id)
    identifiers = [_settle(session, asset_id, i) for i in wanted.identifiers]
    created = row is None
    if row is None:
        row = AssetRow(asset_id=asset_id, version=0, created_at=now)
        session.add(row)
    for name in FIELDS:
        setattr(row, name, getattr(wanted, name))
    row.profile = wanted.profile.model_dump(mode="json") if wanted.profile else None
    row.version += 1
    row.updated_at, row.updated_by = now, actor
    session.flush()
    session.execute(delete(AssetIdentifierRow).where(AssetIdentifierRow.asset_id == asset_id))
    session.add_all(
        AssetIdentifierRow(
            asset_id=asset_id,
            kind=i.kind,
            value=i.value,
            fixed=i.fixed,
            valid_from=i.valid_from,
            valid_to=i.valid_to,
        )
        for i in identifiers
    )
    session.flush()
    asset = _keep_revision(session, row, source)
    append_audit(
        session,
        now,
        AuditEventType.ASSET_CREATED if created else AuditEventType.ASSET_UPDATED,
        {
            "asset_id": asset_id,
            "version": row.version,
            "criticality_tier": row.criticality_tier,
            "protected": row.protected,
            "source": source,
        },
        actor=actor,
        role=role,
    )
    return asset


def create_asset(engine: Engine, wanted: AssetCreate, now: datetime, actor: str, role: UserRole):
    with Session(engine) as session, session.begin():
        lock_audit(session)
        if session.get(AssetRow, wanted.asset_id) is not None:
            raise AssetExists(f"asset {wanted.asset_id} already exists")
        asset = _write(
            session, wanted.asset_id, wanted, now=now, actor=actor, role=role, source="manual"
        )
        _check_dependencies(session, wanted.asset_id)
        return asset


def update_asset(
    engine: Engine,
    asset_id: str,
    wanted: AssetInput,
    version: int,
    now: datetime,
    actor: str,
    role: UserRole,
) -> Asset:
    with Session(engine) as session, session.begin():
        lock_audit(session)
        row = session.get(AssetRow, asset_id)
        if row is None:
            raise AssetNotFound(asset_id)
        if row.version != version:
            raise StaleVersion(f"asset {asset_id} is at version {row.version}, not {version}")
        if "profile" not in wanted.model_fields_set:
            wanted = _keep_profile(wanted, _assets(session, [row])[0])
        asset = _write(session, asset_id, wanted, now=now, actor=actor, role=role, source="manual")
        _check_dependencies(session, asset_id)
        return asset


def confirm_rating(
    engine: Engine,
    asset_id: str,
    version: int,
    note: str,
    now: datetime,
    actor: str,
    role: UserRole,
    then: Callable[[Session, Asset], None] | None = None,
) -> Asset:
    """The Risk Owner agrees with the rating of this version. It is a new version of the asset, so
    the history shows it; an earlier confirmation stays in the versions before. `then` does what
    follows from it in the same transaction (app/incidents/rerate.py)."""
    with Session(engine) as session, session.begin():
        lock_audit(session)
        row = session.get(AssetRow, asset_id)
        if row is None:
            raise AssetNotFound(asset_id)
        if row.version != version:
            raise StaleVersion(f"asset {asset_id} is at version {row.version}, not {version}")
        current = _rating(row)
        if current["rating_status"] in ("none", "confirmed"):
            why = "has no business profile" if row.profile is None else "is already confirmed"
            raise NothingToConfirm(f"asset {asset_id} {why}")
        rating = current["rating"]
        row.confirmation = Confirmation(
            confirmed_by=actor, confirmed_at=now, note=note, rating=rating
        ).model_dump(mode="json")
        row.version += 1
        row.updated_at, row.updated_by = now, actor
        session.flush()
        asset = _keep_revision(session, row, "confirmation")
        append_audit(
            session,
            now,
            AuditEventType.ASSET_RATING_CONFIRMED,
            {
                "asset_id": asset_id,
                "version": row.version,
                "impact": rating.impact.value,
                "criticality_tier": rating.tier,
                "note": note,
            },
            actor=actor,
            role=role,
        )
        if then is not None:
            then(session, asset)
        return asset


# ---- the company and its services ------------------------------------------------------------


def _company(row: CompanyRow | None) -> Company | None:
    if row is None:
        return None
    return Company(**{name: getattr(row, name) for name in Company.model_fields})


def save_company(
    engine: Engine, wanted: CompanyInput, now: datetime, actor: str, role: UserRole
) -> Company:
    with Session(engine) as session, session.begin():
        lock_audit(session)
        row = session.get(CompanyRow, 1)
        if row is None:
            row = CompanyRow(company_id=1)
            session.add(row)
        for name, value in wanted.model_dump().items():
            setattr(row, name, value)
        row.updated_at, row.updated_by = now, actor
        append_audit(
            session,
            now,
            AuditEventType.COMPANY_CHANGED,
            wanted.model_dump(),
            actor=actor,
            role=role,
        )
        return _company(row)


def _all_assets(session: Session) -> list[Asset]:
    return _assets(session, session.scalars(select(AssetRow).order_by(AssetRow.asset_id)).all())


def overview(engine: Engine) -> BusinessOverview:
    with Session(engine) as session:
        company = _company(session.get(CompanyRow, 1))
        assets = _all_assets(session)
    stops = stopped_by({a.asset_id: a.profile for a in assets})
    services: dict[str, list[ServiceAsset]] = {}
    for a in assets:
        if a.profile and a.rating:
            services.setdefault(a.profile.service, []).append(
                ServiceAsset(
                    asset_id=a.asset_id,
                    business_function=a.business_function,
                    criticality_tier=a.criticality_tier,
                    impact=a.rating.impact,
                    rating_status=a.rating_status,
                    stops=stops[a.asset_id],
                )
            )
    return BusinessOverview(
        company=company,
        services=[
            ServiceSummary(
                service=name,
                impact=max((m.impact for m in members), key=LEVELS.index),
                assets=members,
            )
            for name, members in sorted(services.items())
        ],
        without_profile=[a.asset_id for a in assets if a.profile is None],
        waiting_for_confirmation=[
            a.asset_id for a in assets if a.rating_status in ("unconfirmed", "changed")
        ],
        single_points_of_failure=[i for i, stopped in stops.items() if len(stopped) >= 2],
    )


def published_profiles(engine: Engine) -> AssetProfiles:
    """Every asset as other tools need it. The first current name and address are given."""
    with Session(engine) as session:
        assets = _all_assets(session)

    def first(asset: Asset, kind: str) -> str | None:
        return next(
            (i.value for i in asset.identifiers if i.kind == kind and i.valid_to is None), None
        )

    return AssetProfiles(
        items=[
            ProfileEntry(
                asset_id=a.asset_id,
                hostname=first(a, "hostname"),
                ip_or_url=first(a, "ip"),
                service=a.profile.service if a.profile else None,
                criticality_tier=a.criticality_tier,
                impact=a.rating.impact if a.rating else None,
                rating_status=a.rating_status,
                mtd_minutes=a.profile.max_downtime_minutes if a.profile else None,
                rpo_minutes=a.recovery_point_minutes,
                applicable_standards=a.profile.standards if a.profile else [],
            )
            for a in assets
        ]
    )


# ---- CSV import ------------------------------------------------------------------------------


def _split(cell: str) -> list[str]:
    return [part.strip() for part in cell.split(";") if part.strip()]


_YES, _NO = {"true", "yes", "1"}, {"false", "no", "0", ""}


def _parse_profile(cells: dict[str, str]) -> dict | None:
    """The profile columns of a row: all empty is no profile, some empty is a mistake."""
    if not any(cells[name] for name in PROFILE_COLUMNS):
        return None
    lists = ("depends_on", "standards")
    if absent := [n for n in PROFILE_COLUMNS if n not in lists and not cells[n]]:
        raise ValueError(f"the business profile is not complete: {', '.join(absent)}")
    return {n: _split(cells[n]) if n in lists else cells[n] for n in PROFILE_COLUMNS}


def _parse_row(row: dict[str, str | None]) -> AssetCreate:
    cells = {name: (row.get(name) or "").strip() for name in CSV_COLUMNS}
    flag = cells["protected"].lower()
    if flag not in _YES | _NO:
        raise ValueError(f"protected: {cells['protected']!r} is not yes or no")
    return AssetCreate(
        asset_id=cells["asset_id"],
        owner=cells["owner"],
        business_function=cells["business_function"],
        criticality_tier=cells["criticality_tier"],
        environment=cells["environment"].lower(),
        protected=flag in _YES,
        recovery_time_minutes=cells["recovery_time_minutes"] or None,
        recovery_point_minutes=cells["recovery_point_minutes"] or None,
        profile=_parse_profile(cells),
        identifiers=[
            *(AssetIdentifier(kind="hostname", value=v) for v in _split(cells["hostnames"])),
            *(AssetIdentifier(kind="ip", value=v, fixed=True) for v in _split(cells["fixed_ips"])),
            *(AssetIdentifier(kind="ip", value=v) for v in _split(cells["dynamic_ips"])),
        ],
    )


def describe(exc: ValueError) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        message = first["msg"].removeprefix("Value error, ")
        return f"{where}: {message}" if where else message
    return str(exc)


def parse_csv(content: bytes) -> tuple[list[tuple[int, AssetCreate]], list[ImportProblem]]:
    """(line, asset) of every good row and the problems of the bad ones. Cells are only data:
    nothing is evaluated, and unknown columns are refused instead of being ignored."""
    if len(content) > MAX_IMPORT_BYTES:
        return [], [ImportProblem(line=1, message="the file is larger than 2 MB")]
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
        names = [n.strip() for n in reader.fieldnames or []]
        missing = [c for c in CSV_COLUMNS if c not in names and c not in OPTIONAL_COLUMNS]
        unknown = [n for n in names if n not in CSV_COLUMNS]
        if missing or unknown or len(set(names)) != len(names):
            parts = [f"missing columns: {', '.join(missing)}"] if missing else []
            parts += [f"unknown columns: {', '.join(unknown)}"] if unknown else []
            return [], [
                ImportProblem(line=1, message="; ".join(parts) or "a column is listed twice")
            ]
        reader.fieldnames = names
        good, problems, seen = [], [], {}
        for row in reader:
            line = reader.line_num
            if len(good) + len(problems) >= MAX_IMPORT_ROWS:
                problems.append(ImportProblem(line=line, message=f"over {MAX_IMPORT_ROWS} rows"))
                break
            try:
                if None in row or None in row.values():
                    raise ValueError("wrong number of cells")
                asset = _parse_row(row)
                if asset.asset_id in seen:
                    raise ValueError(f"{asset.asset_id} is already on line {seen[asset.asset_id]}")
                seen[asset.asset_id] = line
                good.append((line, asset))
            except ValueError as exc:
                problems.append(ImportProblem(line=line, message=describe(exc)))
    except UnicodeDecodeError:
        return [], [ImportProblem(line=1, message="the file is not UTF-8 text")]
    except csv.Error as exc:
        return [], [ImportProblem(line=1, message=f"not a valid CSV file: {exc}")]
    if not good and not problems:
        problems.append(ImportProblem(line=1, message="the file has no assets"))
    return good, problems


def _keep_validity(asset: AssetCreate, current: Asset, now: datetime) -> AssetCreate:
    """A CSV has no dates. A name the asset still has keeps its dates; one that is no longer listed
    ends now; a new one starts now. So importing the same file twice changes nothing."""
    listed = {(i.kind, i.value, i.fixed) for i in asset.identifiers}
    kept, open_now = [], set()
    for i in current.identifiers:
        key = (i.kind, i.value, i.fixed)
        if i.valid_to is None and key in listed:
            open_now.add(key)
            kept.append(i)
        elif i.valid_to is None:
            if i.valid_from is None or i.valid_from < now:
                kept.append(i.model_copy(update={"valid_to": now}))
        else:
            kept.append(i)
    new = [i for i in asset.identifiers if (i.kind, i.value, i.fixed) not in open_now]
    return asset.model_copy(update={"identifiers": [*kept, *new]})


def _keep_profile[T: AssetInput](asset: T, current: Asset) -> T:
    """Input that does not speak of a profile never takes one away, but it must still fit it."""
    if asset.profile is not None or current.profile is None:
        return asset
    data = asset.model_dump() | {"profile": current.profile.model_dump()}
    for name in ("recovery_time_minutes", "recovery_point_minutes"):
        if data[name] is None:
            data[name] = getattr(current, name)
    return type(asset).model_validate(data)


def _current(session: Session, ids: list[str]) -> dict[str, Asset]:
    return {a.asset_id: a for a in _assets(session, _rows(session, ids))}


def _end_dropped(session: Session, asset_id: str, wanted: AssetInput, now: datetime) -> None:
    for i in wanted.identifiers:
        if i.valid_to == now:
            session.execute(
                update(AssetIdentifierRow)
                .where(
                    AssetIdentifierRow.asset_id == asset_id,
                    AssetIdentifierRow.kind == i.kind,
                    AssetIdentifierRow.value == i.value,
                    AssetIdentifierRow.valid_to.is_(None),
                )
                .values(valid_to=now)
            )


class _Undo(Exception):
    pass


def import_csv(
    engine: Engine,
    content: bytes,
    now: datetime,
    actor: str,
    role: UserRole,
    *,
    dry_run: bool = False,
) -> ImportResult:
    """Create and update assets from a CSV file, all or nothing. Assets not in the file stay."""
    good, problems = parse_csv(content)
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    if not problems:
        try:
            with Session(engine) as session, session.begin():
                lock_audit(session)
                current = _current(session, [asset.asset_id for _, asset in good])
                wanted = {}
                for line, a in good:
                    known = current.get(a.asset_id)
                    try:
                        wanted[a.asset_id] = (
                            _keep_validity(_keep_profile(a, known), known, now) if known else a
                        )
                    except ValueError as exc:
                        problems.append(ImportProblem(line=line, message=describe(exc)))
                if problems:
                    raise _Undo
                # First end what the file takes away: an address may move between two of its rows.
                for asset_id in current:
                    _end_dropped(session, asset_id, wanted[asset_id], now)
                for line, asset in good:
                    known = asset.asset_id in current
                    if known and _content(wanted[asset.asset_id]) == _content(
                        current[asset.asset_id]
                    ):
                        counts["unchanged"] += 1
                        continue
                    try:
                        _write(
                            session, asset.asset_id, wanted[asset.asset_id], now=now, actor=actor,
                            role=role, source="csv",
                        )  # fmt: skip
                    except IdentifierTaken as exc:
                        problems.append(ImportProblem(line=line, message=str(exc)))
                        continue
                    counts["updated" if known else "created"] += 1
                # After every row, because an asset may stand below the ones that need it.
                lines = {asset.asset_id: line for line, asset in good}
                for asset_id, needed, message in broken_dependencies(_profiles(session), lines):
                    line = lines.get(asset_id) or lines[needed]
                    problems.append(ImportProblem(line=line, message=message))
                if dry_run or problems:
                    raise _Undo
                append_audit(
                    session,
                    now,
                    AuditEventType.ASSET_IMPORTED,
                    dict(counts),
                    actor=actor,
                    role=role,
                )
        except _Undo:
            pass
    if problems:
        counts = dict.fromkeys(counts, 0)
    return ImportResult(applied=not problems and not dry_run, problems=problems, **counts)
