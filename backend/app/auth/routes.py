"""Login, logout and account endpoints (P0-03)."""

import os

from fastapi import APIRouter, Request, Response

from app.api.errors import ApiException
from app.api.schemas import CurrentUser, ErrorCode
from app.auth.access import COOKIE, CurrentIdentity, auth_mode, client_of
from app.auth.models import UserRow
from app.auth.passwords import WeakPassword
from app.auth.permissions import permissions_of
from app.auth.schemas import (
    LoginRequest,
    PasswordChange,
    UserAccount,
    UserCreate,
    UserList,
    UserUpdate,
)
from app.auth.service import (
    LIFETIME,
    Identity,
    LoginFailed,
    OwnAccount,
    UserExists,
    UserNotFound,
    change_password,
    create_user,
    list_users,
    login,
    logout,
    update_user,
)
from app.db import get_engine
from app.jobs.queue import utcnow

router = APIRouter()


def _me(who: Identity) -> CurrentUser:
    return CurrentUser(
        user=who.user,
        role=who.role,
        permissions=[p.value for p in permissions_of(who.role)],
        must_change_password=who.must_change_password,
    )


def _secure_cookie() -> bool:
    """Sent over TLS only (and to localhost). ICD_COOKIE_SECURE=0 is for a test network."""
    return os.environ.get("ICD_COOKIE_SECURE", "1").strip() != "0"


@router.get("/me", response_model=CurrentUser)
def me(who: CurrentIdentity) -> CurrentUser:
    """Who is signed in. The dashboard hides and explains with it; the server decides."""
    return _me(who)


@router.post("/auth/login", response_model=CurrentUser)
def post_login(body: LoginRequest, request: Request, response: Response) -> CurrentUser:
    if auth_mode() == "dev":
        raise ApiException(409, ErrorCode.VALIDATION_ERROR, "There is no login in dev mode.")
    try:
        token, who = login(
            get_engine(),
            body.username,
            body.password.get_secret_value(),
            utcnow(),
            client_of(request),
        )
    except LoginFailed:
        raise ApiException(
            401,
            ErrorCode.LOGIN_FAILED,
            "Invalid username or password, or too many attempts. After five wrong attempts an "
            "account waits 15 minutes.",
        ) from None
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(LIFETIME.total_seconds()),
        path="/",
        secure=_secure_cookie(),
        httponly=True,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return _me(who)


@router.post("/auth/logout")
def post_logout(request: Request, response: Response) -> dict[str, str]:
    token = request.cookies.get(COOKIE)
    if token:
        logout(get_engine(), token, utcnow())
    response.delete_cookie(
        COOKIE, path="/", secure=_secure_cookie(), httponly=True, samesite="strict"
    )
    return {"status": "signed_out"}


def _weak(exc: WeakPassword) -> ApiException:
    return ApiException(422, ErrorCode.VALIDATION_ERROR, str(exc))


@router.post("/auth/password", response_model=CurrentUser)
def post_password(body: PasswordChange, request: Request, who: CurrentIdentity) -> CurrentUser:
    if auth_mode() == "dev":
        raise ApiException(409, ErrorCode.VALIDATION_ERROR, "There are no passwords in dev mode.")
    try:
        change_password(
            get_engine(),
            who,
            body.current_password.get_secret_value(),
            body.new_password.get_secret_value(),
            utcnow(),
            request.cookies.get(COOKIE),
        )
    except WeakPassword as exc:
        raise _weak(exc) from None
    except LoginFailed:
        raise ApiException(422, ErrorCode.LOGIN_FAILED, "The current password is wrong.") from None
    return _me(Identity(who.user, who.role))


def _account(user: UserRow, locked: bool = False) -> UserAccount:
    return UserAccount(
        username=user.username,
        role=user.role,
        disabled=user.disabled,
        must_change_password=user.must_change_password,
        locked=locked,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.get("/users", response_model=UserList)
def get_users() -> UserList:
    return UserList(items=[_account(u, locked) for u, locked in list_users(get_engine(), utcnow())])


@router.post("/users", status_code=201, response_model=UserAccount)
def post_user(body: UserCreate, who: CurrentIdentity) -> UserAccount:
    try:
        return _account(
            create_user(
                get_engine(),
                body.username,
                body.role,
                body.password.get_secret_value(),
                utcnow(),
                who,
            )
        )
    except UserExists:
        raise ApiException(409, ErrorCode.CONFLICT, "This username already exists.") from None
    except WeakPassword as exc:
        raise _weak(exc) from None


@router.patch("/users/{username}", response_model=UserAccount)
def patch_user(username: str, body: UserUpdate, who: CurrentIdentity) -> UserAccount:
    try:
        return _account(
            update_user(
                get_engine(),
                username,
                utcnow(),
                who,
                role=body.role,
                disabled=body.disabled,
                unlock=body.unlock,
                password=body.password.get_secret_value() if body.password else None,
            )
        )
    except UserNotFound:
        raise ApiException(404, ErrorCode.NOT_FOUND, "No such user.") from None
    except OwnAccount:
        raise ApiException(
            409, ErrorCode.CONFLICT, "Another administrator must change your role or disable you."
        ) from None
    except WeakPassword as exc:
        raise _weak(exc) from None
