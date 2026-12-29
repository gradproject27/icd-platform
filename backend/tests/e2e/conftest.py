"""The whole product through its real API, worker and database, one signed-in browser per role."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.contracts import UserRole
from app.db import get_engine
from app.jobs.queue import utcnow
from app.main import app
from app.settings import get_settings
from app.worker.runner import run_once

LOGS = Path(__file__).resolve().parents[3] / "fixtures" / "logs"
PASSWORD = "correct-horse-battery"


@pytest.fixture
def db(monkeypatch, tmp_path):
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")
    monkeypatch.setenv("ICD_AUTH_MODE", "session")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("ICD_ANALYSIS_BACKEND", "stub")
    engine = get_engine()
    names = "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"

    def empty():
        with engine.begin() as connection:
            tables = [t for t in connection.scalars(text(names)) if t != "alembic_version"]
            connection.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))

    empty()
    yield engine
    empty()


@pytest.fixture
def people(db):
    """One signed-in browser per role."""
    browsers = {}
    for role in UserRole:
        if role == UserRole.SECURITY_ENGINEER:
            continue
        name = role.value.replace("_", "-")
        create_user(db, name, role, PASSWORD, utcnow())
        browser = TestClient(app, base_url="https://icd.test")
        browser.post("/auth/login", json={"username": name, "password": PASSWORD})
        new = {"current_password": PASSWORD, "new_password": PASSWORD + "-2"}
        assert browser.post("/auth/password", json=new).status_code == 200
        browsers[role.value] = browser
    return browsers


@pytest.fixture
def run_worker(db):
    """run_worker() works until the queue is empty."""

    def run():
        runs = 0
        while run_once(db, "e2e", get_settings(), utcnow):
            runs += 1
            assert runs < 500, "the queue never empties"
        return runs

    return run


@pytest.fixture
def send(people, run_worker):
    """send(source, file, ...) uploads one log as the analyst and runs the worker."""

    def upload(source, name, content=None, host=None):
        data = {"dataset_id": source, **({"source_host": host} if host else {})}
        content = content if content is not None else (LOGS / name).read_bytes()
        accepted = people["soc_analyst"].post(
            "/uploads", data=data, files={"file": (name, content)}
        )
        assert accepted.status_code == 202, accepted.text
        run_worker()
        job = people["soc_analyst"].get(accepted.json()["status_url"]).json()
        assert job["state"] == "done", job
        return accepted.json()["upload_id"], job["counts"]

    return upload
