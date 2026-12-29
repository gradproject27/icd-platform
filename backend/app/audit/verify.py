"""Check the audit chain, and make checkpoints that prove it later (P0-06).

The chain alone shows a change, a removal, an addition or a new order inside the trail. It cannot
show that the newest records were cut off, or that someone with full control of the database
rewrote everything after a point. A checkpoint can: it names a position and its hash, is signed,
and is kept somewhere the database administrator cannot change.
"""

import hashlib
import hmac
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.audit.chain import CHAIN_VERSION, GENESIS, RECORD_FIELDS, record_hash
from app.audit.models import AuditChainRow
from app.response.models import AuditRow

MAX_PROBLEMS = 20
MIN_KEY_LENGTH = 32
_ROWS = 2_000


@dataclass(frozen=True)
class Checkpoint:
    position: int
    record_hash: str
    created_at: str
    chain_version: str = CHAIN_VERSION
    signature: str | None = None  # HMAC-SHA256 over the other fields

    def _signed_text(self) -> bytes:
        data = asdict(self)
        data.pop("signature")
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()

    def sign(self, key: str) -> "Checkpoint":
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"the audit key must have at least {MIN_KEY_LENGTH} characters")
        digest = hmac.new(key.encode(), self._signed_text(), hashlib.sha256).hexdigest()
        return Checkpoint(self.position, self.record_hash, self.created_at, signature=digest)

    def signed_by(self, key: str) -> bool:
        return self.signature is not None and hmac.compare_digest(
            self.signature, self.sign(key).signature or ""
        )

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2) + "\n"

    @classmethod
    def from_json(cls, text: str) -> "Checkpoint":
        data = json.loads(text)
        if data.get("chain_version") != CHAIN_VERSION:
            raise ValueError("not a checkpoint of this chain version")
        return cls(**data)


@dataclass
class Verification:
    checked: int = 0
    backfilled: int = 0
    head_position: int = 0
    head_hash: str = GENESIS
    checkpoints: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def add(self, problem: str) -> None:
        if len(self.problems) < MAX_PROBLEMS:
            self.problems.append(problem)


def verify(engine: Engine, checkpoints: list[Checkpoint] | None = None) -> Verification:
    """Recompute every hash in one consistent read of the database."""
    result = Verification()
    expected = {c.position: c for c in checkpoints or []}
    with Session(engine.execution_options(isolation_level="REPEATABLE READ")) as session:
        rows = session.execute(
            select(AuditChainRow, *(getattr(AuditRow, name) for name in RECORD_FIELDS))
            .outerjoin(AuditRow, AuditRow.seq == AuditChainRow.seq)
            .order_by(AuditChainRow.position)
            .execution_options(yield_per=_ROWS)
        )
        last_seq = 0
        for link, *values in rows:
            record = dict(zip(RECORD_FIELDS, values, strict=True))
            position = result.head_position + 1
            if link.position != position:
                result.add(f"positions {position} to {link.position - 1} are missing")
            if link.previous_hash != result.head_hash:
                result.add(f"position {link.position} does not follow the record before it")
            if link.seq <= last_seq:
                result.add(f"position {link.position} is out of order")
            if record["record_id"] is None:
                result.add(f"position {link.position}: its audit record was removed")
            elif (
                record_hash(link.position, link.seq, link.previous_hash, record) != link.record_hash
            ):
                result.add(f"position {link.position}: record {record['record_id']} was changed")
            checkpoint = expected.pop(link.position, None)
            if checkpoint is not None:
                result.checkpoints += 1
                if checkpoint.record_hash != link.record_hash:
                    result.add(f"position {link.position} differs from the checkpoint")
            result.checked += 1
            result.backfilled += link.backfilled
            result.head_position, result.head_hash = link.position, link.record_hash
            last_seq = link.seq
        extra = session.scalar(
            select(func.count())
            .select_from(AuditRow)
            .outerjoin(AuditChainRow, AuditChainRow.seq == AuditRow.seq)
            .where(AuditChainRow.seq.is_(None))
        )
    if extra:
        result.add(f"{extra} audit record(s) were added outside the chain")
    for position in sorted(expected):
        result.add(f"the trail ends before checkpoint position {position}: records were cut off")
    return result


def checkpoint(engine: Engine, key: str | None, now: datetime | None = None) -> Checkpoint:
    """The current end of the chain. Raises ValueError when there is nothing to record."""
    with Session(engine) as session:
        head = session.execute(
            select(AuditChainRow.position, AuditChainRow.record_hash)
            .order_by(AuditChainRow.position.desc())
            .limit(1)
        ).first()
    if head is None:
        raise ValueError("the audit trail is empty")
    made = Checkpoint(
        head.position, head.record_hash, (now or datetime.now(UTC)).isoformat(timespec="seconds")
    )
    return made if key is None else made.sign(key)
