"""Check the audit trail from the command line, without the API.

    python -m app.audit verify [--checkpoint FILE ...]
    python -m app.audit checkpoint --out DIRECTORY

Set ICD_AUDIT_KEY (32 characters or more) to sign checkpoints and check their signatures. Keep the
key and the checkpoints outside this server. Exit code: 0 the trail is intact, 1 it is not.
"""

import argparse
import os
import sys
from pathlib import Path

from app.audit.verify import Checkpoint, checkpoint, verify
from app.db import get_engine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.audit", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify")
    check.add_argument("--checkpoint", type=Path, action="append", default=[])
    make = commands.add_parser("checkpoint")
    make.add_argument("--out", type=Path, required=True)
    make.add_argument("--unsigned", action="store_true", help="allow a checkpoint without a key")
    args = parser.parse_args(argv)
    key = os.environ.get("ICD_AUDIT_KEY") or None

    if args.command == "checkpoint":
        if key is None and not args.unsigned:
            print("refused: set ICD_AUDIT_KEY, or pass --unsigned", file=sys.stderr)
            return 2
        made = checkpoint(get_engine(), key)
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / f"audit-checkpoint-{made.position:012d}.json"
        path.write_text(made.to_json(), encoding="utf-8")
        print(f"position {made.position} written to {path}")
        return 0

    given, bad = [], 0
    for path in args.checkpoint:
        item = Checkpoint.from_json(path.read_text(encoding="utf-8"))
        if key is not None and not item.signed_by(key):
            print(f"PROBLEM {path}: the signature is missing or wrong")
            bad += 1
            continue
        if key is None:
            print(f"note: {path}: signature not checked (ICD_AUDIT_KEY is not set)")
        given.append(item)
    result = verify(get_engine(), given)
    for problem in result.problems:
        print(f"PROBLEM {problem}")
    print(
        f"{result.checked} records checked, {result.backfilled} chained by the migration, "
        f"{result.checkpoints} checkpoints matched; head {result.head_position} {result.head_hash}"
    )
    print("audit trail intact" if result.ok and not bad else "AUDIT TRAIL NOT INTACT")
    return 0 if result.ok and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
