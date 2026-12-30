"""The demo company through the real API, worker and database: its assets are imported, the Risk
Owner confirms an impact, and the undecided incidents on that asset are rated again."""

from pathlib import Path

import pytest
from sqlalchemy import text

COMPANY = Path(__file__).resolve().parents[3] / "fixtures" / "company" / "assets.csv"
LOGS = Path(__file__).resolve().parents[3] / "fixtures" / "logs"


@pytest.fixture
def company(people):
    """company() imports the 12 assets, as the Risk Owner would. Nothing is confirmed yet."""

    def run():
        files = {"file": ("assets.csv", COMPANY.read_bytes())}
        answer = people["risk_owner"].post("/assets/import", files=files).json()
        assert (answer["applied"], answer["created"]) == (True, 12), answer

    return run


@pytest.fixture
def confirm(people):
    def run(asset_id):
        owner = people["risk_owner"]
        version = owner.get(f"/assets/{asset_id}").json()["version"]
        answer = owner.post(
            f"/assets/{asset_id}/confirmation", json={"version": version, "note": "Agreed"}
        )
        assert answer.status_code == 200, answer.text

    return run


def risks(people, **params):
    found = people["soc_analyst"].get("/incidents", params=params).json()["items"]
    return {i["incident"]["incident_id"]: i["incident"]["risk"] for i in found}


def updates(people, incident_id):
    items = people["soc_analyst"].get(f"/incidents/{incident_id}/audit").json()["items"]
    return [i["details"] for i in items if i["event_type"] == "incident.updated"]


def steps(people, incident_id):
    items = people["soc_analyst"].get(f"/incidents/{incident_id}/audit").json()["items"]
    return [i["details"]["transition_id"] for i in items if i["event_type"] == "status_changed"]


def injection():
    lines = (LOGS / "web-access.log").read_text().splitlines()
    return next(line for line in lines if "union" in line.lower()).encode() + b"\n"


def test_a_confirmed_impact_rates_the_undecided_incidents_again(people, send, company, confirm, db):
    company()
    send("web-access", "a.log", injection(), host="pay-gw-01")
    send("web-access", "b.log", injection(), host="dev-01")
    before = risks(people)
    by_asset = {r["nist"]["assets"][0]["asset_id"]: i for i, r in before.items()}
    assert set(by_asset) == {"pay-gw-01", "dev-01"}
    # Registered, but nobody confirmed it: both count as High, and both say so.
    assert {(r["score"], "impact_unconfirmed" in r["flags"]) for r in before.values()} == {
        (50, True)
    }

    gateway, test_server = by_asset["pay-gw-01"], by_asset["dev-01"]
    confirm("pay-gw-01")
    after = risks(people)
    assert after[test_server] == before[test_server], "another asset's incident does not change"
    top = after[gateway]["nist"]["assets"][0]
    assert (after[gateway]["score"], top["impact"]) == (80, "very_high")
    assert (top["impact_basis"], after[gateway]["flags"]) == ("confirmed", ["outcome_unknown"])
    [line] = updates(people, gateway)
    assert (line["change"], line["asset_id"]) == ("asset impact confirmed", "pay-gw-01")
    assert (line["previous_risk_score"], line["risk_score"]) == (50, 80)
    # The level rose, so the incident is analysed and judged again.
    assert steps(people, gateway) == ["T01", "T02", "T04", "T19"]

    confirm("dev-01")
    assert risks(people)[test_server]["score"] == 20
    assert steps(people, test_server) == ["T01", "T02", "T04"]
    with db.connect() as connection:  # the first result stays in the history
        kept = connection.scalars(
            text("SELECT score FROM risk_assessments WHERE incident_id = :i ORDER BY 1"),
            {"i": gateway},
        ).all()
    assert kept == [50, 80]


def test_a_decided_incident_keeps_its_risk(people, send, company, confirm):
    company()
    send("web-access", "web-access.log", host="dev-01")
    [(incident_id, before)] = risks(people).items()
    assert before["score"] == 80
    url = f"/incidents/{incident_id}"
    done = people["soc_analyst"].post(
        f"{url}/decisions", json={"decision": "approve", "comment": "Seen"}
    )
    assert done.status_code == 201, done.text
    confirm("dev-01")
    assert risks(people)[incident_id] == before and updates(people, incident_id) == []


def test_incidents_that_came_before_the_register(people, send, company, confirm):
    send("linux-auth", "linux-auth.log")
    [(incident_id, before)] = risks(people).items()
    assert "asset_unknown" in before["flags"]
    company()
    confirm("web-01")
    after = risks(people)[incident_id]
    assert after["flags"] == [] and after["nist"]["assets"][0]["asset_id"] == "web-01"
    assert after["nist"]["assets"][0]["outcome"] == "confirmed"


def test_equal_scores_are_listed_by_impact(people, send, company, confirm):
    """A High risk of 80 on a Very High asset comes before one on a High asset."""
    company()
    for asset_id in ("web-01", "pay-gw-01"):
        confirm(asset_id)
    send("web-access", "web-access.log", host="web-01")
    send("web-access", "b.log", injection(), host="pay-gw-01")
    listed = list(risks(people, sort="-risk_score").values())
    assert [(r["score"], r["nist"]["assets"][0]["asset_id"]) for r in listed] == [
        (80, "pay-gw-01"),
        (80, "web-01"),
    ]
    assert list(risks(people, sort="risk_score").values()) == listed[::-1]


def test_after_the_method_changed_the_undecided_incidents_can_be_rated_again(
    people, send, monkeypatch, capsys
):
    from app.incidents.rerate import main

    monkeypatch.setenv("ICD_RISK_CONFIG", "risk-v0.3.toml")
    send("web-access", "web-access.log", host="web-01")
    [(incident_id, old)] = risks(people).items()
    assert (old["config_version"], old["nist"]) == ("risk-v0.3", None)
    monkeypatch.setenv("ICD_RISK_CONFIG", "")
    assert main() == 0
    assert "1 undecided incidents, 1 rated again" in capsys.readouterr().out
    assert risks(people)[incident_id]["config_version"] == "nist-v2"
    assert main() == 0
    assert "0 rated again" in capsys.readouterr().out
    assert len(updates(people, incident_id)) == 1
