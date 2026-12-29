"""Real sessions: the tests here switch the development identity off."""

import os
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth import access, routes
from app.auth.service import create_user
from app.contracts import UserRole
from app.db import get_engine
from app.main import app

PASSWORD = "correct-horse-battery"
START = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
ROLES = [r for r in UserRole if r != UserRole.SECURITY_ENGINEER]


class Clock:
    now = START

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(access, "utcnow", clock)
    monkeypatch.setattr(routes, "utcnow", clock)
    return clock


@pytest.fixture
def db(monkeypatch):
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    monkeypatch.setenv("ICD_AUTH_MODE", "session")
    with get_engine().begin() as connection:
        connection.execute(
            text("TRUNCATE users, user_sessions, login_failures, audit_records CASCADE")
        )
    return get_engine()


@pytest.fixture
def account(db):
    """account(name, role) makes an account whose first password was already changed."""

    def make(name="ann", role=UserRole.SOC_ANALYST, *, first=False):
        create_user(db, name, role, PASSWORD, START)
        if not first:
            with db.begin() as connection:
                connection.execute(text("UPDATE users SET must_change_password = false"))
        return name

    return make


@pytest.fixture
def client(db, clock):
    return TestClient(app, base_url="https://icd.test")


@pytest.fixture
def signed_in(account, clock):
    def make(role=UserRole.SOC_ANALYST, name=None):
        name = account(name or f"u-{role.value}".replace("_", "-"), role)
        browser = TestClient(app, base_url="https://icd.test")
        assert sign_in(browser, name).status_code == 200
        return browser

    return make


def sign_in(client, name="ann", password=PASSWORD, **headers):
    return client.post(
        "/auth/login", json={"username": name, "password": password}, headers=headers
    )


def audited(db):
    with db.connect() as connection:
        return [
            tuple(r)
            for r in connection.execute(
                text("SELECT event_type, actor, details FROM audit_records ORDER BY seq")
            )
        ]
