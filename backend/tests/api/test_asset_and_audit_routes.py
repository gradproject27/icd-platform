"""The asset register and the audit trail over HTTP (P0-06, P0-07)."""

import pytest
from fastapi.testclient import TestClient

from app.db import get_engine
from app.main import app

BODY = {
    "asset_id": "srv-1",
    "owner": "Ann",
    "business_function": "Billing",
    "criticality_tier": 2,
    "environment": "production",
    "identifiers": [{"kind": "hostname", "value": "Web-01"}],
}


@pytest.fixture
def client(register_asset, monkeypatch):
    from sqlalchemy import text

    with get_engine().begin() as connection:
        connection.execute(text("TRUNCATE audit_records CASCADE"))
    monkeypatch.setenv("ICD_DEV_ROLE", "system_administrator")
    return TestClient(app)


def code(answer):
    return answer.json()["error"]["code"]


def test_create_change_and_read(client):
    created = client.post("/assets", json=BODY)
    assert created.status_code == 201, created.text
    assert created.json()["identifiers"][0]["value"] == "web-01"
    assert code(client.post("/assets", json=BODY)) == "conflict"
    changed = {k: v for k, v in BODY.items() if k != "asset_id"} | {"criticality_tier": 1}
    assert client.put("/assets/srv-1", json=changed | {"version": 1}).json()["version"] == 2
    assert code(client.put("/assets/srv-1", json=changed | {"version": 1})) == "conflict"
    assert client.put("/assets/none", json=changed | {"version": 1}).status_code == 404
    assert client.post("/assets", json=BODY | {"criticality_tier": 7}).status_code == 422
    page = client.get("/assets", params={"q": "web", "tier": 1}).json()
    assert (page["total"], page["items"][0]["asset_id"]) == (1, "srv-1")
    versions = client.get("/assets/srv-1/history").json()["items"]
    assert [(v["version"], v["changed_by"]) for v in versions] == [
        (1, "analyst-dev"),
        (2, "analyst-dev"),
    ]


def test_import(client):
    content = (
        "asset_id,owner,business_function,criticality_tier,environment,fixed_ips\n"
        "srv-2,Bob,Mail,3,production,10.0.0.7\n"
    )
    files = {"file": ("assets.csv", content)}
    dry = client.post("/assets/import", files=files, params={"dry_run": "true"}).json()
    assert (dry["applied"], dry["created"]) == (False, 1)
    assert client.get("/assets/srv-2").status_code == 404
    assert client.post("/assets/import", files=files).json()["applied"] is True
    assert client.get("/assets/srv-2").json()["identifiers"][0]["fixed"] is True


def test_the_whole_trail_in_pages_and_its_check(client):
    for i in range(5):
        body = BODY | {
            "asset_id": f"s{i}",
            "identifiers": [{"kind": "hostname", "value": f"h{i}"}],
        }
        client.post("/assets", json=body)
    first = client.get("/audit/records", params={"limit": 2}).json()
    assert [r["record"]["details"]["asset_id"] for r in first["items"]] == ["s4", "s3"]
    rest = client.get("/audit/records", params={"before": first["next_before"]}).json()
    assert ([r["seq"] for r in rest["items"]][0], rest["next_before"]) == (
        first["next_before"] - 1,
        None,
    )
    assert client.get("/audit/records", params={"event_type": "auth.logout"}).json()["items"] == []
    check = client.get("/audit/verification").json()
    assert (check["intact"], check["checked"], check["problems"]) == (True, 5, [])
