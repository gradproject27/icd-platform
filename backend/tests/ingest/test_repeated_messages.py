"""rsyslog's "message repeated N times" counts as N sign-ins, in the parser and in the rules."""

from datetime import UTC, datetime

import pytest

from app.detection.engine import MAX_COUNT, Detector
from app.detection.rules import active_rules
from app.ingest.interface import IntakeContext
from app.ingest.linux_auth import parse_linux_auth
from tests.detection.test_rules import ev, findings

FAILED = "Failed password for root from 203.0.113.50 port 4022 ssh2"
NOW = datetime(2026, 12, 29, tzinfo=UTC)


def read(tmp_path, *messages):
    """One sshd message a minute."""
    path = tmp_path / "auth.log"
    lines = [f"2026-12-28T09:{n:02}:00+00:00 web-01 sshd[1]: {m}" for n, m in enumerate(messages)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    context = IntakeContext("upl-1", "linux-auth", "auth.log", NOW, None)
    return list(parse_linux_auth(path, context))


def alerts(events):
    detector = Detector(active_rules(), "linux-auth")
    for event in events:
        detector.add(event)
    return {f.detection.rule_id: f for f in detector.findings()}


def test_the_message_inside_is_read_and_the_number_is_kept(tmp_path):
    (event,) = read(tmp_path, f"message repeated 20 times: [ {FAILED}]")
    assert (event.event_type, event.user, str(event.src_ip)) == (
        "logon_failure", "root", "203.0.113.50",
    )  # fmt: skip
    assert event.extra_fields["repeated"] == 20
    assert event.summary == "SSH sign-in failed, repeated 20 times"
    assert event.extra_fields["message"].startswith("message repeated 20 times")


def test_one_failure_and_twenty_repeats_are_twenty_one(tmp_path):
    found = alerts(read(tmp_path, FAILED, f"message repeated 20 times: [ {FAILED}]"))
    assert found["auth-brute-force"].event_count == 21
    assert len(found["auth-brute-force"].hits) == 2


@pytest.mark.parametrize(("times", "fires"), [(3, False), (4, True)])
def test_the_limit_of_five_is_exact(tmp_path, times, fires):
    found = alerts(read(tmp_path, FAILED, f"message repeated {times} times: [ {FAILED}]"))
    assert ("auth-brute-force" in found) == fires


def test_a_success_after_repeated_failures_is_found(tmp_path):
    accepted = "Accepted password for root from 203.0.113.50 port 4022 ssh2"
    found = alerts(read(tmp_path, f"message repeated 5 times: [ {FAILED}]", accepted))
    assert "auth-success-after-failures" in found
    fewer = alerts(read(tmp_path, f"message repeated 4 times: [ {FAILED}]", accepted))
    assert "auth-success-after-failures" not in fewer


def test_one_account_many_times_is_not_password_spraying(tmp_path):
    found = alerts(read(tmp_path, f"message repeated 50 times: [ {FAILED}]"))
    assert "auth-password-spraying" not in found


@pytest.mark.parametrize(
    "message",
    [f"message repeated 0 times: [ {FAILED}]", f"message repeated 9999999 times: [ {FAILED}]",
     f"message repeated -5 times: [ {FAILED}]", f"message repeated 5 times: {FAILED}"],
)  # fmt: skip
def test_a_malformed_repeat_is_an_ordinary_message(tmp_path, message):
    (event,) = read(tmp_path, message)
    assert event.event_type == "system_message" and "repeated" not in event.extra_fields


def test_the_field_of_another_log_is_only_text():
    event = ev(1, "logon_failure", source="otrf", ip="203.0.113.50", user="root", repeated=99)
    assert findings([event], "otrf") == []
    for value in (True, "99", 9.5, -3, None):
        assert findings([ev(1, "logon_failure", ip="203.0.113.50", repeated=value)]) == []


def test_the_count_always_fits_the_database():
    events = [ev(n, "logon_failure", at=n / 600, ip="203.0.113.50", user="root", repeated=2**31)
              for n in range(3)]  # fmt: skip
    (found,) = findings(events)
    assert found.event_count == MAX_COUNT
