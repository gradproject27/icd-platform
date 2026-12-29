"""Shared by every test: the development identity, how the audit tables
are emptied, and a helper to register assets."""

import os
from datetime import UTC, datetime

import pytest

# Migration 0013 refuses TRUNCATE of the audit tables unless the session asks for a reset.
os.environ.setdefault("PGOPTIONS", "-c icd.allow_reset=1")
# scikit-learn's worker threads wait by spinning. On a busy machine they block each other for many
# minutes; with one thread the small test models are also faster. Set before scikit-learn loads.
os.environ.setdefault("OMP_NUM_THREADS", "1")
# The tests of the API call it as one fixed analyst; tests/auth covers the login itself.
os.environ["ICD_AUTH_MODE"] = "dev"
os.environ["ICD_DEV_USER"] = "analyst-dev"
os.environ["ICD_DEV_ROLE"] = "soc_analyst"


@pytest.fixture
def register_asset():
    """register_asset(name, tier=3, protected=False, ...) puts a host name or address in the asset
    register; the register is emptied before and after the test."""
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    from sqlalchemy import text

    from app.assets.schemas import AssetCreate
    from app.assets.store import create_asset
    from app.contracts import UserRole
    from app.db import get_engine

    def empty():
        with get_engine().begin() as connection:
            connection.execute(text("TRUNCATE asset_identifiers, asset_revisions, assets"))

    def register(name, tier=3, protected=False, *, kind="hostname", fixed=True, **times):
        return create_asset(
            get_engine(),
            AssetCreate(
                asset_id=f"asset-{name}".replace(":", "-"),
                owner="Test owner",
                business_function="Test function",
                criticality_tier=tier,
                environment="production",
                protected=protected,
                identifiers=[{"kind": kind, "value": name, "fixed": fixed, **times}],
            ),
            datetime(2026, 1, 1, tzinfo=UTC),
            "usr-admin-1",
            UserRole.SYSTEM_ADMINISTRATOR,
        )

    empty()
    yield register
    empty()
