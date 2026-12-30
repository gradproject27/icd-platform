"""P0-03: every route has a permission, and every role gets exactly what the matrix says."""

import subprocess
import sys

import pytest

from app.auth.permissions import MATRIX, ROUTES, Permission, allowed, permissions_of
from app.contracts import UserRole
from app.main import app
from tests.auth.conftest import ROLES, audited

A, M, R, U, P = (
    UserRole.SOC_ANALYST,
    UserRole.SOC_MANAGER,
    UserRole.RISK_OWNER,
    UserRole.AUDITOR,
    UserRole.SYSTEM_ADMINISTRATOR,
)
# Written out by hand on purpose: a change of the matrix must be made twice, knowingly.
EXPECTED = {
    "incidents.read": {A, M, R, U},
    "incidents.read_raw": {A, M, U},
    "incidents.decide": {A},
    "incidents.close": {A, M},
    "analysis.run": {A, M},
    "cases.work": {A, M},
    "incidents.export": {A, M, U},
    "incidents.read_audit": {A, M, U, P},
    "uploads.read": {A, M, U, P},
    "uploads.create": {A, P},
    "assets.read": {A, M, R, U, P},
    "assets.write": {R, P},
    "assets.confirm": {R},
    "configuration.read": {A, M, R, U, P},
    "audit.read": {U, P},
    "users.manage": {P},
    "detection.manage": {M},
    "intel.write": {A, M},
    "connectors.manage": {P},
    "soc.manage": {M},
    "compliance.read": {M, R, U, P},
    "risks.read": {A, M, R, U},
    "risks.write": {A, M, R},
    "risks.sign": {R},
    "breaches.confirm": {M, R},
    "governance.write": {M, R},
    "governance.approve": {R},
    "ratings.give": {A, M, R},
}


def all_routes(routes):
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            yield from all_routes(inner.routes)
        else:
            for method in getattr(route, "methods", None) or {"WS"}:
                if method != "HEAD":
                    yield method, route.path


def test_the_matrix_is_the_agreed_one():
    assert {p.value: set(roles) for p, roles in MATRIX.items()} == EXPECTED


def test_every_route_has_a_permission_and_no_entry_is_stale():
    documentation = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}
    found = {r for r in all_routes(app.routes) if r[1] not in documentation}
    assert found == set(ROUTES)


def test_only_login_logout_and_health_are_public():
    public = {route for route, p in ROUTES.items() if p == Permission.PUBLIC}
    assert public == {("GET", "/health"), ("POST", "/auth/login"), ("POST", "/auth/logout")}


def test_only_the_intake_of_a_connector_uses_the_token_of_a_connector(client):
    by_token = {route for route, p in ROUTES.items() if p == Permission.CONNECTOR_TOKEN}
    assert by_token == {("POST", "/ingest/{connector_id}")}
    assert client.post("/ingest/x", content=b"{}").status_code == 401


def test_the_retired_role_has_no_permission():
    assert permissions_of(UserRole.SECURITY_ENGINEER) == []


def call(client, method, path):
    url = path.format(upload_id="x", job_id="x", incident_id="x", event_id="x", username="x",
                      asset_id="x", alert_id="x", sha256="0" * 64, rule_id="x",
                      entry_id=1, indicator_id=1, vulnerability_id=1, task_id=1, deadline_id=1,
                      playbook_id="x", view_id=1, risk_id=1, regulation_id=1,
                      policy_id=1, round_id=1, number=1, option_id=1, connector_id="x",
                      role="legal")  # fmt: skip
    return client.request(method, url)


NO_SESSION = (Permission.PUBLIC, Permission.CONNECTOR_TOKEN)
HTTP = [r for r in ROUTES if r[0] != "WS" and ROUTES[r] not in NO_SESSION]


@pytest.mark.parametrize("role", ROLES)
def test_each_role_is_refused_exactly_where_the_matrix_says(signed_in, db, role):
    client = signed_in(role)
    for method, path in HTTP:
        answer = call(client, method, path)
        if allowed(role, ROUTES[method, path]):
            assert answer.status_code not in (401, 403), (role, method, path, answer.text)
        else:
            assert answer.status_code == 403, (role, method, path)
            assert answer.json()["error"]["code"] == "not_authorized"
    refused = [d for kind, actor, d in audited(db) if kind == "access.refused"]
    assert len(refused) == sum(not allowed(role, ROUTES[r]) for r in HTTP)


def test_without_a_session_everything_but_the_public_routes_is_401(client):
    for method, path in HTTP:
        assert call(client, method, path).status_code == 401, (method, path)
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("mode", ["", "session"])
def test_the_documentation_is_not_served_without_dev_mode(mode):
    code = "from app.main import app; print(app.docs_url, app.openapi_url)"
    import os

    out = subprocess.run([sys.executable, "-c", code], env=os.environ | {"ICD_AUTH_MODE": mode},
                         capture_output=True, text=True, check=True).stdout  # fmt: skip
    assert out.strip() == "None None"
