"""P0-03: login, sessions, the login limit, cross-site requests, WebSocket and accounts."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from app.auth import __main__ as command
from app.auth.passwords import WeakPassword, check_policy
from app.contracts import UserRole
from app.main import app
from tests.auth.conftest import PASSWORD, audited, sign_in

ADMIN = UserRole.SYSTEM_ADMINISTRATOR


def code(answer):
    return answer.json()["error"]["code"]


def test_login_sets_a_safe_cookie_and_me_answers(account, client, db):
    account()
    answer = sign_in(client, "  ANN ")
    assert answer.status_code == 200
    cookie = answer.headers["set-cookie"].lower()
    for part in ("icd_session=", "httponly", "secure", "samesite=strict", "path=/"):
        assert part in cookie
    assert "domain" not in cookie
    me = client.get("/me").json()
    assert (me["user"], me["role"], me["must_change_password"]) == ("ann", "soc_analyst", False)
    assert "incidents.decide" in me["permissions"]
    token = client.cookies["icd_session"]
    with db.connect() as connection:
        stored = connection.execute(text("SELECT * FROM users, user_sessions")).mappings().one()
    assert token not in str(dict(stored)) and PASSWORD not in str(dict(stored))
    assert stored["password_hash"].startswith("$argon2id$")
    assert [r[:2] for r in audited(db)][-1] == ("auth.login_succeeded", "ann")


def test_every_failure_has_the_same_answer(account, client, db):
    account()
    account("bob")
    with db.begin() as connection:
        connection.execute(text("UPDATE users SET disabled = true WHERE username = 'bob'"))
    answers = [
        sign_in(client, "ann", "wrong-password-1"),
        sign_in(client, "nobody", PASSWORD),
        sign_in(client, "bob", PASSWORD),
    ]
    assert {a.status_code for a in answers} == {401}
    assert len({a.text for a in answers}) == 1
    failed = [d for kind, _, d in audited(db) if kind == "auth.login_failed"]
    assert [d["username"] for d in failed] == ["ann", None, "bob"]  # no unknown name is stored


def test_five_failures_lock_the_account_for_fifteen_minutes(account, client, clock, db):
    account()
    for _ in range(5):
        assert sign_in(client, password="wrong-password-1").status_code == 401
    assert sign_in(client).status_code == 401  # the right password does not help now
    clock.now += timedelta(minutes=14)
    assert sign_in(client).status_code == 401
    clock.now += timedelta(minutes=2)
    assert sign_in(client).status_code == 200
    assert "auth.lockout" in [r[0] for r in audited(db)]


def test_one_client_cannot_try_many_accounts(client):
    header = {"X-Forwarded-For": "6.6.6.6, 192.0.2.7"}  # only the last hop, our proxy's, counts
    for i in range(30):
        sign_in(client, f"user{i}", "wrong-password-1", **header)
    from sqlalchemy.orm import Session

    from app.auth.service import _refusal
    from app.db import get_engine
    from tests.auth.conftest import START

    with Session(get_engine()) as session:
        assert _refusal(session, START, "fresh", "192.0.2.7") == "too_many_from_client"
        assert _refusal(session, START, "fresh", "6.6.6.6") is None


def test_a_session_ends_when_idle_when_old_and_at_logout(account, client, clock):
    account()
    sign_in(client)
    clock.now += timedelta(minutes=29)
    assert client.get("/incidents").status_code == 200  # use keeps it alive
    clock.now += timedelta(minutes=29)
    assert client.get("/incidents").status_code == 200
    clock.now += timedelta(minutes=31)
    assert client.get("/incidents").status_code == 401

    sign_in(client)
    for _ in range(19):
        clock.now += timedelta(minutes=25)
        client.get("/incidents")
    assert client.get("/me").status_code == 200  # 7 h 55 min
    clock.now += timedelta(minutes=6)
    assert client.get("/me").status_code == 401  # 8 hours, however busy

    sign_in(client)
    token = client.cookies["icd_session"]
    assert client.post("/auth/logout").json() == {"status": "signed_out"}
    assert client.get("/me", headers={"Cookie": f"icd_session={token}"}).status_code == 401


def test_a_page_left_open_does_not_keep_the_session_alive(account, client, clock):
    account()
    sign_in(client)
    for _ in range(4):
        clock.now += timedelta(minutes=8)
        last = client.get("/notifications").status_code
    assert last == 401


def test_each_login_has_a_new_token(account, client):
    account()
    sign_in(client)
    first = client.cookies["icd_session"]
    sign_in(client)
    assert client.cookies["icd_session"] != first


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.test"},
        {"Origin": "http://icd.test:8080"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_a_request_from_another_site_is_refused(signed_in, headers):
    client = signed_in(ADMIN)
    body = {"username": "eve", "role": "auditor", "password": PASSWORD}
    assert client.post("/users", json=body, headers=headers).status_code == 403
    ok = client.post("/users", json=body, headers={"Origin": "https://icd.test"})
    assert ok.status_code == 201


def test_the_websocket_needs_a_session_a_role_and_our_origin(signed_in, client, monkeypatch):
    url = "wss://icd.test/ws/response-windows?incident_id=x"
    ours = {"Origin": "https://icd.test"}

    def refused(who, headers):
        with pytest.raises(WebSocketDisconnect), who.websocket_connect(url, headers=headers) as ws:
            ws.receive_json()

    refused(client, ours)
    analyst = signed_in()
    refused(analyst, {})
    refused(analyst, {"Origin": "https://evil.test"})
    refused(signed_in(ADMIN), ours)

    monkeypatch.setattr("app.api.incidents.SESSION_CHECK_SECONDS", 0.1)
    cookie = {"Cookie": f"icd_session={analyst.cookies['icd_session']}"}
    with analyst.websocket_connect(url, headers=ours) as ws:
        TestClient(app, base_url="https://icd.test").post("/auth/logout", headers=cookie)
        with pytest.raises(WebSocketDisconnect) as ended:
            ws.receive_json()
    assert ended.value.code == 1008


def test_the_client_cannot_choose_its_role(signed_in):
    client = signed_in(UserRole.AUDITOR)
    headers = {"X-User": "ann", "X-Role": "system_administrator"}
    assert client.get("/users?role=system_administrator", headers=headers).status_code == 403
    assert client.patch("/users/u-auditor", json={"role": ADMIN.value}).status_code == 403
    assert client.get("/me").json()["role"] == "auditor"


def test_a_first_password_must_be_changed(account, client):
    account(first=True)
    assert sign_in(client).json()["must_change_password"] is True
    assert code(client.get("/incidents")) == "password_change_required"
    change = {"current_password": PASSWORD, "new_password": "another-good-secret-9"}
    wrong = client.post("/auth/password", json=change | {"current_password": "nope-nope-nope"})
    assert code(wrong) == "login_failed"
    same = client.post("/auth/password", json=change | {"new_password": PASSWORD})
    assert same.status_code == 422
    assert client.post("/auth/password", json=change).status_code == 200
    assert client.get("/incidents").status_code == 200
    assert sign_in(client).status_code == 401
    assert sign_in(client, password="another-good-secret-9").status_code == 200


def test_an_administrator_manages_accounts(signed_in, client, db):
    admin = signed_in(ADMIN)
    created = admin.post(
        "/users", json={"username": "Cy", "role": "soc_manager", "password": PASSWORD}
    )
    assert (created.status_code, created.json()["username"]) == (201, "cy")
    again = {"username": "cy", "role": "auditor", "password": PASSWORD}
    assert admin.post("/users", json=again).status_code == 409
    retired = {"username": "dd", "role": "security_engineer", "password": PASSWORD}
    assert admin.post("/users", json=retired).status_code == 422

    sign_in(client, "cy")
    assert client.get("/me").status_code == 200
    # A new role ends the sessions at once.
    assert admin.patch("/users/cy", json={"role": "auditor"}).json()["role"] == "auditor"
    assert client.get("/me").status_code == 401
    sign_in(client, "cy")
    admin.patch("/users/cy", json={"disabled": True})
    assert client.get("/me").status_code == 401
    assert sign_in(client, "cy").status_code == 401
    # Nobody raises or locks out themselves.
    own = "/users/u-system-administrator"
    assert admin.patch(own, json={"role": "soc_analyst"}).status_code == 409
    assert admin.patch(own, json={"disabled": True}).status_code == 409
    changes = [d for kind, _, d in audited(db) if kind == "user.updated"]
    assert changes[0] == {"username": "cy", "previous_role": "soc_manager", "role": "auditor"}
    assert PASSWORD not in str(audited(db)) + admin.get("/users").text


def test_an_administrator_unlocks_an_account(signed_in, account, client):
    account()
    for _ in range(5):
        sign_in(client, password="wrong-password-1")
    admin = signed_in(ADMIN)
    assert [u["locked"] for u in admin.get("/users").json()["items"]] == [True, False]
    admin.patch("/users/ann", json={"unlock": True})
    assert sign_in(client).status_code == 200


@pytest.mark.parametrize(
    "bad", ["short", "x" * 129, "password1234", "aaaaaaaaaaaaaa", "ann-ann-ann-ann"]
)
def test_weak_passwords_are_refused(bad):
    with pytest.raises(WeakPassword):
        check_policy(bad, "ann")


def test_the_command_line_makes_the_first_administrator(db, client, capsys, monkeypatch):
    monkeypatch.delenv("ICD_NEW_PASSWORD", raising=False)
    assert command.main(["create-user", "root-admin", "--role", ADMIN.value]) == 0
    password = capsys.readouterr().out.strip().rsplit(" ", 1)[1]
    assert sign_in(client, "root-admin", password).json()["must_change_password"] is True
    assert command.main(["create-user", "root-admin", "--role", ADMIN.value]) == 2
    monkeypatch.setenv("ICD_NEW_PASSWORD", "short")
    assert command.main(["reset-password", "root-admin"]) == 2


def test_an_unknown_mode_is_refused(monkeypatch, client):
    monkeypatch.setenv("ICD_AUTH_MODE", "off")
    with pytest.raises(ValueError, match="session or dev"):
        client.get("/me")
