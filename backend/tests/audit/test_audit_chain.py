"""P0-06: the hash chain finds a changed, removed, added or reordered record, and a checkpoint
finds a trail that was cut off or rewritten. The attacker here owns the database: the triggers are
switched off first, which the application's own role cannot do."""

import json
import os
import threading
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.audit import __main__ as command
from app.audit.chain import GENESIS, RECORD_FIELDS, record_hash
from app.audit.log import append_audit
from app.audit.verify import Checkpoint, checkpoint, verify
from app.contracts import AuditEventType
from app.db import get_engine

T = datetime(2026, 11, 2, 9, 0, 0, 123456, tzinfo=UTC)
KEY = "a-test-key-that-is-long-enough-000000"


def write(engine, count, prefix="n"):
    for i in range(count):
        with Session(engine) as session, session.begin():
            append_audit(session, T, AuditEventType.AUTH_LOGOUT,
                         {"n": i, "x": 0.1 * i, "é": None, "by": prefix})  # fmt: skip


@pytest.fixture
def db():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE audit_records RESTART IDENTITY CASCADE"))
    write(engine, 6)
    yield engine
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE audit_records RESTART IDENTITY CASCADE"))


def tamper(engine, *statements):
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL session_replication_role = 'replica'"))
        for statement in statements:
            connection.execute(text(statement))


def test_an_untouched_trail_is_intact(db):
    result = verify(db)
    assert (result.ok, result.checked, result.head_position, result.backfilled) == (True, 6, 6, 0)


INSERT = (
    "INSERT INTO audit_records (record_id, occurred_at, event_type, actor, result, simulated, "
    "details) VALUES ('forged', now(), 'auth.logout', 'system', 'success', false, '{}')"
)


@pytest.mark.parametrize(
    ("statements", "problem"),
    [
        (["UPDATE audit_records SET actor = 'mallory' WHERE seq = 3"], "was changed"),
        (["UPDATE audit_records SET details = '{\"n\": 9}' WHERE seq = 3"], "was changed"),
        (
            ["UPDATE audit_records SET occurred_at = occurred_at + interval '1 us' WHERE seq = 3"],
            "was changed",
        ),
        (["DELETE FROM audit_records WHERE seq = 3"], "was removed"),
        (
            ["DELETE FROM audit_records WHERE seq = 3", "DELETE FROM audit_chain WHERE seq = 3"],
            "missing",
        ),
        ([INSERT], "outside the chain"),
        (
            [
                "UPDATE audit_chain SET seq = -seq WHERE seq IN (3, 4)",
                "UPDATE audit_chain SET seq = 7 + seq WHERE seq IN (-3, -4)",
            ],
            "out of order",
        ),
    ],
)
def test_tampering_is_found(db, statements, problem):
    tamper(db, *statements)
    result = verify(db)
    assert not result.ok
    assert any(problem in p for p in result.problems), result.problems


def test_a_cut_off_end_needs_the_checkpoint(db):
    made = checkpoint(db, KEY)
    assert made.signed_by(KEY) and not made.signed_by(KEY + "x")
    write(db, 2)
    assert verify(db, [made]).checkpoints == 1 and verify(db, [made]).ok
    tamper(db, "DELETE FROM audit_records WHERE seq > 4", "DELETE FROM audit_chain WHERE seq > 4")
    assert verify(db).ok  # the chain alone can not see it
    assert "cut off" in verify(db, [made]).problems[0]


def test_a_rewritten_trail_needs_the_checkpoint(db):
    made = checkpoint(db, KEY)
    with db.begin() as connection:
        connection.execute(text("SET LOCAL session_replication_role = 'replica'"))
        connection.execute(text("UPDATE audit_records SET actor = 'mallory' WHERE seq = 2"))
        previous = GENESIS
        for row in connection.execute(text("SELECT * FROM audit_records ORDER BY seq")).mappings():
            digest = record_hash(
                row["seq"], row["seq"], previous, {k: row[k] for k in RECORD_FIELDS}
            )
            connection.execute(
                text("UPDATE audit_chain SET previous_hash=:p, record_hash=:h WHERE seq=:s"),
                {"p": previous, "h": digest, "s": row["seq"]},
            )
            previous = digest
    assert verify(db).ok
    assert "differs from the checkpoint" in verify(db, [made]).problems[0]


def test_a_forged_checkpoint_is_not_signed(db):
    made = checkpoint(db, KEY)
    forged = Checkpoint(made.position, "0" * 64, made.created_at, signature=made.signature)
    assert not forged.signed_by(KEY)
    with pytest.raises(ValueError, match="at least 32"):
        checkpoint(db, "short")


def test_concurrent_writers_make_one_chain(db):
    threads = [threading.Thread(target=write, args=(db, 10, f"t{i}")) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    result = verify(db)
    assert (result.ok, result.checked) == (True, 66), result.problems


def test_a_rolled_back_change_leaves_no_record(db):
    with pytest.raises(RuntimeError), Session(db) as session, session.begin():
        append_audit(session, T, AuditEventType.AUTH_LOGOUT, {})
        raise RuntimeError
    write(db, 1)
    assert verify(db).ok and verify(db).checked == 7


@pytest.mark.parametrize("table", ["audit_records", "audit_chain"])
@pytest.mark.parametrize("statement", ["DELETE FROM {}", "TRUNCATE {} CASCADE"])
def test_the_database_refuses_changes(db, table, statement):
    with pytest.raises(DBAPIError, match="append-only"), db.begin() as connection:
        connection.execute(text("SET LOCAL icd.allow_reset = '0'"))
        connection.execute(text(statement.format(table)))


def test_the_command_line(db, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ICD_AUDIT_KEY", raising=False)
    assert command.main(["checkpoint", "--out", str(tmp_path)]) == 2
    monkeypatch.setenv("ICD_AUDIT_KEY", KEY)
    assert command.main(["checkpoint", "--out", str(tmp_path)]) == 0
    [path] = tmp_path.iterdir()
    assert command.main(["verify", "--checkpoint", str(path)]) == 0
    assert "audit trail intact" in capsys.readouterr().out
    data = json.loads(path.read_text())
    path.write_text(json.dumps(data | {"position": 5}))
    assert command.main(["verify", "--checkpoint", str(path)]) == 1
    tamper(db, "DELETE FROM audit_records WHERE seq = 2")
    assert command.main(["verify"]) == 1
