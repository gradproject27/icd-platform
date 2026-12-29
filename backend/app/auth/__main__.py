"""Accounts from the command line: the first administrator, and recovery.

    python -m app.auth create-user NAME --role system_administrator
    python -m app.auth reset-password NAME

The first password comes from ICD_NEW_PASSWORD, or is generated and printed once. It must be
changed at the first login.
"""

import argparse
import os
import sys

from pydantic import SecretStr, ValidationError

from app.auth.passwords import WeakPassword, generate_password
from app.auth.schemas import UserCreate
from app.auth.service import UserExists, UserNotFound, create_user, update_user
from app.contracts import UserRole
from app.db import get_engine
from app.jobs.queue import utcnow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.auth")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-user")
    create.add_argument("username")
    create.add_argument("--role", required=True, choices=[r.value for r in UserRole])
    reset = commands.add_parser("reset-password")
    reset.add_argument("username")
    args = parser.parse_args(argv)
    given = os.environ.get("ICD_NEW_PASSWORD") or None
    password = given or generate_password()
    try:
        if args.command == "create-user":
            wanted = UserCreate(
                username=args.username, role=args.role, password=SecretStr(password)
            )
            create_user(get_engine(), wanted.username, wanted.role, password, utcnow())
        else:
            update_user(
                get_engine(), args.username.lower(), utcnow(), None, password=password, unlock=True
            )
    except ValidationError as exc:
        print(f"refused: {exc.errors()[0]['msg']}", file=sys.stderr)
        return 2
    except (UserExists, UserNotFound) as exc:
        problem = "already exists" if isinstance(exc, UserExists) else "does not exist"
        print(f"refused: {args.username} {problem}", file=sys.stderr)
        return 2
    except WeakPassword as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(f"{args.command}: {args.username}")
    if given is None:
        print(f"first password (shown once, change it at the first login): {password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
