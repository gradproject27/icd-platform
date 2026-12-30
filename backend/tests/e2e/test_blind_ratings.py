"""The blind rating tool. The ratings here are made up to test the arithmetic; no number in this
file says anything about ICD's accuracy."""

import json

import pytest

from app.soc.ratings import median_level, share_of, weighted_kappa
from tests.e2e.test_company_risk import company, confirm, risks
from tests.e2e.test_risk_register import ok, second_owner

__all__ = ["company", "confirm", "second_owner"]  # fixtures


def test_the_figures_against_values_worked_out_by_hand():
    assert weighted_kappa([0, 1, 2, 3], [0, 1, 2, 3]) == 1
    assert weighted_kappa([2, 2], [2, 2]) is None
    # squared differences 1+0+0+1 = 2 over 4; by chance all 16 pairs give 40 over 16
    assert weighted_kappa([0, 1, 2, 3], [1, 1, 2, 2]) == pytest.approx(1 - 0.5 / (24 / 16))
    assert weighted_kappa([0, 4], [4, 0]) == -1
    assert [median_level(r) for r in ([0, 1, 4], [1, 2, 3, 4], [2])] == [1, 3, 2]
    half = share_of(5, 10)
    assert (round(half.low, 3), round(half.high, 3)) == (0.237, 0.763)  # Wilson, 95 %
    assert share_of(10, 10).high == pytest.approx(1)


@pytest.fixture
def started(people, send, company, confirm):
    company()
    confirm("web-01")
    send("web-access", "web-access.log", host="web-01")
    send("linux-auth", "linux-auth.log")
    send("windows-events", "windows-events.jsonl")
    known = risks(people)
    assert len(known) >= 3
    body = {"title": "First round", "incident_ids": list(known)[:3]}
    [found] = ok(people["soc_manager"].post("/rating-rounds", json=body))["items"]
    assert (found["items"], found["may_rate"]) == (3, False)
    return known


def rate(browser, *levels):
    for number, level in enumerate(levels, start=1):
        path = f"/rating-rounds/1/ratings/{number}"
        ok(browser.put(path, json={"level": level}), 200)


def test_raters_see_facts_and_nothing_of_icd_or_of_each_other(people, started):
    analyst, owner = people["soc_analyst"], people["risk_owner"]
    sheet = analyst.get("/rating-rounds/1").json()
    shown = json.dumps(sheet["items"])
    for hidden in [*started, "web-01", "203.0.113.50", "score", "tier", "impact", "likelihood",
                   "certainty", "confidence"]:  # fmt: skip
        assert hidden not in shown, hidden
    assert all(i["facts"]["events"] and i["facts"]["assets"] for i in sheet["items"])
    assert any(a["business_function"] for i in sheet["items"] for a in i["facts"]["assets"])
    rate(analyst, "high")
    assert [i["mine"] for i in owner.get("/rating-rounds/1").json()["items"]] == [None] * 3
    [found] = owner.get("/rating-rounds").json()["items"]
    assert (found["other_raters"], found["finished_raters"], found["rated_by_me"]) == (1, 0, 0)
    assert owner.get("/rating-rounds/1/results").status_code == 409
    seen = people["auditor"].get("/audit/records", params={"event_type": "rating.given"}).json()
    assert "high" not in json.dumps(seen), "the trail does not give a rating away"


def test_the_round_closes_with_three_people_who_rated_everything(people, started, second_owner):
    manager = people["soc_manager"]
    assert manager.put("/rating-rounds/1/ratings/1", json={"level": "low"}).status_code == 409
    end = {"action": "close"}
    rate(people["soc_analyst"], "very_high", "very_high", "very_high")
    rate(people["risk_owner"], "very_high", "very_high", "very_high")
    rate(second_owner, "very_high", "high")
    assert manager.post("/rating-rounds/1/end", json=end).status_code == 409, "one is not done"
    rate(second_owner, "very_high", "very_high", "low")
    ok(manager.post("/rating-rounds/1/end", json=end), 200)
    late = people["soc_analyst"].put("/rating-rounds/1/ratings/1", json={"level": "low"})
    assert late.status_code == 409

    found = ok(people["auditor"].get("/rating-rounds/1/results"), 200)
    assert (found["raters"], found["enough_items"]) == (3, False)
    order = ["very_low", "low", "moderate", "high", "very_high"]
    for item in found["items"]:
        assert item["people"] == "very_high" and sum(item["votes"].values()) == 3
        assert item["steps"] == order.index(item["icd"]) - 4
        assert item["incident_id"] in started
    assert found["icd_lower"] == sum(i["steps"] < 0 for i in found["items"]) > 0
    assert found["exact"]["count"] == sum(i["steps"] == 0 for i in found["items"])
    assert found["people_exact"] == pytest.approx((1 + 2 / 3 + 2 / 3) / 3)
    assert risks(people) == started, "a rating never changes a risk"


def test_the_choice_takes_every_level_and_a_round_can_be_cancelled(people, started):
    manager = people["soc_manager"]
    assert manager.post(
        "/rating-rounds", json={"title": "x", "incident_ids": ["nothing"] * 3}
    ).status_code == 422  # fmt: skip
    assert manager.post(
        "/rating-rounds", json={"title": "x", "incident_ids": ["a", "b", "c"]}
    ).status_code == 404  # fmt: skip
    ok(manager.post("/rating-rounds", json={"title": "Picked by ICD", "count": 100}))
    first = manager.get("/rating-rounds").json()["items"][0]
    assert first["items"] == len(started)
    ok(manager.post("/rating-rounds/2/end", json={"action": "cancel"}), 200)
    assert manager.get("/rating-rounds/2/results").status_code == 409
    assert people["soc_analyst"].post("/rating-rounds/1/end", json={}).status_code == 403
