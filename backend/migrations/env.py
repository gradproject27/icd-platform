"""Alembic environment. The URL is read from DATABASE_URL, never from alembic.ini."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.analysis.models  # noqa: F401  (AI1 stored reports, migration 0006)
import app.assets.models  # noqa: F401  (asset register, migration 0012)
import app.audit.models  # noqa: F401  (audit chain, migration 0013)
import app.auth.models  # noqa: F401  (accounts and sessions, migration 0014)
import app.cases.models  # noqa: F401  (case work, migration 0015)
import app.detection.models  # noqa: F401  (alerts, migration 0015)
import app.evidence.models  # noqa: F401  (C2 masking maps, migration 0004)
import app.grc.models  # noqa: F401  (governance, migration 0022)
import app.incidents.models  # noqa: F401  (C1 incidents, migration 0005)
import app.models  # noqa: F401  (registers the tables on Base.metadata)
import app.response.models  # noqa: F401  (C5 tables, migration 0003)
import app.soc.models  # noqa: F401  (console, migration 0017)
from app.db import Base, database_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(database_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
