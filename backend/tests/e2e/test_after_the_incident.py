"""After an incident: the breach clocks, the times, the review and the record for a GRC tool,
through the real API, worker and database."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.jobs.queue import utcnow
from app.soc.aftermath import _finished_at
from app.soc.breach import working_days_after
from tests.e2e.test_company_risk import company, confirm, risks
from tests.e2e.test_risk_register import attacked, ok

__all__ = ["attacked", "company", "confirm"]  # fixtures


def moment(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def breach(browser, incident_id, **more):
    body = {"what": "Order rows were read", "laws": ["egypt_pdpl", "gdpr"], "high_risk": True,
            "aware_at": (utcnow() - timedelta(hours=1)).isoformat()} | more  # fmt: skip
    return browser.post(f"/incidents/{incident_id}/breach", json=body)


def close(people, incident_id):
    analyst = people["soc_analyst"]
    body = {"decision": "select", "scenario_id": "S1", "comment": "Stop it"}
    ok(analyst.post(f"/incidents/{incident_id}/decisions", json=body))
    verdict = {"verdict": "true_positive", "reason": "A real attack"}
    ok(analyst.put(f"/incidents/{incident_id}/case/verdict", json=verdict), 200)
    answer = analyst.post(f"/incidents/{incident_id}/close", json={"comment": "Handled"})
    assert answer.status_code in (200, 201), answer.text


def test_three_working_days_skip_friday_and_saturday():
    wednesday = datetime(2026, 12, 30, 10, tzinfo=UTC)
    assert working_days_after(wednesday, 3) == datetime(2027, 1, 4, 10, tzinfo=UTC)  # Monday
    late_thursday = datetime(2026, 12, 31, 23, tzinfo=UTC)  # already Friday in Cairo
    assert working_days_after(late_thursday, 1) == datetime(2027, 1, 2, 23, tzinfo=UTC)


def test_a_reopened_case_counts_to_its_last_end():
    at = [datetime(2026, 1, d, tzinfo=UTC) for d in range(1, 5)]
    story = [("resolved", at[0]), ("closed", at[1]), ("analysed", at[2]), ("closed", at[3])]
    assert _finished_at(story[:2], "closed") == at[0]
    assert _finished_at(story[:3], "analysed") is None
    assert _finished_at(story, "closed") == at[3]


# ---- the breach --------------------------------------------------------------------------------


def test_only_a_person_starts_the_breach_clocks(people, attacked):
    url = f"/incidents/{attacked}/breach"
    manager = people["soc_manager"]
    before = ok(manager.get(url), 200)
    assert (before["breach"], before["duties"]) == (None, [])
    assert breach(people["soc_analyst"], attacked).status_code == 403
    assert breach(manager, "nobody").status_code == 404
    late = (utcnow() + timedelta(hours=1)).isoformat()
    assert breach(manager, attacked, aware_at=late).status_code == 422

    file = ok(breach(manager, attacked, people=120))
    duties = {d["key"]: d for d in file["duties"]}
    assert list(duties) == ["pdpl_centre", "pdpl_people", "gdpr_authority", "gdpr_people",
                            "gdpr_record"]  # fmt: skip
    aware = moment(file["breach"]["aware_at"])
    for key in ("pdpl_centre", "gdpr_authority"):
        assert moment(duties[key]["due_at"]) == aware + timedelta(hours=72)
    assert duties["pdpl_people"]["due_at"] is None, "it counts from the report to the centre"
    assert breach(manager, attacked).status_code == 409
    called = [r["role"] for r in file["call_now"]]
    assert {"incident_lead", "data_protection_officer", "legal"} <= set(called)


def test_the_report_to_the_centre_starts_the_second_clock(people, attacked):
    ok(breach(people["risk_owner"], attacked, laws=["egypt_pdpl"], high_risk=False))
    analyst = people["soc_analyst"]
    [clock] = ok(analyst.get(f"/incidents/{attacked}/work"), 200)["deadlines"]
    assert clock["duty"] == "pdpl_centre"
    url = f"/incidents/{attacked}/deadlines/{clock['deadline_id']}/met"
    work = ok(analyst.post(url), 200)
    told = {d["duty"]: d for d in work["deadlines"]}
    start = moment(told["pdpl_centre"]["met_at"])
    assert moment(told["pdpl_people"]["due_at"]) == working_days_after(start, 3)
    assert analyst.post(url).status_code == 409


def test_a_withdrawn_breach_stops_its_clocks_and_stays_on_record(people, attacked):
    manager = people["soc_manager"]
    ok(breach(manager, attacked))
    url = f"/incidents/{attacked}/breach"
    file = ok(manager.post(f"{url}/withdrawal", json={"reason": "Test rows only"}), 200)
    assert file["breach"] is None and file["duties"] == []
    assert file["withdrawn"][0]["withdraw_reason"] == "Test rows only"
    assert ok(manager.get(f"/incidents/{attacked}/work"), 200)["deadlines"] == []
    assert manager.post(f"{url}/withdrawal", json={"reason": "x"}).status_code == 404
    ok(breach(manager, attacked, laws=["pci_dss"]))


def test_personal_data_is_shown_and_proves_nothing(people, send, company, confirm):
    company()
    confirm("shop-db-01")
    send("web-access", "web-access.log", host="shop-db-01")
    [incident_id] = risks(people)
    file = ok(people["soc_analyst"].get(f"/incidents/{incident_id}/breach"), 200)
    assert file["breach"] is None
    assert file["personal_data"] == [
        {"asset_id": "shop-db-01", "holds": "personal data of customers"}
    ]


def test_the_response_team(people):
    manager = people["soc_manager"]
    body = {"person": "Nour", "deputy": "Karim", "contact": "Extension 12"}
    assert people["soc_analyst"].put("/csirt/legal", json=body).status_code == 403
    items = {r["role"]: r for r in ok(manager.put("/csirt/legal", json=body), 200)["items"]}
    assert (items["legal"]["person"], items["management"]["person"]) == ("Nour", None)
    assert manager.put("/csirt/nobody", json=body).status_code == 422


# ---- times, review and record ------------------------------------------------------------------


@pytest.fixture
def ended(people, attacked):
    close(people, attacked)
    return attacked


def test_the_times_come_from_the_stored_moments(people, ended, db):
    with db.begin() as connection:  # a known distance: the attack began 90 minutes earlier
        connection.execute(
            text("UPDATE incidents SET first_event_at = created_at - interval '90 minutes'")
        )
    review = ok(people["soc_analyst"].get(f"/incidents/{ended}/review"), 200)
    times = review["times"]
    assert times["mttd_sec"] == 5400
    contained = moment(times["contained_at"]) - moment(times["detected_at"])
    assert times["mttc_sec"] == contained.total_seconds()
    assert times["mttr_sec"] >= times["mttc_sec"]
    checks = {c["step"]: c["met"] for c in review["checks"]}
    assert checks == {"detect": False, "contain": True, "recover": True}
    improve = [f["text"] for f in review["findings"] if f["kind"] == "improve"]
    assert "The attack was detected after the target of 60 minutes." in improve
    assert "The attack worked on web-01." in improve and "No playbook was used." in improve
    assert all(f["proposal"] for f in review["findings"] if f["kind"] == "improve")

    means = ok(people["soc_analyst"].get("/metrics/response-times"), 200)["levels"]
    high = next(level for level in means if level["level"] == "high")
    assert (high["detect"]["mean_sec"], high["detect"]["in_time"]) == (5400, 0)
    assert (high["contain"]["incidents"], high["contain"]["in_time"]) == (1, 1)
    low = next(level for level in means if level["level"] == "low")
    assert (low["incidents"], low["recover"]["mean_sec"]) == (0, None)


def test_a_review_is_approved_by_another_person_after_the_end(people, attacked, db):
    analyst, manager = people["soc_analyst"], people["soc_manager"]
    url = f"/incidents/{attacked}/review"
    text_of = {"root_cause": "The search field was not checked", "lessons": "Test every form",
               "actions": [{"text": "Fix it", "owner": "Mona", "due": "2027-01-10"}]}  # fmt: skip
    assert manager.post(f"{url}/approval", json={"version": 1}).status_code == 404
    first = ok(analyst.put(url, json=text_of | {"exercise_run_id": "EX-7"}), 200)
    assert first["written"]["version"] == 1
    assert analyst.put(url, json=text_of).status_code == 409, "it has version 1 by now"
    assert manager.post(f"{url}/approval", json={"version": 1}).status_code == 409, "still open"
    close(people, attacked)
    assert analyst.post(f"{url}/approval", json={"version": 1}).status_code == 403
    done = ok(manager.post(f"{url}/approval", json={"version": 1}), 200)
    assert done["written"]["approved_by"] == "soc-manager"
    assert done["changed_since_approval"] is False
    # The manager writes the next version: the approval is gone, and the manager cannot give it.
    again = ok(manager.put(url, json=text_of | {"version": 1}), 200)["written"]
    assert (again["version"], again["approved_by"]) == (2, None)
    assert manager.post(f"{url}/approval", json={"version": 2}).status_code == 409


def test_new_facts_after_the_approval_are_shown(people, ended):
    analyst, manager = people["soc_analyst"], people["soc_manager"]
    url = f"/incidents/{ended}/review"
    ok(analyst.put(url, json={"root_cause": "a", "lessons": "b"}), 200)
    ok(manager.post(f"{url}/approval", json={"version": 1}), 200)
    ok(manager.post(f"/incidents/{ended}/reopen", json={"comment": "New logs"}), 200)
    assert ok(analyst.get(url), 200)["changed_since_approval"] is True


def test_the_record_for_a_grc_tool(people, attacked):
    analyst = people["soc_analyst"]
    url = f"/incidents/{attacked}/grc-record"
    assert people["risk_owner"].get(url).status_code == 403
    before = ok(analyst.get(url), 200)
    assert (before["containment_status"], before["mttc_sec"]) == ("not_contained", None)
    assert (before["residual_status"], before["risk_level"]) == ("not reduced", "high")
    assert before["mitre_technique_id"] and before["alerts"] and before["risk_reasons"]
    close(people, attacked)
    after = ok(analyst.get(url), 200)
    assert (after["target_asset"], after["containment_action"]) == ("web-01", "S1")
    assert after["containment_status"] == "contained_simulated"
    assert after["residual_status"] == "projected: moderate"
    assert after["mttc_sec"] is not None and after["mttr_sec"] is not None
    file = json.loads(ok(analyst.post(f"/incidents/{attacked}/report-export"), 200)["content"])
    assert file["grc"]["mttc_sec"] == after["mttc_sec"]
    assert file["review"]["times"]["mttr_sec"] == after["mttr_sec"]


def test_the_new_targets_are_kept_apart(people):
    manager = people["soc_manager"]
    old = {"level": "high", "take_minutes": 30, "decide_minutes": 240}
    keep = ok(manager.put("/sla/targets", json={"items": [old]}), 200)["levels"]
    high = next(x["target"] for x in keep if x["target"]["level"] == "high")
    assert (high["contain_minutes"], high["changed_by"]) == (240, None)
    new = ok(manager.put("/sla/targets", json={"items": [old | {"contain_minutes": 60}]}), 200)
    high = next(x["target"] for x in new["levels"] if x["target"]["level"] == "high")
    assert (high["contain_minutes"], high["recover_minutes"]) == (60, 1440)
    wrong = {"items": [old | {"contain_minutes": 5000}]}
    assert manager.put("/sla/targets", json=wrong).status_code == 422
