"""Governance through the real API and database: the library, a new regulation, mappings, policies,
AI models, the budget and the recovery sites. Nothing here may change a risk score."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.e2e.test_company_risk import company, confirm, risks
from tests.e2e.test_risk_register import attacked, day, ok, second_owner
from tests.grc.make_pdf import make_pdf

__all__ = ["attacked", "company", "confirm", "second_owner"]  # fixtures

LAW = make_pdf(
    [
        ["Shop Law", "Article 1", "Every shop shall keep a log of its sales."],
        ["Article 2", "A shop must not keep card data.", "Article 3", "This law has three parts."],
    ]
)


@pytest.fixture
def owner(people):
    return people["risk_owner"]


@pytest.fixture
def manager(people):
    return people["soc_manager"]


def control(browser, key):
    return next(c for c in browser.get("/governance").json()["controls"] if c["key"] == key)


def clause(browser, ref):
    standards = browser.get("/governance").json()["standards"]
    return next(c for s in standards for c in s["clauses"] if c["clause"] == ref)


def recorded(people, kind):
    page = people["auditor"].get("/audit/records", params={"event_type": kind}).json()
    return [i["record"]["details"] for i in page["items"]]


def test_without_data_nothing_is_called_good(owner):
    found = owner.get("/governance").json()
    by_key = {c["key"]: c for c in found["controls"]}
    assert len(found["standards"]) == 7 and len(by_key) == 21
    assert by_key["suppliers"]["result"] == "unknown"  # ICD cannot see it and says so
    assert by_key["policies"]["evidence"]["finding"] == "Approved documents: 0 of 63."
    assert by_key["assets"]["result"] != "holds"
    results = {c["result"] for s in found["standards"] for c in s["clauses"]}
    assert "gap" not in results, "every clause of the library has a control"


def test_a_success_is_drift_until_the_review_is_approved(people, attacked, owner):
    """Clause, control, evidence and risk in one chain (M09-04), and the drift in it (M09-03)."""
    before = risks(people)
    coding = control(owner, "secure-coding")
    assert coding["result"] == "drift"
    assert {d["incident_id"] for d in coding["drift"]} == {attacked}
    assert clause(owner, "pci:6.2.4")["result"] == "drift"
    assert coding["risks"] == []
    ok(owner.post("/risk-register", json={"incident_id": attacked, "description": "Data loss"}))
    [risk] = control(owner, "secure-coding")["risks"]
    assert (risk["level"], risk["state"]) == ("high", "open")
    assert risks(people) == before


def test_a_regulation_becomes_clauses_only_when_a_person_confirms(people, manager, owner):
    files = {"file": ("shop.pdf", LAW)}
    read = ok(manager.post("/governance/regulations", files=files, data={"title": "Shop Law"}))
    assert [(c["ref"], c["page"], c["state"]) for c in read["clauses"]] == [
        ("Article 1", 1, "found"), ("Article 2", 2, "found"), ("Article 3", 2, "found")
    ]  # fmt: skip
    assert [len(c["duties"]) for c in read["clauses"]] == [1, 1, 0]
    assert manager.post(
        "/governance/regulations", files=files, data={"title": "Again"}
    ).status_code == 409  # fmt: skip
    link = {"clause": "doc1:Article 1", "control": "audit", "reason": "The audit trail is a log"}
    assert manager.post("/governance/links", json=link).status_code == 404

    [one, two, three] = [c["clause_id"] for c in read["clauses"]]
    review = "/governance/regulations/1/review"
    ok(manager.post(review, json={"clause_ids": [one, two], "confirm": True}), 200)
    done = ok(manager.post(review, json={"clause_ids": [three], "confirm": False}), 200)
    assert done["regulation"]["waiting"] == 0
    assert clause(owner, "doc1:Article 1")["result"] == "gap"

    ok(manager.post("/governance/links", json=link))
    assert clause(owner, "doc1:Article 1")["controls"] == ["audit"]
    assert manager.post("/governance/links", json=link).status_code == 409
    reject = {"clause_ids": [one], "confirm": False}
    assert manager.post(review, json=reject).status_code == 409, "it is linked"
    assert manager.post(review, json={"clause_ids": [99], "confirm": True}).status_code == 404
    [added] = recorded(people, "governance.regulation_added")
    assert (added["pages"], added["clauses"]) == (2, 3)
    bad = manager.post(
        "/governance/regulations", files={"file": ("x.pdf", b"text")}, data={"title": "x"}
    )
    assert (bad.status_code, bad.json()["error"]["message"]) == (422, "The file is not a PDF.")


def test_a_conflict_is_decided_by_a_person_and_never_by_its_author(manager, owner):
    first = owner.get("/governance/mappings").json()
    assert first["open_conflicts"] == 3
    one = first["items"][0]
    assert (one["relation"], one["proposed_by"]) == ("conflicting", None)
    body = {"source": one["source"], "target": one["target"], "approve": True,
            "decision": "The stricter rule is followed for all customers"}  # fmt: skip
    after = ok(manager.post("/governance/mappings/decision", json=body), 200)
    assert after["open_conflicts"] == 2
    assert manager.post("/governance/mappings/decision", json=body).status_code == 409

    new = {"source": "pci:6.2.4", "target": "gdpr:Art. 32", "relation": "partial",
           "reason": "Both ask for safe code"}  # fmt: skip
    assert manager.post("/governance/mappings", json=new).status_code == 422, "no difference"
    new["difference"] = "GDPR names no attack"
    same = new | {"target": "pci:6.3.3"}
    assert manager.post("/governance/mappings", json=same).status_code == 422
    ok(manager.post("/governance/mappings", json=new))
    turned = new | {"source": new["target"], "target": new["source"]}
    assert owner.post("/governance/mappings", json=turned).status_code == 409
    decide = {"source": new["source"], "target": new["target"], "approve": False,
              "decision": "Too weak"}  # fmt: skip
    assert manager.post("/governance/mappings/decision", json=decide).status_code == 409
    ok(owner.post("/governance/mappings/decision", json=decide), 200)
    ok(owner.post("/governance/mappings", json=turned))  # a rejected one can come back


def test_three_documents_per_control_with_a_second_signature(
    people, manager, owner, second_owner, db
):
    drafts = ok(owner.post("/governance/policies", json={"control": "mfa"}))
    assert [p["tier"] for p in drafts["items"]] == ["policy", "standard", "procedure"]
    assert {c["clause"] for c in drafts["items"][0]["clauses"]} >= {"pci:8.4.2"}
    assert owner.post("/governance/policies", json={"control": "mfa"}).status_code == 409
    assert owner.post("/governance/policies", json={"control": "nothing"}).status_code == 404

    path = "/governance/policies/1"
    assert owner.post(f"{path}/approval", json={"version": 1}).status_code == 409, "the writer"
    assert manager.post(f"{path}/approval", json={"version": 1}).status_code == 403
    signed = ok(second_owner.post(f"{path}/approval", json={"version": 1}), 200)["items"][0]
    assert signed["approved_by"] == "risk-owner-2"
    [mark] = [p for p in control(owner, "mfa")["policies"] if p["tier"] == "policy"]
    assert mark["approved"]

    new = {"title": "Policy: Second factor", "body": "All of us use it.", "version": 1}
    changed = ok(manager.put(path, json=new), 200)["items"][0]
    assert (changed["version"], changed["approved_by"]) == (2, None)
    assert manager.put(path, json=new).status_code == 409, "an old version"
    assert owner.post(f"{path}/approval", json={"version": 1}).status_code == 409
    ok(owner.post(f"{path}/approval", json={"version": 2}), 200)
    assert len(recorded(people, "governance.policy_approved")) == 2
    with pytest.raises(IntegrityError), db.begin() as connection:
        connection.execute(text("UPDATE policies SET approved_by = written_by WHERE policy_id = 1"))


def test_a_model_in_use_shows_up_until_it_is_approved(
    people, attacked, run_worker, manager, owner, db
):
    found = owner.get("/governance/ai-models").json()
    [model] = found["items"]  # the stub wrote the report of the incident
    assert model["in_use"] and model["text"] is None and "nobody" in model["problem"]
    assert control(owner, "ai-register")["result"] == "attention"
    body = found["suggestion"] | {"model_id": model["model_id"]}
    assert manager.put("/governance/ai-models", json=body).status_code == 422, "no owner named"
    body["owner"] = "Sara"
    ok(manager.put("/governance/ai-models", json=body), 200)
    assert manager.put("/governance/ai-models", json=body).status_code == 409
    sign = {"model_id": model["model_id"], "version": 1}
    ok(owner.post("/governance/ai-models/approval", json=sign), 200)
    [model] = owner.get("/governance/ai-models").json()["items"]
    assert (model["problem"], model["approved_by"]) == (None, "risk-owner")
    assert control(owner, "ai-register")["result"] == "holds"
    with db.begin() as connection:  # another prompt than the approved one
        connection.execute(text("UPDATE ai_models SET prompt_version = 'older'"))
    [model] = owner.get("/governance/ai-models").json()["items"]
    assert "another prompt" in model["problem"]


def test_the_budget_buys_the_largest_fall_of_risk(people, attacked, manager, owner):
    ok(owner.post("/risk-register", json={"incident_id": attacked, "description": "Data loss"}))
    before = risks(people)

    def add(title, cost, level):
        body = {"title": title, "cost": cost, "reason": "Expert view",
                "effects": [{"risk_id": 1, "level_after": level}]}  # fmt: skip
        return manager.post("/governance/options", json=body)

    assert add("Nothing", 1, "high").status_code == 422, "it lowers nothing"
    ok(add("Filter", 100, "moderate"))
    ok(add("New shop", 900, "low"))

    def plan(budget):
        found = owner.get("/governance/budget", params={"budget": budget}).json()
        return [o["title"] for o in found["options"] if o["chosen"]], found["points_after"]

    assert plan(99) == ([], 80)
    assert plan(899) == (["Filter"], 50)
    assert plan(1000) == (["New shop"], 20)  # both together save no more, so the cheaper one
    assert owner.delete("/governance/options/2").status_code == 200
    assert plan(1000) == (["Filter"], 50)
    treatment = {"choice": "mitigate", "plan": "Filter", "until": day(30)}
    ok(owner.post("/risk-register/1/treatments", json=treatment))
    assert risks(people) == before


def test_each_asset_gets_a_recovery_site(company, owner):
    company()
    found = owner.get("/governance/recovery-sites", params={"limit": "warm"}).json()
    assert len(found["items"]) == 12 and found["without_profile"] == []
    by_id = {i["asset_id"]: i for i in found["items"]}
    assert by_id["pay-gw-01"]["site"] == "mirrored" and not by_id["pay-gw-01"]["affordable"]
    assert "Risk Owner" in by_id["pay-gw-01"]["problem"]
    assert by_id["dev-01"]["shared"] and by_id["dev-01"]["affordable"]


def test_the_text_of_a_contract_is_not_stored(people, owner):
    before = len(recorded(people, "governance.option_changed"))
    answer = ok(owner.post("/governance/contract-check", json={"text": "We act promptly."}), 200)
    assert [v["words"] for v in answer["vague"]] == ["promptly"]
    assert len(recorded(people, "governance.option_changed")) == before
