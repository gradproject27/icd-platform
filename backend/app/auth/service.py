"""Accounts, logins and sessions (P0-03, docs/auth-and-threat-model.md A2)."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session

from app.audit.log import append_audit, lock_audit
from app.auth.models import LoginFailureRow, SessionRow, UserRow
from app.auth.passwords import (
    WeakPassword,
    check_policy,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.contracts import AuditEventType, AuditResult, UserRole

IDLE = timedelta(minutes=30)
LIFETIME = timedelta(hours=8)
LOCK_WINDOW = timedelta(minutes=15)
MAX_FAILURES_PER_NAME = 5
MAX_FAILURES_PER_CLIENT = 30
TOUCH_EVERY = timedelta(seconds=60)
ANONYMOUS = "anonymous"


@dataclass(frozen=True)
class Identity:
    user: str
    role: UserRole
    must_change_password: bool = False


class LoginFailed(Exception):
    """One message for every reason, so an answer never says which part was wrong."""


class UserExists(ValueError):
    pass


class UserNotFound(LookupError):
    pass


class OwnAccount(ValueError):
    """An administrator may not change their own role or disable themselves."""


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _failures(session: Session, now: datetime, *, name: str | None = None, client=None) -> int:
    query = select(func.count()).where(LoginFailureRow.failed_at > now - LOCK_WINDOW)
    if name is not None:
        query = query.where(LoginFailureRow.name_hash == _digest(name))
    if client is not None:
        query = query.where(LoginFailureRow.client == client)
    return session.scalar(query) or 0


def _refusal(session: Session, now: datetime, name: str, client: str) -> str | None:
    if _failures(session, now, name=name) >= MAX_FAILURES_PER_NAME:
        return "locked"
    if _failures(session, now, client=client) >= MAX_FAILURES_PER_CLIENT:
        return "too_many_from_client"
    return None


def login(
    engine: Engine, username: str, password: str, now: datetime, client: str
) -> tuple[str, Identity]:
    """A new session token (given out once, only its hash is stored), or LoginFailed."""
    name = username.strip().lower()
    with Session(engine) as session:
        blocked = _refusal(session, now, name, client)
        user = session.get(UserRow, name)
        stored = user.password_hash if user else None
    # Outside any transaction: hashing is slow on purpose. It runs for every attempt, blocked or
    # not, so the time of the answer says nothing.
    correct = verify_password(stored, password)
    new_hash = hash_password(password) if correct and stored and needs_rehash(stored) else None

    with Session(engine) as session, session.begin():
        lock_audit(session)  # also puts logins in order, so parallel guesses are all counted
        blocked = blocked or _refusal(session, now, name, client)
        user = session.get(UserRow, name, with_for_update=True)
        ok = correct and not blocked and user is not None and not user.disabled
        ok = ok and user.password_hash == stored  # it did not change since it was checked
        if ok:
            if new_hash:
                user.password_hash = new_hash
            session.execute(
                delete(LoginFailureRow).where(LoginFailureRow.name_hash == _digest(name))
            )
            session.execute(delete(SessionRow).where(SessionRow.expires_at < now - LIFETIME))
            token = secrets.token_urlsafe(32)
            session.add(
                SessionRow(
                    token_hash=_digest(token),
                    username=name,
                    created_at=now,
                    last_seen_at=now,
                    expires_at=now + LIFETIME,
                )
            )
            identity = Identity(name, UserRole(user.role), user.must_change_password)
            append_audit(
                session,
                now,
                AuditEventType.AUTH_LOGIN_SUCCEEDED,
                {"client": client},
                actor=name,
                role=identity.role,
            )
        else:
            session.execute(
                delete(LoginFailureRow).where(LoginFailureRow.failed_at < now - LOCK_WINDOW)
            )
            if not blocked:
                session.add(LoginFailureRow(name_hash=_digest(name), client=client, failed_at=now))
                session.flush()
            reason = blocked or ("disabled" if user and user.disabled else "wrong_credentials")
            append_audit(
                session,
                now,
                AuditEventType.AUTH_LOGIN_FAILED,
                # A name that is no account may be a mistyped password: it is not written down.
                {"username": name if user else None, "client": client, "reason": reason},
                actor=ANONYMOUS,
                result=AuditResult.FAILURE,
            )
            if not blocked and _failures(session, now, name=name) >= MAX_FAILURES_PER_NAME:
                append_audit(
                    session,
                    now,
                    AuditEventType.AUTH_LOCKOUT,
                    {"username": name if user else None, "client": client},
                    actor=ANONYMOUS,
                    result=AuditResult.REFUSED,
                )
    if not ok:
        raise LoginFailed
    return token, identity


def identify(engine: Engine, token: str, now: datetime, *, touch: bool = True) -> Identity | None:
    """The user of a session token, or None when it is unknown, expired or ended. The role is read
    from the account each time, so a change of role counts at once."""
    with Session(engine) as session:
        found = session.execute(
            select(SessionRow.last_seen_at, UserRow.role, UserRow.must_change_password,
                   UserRow.username)
            .join(UserRow, UserRow.username == SessionRow.username)
            .where(
                SessionRow.token_hash == _digest(token),
                SessionRow.revoked_at.is_(None),
                SessionRow.expires_at > now,
                SessionRow.last_seen_at > now - IDLE,
                UserRow.disabled.is_(False),
            )
        ).first()  # fmt: skip
        if found is None:
            return None
        if touch and now - found.last_seen_at >= TOUCH_EVERY:
            session.execute(
                update(SessionRow)
                .where(SessionRow.token_hash == _digest(token))
                .values(last_seen_at=now)
            )
            session.commit()
    return Identity(found.username, UserRole(found.role), found.must_change_password)


def logout(engine: Engine, token: str, now: datetime) -> None:
    with Session(engine) as session, session.begin():
        lock_audit(session)
        ended = session.scalar(
            update(SessionRow)
            .where(SessionRow.token_hash == _digest(token), SessionRow.revoked_at.is_(None))
            .values(revoked_at=now)
            .returning(SessionRow.username)
        )
        if ended is not None:
            role = session.scalar(select(UserRow.role).where(UserRow.username == ended))
            append_audit(
                session, now, AuditEventType.AUTH_LOGOUT, {}, actor=ended, role=UserRole(role)
            )


def _end_sessions(session: Session, username: str, now: datetime, keep: str | None = None) -> None:
    query = update(SessionRow).where(
        SessionRow.username == username, SessionRow.revoked_at.is_(None)
    )
    if keep is not None:
        query = query.where(SessionRow.token_hash != _digest(keep))
    session.execute(query.values(revoked_at=now))


def change_password(
    engine: Engine, who: Identity, current: str, new: str, now: datetime, token: str | None
) -> None:
    """Change one's own password; every other session of the account ends."""
    check_policy(new, who.user)
    with Session(engine) as session:
        user = session.get(UserRow, who.user)
        stored = user.password_hash if user else None
        if _failures(session, now, name=who.user) >= MAX_FAILURES_PER_NAME:
            raise LoginFailed
    if not verify_password(stored, current):
        with Session(engine) as session, session.begin():
            session.add(
                LoginFailureRow(name_hash=_digest(who.user), client="session", failed_at=now)
            )
        raise LoginFailed
    if current == new:
        raise WeakPassword("The new password must be different.")
    new_hash = hash_password(new)
    with Session(engine) as session, session.begin():
        lock_audit(session)
        user = session.get(UserRow, who.user, with_for_update=True)
        user.password_hash, user.must_change_password, user.updated_at = new_hash, False, now
        _end_sessions(session, who.user, now, keep=token)
        append_audit(
            session,
            now,
            AuditEventType.USER_UPDATED,
            {"username": who.user, "changed": "own password"},
            actor=who.user,
            role=who.role,
        )


def create_user(
    engine: Engine,
    username: str,
    role: UserRole,
    password: str,
    now: datetime,
    by: Identity | None = None,
) -> UserRow:
    """`by` is None only on the command line (app/auth/__main__.py)."""
    check_policy(password, username)
    password_hash = hash_password(password)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        lock_audit(session)
        if session.get(UserRow, username) is not None:
            raise UserExists(username)
        user = UserRow(
            username=username,
            role=role.value,
            password_hash=password_hash,
            must_change_password=True,
            disabled=False,
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        append_audit(
            session,
            now,
            AuditEventType.USER_CREATED,
            {"username": username, "role": role.value, "via": "api" if by else "command line"},
            actor=by.user if by else "system",
            role=by.role if by else None,
        )
    return user


def update_user(
    engine: Engine,
    username: str,
    now: datetime,
    by: Identity | None,
    *,
    role: UserRole | None = None,
    disabled: bool | None = None,
    unlock: bool = False,
    password: str | None = None,
) -> UserRow:
    """Change an account. A new role, password or disabling ends its sessions at once."""
    if by is not None and by.user == username and (role is not None or disabled is not None):
        raise OwnAccount
    password_hash = None
    if password is not None:
        check_policy(password, username)
        password_hash = hash_password(password)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        lock_audit(session)
        user = session.get(UserRow, username, with_for_update=True)
        if user is None:
            raise UserNotFound(username)
        details: dict[str, str | bool | None] = {"username": username}
        if role is not None and role.value != user.role:
            details |= {"previous_role": user.role, "role": role.value}
            user.role = role.value
        if disabled is not None and disabled != user.disabled:
            details["disabled"] = disabled
            user.disabled = disabled
        if password_hash is not None:
            details["password_reset"] = True
            user.password_hash, user.must_change_password = password_hash, True
        if len(details) > 1:
            _end_sessions(session, username, now)
        if unlock:
            details["unlocked"] = True
            session.execute(
                delete(LoginFailureRow).where(LoginFailureRow.name_hash == _digest(username))
            )
        if len(details) > 1:
            user.updated_at = now
            append_audit(
                session,
                now,
                AuditEventType.USER_UPDATED,
                details,
                actor=by.user if by else "system",
                role=by.role if by else None,
            )
    return user


def list_users(engine: Engine, now: datetime) -> list[tuple[UserRow, bool]]:
    """Every account by name, and whether it is locked now."""
    with Session(engine, expire_on_commit=False) as session:
        users = session.scalars(select(UserRow).order_by(UserRow.username)).all()
        counts = dict(
            session.execute(
                select(LoginFailureRow.name_hash, func.count())
                .where(LoginFailureRow.failed_at > now - LOCK_WINDOW)
                .group_by(LoginFailureRow.name_hash)
            ).all()
        )
    return [(u, counts.get(_digest(u.username), 0) >= MAX_FAILURES_PER_NAME) for u in users]
