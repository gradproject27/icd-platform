"""NR-18: what opens a response window. The rule "attack" is off unless it is switched on."""

import pytest

from app.contracts import Incident, Level, RiskLevel
from app.response import NoFreezeReason, check_freeze, find_targets, load_response_config
from app.response.config import Rule
from app.response.engine import installed_config
from app.response.freeze import attack_is_clear, rated_target

R = NoFreezeReason


def rated(incident, **parts):
    """The incident with only its first asset, rated otherwise,, and a risk that is not High."""
    data = incident.model_dump()
    data["risk"] |= {"score": 50, "level": RiskLevel.MEDIUM}
    data["risk"]["nist"]["assets"] = [data["risk"]["nist"]["assets"][0] | parts]
    return Incident.model_validate(data)


def check(incident, events, rule, **more):
    config = load_response_config().with_rule(rule)
    return check_freeze(
        incident, find_targets(incident, events, config), window_open=False, config=config, **more
    )


@pytest.fixture
def clear(incident_a, events, analysed):
    """A clear, harmful attack on a target of little worth: the risk is Medium."""
    incident = analysed(incident_a, 0.9)
    host = find_targets(incident, events, load_response_config()).host
    return rated(incident, asset=host, certainty=Level.HIGH, harm=Level.VERY_HIGH)


def test_only_a_high_risk_opens_a_window_by_default(clear, events, monkeypatch):
    monkeypatch.delenv("ICD_RESPONSE_RULE", raising=False)
    config = installed_config()
    assert (config.rule, config.config_version) == (Rule.RISK_HIGH, "response-v2")
    assert check(clear, events, config.rule).reasons == (R.RISK_NOT_HIGH,)


def test_the_other_rule_opens_it_and_names_itself(clear, events, monkeypatch):
    monkeypatch.setenv("ICD_RESPONSE_RULE", "attack")
    config = installed_config()
    assert (config.rule, config.config_version) == (Rule.ATTACK, "response-v2-attack")
    assert check(clear, events, config.rule).freeze
    assert config.with_rule(Rule.RISK_HIGH).config_version == "response-v2"


@pytest.mark.parametrize("part", [{"certainty": Level.MODERATE}, {"harm": Level.MODERATE}])
def test_both_certainty_and_harm_must_be_high(clear, events, part):
    assert check(rated(clear, **part), events, Rule.ATTACK).reasons == (R.ATTACK_NOT_CLEAR,)


def test_the_other_conditions_stay(clear, events, analysed):
    unsure = analysed(clear, 0.5)
    assert check(unsure, events, Rule.ATTACK).reasons == (R.CONFIDENCE_BELOW_THRESHOLD,)


def test_only_the_rating_of_the_target_counts(clear, events):
    other = rated(clear, asset="another-host", asset_id="asset-9")
    assert not attack_is_clear(other, "web-01")
    assert check(other, events, Rule.ATTACK).reasons == (R.ATTACK_NOT_CLEAR,)
    # An address and its register entry are the same target.
    assert rated_target(other, "10.0.0.9", "asset-9") is not None
    assert rated_target(other, None, "asset-9") is None


def test_an_unknown_rule_stops_the_start(monkeypatch):
    monkeypatch.setenv("ICD_RESPONSE_RULE", "always")
    with pytest.raises(ValueError, match="always"):
        installed_config()
