"""The risk after a response, and the risk register with a signed acceptance, through the real API,
worker and database."""

import threading
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.auth.service import create_user
from app.contracts import UserRole
from app.jobs.queue import utcnow
from app.main import app
from app.response.clock import FakeClock
from app.response.expiry import run_expiry_loop
from app.soc.risks import end_acceptances
from tests.e2e.conftest import PASSWORD
from tests.e2e.test_company_risk import company, confirm, injection, risks

__all__ = ["company", "confirm"]  # fixtures


def day(days):
    return (utcnow().date() + timedelta(days=days)).isoformat()


@pytest.fixture
def second_owner(db):
    create_user(db, "risk-owner-2", UserRole.RISK_OWNER, PASSWORD, utcnow())
    browser = TestClient(app, base_url="https://icd.test")
    browser.post("/auth/login", json={"username": "risk-owner-2", "password": PASSWORD})
    new = {"current_password": PASSWORD, "new_password": PASSWORD + "-2"}
    assert browser.post("/auth/password", json=new).status_code == 200
    return browser


@pytest.fixture
def attacked(people, send, company, confirm):
    """The incident of a break-in on the website, whose impact is confirmed: risk High, 80."""
    company()
    confirm("web-01")
    send("web-access", "web-access.log", host="web-01")
    [(incident_id, risk)] = risks(people).items()
    assert risk["score"] == 80
    return incident_id


@pytest.fixture
def weakness(people, company, confirm):
    company()
    confirm("web-01")
    body = {"asset_id": "web-01", "cve": "CWE-89", "title": "SQL injection", "severity": "high",
            "source": "Tester"}  # fmt: skip
    return people["risk_owner"].post("/vulnerabilities", json=body).json()["vulnerability_id"]


def ok(answer, status=201):
    assert answer.status_code == status, answer.text
    return answer.json()


def register(browser, **body):
    return browser.post("/risk-register", json={"description": "Customers lose data"} | body)


def treat(browser, risk_id, choice, **more):
    body = {"choice": choice, "plan": "The plan", "until": day(30)} | more
    return browser.post(f"/risk-register/{risk_id}/treatments", json=body)


def sign(browser, risk, **more):
    body = {"treatment_id": risk["treatments"][0]["treatment_id"], "level": risk["level"],
            "accept": True, "reason": "The sale ends first", "until": day(30)} | more  # fmt: skip
    return browser.post(f"/risk-register/{risk['risk_id']}/acceptance", json=body)


def weakness_state(people, vulnerability_id):
    items = people["soc_analyst"].get("/vulnerabilities").json()["items"]
    return next(i["status"] for i in items if i["vulnerability_id"] == vulnerability_id)


# ---- the risk after a response -----------------------------------------------------------------


def test_the_risk_after_a_response(people, attacked):
    analyst = people["soc_analyst"]
    url = f"/incidents/{attacked}"
    nothing = ok(analyst.get(f"{url}/risk-after-response"), 200)
    assert nothing["projected"] is None and "No response" in nothing["explanation"]
    preview = ok(analyst.get(f"{url}/response-preview"), 200)["scenarios"]
    after = {s["scenario_id"]: s["risk_after"] for s in preview}
    assert (after["S1"]["before_score"], after["S1"]["after_score"]) == (80, 50)
    assert "already worked" in after["S1"]["reason"] and after["S4"] is None

    before = risks(people)[attacked]
    body = {"decision": "select", "scenario_id": "S1", "comment": "Stop it"}
    ok(analyst.post(f"{url}/decisions", json=body))
    done = ok(analyst.get(f"{url}/risk-after-response"), 200)
    assert (done["scenario_id"], done["projected"]["after"]) == ("S1", "moderate")
    assert "No real system" in done["explanation"]
    assert risks(people)[attacked] == before, "the risk of the incident itself does not change"
    assert people["system_administrator"].get(f"{url}/risk-after-response").status_code == 403


def test_releasing_the_host_takes_the_projection_back(people, attacked):
    analyst = people["soc_analyst"]
    url = f"/incidents/{attacked}"
    body = {"decision": "select", "scenario_id": "S4", "comment": "False alarm"}
    ok(analyst.post(f"{url}/decisions", json=body))
    answer = ok(analyst.get(f"{url}/risk-after-response"), 200)
    assert answer["projected"] is None and "not isolated" in answer["explanation"]


# ---- the register ------------------------------------------------------------------------------


def test_an_incident_on_the_register(people, second_owner, attacked):
    analyst, owner = people["soc_analyst"], people["risk_owner"]
    risk = ok(register(analyst, incident_id=attacked))
    assert (risk["level"], risk["state"], risk["asset_id"]) == ("high", "open", "web-01")
    asset = ok(owner.get("/assets/web-01"), 200)
    assert risk["owner"] == asset["owner"]
    assert register(owner, incident_id=attacked).status_code == 409
    assert register(owner, incident_id="nobody").status_code == 404
    assert register(owner).status_code == 422
    assert register(owner, incident_id=attacked, vulnerability_id=1).status_code == 422
    assert register(people["auditor"], incident_id=attacked).status_code == 403
    assert register(people["system_administrator"], incident_id=attacked).status_code == 403

    number = risk["risk_id"]
    assert treat(analyst, number, "transfer").status_code == 422, "to whom?"
    assert treat(analyst, number, "avoid", party="Insurer").status_code == 422
    assert treat(analyst, number, "mitigate", until=day(-1)).status_code == 422
    for choice, more in (("transfer", {"party": "Insurer"}), ("avoid", {}), ("mitigate", {})):
        risk = ok(treat(owner, number, choice, **more))
        assert risk["state"] == "treated"
    assert [t["state"] for t in risk["treatments"]] == ["active", "ended", "ended"]

    path = f"/risk-register/{number}/closure"
    body = {"treatment_id": risk["treatments"][0]["treatment_id"], "reason": "Tested again"}
    assert analyst.post(path, json=body).status_code == 403
    assert owner.post(path, json=body).status_code == 409, "the same person chose the treatment"
    assert ok(second_owner.post(path, json=body), 200)["state"] == "closed"
    assert treat(owner, number, "avoid").status_code == 409
    listed = ok(owner.get("/risk-register"), 200)
    assert (listed["items"], listed["by_state"]["closed"]) == ([], 1)
    assert ok(owner.get("/risk-register", params={"incident_id": attacked}), 200)["total"] == 1

    trail = ok(analyst.get(f"/incidents/{attacked}/audit"), 200)["items"]
    kinds = [i["event_type"] for i in trail if i["event_type"].startswith("risk.")]
    assert sorted(set(kinds)) == ["risk.closed", "risk.registered", "risk.treatment_chosen"]
    ok(register(analyst, incident_id=attacked))


def test_an_acceptance_needs_a_second_risk_owner(people, second_owner, attacked, db):
    analyst, owner = people["soc_analyst"], people["risk_owner"]
    number = ok(register(analyst, incident_id=attacked))["risk_id"]
    ok(treat(analyst, number, "mitigate"))
    assert treat(owner, number, "accept", until=day(366)).status_code == 422
    risk = ok(treat(owner, number, "accept"))
    assert risk["state"] == "pending"
    assert [t["state"] for t in risk["treatments"]] == ["pending", "active"], "still mitigated"

    assert sign(analyst, risk).status_code == 403
    assert sign(people["soc_manager"], risk).status_code == 403
    assert sign(owner, risk).status_code == 409, "the one who proposed it"
    assert sign(second_owner, risk, until=None).status_code == 422
    assert sign(second_owner, risk, reason=" ").status_code == 422
    assert sign(second_owner, risk, until=day(400)).status_code == 422
    assert sign(second_owner, risk, level="low").status_code == 409, "not what was read"
    assert sign(second_owner, risk, treatment_id=999).status_code == 409

    done = ok(sign(second_owner, risk, until=day(10)), 200)
    top = done["treatments"][0]
    assert (done["state"], top["signed_by"], top["until"]) == ("accepted", "risk-owner-2", day(10))
    assert (top["accepted_level"], done["treatments"][1]["state"]) == ("high", "ended")
    assert sign(second_owner, risk).status_code == 409, "once"
    close = {"treatment_id": top["treatment_id"], "reason": "x"}
    assert owner.post(f"/risk-register/{number}/closure", json=close).status_code == 409

    # The database refuses it too, whoever writes to it.
    with pytest.raises(IntegrityError), db.begin() as connection:
        connection.execute(text("UPDATE risk_treatments SET signed_by = proposed_by"))
    with pytest.raises(IntegrityError), db.begin() as connection:
        connection.execute(
            text(
                "UPDATE risk_treatments SET signed_by = NULL, signed_at = NULL, sign_reason = NULL"
            )
        )


def test_a_refused_acceptance_leaves_the_risk_open(people, second_owner, attacked):
    owner = people["risk_owner"]
    number = ok(register(owner, incident_id=attacked))["risk_id"]
    risk = ok(treat(owner, number, "accept"))
    refused = ok(sign(second_owner, risk, accept=False, until=None, reason="Too much"), 200)
    assert (refused["state"], refused["treatments"][0]["state"]) == ("open", "refused")


def test_an_acceptance_ends_by_itself(people, second_owner, weakness, db):
    owner = people["risk_owner"]
    assert register(owner, vulnerability_id=weakness).status_code == 422, "how likely?"
    risk = ok(register(owner, vulnerability_id=weakness, likelihood="high"))
    assert risk["level"] == "high" and "confirmed by the Risk Owner" in risk["level_reason"]
    risk = ok(treat(owner, risk["risk_id"], "accept"))
    assert weakness_state(people, weakness) == "open", "not before it is signed"
    ok(sign(second_owner, risk), 200)
    assert weakness_state(people, weakness) == "accepted"

    now = utcnow()
    assert end_acceptances(db, now) == []
    assert end_acceptances(db, now + timedelta(days=30)) == [], "the last day still counts"
    assert end_acceptances(db, now + timedelta(days=31)) == [risk["risk_id"]]
    assert end_acceptances(db, now + timedelta(days=31)) == []
    [again] = ok(owner.get("/risk-register"), 200)["items"]
    assert again["state"] == "open" and "last day" in again["treatments"][0]["end_reason"]
    assert weakness_state(people, weakness) == "open"
    record = ok(people["auditor"].get("/audit/records"), 200)["items"][0]["record"]
    assert (record["event_type"], record["actor"]) == ("risk.acceptance_ended", "system")


def test_the_worker_ends_it(people, second_owner, weakness, db):
    owner = people["risk_owner"]
    risk = ok(register(owner, vulnerability_id=weakness, likelihood="high"))
    ok(sign(second_owner, ok(treat(owner, risk["risk_id"], "accept"))), 200)
    stop = threading.Event()
    clock = FakeClock(utcnow() + timedelta(days=31))
    worker = threading.Thread(target=run_expiry_loop, args=(db, stop, clock, 0.05))
    worker.start()
    try:
        for _ in range(100):
            if weakness_state(people, weakness) == "open":
                break
            time.sleep(0.05)
    finally:
        stop.set()
        worker.join()
    assert weakness_state(people, weakness) == "open"


def test_a_risk_that_rises_is_not_covered_by_the_signature(people, second_owner, send, company,
                                                           confirm, db):  # fmt: skip
    company()
    send("web-access", "a.log", injection(), host="pay-gw-01")
    [incident_id] = risks(people)
    owner = people["risk_owner"]
    risk = ok(register(owner, incident_id=incident_id))
    assert risk["level"] == "moderate"
    ok(sign(second_owner, ok(treat(owner, risk["risk_id"], "accept"))), 200)
    confirm("pay-gw-01")  # Very High: the risk is High now
    assert end_acceptances(db, utcnow()) == [risk["risk_id"]]
    [again] = ok(owner.get("/risk-register"), 200)["items"]
    assert "rose from moderate to high" in again["treatments"][0]["end_reason"]


def test_a_repair_closes_the_risk_of_a_weakness(people, second_owner, weakness):
    owner = people["risk_owner"]
    path = f"/vulnerabilities/{weakness}"
    risk = ok(register(owner, vulnerability_id=weakness, likelihood="moderate"))
    ok(sign(second_owner, ok(treat(owner, risk["risk_id"], "accept"))), 200)
    ok(owner.put(path, json={"status": "open"}), 200)
    [item] = ok(owner.get("/risk-register"), 200)["items"]
    assert (item["state"], item["treatments"][0]["state"]) == ("open", "ended")
    ok(owner.put(path, json={"status": "fixed"}), 200)
    [item] = ok(owner.get("/risk-register", params={"state": "closed"}), 200)["items"]
    assert "repaired" in item["close_reason"] and item["closed_by"] == "risk-owner"
    assert register(owner, vulnerability_id=weakness, likelihood="low").status_code == 409
