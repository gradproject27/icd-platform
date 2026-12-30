"""NR-18 through the real API: the second rule on a tier 3 asset, off and on."""

import pytest

from tests.e2e.test_company_risk import company, confirm, risks
from tests.e2e.test_risk_register import ok

__all__ = ["company", "confirm"]  # fixtures


@pytest.fixture
def shipping(people, send, company, confirm):
    """A break-in on the shipping server, tier 3: a clear attack whose risk is only Medium."""

    def run():
        company()
        confirm("ship-01")
        send("web-access", "web-access.log", host="ship-01")
        [(incident_id, risk)] = risks(people).items()
        assert risk["level"] == "medium"
        return incident_id

    return run


def test_the_comparison_shows_what_the_other_rule_would_do(people, shipping):
    incident_id = shipping()
    rules = ok(people["soc_manager"].get("/response-rules"), 200)
    assert (rules["active"], rules["opened_by_risk"], rules["opened_by_attack"]) == (
        "risk_high", 0, 1)  # fmt: skip
    [one] = rules["only_by_attack"]
    assert (one["asset_id"], one["tier"], one["automatic_allowed"]) == ("ship-01", 3, True)
    audit = people["soc_analyst"].get(f"/incidents/{incident_id}/audit").json()["items"]
    assert not [a for a in audit if a["event_type"] == "response.window_opened"]
    assert people["system_administrator"].get("/response-rules").status_code == 403


def test_switched_on_it_opens_the_window_and_isolates(people, shipping, monkeypatch):
    monkeypatch.setenv("ICD_RESPONSE_RULE", "attack")
    incident_id = shipping()
    audit = people["soc_analyst"].get(f"/incidents/{incident_id}/audit").json()["items"]
    [opened] = [a["details"] for a in audit if a["details"].get("rule")]
    assert (opened["rule"], opened["freeze"]) == ("attack", True)
    assert [a for a in audit if a["details"].get("action") == "isolate"]
