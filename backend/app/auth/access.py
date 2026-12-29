"""The check in front of every route (P0-03): one dependency on the whole application.

It finds the route's permission (permissions.py), who is calling, and whether the request came
from the dashboard's own origin. Nothing in a request can name a user or a role.

ICD_AUTH_MODE=session is the default. ICD_AUTH_MODE=dev replaces the login by one fixed identity
from ICD_DEV_USER and ICD_DEV_ROLE, for local development only; permissions apply there too.
"""

import logging
import os
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Query, WebSocketException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection

from app.api.errors import ApiException
from app.api.schemas import ErrorCode
from app.audit.log import Details, append_audit
from app.auth.permissions import BACKGROUND_READS, ROUTES, Permission, allowed
from app.auth.service import Identity, identify
from app.contracts import AuditEventType, AuditResult, UserRole
from app.db import get_engine
from app.jobs.queue import utcnow

log = logging.getLogger("icd.auth")

COOKIE = "icd_session"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
POLICY_VIOLATION = 1008


def auth_mode() -> str:
    mode = os.environ.get("ICD_AUTH_MODE", "").strip() or "session"
    if mode not in ("session", "dev"):
        raise ValueError("ICD_AUTH_MODE must be session or dev")
    return mode


def dev_identity() -> Identity | None:
    """The fixed identity of ICD_AUTH_MODE=dev, or None when it is not set correctly."""
    user = os.environ.get("ICD_DEV_USER", "").strip()
    role = os.environ.get("ICD_DEV_ROLE", "").strip()
    if not user or role not in {r.value for r in UserRole}:
        return None
    return Identity(user, UserRole(role))


def client_of(connection: HTTPConnection) -> str:
    """The caller's address for the login limit: the last hop our own proxy added."""
    forwarded = connection.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return (forwarded or (connection.client.host if connection.client else "unknown"))[:64]


def same_origin(connection: HTTPConnection, *, required: bool) -> bool:
    """The request was started by the dashboard. SameSite=Strict is the first defence; this is the
    second. A browser always sends Origin with a cross-site POST or a WebSocket."""
    origin = connection.headers.get("origin")
    if origin is None:
        site = connection.headers.get("sec-fetch-site", "none")
        return not required and site in ("none", "same-origin")
    allow = {o.strip() for o in os.environ.get("ICD_ALLOWED_ORIGINS", "").split(",") if o.strip()}
    if allow:
        return origin in allow
    return urlsplit(origin).netloc.lower() == connection.headers.get("host", "").lower()


def who_is(connection: HTTPConnection, *, touch: bool) -> Identity | None:
    if auth_mode() == "dev":
        return dev_identity()
    token = connection.cookies.get(COOKIE)
    return identify(get_engine(), token, utcnow(), touch=touch) if token else None


def _audit_refusal(who: Identity, route: tuple[str, str], permission: str) -> None:
    with Session(get_engine()) as session, session.begin():
        append_audit(
            session,
            utcnow(),
            AuditEventType.ACCESS_REFUSED,
            {"method": route[0], "route": route[1], "permission": permission},
            actor=who.user,
            role=who.role,
            result=AuditResult.REFUSED,
        )


def _check(connection: HTTPConnection) -> Identity | None:
    websocket = connection.scope["type"] == "websocket"
    method = "WS" if websocket else connection.scope["method"].replace("HEAD", "GET")
    route = (method, connection.scope["route"].path)
    permission = ROUTES.get(route)
    if (websocket or method not in SAFE_METHODS) and not same_origin(
        connection, required=websocket
    ):
        raise ApiException(
            403, ErrorCode.NOT_AUTHORIZED, "This request did not come from the dashboard."
        )
    if permission in (Permission.PUBLIC, Permission.CONNECTOR_TOKEN):
        return None
    who = who_is(connection, touch=route not in BACKGROUND_READS)
    if who is None:
        raise ApiException(401, ErrorCode.NOT_AUTHENTICATED, "Sign in to continue.")
    if permission is None or not allowed(who.role, permission):
        _audit_refusal(who, route, permission.value if permission else "none")
        raise ApiException(403, ErrorCode.NOT_AUTHORIZED, "Your role does not allow this action.")
    if who.must_change_password and permission != Permission.SIGNED_IN:
        raise ApiException(
            403, ErrorCode.PASSWORD_CHANGE_REQUIRED, "Choose a new password to continue."
        )
    return who


async def authorize(connection: HTTPConnection) -> None:
    """The application-wide dependency (app/main.py)."""
    try:
        connection.state.identity = await run_in_threadpool(_check, connection)
    except ApiException as refused:
        if connection.scope["type"] == "websocket":
            raise WebSocketException(POLICY_VIOLATION, refused.message) from None
        raise


def _current(connection: HTTPConnection) -> Identity:
    who = connection.state.identity
    assert who is not None  # authorize refused the request otherwise
    return who


CurrentIdentity = Annotated[Identity, Depends(_current)]


def _raw_reader(
    connection: HTTPConnection,
    include_raw: Annotated[
        bool,
        Query(description="Also the raw text of the log. Needs incidents.read_raw; it is audited."),
    ] = False,
) -> Identity | None:
    """Who asked for raw log text and may read it; None when it was not asked for. The permission
    of a route only opens the route: this one guards what stands inside the answer."""
    if not include_raw:
        return None
    who = _current(connection)
    if not allowed(who.role, Permission.READ_RAW):
        route = (connection.scope["method"], connection.scope["route"].path)
        _audit_refusal(who, route, Permission.READ_RAW.value)
        raise ApiException(403, ErrorCode.NOT_AUTHORIZED, "Your role may not read log lines.")
    return who


RawReader = Annotated[Identity | None, Depends(_raw_reader)]


def audit_raw_view(who: Identity, details: Details, incident_id: str | None = None) -> None:
    """Every answer that holds raw log text leaves one record, before it is sent."""
    with Session(get_engine()) as session, session.begin():
        append_audit(
            session,
            utcnow(),
            AuditEventType.RAW_RECORD_VIEWED,
            details,
            incident_id=incident_id,
            actor=who.user,
            role=who.role,
        )


def still_allowed(connection: HTTPConnection, permission: Permission) -> bool:
    """Asked again while a WebSocket is open: a socket never outlives its session."""
    who = who_is(connection, touch=False)
    return who is not None and allowed(who.role, permission)


def warn_about_mode() -> None:
    if auth_mode() == "dev":
        log.warning("ICD_AUTH_MODE=dev: there is NO LOGIN. Never use this outside development.")
