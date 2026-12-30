"""Rate stored incidents again when an impact is confirmed or a verified weakness changes.

Only undecided incidents change: what a person has decided on stays as it was. The old result stays
in risk_assessments, and every change is audited.

    python -m app.incidents.rerate      every undecided incident, after risk.toml changed
"""

import logging
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, exists, func, or_, select
from sqlalchemy.orm import Session

from app.assets.schemas import Asset
from app.audit.log import append_audit, lock_audit
from app.cases.models import IncidentCaseRow
from app.contracts import AuditEventType, Incident
from app.correlation.risk import score_incidents
from app.incidents.growth import _level, _stored_incidents, undecided
from app.incidents.models import IncidentEventRow, IncidentRow
from app.incidents.store import _chunks, _record_assessments, _register, _snapshots
from app.jobs.analysis import analysis_jobs_for
from app.models import EventRow
from app.response.engine import ResponseEngine
from app.response.models import IncidentLifecycleRow

log = logging.getLogger("icd.rerate")


def _on_asset(asset: Asset) -> ColumnElement[bool]:
    """A suspicious event of the incident names the asset. A name it held at another time finds too
    many incidents, never too few: the rating itself asks who held the name at that moment."""
    names = [i.value for i in asset.identifiers]
    addresses = [i.value for i in asset.identifiers if i.kind == "ip"]
    host = func.rtrim(func.lower(func.trim(EventRow.host)), ".")
    return exists().where(
        IncidentEventRow.incident_id == IncidentRow.incident_id,
        EventRow.upload_id == IncidentEventRow.upload_id,
        EventRow.event_id == IncidentEventRow.event_id,
        EventRow.suspicious,
        or_(host.in_(names), EventRow.dst_ip.in_(addresses)),
    )


def _undecided_ids(session: Session, where: ColumnElement[bool] | None) -> Sequence[str]:
    query = (
        select(IncidentRow.incident_id)
        .outerjoin(
            IncidentLifecycleRow, IncidentLifecycleRow.incident_id == IncidentRow.incident_id
        )
        .outerjoin(IncidentCaseRow, IncidentCaseRow.incident_id == IncidentRow.incident_id)
        .where(undecided(), IncidentRow.risk_score.is_not(None))
        .order_by(IncidentRow.incident_id)
    )
    return session.scalars(query if where is None else query.where(where)).all()


def rerate(
    session: Session,
    ids: Sequence[str],
    now: datetime,
    response: ResponseEngine,
    max_attempts: int,
    details: dict[str, str],
) -> list[str]:
    """Rate these incidents again and store the ones whose rating changed. The caller holds the
    audit lock, which every decision takes too. Returns the changed ones.

    A score with the model's confidence (risk-v1) is left alone: its job is the one that knows
    the values behind it."""
    changed: list[str] = []
    look_again: list[str] = []
    for chunk in _chunks(ids):
        for start in range(0, len(chunk), 100):  # their events are held in memory
            part = chunk[start : start + 100]
            stored, flagged, _ = _stored_incidents(session, part)
            todo = [i for i in stored.values() if i.risk is not None and i.risk.phase is None]
            events = [e for i in todo for e in flagged[i.incident_id]]
            register = _register(session, events)
            for incident in score_incidents(todo, events, now, register=register):
                before = stored[incident.incident_id]
                if _same(before, incident):
                    continue
                _store(
                    session,
                    before,
                    incident,
                    now,
                    details,
                    _snapshots([incident], events, register),
                )
                changed.append(incident.incident_id)
                if _level(incident) > _level(before) and response.look_again(
                    session, incident.incident_id, f"the risk level rose: {details['change']}"
                ):
                    look_again.append(incident.incident_id)
    session.add_all(analysis_jobs_for(session, look_again, now, max_attempts))
    return changed


def _same(before: Incident, after: Incident) -> bool:
    ignore = {"computed_at"}
    return before.risk.model_dump(exclude=ignore) == after.risk.model_dump(exclude=ignore)


def _store(
    session: Session,
    before: Incident,
    after: Incident,
    now: datetime,
    details: dict[str, str],
    assets: dict[str, list[dict]],
) -> None:
    row = session.scalars(
        select(IncidentRow).where(IncidentRow.incident_id == after.incident_id).with_for_update()
    ).one()
    current = Incident.model_validate(row.data)  # an analysis may have ended meanwhile
    merged = Incident.model_validate(
        current.model_dump()
        | {"risk": after.risk.model_dump(), "updated_at": max(now, current.updated_at)}
    )
    row.data = merged.model_dump(mode="json")
    row.updated_at = merged.updated_at
    row.risk_score, row.risk_level = merged.risk.score, merged.risk.level.value
    _record_assessments(session, row.upload_id, [merged], assets)
    append_audit(
        session,
        now,
        AuditEventType.INCIDENT_UPDATED,
        {
            **details,
            "previous_risk_score": before.risk.score,
            "risk_score": merged.risk.score,
            "previous_risk_level": before.risk.level.value,
            "risk_level": merged.risk.level.value,
            "previous_risk_version": before.risk.config_version,
            "risk_version": merged.risk.config_version,
        },
        incident_id=merged.incident_id,
    )


def rerate_asset(
    session: Session,
    asset: Asset,
    now: datetime,
    response: ResponseEngine,
    max_attempts: int,
    change: str = "asset impact confirmed",
) -> list[str]:
    """The undecided incidents on an asset, after its confirmed impact or a verified weakness of it
    changed."""
    details = {
        "change": change,
        "asset_id": asset.asset_id,
        "asset_version": str(asset.version),
    }
    ids = _undecided_ids(session, _on_asset(asset))
    return rerate(session, ids, now, response, max_attempts, details)


def main() -> int:
    from app.db import get_engine
    from app.jobs.queue import utcnow
    from app.response.clock import DatabaseClock
    from app.settings import get_settings

    engine = get_engine()
    response = ResponseEngine(engine, DatabaseClock(engine))
    with Session(engine) as session, session.begin():
        lock_audit(session)
        ids = _undecided_ids(session, None)
        changed = rerate(
            session, ids, utcnow(), response, get_settings().job_max_attempts,
            {"change": "risk method changed"},
        )  # fmt: skip
    print(f"{len(ids)} undecided incidents, {len(changed)} rated again")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
