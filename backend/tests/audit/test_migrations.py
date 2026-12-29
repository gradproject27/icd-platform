"""P0-06, on-premise upgrades: old records are chained by the migration, the schema goes down and
up again, and the application's account cannot touch the trail."""

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.audit.verify import verify
from app.deploy import APPEND_ONLY, grant

NAME, APP = "icd_migration_test", "icd_app_test"


@pytest.fixture
def fresh(monkeypatch):
    """An empty database of its own, and alembic pointed at it."""
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    url = make_url(os.environ["DATABASE_URL"])
    name = f"{NAME}_{url.database}"
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {name}"))
        connection.execute(text(f"CREATE DATABASE {name}"))
    target = url.set(database=name)
    monkeypatch.setenv("DATABASE_URL", target.render_as_string(hide_password=False))
    engine = create_engine(target)
    yield engine
    engine.dispose()
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        connection.execute(text(f"DROP ROLE IF EXISTS {APP}"))
    server.dispose()


OLD = (
    "INSERT INTO audit_records (record_id, occurred_at, event_type, actor, result, simulated, "
    "details) SELECT 'old-' || i, now(), 'notification.sent', 'system', 'success', false, "
    "jsonb_build_object('n', i, 'x', i / 3.0) FROM generate_series(1, 50) i"
)


def test_old_records_are_chained_and_the_schema_goes_both_ways(fresh):
    config = Config("alembic.ini")
    command.upgrade(config, "0008")
    with fresh.begin() as connection:
        connection.execute(text(OLD))
    command.upgrade(config, "head")
    result = verify(fresh)
    assert (result.ok, result.checked, result.backfilled) == (True, 50, 50), result.problems
    command.downgrade(config, "0008")
    with fresh.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM audit_records")) == 50
    command.upgrade(config, "head")
    assert verify(fresh).ok


def test_the_application_account_cannot_change_the_trail(fresh):
    command.upgrade(Config("alembic.ini"), "head")
    grant(fresh, APP, "it's a test; --")
    grant(fresh, APP, "changed")  # every start runs it again
    with fresh.connect() as connection:
        allowed = connection.execute(
            text(
                "SELECT table_name, string_agg(privilege_type, ',' ORDER BY privilege_type) "
                "FROM information_schema.role_table_grants WHERE grantee = :role GROUP BY 1"
            ),
            {"role": APP},
        ).all()
    rights = dict(tuple(r) for r in allowed)
    assert {t for t, r in rights.items() if r == "INSERT,SELECT"} == set(APPEND_ONLY)
    assert rights["alembic_version"] == "SELECT"
    assert rights["jobs"] == "DELETE,INSERT,SELECT,UPDATE"
    for statement in (
        "DELETE FROM audit_records",
        "UPDATE audit_chain SET seq = 1",
        "TRUNCATE audit_records",
        "ALTER TABLE audit_records DISABLE TRIGGER ALL",
    ):
        with pytest.raises(DBAPIError), fresh.begin() as connection:
            connection.execute(text(f"SET LOCAL ROLE {APP}"))
            connection.execute(text(statement))


def test_the_owner_is_not_accepted_as_the_application(fresh):
    owner = make_url(os.environ["DATABASE_URL"]).username
    with pytest.raises(ValueError, match="must not be the owner"):
        grant(fresh, owner, "x")
