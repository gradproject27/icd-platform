"""The partial indexes over live events name exactly the live sources.

A source added to LIVE_SOURCES without a migration still works, but its events miss the indexes
that replay protection and detection across uploads read (0024 added fortigate and suricata).
"""

import importlib.util
import re
from pathlib import Path

from app import models
from app.api.schemas import LIVE_SOURCES

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def named(predicate: str) -> set[str]:
    return set(re.findall(r"'([^']+)'", predicate))


def test_the_index_names_every_live_source():
    assert named(models._LIVE) == {s.value for s in LIVE_SOURCES}


def test_the_latest_index_migration_creates_the_same_predicate():
    path = MIGRATIONS / "0024_live_index_network_sources.py"
    spec = importlib.util.spec_from_file_location("m0024", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.AFTER == models._LIVE
    assert named(migration.BEFORE) | {"fortigate", "suricata"} == named(migration.AFTER)
