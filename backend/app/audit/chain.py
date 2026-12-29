"""The hash of one audit record in the chain (P0-06). Standard library only: the migration and an
independent checker use exactly this.

    record_hash = SHA-256( "icd-audit-v1" LF position LF seq LF previous_hash LF record )

`record` is the record as JSON with sorted keys and no spaces. Position 1 has GENESIS as its
previous hash. Changing, removing, adding or reordering a record breaks every hash after it.
"""

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

CHAIN_VERSION = "icd-audit-v1"
GENESIS = "0" * 64
RECORD_FIELDS = (
    "record_id",
    "occurred_at",
    "event_type",
    "actor",
    "actor_role",
    "incident_id",
    "result",
    "simulated",
    "details",
)


def canonical(record: Mapping[str, Any]) -> str:
    """The exact text that is hashed. `details` must be as PostgreSQL returns it."""
    data = {name: record[name] for name in RECORD_FIELDS}
    occurred: datetime = data["occurred_at"]
    data["occurred_at"] = occurred.astimezone(UTC).isoformat(timespec="microseconds")
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def record_hash(position: int, seq: int, previous_hash: str, record: Mapping[str, Any]) -> str:
    text = "\n".join((CHAIN_VERSION, str(position), str(seq), previous_hash, canonical(record)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
