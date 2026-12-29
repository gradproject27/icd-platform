"""Case work: one owner at a time, notes that nobody can change, a verdict before closing."""

import os
from datetime import UTC, datetime
from threading import Barrier, Thread

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.audit.verify import verify
from app.auth.service import Identity, create_user
from app.cases.models import IncidentCaseRow
from app.cases.store import (
    CannotOwn,
    CaseClosed,
    CaseConflict,
    Verdict,
    add_note,
    assign,
    notes_of,
    set_verdict,
)  # fmt: skip
from app.contracts import UserRole
from app.db import get_engine

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
INCIDENT = "inc-case-1"
ANN = Identity("ann", UserRole.SOC_ANALYST)
BEN = Identity("ben", UserRole.SOC_MANAGER)


@pytest.fixture
def engine():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    engine = get_engine()
    names = "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
    with engine.begin() as connection:
        tables = [t for t in connection.scalars(text(names)) if t != "alembic_version"]
        connection.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        connection.execute(
            text(
                "INSERT INTO uploads (upload_id, dataset_id, filename, size_bytes, "
                "sha256, received_at) VALUES ('u', 'linux-auth', 'a', 1, :h, :now)"
            ),
            {"h": "0" * 64, "now": NOW},
        )
        connection.execute(
            text(
                "INSERT INTO incidents (incident_id, upload_id, status, first_event_at, "
                "last_event_at, created_at, updated_at, correlation_config_version, data) "
                "VALUES (:i, 'u', 'new', :now, :now, :now, :now, 'c', '{}')"
            ),
            {"i": INCIDENT, "now": NOW},
        )
    for name, role in (("ann", ANN.role), ("ben", BEN.role), ("eve", UserRole.AUDITOR)):
        create_user(engine, name, role, "correct-horse-battery", NOW)
    return engine


def owner(engine):
    from sqlalchemy.orm import Session

    with Session(engine) as session:
        return session.get(IncidentCaseRow, INCIDENT).assignee


def close(engine):
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO incident_lifecycle (incident_id, status, isolated, created_at, "
                "updated_at) VALUES (:i, 'closed', false, :now, :now)"
            ),
            {"i": INCIDENT, "now": NOW},
        )


def test_two_people_who_claim_at_once_do_not_both_own_it(engine):
    ready, results = Barrier(2), []

    def claim(who):
        ready.wait()
        try:
            assign(engine, INCIDENT, who.user, None, NOW, who)
            results.append(who.user)
        except CaseConflict as exc:
            results.append(str(exc))

    threads = [Thread(target=claim, args=(who,)) for who in (ANN, BEN)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    winner = owner(engine)
    assert sorted(results) == sorted([winner, f"{winner} owns this incident now."])


def test_only_people_who_work_on_incidents_can_own_one(engine):
    for name in ("eve", "nobody-with-this-name"):
        with pytest.raises(CannotOwn):
            assign(engine, INCIDENT, name, None, NOW, ANN)
    with engine.begin() as connection:
        connection.execute(text("UPDATE users SET disabled = true WHERE username = 'ben'"))
    with pytest.raises(CannotOwn):
        assign(engine, INCIDENT, "ben", None, NOW, ANN)


def test_a_repeated_assignment_leaves_one_record(engine):
    assign(engine, INCIDENT, "ben", None, NOW, ANN)
    assign(engine, INCIDENT, "ben", "ben", NOW, ANN)
    with engine.connect() as connection:
        kinds = connection.scalars(text("SELECT event_type FROM audit_records")).all()
    assert kinds.count("case.assigned") == 1


def test_a_closed_incident_keeps_its_owner_and_verdict_but_takes_notes(engine):
    set_verdict(engine, INCIDENT, Verdict.FALSE_POSITIVE, "A test", NOW, ANN)
    close(engine)
    with pytest.raises(CaseClosed):
        assign(engine, INCIDENT, "ann", None, NOW, ANN)
    with pytest.raises(CaseClosed):
        set_verdict(engine, INCIDENT, Verdict.TRUE_POSITIVE, "No", NOW, ANN)
    add_note(engine, INCIDENT, "Found later", NOW, BEN)
    assert [(n.author, n.body) for n in notes_of(engine, INCIDENT)] == [("ben", "Found later")]


@pytest.mark.parametrize("change", ["UPDATE case_notes SET body = 'x'", "DELETE FROM case_notes"])
def test_the_database_refuses_to_change_a_note(engine, change):
    add_note(engine, INCIDENT, "First", NOW, ANN)
    with pytest.raises(DatabaseError, match="append-only"), engine.begin() as connection:
        connection.execute(text(change))


def test_every_change_is_in_the_audit_chain(engine):
    assign(engine, INCIDENT, "ann", None, NOW, ANN)
    add_note(engine, INCIDENT, "Secret detail", NOW, ANN)
    set_verdict(engine, INCIDENT, Verdict.TRUE_POSITIVE, "Real", NOW, BEN)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT event_type, actor, details::text FROM audit_records "
                "WHERE event_type LIKE 'case.%' ORDER BY seq"
            )
        ).all()
    assert [(r[0], r[1]) for r in rows] == [
        ("case.assigned", "ann"), ("case.note_added", "ann"), ("case.verdict_recorded", "ben")
    ]  # fmt: skip
    assert "Secret detail" not in rows[1][2], "the trail names the note, it does not copy it"
    assert verify(engine).ok
