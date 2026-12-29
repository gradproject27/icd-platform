"""Prepare the database for the application, with the owner's account (P0-06, P0-03).

    DATABASE_URL=<owner> ICD_APP_DB_USER=... ICD_APP_DB_PASSWORD=... python -m app.deploy

Applies the migrations, then gives the application its own account. That account can read and add
audit records, chain rows, risk assessments and asset versions, and can never change or delete
them; it owns nothing, so it cannot switch the append-only triggers off either.
"""

import os
import re

from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import Engine

from app.db import get_engine

APPEND_ONLY = (
    "audit_records",
    "audit_chain",
    "risk_assessments",
    "asset_revisions",
    "case_notes",
    "shift_handovers",
)


def grant(engine: Engine, user: str, password: str) -> None:
    """Create or update the application's account and its rights. Safe to run again."""
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", user):
        raise ValueError("ICD_APP_DB_USER must be a plain lower-case name")
    role = sql.Identifier(user)
    with engine.begin() as connection:
        cursor = connection.connection.cursor()
        cursor.execute("SELECT current_user, current_database()")
        owner, database = cursor.fetchone()
        if owner == user:
            raise ValueError("the application's account must not be the owner of the database")
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (user,))
        verb = "ALTER" if cursor.fetchone() else "CREATE"
        cursor.execute(
            sql.SQL(verb + " ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
                role, sql.Literal(password)
            )
        )
        for statement in (
            "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}",
            "GRANT CONNECT ON DATABASE {database} TO {role}",
            "GRANT USAGE ON SCHEMA public TO {role}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}",
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}",
            "REVOKE UPDATE, DELETE ON {append_only} FROM {role}",
            "REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM {role}",
        ):
            cursor.execute(
                sql.SQL(statement).format(
                    role=role,
                    database=sql.Identifier(database),
                    append_only=sql.SQL(", ").join(map(sql.Identifier, APPEND_ONLY)),
                )
            )


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    grant(get_engine(), os.environ["ICD_APP_DB_USER"], os.environ["ICD_APP_DB_PASSWORD"])
    print("database ready: migrations applied, application account limited")


if __name__ == "__main__":
    main()
