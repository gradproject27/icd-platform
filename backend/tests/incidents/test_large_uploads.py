"""Uploads with more rows than one statement can carry (65,535 parameters)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.assets.store import index_for
from app.contracts import Event, Incident
from app.incidents.models import IncidentEventRow, IncidentRow
from app.incidents.store import correlate_upload, store_incidents
from tests.incidents.test_incident_store import NOW, stored_upload

T0 = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


def flagged(n, host, at=0):
    return Event.model_validate(
        {
            "event_id": f"big:{n:06d}",
            "timestamp": T0 + timedelta(seconds=at),
            "ingested_at": NOW,
            "event_type": "logon_failure",
            "label": {"status": "flagged", "raw_value": "1"},
            "host": host,
            "summary": "test event",
            "provenance": {
                "dataset_id": "fixture",
                "source_file": "big.json",
                "record_ref": f"big.json:{n}",
                "source_format": "json",
            },
        }
    )


def test_six_thousand_incidents_of_one_upload(engine):
    """6,000 incident rows of 12 columns are 72,000 parameters."""
    upload_id = stored_upload(engine, [flagged(n, f"host-{n}") for n in range(6000)])
    first = correlate_upload(engine, upload_id, NOW)
    assert len(first) == 6000
    # The same upload again replaces them: nothing is doubled.
    correlate_upload(engine, upload_id, NOW)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(IncidentRow)) == 6000
        assert session.scalar(select(func.count()).select_from(IncidentEventRow)) == 6000


def test_seventy_thousand_linked_events(engine):
    upload_id = stored_upload(engine, [flagged(0, "web-01")])
    total, size = 70_000, 500
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO events SELECT upload_id, 'big:' || lpad(n::text, 6, '0'), dataset_id, "
                'timestamp, label_status, event_type, host, src_ip, dst_ip, "user", data, '
                "suspicious FROM events, generate_series(1, :last) n"
            ),
            {"last": total - 1},
        )

    def one(start):
        ids = [f"big:{n:06d}" for n in range(start, start + size)]
        return Incident.model_validate(
            {
                "incident_id": f"inc-{start}",
                "created_at": NOW,
                "updated_at": NOW,
                "first_event_at": T0,
                "last_event_at": T0,
                "events": [
                    {"event_id": i, "role": "flagged", "link_keys": ["host"] if n else [],
                     "linked_at": NOW}
                    for n, i in enumerate(ids)
                ],
            }
        )  # fmt: skip

    incidents = [one(start) for start in range(0, total, size)]
    assert store_incidents(engine, upload_id, incidents, "correlation-v4") == total // size
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(IncidentEventRow)) == total


def test_seventy_thousand_registered_assets(engine):
    names = [f"srv-{n}" for n in range(70_000)]
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE risk_treatments, risks, vulnerabilities, "
                    "asset_identifiers, asset_revisions, assets"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO assets (asset_id, owner, business_function, criticality_tier, "
                    "environment, protected, version, created_at, updated_at, updated_by) "
                    "SELECT 'a-' || n, "
                    "'Ann', 'Test', 3, 'test', false, 1, now(), now(), 'ann' "
                    "FROM generate_series(0, 69999) n"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO asset_identifiers (asset_id, kind, value, fixed, valid_from) "
                    "SELECT 'a-' || n, 'hostname', 'srv-' || n, true, '2026-01-01' "
                    "FROM generate_series(0, 69999) n"
                )
            )
        with Session(engine) as session:
            index = index_for(session, names)
        assert index.match("srv-69999", None, T0).asset_id == "a-69999"
    finally:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE risk_treatments, risks, vulnerabilities, "
                    "asset_identifiers, asset_revisions, assets"
                )
            )
