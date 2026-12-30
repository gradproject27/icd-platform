"""The parsers of the organisation's own logs: Linux sign-ins, web access, Wazuh, Windows,
FortiGate and Suricata (more for the last two in test_network_logs.py)."""

import ipaddress
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.contracts import Event, LabelStatus
from app.detection.engine import Detector
from app.detection.rules import active_rules
from app.ingest.interface import IntakeContext, ParseError, Quarantined
from app.ingest.registry import PARSERS

LOGS = Path(__file__).resolve().parents[3] / "fixtures" / "logs"
NOW = datetime(2026, 12, 29, 6, 0, tzinfo=UTC)


@pytest.fixture
def parse(tmp_path):
    def run(source, text, host=None):
        path = tmp_path / "x.log"
        path.write_text(text, encoding="utf-8")
        context = IntakeContext(
            upload_id="upl-1",
            dataset_id=source,
            source_file="x.log",
            ingested_at=NOW,
            source_host=host,
        )
        return list(PARSERS[source](path, context))

    return run


@pytest.mark.parametrize(
    ("source", "name", "events", "refused"),
    [
        ("linux-auth", "linux-auth.log", 36, 1),
        ("web-access", "web-access.log", 63, 0),
        ("wazuh-alerts", "wazuh-alerts.json", 4, 0),
        ("windows-events", "windows-events.jsonl", 6, 0),
        ("windows-events", "windows-kerberos.jsonl", 15, 0),
        ("fortigate", "fortigate.log", 39, 0),
        ("suricata", "suricata-eve.json", 21, 1),
    ],
)
def test_the_sample_logs(parse, source, name, events, refused):
    found = parse(source, (LOGS / name).read_text(encoding="utf-8"), host="web-01")
    good = [e for e in found if isinstance(e, Event)]
    assert (len(good), len(found) - len(good)) == (events, refused)
    assert {e.label.status for e in good} == {LabelStatus.UNLABELLED}
    assert all(e.timestamp.tzinfo and e.provenance.record_ref.startswith("x.log:") for e in good)


# ---- Linux -------------------------------------------------------------------------------------

ISO = "2026-12-28T09:00:00.5+02:00 web-01 "


@pytest.mark.parametrize(
    ("message", "event_type", "fields", "extra"),
    [
        (
            "sshd[1]: Failed password for invalid user x from 203.0.113.5 port 22 ssh2",
            "logon_failure",
            {"user": "x", "src_ip": "203.0.113.5", "src_port": 22},
            {"action": "failed", "account_exists": False},
        ),
        (
            "sshd-session[1]: Accepted publickey for ann from 2001:db8::1 port 4000 ssh2: RSA",
            "logon_success",
            {"user": "ann", "src_ip": "2001:db8::1"},
            {"action": "success", "auth_method": "publickey"},
        ),
        (
            "sudo:   ann : TTY=pts/0 ; PWD=/ ; USER=root ; COMMAND=/bin/cat /a ; b",
            "privileged_command",
            {"user": "ann", "privileged_user": True},
            {"command": "/bin/cat /a ; b", "target_user": "root", "action": "success"},
        ),
        (
            "sudo: bob : user NOT in sudoers ; TTY=pts/0 ; PWD=/ ; USER=root ; COMMAND=/bin/sh",
            "privileged_command",
            {"user": "bob", "privileged_user": None},
            {"action": "failed", "problem": "user NOT in sudoers"},
        ),
        ("useradd[9]: new user: name=eve, UID=1002, GID=1", "account_created", {"user": "eve"}, {}),
        ("usermod[9]: add 'eve' to group 'sudo'", "account_change", {"user": "eve"},
         {"group": "sudo"}),
        ("gpasswd[9]: user eve added by root to group wheel", "account_change", {"user": "eve"},
         {"group": "wheel"}),
        ("systemd-logind[1]: New seat seat0.", "system_message", {"user": None}, {}),
    ],
)  # fmt: skip
def test_linux_messages(parse, message, event_type, fields, extra):
    (event,) = parse("linux-auth", ISO + message + "\n")
    assert event.event_type == event_type
    assert event.timestamp == datetime(2026, 12, 28, 7, 0, 0, 500000, tzinfo=UTC)
    shown = event.model_dump(mode="json")
    assert {k: shown[k] for k in fields} == fields
    assert {k: event.extra_fields[k] for k in extra} == extra


def test_a_user_name_cannot_forge_the_address(parse):
    """sshd logs the name as the attacker typed it, so the last `from` is the real one."""
    line = "sshd[1]: Failed password for a from 10.0.0.1 port 1 from 203.0.113.5 port 2"
    (event,) = parse("linux-auth", ISO + line)
    assert str(event.src_ip) == "203.0.113.5"


@pytest.mark.parametrize(
    ("time", "expected"),
    [
        ("Dec 28 09:00:00", datetime(2026, 12, 28, 9, tzinfo=UTC)),
        ("Dec 31 09:00:00", datetime(2025, 12, 31, 9, tzinfo=UTC)),  # would be in the future
        ("Feb 29 09:00:00", datetime(2024, 2, 29, 9, tzinfo=UTC)),
        ("Jan  2 09:00:00", datetime(2026, 1, 2, 9, tzinfo=UTC)),
    ],
)
def test_the_old_syslog_time_says_what_was_assumed(parse, time, expected):
    (event,) = parse("linux-auth", f"{time} web-01 sshd[1]: Connection closed")
    assert event.timestamp == expected
    assert "UTC" in event.extra_fields["timestamp_assumption"]


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ("2026-12-28T09:00:00 web-01 sshd[1]: x", "unknown_time_zone"),
        ("2026-13-28T09:00:00Z web-01 sshd[1]: x", "bad_timestamp"),
        ("Foo 28 09:00:00 web-01 sshd[1]: x", "bad_timestamp"),
        ("2027-02-01T09:00:00Z web-01 sshd[1]: x", "future_timestamp"),
        ("not a log line", "unrecognised_line"),
    ],
)
def test_a_bad_linux_line_is_kept_apart_with_its_reason(parse, line, code):
    found = parse("linux-auth", f"{line}\n{ISO}sshd[1]: fine\n")
    assert isinstance(found[0], Quarantined) and found[0].reason_code == code
    assert isinstance(found[1], Event), "one bad line does not stop the file"


def test_equal_lines_are_two_events_and_the_ids_survive_a_longer_file(parse):
    line = ISO + "sshd[1]: Failed password for root from 203.0.113.5 port 22 ssh2\n"
    first = [e.event_id for e in parse("linux-auth", line * 2)]
    longer = [e.event_id for e in parse("linux-auth", line * 2 + ISO + "sshd[1]: more\n")]
    assert len(set(first)) == 2 and longer[:2] == first


# ---- web ---------------------------------------------------------------------------------------

WEB = '203.0.113.5 - - [28/Dec/2026:11:00:00 +0200] "{}" {} 12 "-" "curl/8"\n'


def test_an_encoded_attack_is_read_as_the_server_reads_it(parse):
    (event,) = parse("web-access", WEB.format("GET /a%252e%252e/x?q=1%27+OR HTTP/1.1", 404), "w1")
    assert event.extra_fields["url_decoded"] == "/a../x?q=1' OR"
    assert event.extra_fields["path"] == "/a../x"
    assert (event.host, event.extra_fields["status"]) == ("w1", 404)
    assert event.timestamp == datetime(2026, 12, 28, 9, tzinfo=UTC)
    assert "/a" not in event.summary, "a stranger's text stays out of the summary"


def test_a_request_that_is_not_http_is_kept(parse):
    (event,) = parse("web-access", WEB.format(r"\x16\x03\x01", 400), "w1")
    assert event.extra_fields["method"] == "unreadable"


def test_the_apache_form_with_a_virtual_host_and_a_common_line(parse):
    text = 'shop.example:443 ::1 - ann [28/Dec/2026:11:00:00 +0000] "GET / HTTP/1.1" 200 -\n'
    (event,) = parse("web-access", text, "w1")
    assert (event.extra_fields["vhost"], event.user) == ("shop.example:443", "ann")


def test_an_access_log_without_its_server_is_refused(parse):
    with pytest.raises(ParseError):
        parse("web-access", WEB.format("GET / HTTP/1.1", 200))


# ---- Wazuh -------------------------------------------------------------------------------------


def finding(**changes):
    record = {
        "timestamp": "2026-12-28T09:00:00.000+0000",
        "rule": {"id": "5712", "level": 10, "description": "sshd: brute force",
                 "mitre": {"id": ["T1110.001"]}, "groups": ["syslog", "authentication_failures"]},
        "agent": {"id": "001", "name": "web-01", "ip": "10.0.0.8"},
        "data": {"srcip": "203.0.113.5", "srcuser": "root"},
    }  # fmt: skip
    return json.dumps(record | changes) + "\n"


@pytest.mark.parametrize(
    ("level", "severity"), [(3, None), (6, None), (7, "medium"), (12, "high"), (15, "critical")]
)
def test_wazuh_levels(parse, level, severity):
    (event,) = parse("wazuh-alerts", finding(rule={"id": "1", "level": level}))
    assert (event.detection and event.detection.severity.value) == severity
    assert event.suspicious is (severity is not None)


def test_a_wazuh_finding_keeps_its_origin(parse):
    (event,) = parse("wazuh-alerts", finding())
    found = event.detection
    assert (found.rule_id, found.source) == ("wazuh:5712", "source_tool")
    assert (found.technique_id, found.attack_type) == ("T1110.001", "Brute Force")
    assert (event.event_type, event.host, str(event.src_ip)) == (
        "logon_failure", "web-01", "203.0.113.5"
    )  # fmt: skip


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("{", "bad_json"),
        ("[]", "not_a_finding"),
        pytest.param("[" * 60_000, "bad_json", id="deep nesting"),
        (finding(rule={"id": "1", "level": "high"}), "not_a_finding"),
        (finding(timestamp="2026-12-28T09:00:00"), "unknown_time_zone"),
    ],
)
def test_bad_wazuh_lines(parse, text, code):
    (record,) = parse("wazuh-alerts", text.strip() + "\n")
    assert isinstance(record, Quarantined) and record.reason_code == code


# ---- Windows -----------------------------------------------------------------------------------


def test_a_windows_time_without_a_zone_is_refused(parse):
    record = {"EventID": 1102, "Channel": "Security", "Hostname": "ws-1"}
    (bad,) = parse("windows-events", json.dumps(record | {"EventTime": "2026-12-28 09:00:00"}))
    assert isinstance(bad, Quarantined)
    (good,) = parse("windows-events", json.dumps(record | {"EventTime": "2026-12-28T09:00:00Z"}))
    assert (good.event_type, good.host) == ("audit_log_cleared", "ws-1")


def test_windows_failed_signins_from_one_address_raise_the_brute_force_alert(parse):
    """Security 4625 names the caller's address in IpAddress (and port in IpPort), not in
    SourceAddress. Without it the events had no src_ip, and auth-brute-force (by host and
    address) could not group them."""
    lines = [
        json.dumps(
            {
                "@timestamp": f"2026-12-28T09:00:{second:02d}Z",
                "Hostname": "DC-01.corp.example",
                "Channel": "Security",
                "EventID": 4625,
                "TargetUserName": "administrator",
                "LogonType": "3",
                "IpAddress": "203.0.113.50",
                "IpPort": str(50000 + second),
            }
        )
        for second in range(0, 60, 10)
    ]
    events = parse("windows-events", "\n".join(lines) + "\n")
    assert all(isinstance(e, Event) for e in events)
    assert {(e.event_type, str(e.src_ip), e.host) for e in events} == {
        ("logon_failure", "203.0.113.50", "DC-01.corp.example")
    }
    assert events[0].src_port == 50000
    detector = Detector(active_rules(), "windows-events")
    for event in events:
        detector.add(event)
    assert "auth-brute-force" in {f.detection.rule_id for f in detector.findings()}


def test_a_local_windows_signin_has_no_address(parse):
    """IpAddress "-" is a local sign-in: no address, and the value is kept as it was."""
    record = {"@timestamp": "2026-12-28T09:00:00Z", "Hostname": "ws-1", "Channel": "Security"}
    (event,) = parse("windows-events", json.dumps(record | {"EventID": 4624, "IpAddress": "-"}))
    assert event.src_ip is None


# ---- Windows Kerberos and account names --------------------------------------------------------


def kerberos(event_id, second=0, **fields):
    record = {
        "@timestamp": f"2026-12-28T09:00:{second:02d}Z",
        "Hostname": "DC-01.corp.example",
        "Channel": "Security",
        "EventID": event_id,
    }
    return json.dumps(record | fields)


def rules_fired(events, source="windows-events"):
    detector = Detector(active_rules(), source)
    for event in events:
        detector.add(event)
    return {f.detection.rule_id for f in detector.findings()}


@pytest.mark.parametrize(
    ("status", "event_type"),
    [("0x18", "logon_failure"), ("0x6", "logon_failure"), ("24", "logon_failure"),
     ("0x12", "credential_validation"), ("0x17", "credential_validation"),
     ("0x25", "credential_validation"), (None, "credential_validation")],
)  # fmt: skip
def test_a_kerberos_preauth_failure_is_a_failed_signin_only_for_a_wrong_password_or_name(
    parse, status, event_type
):
    fields = {"TargetUserName": "alice", "IpAddress": "::ffff:10.10.4.66"}
    if status is not None:
        fields["Status"] = status
    (event,) = parse("windows-events", kerberos(4771, **fields))
    assert (event.event_type, event.user, str(event.src_ip)) == (event_type, "alice", "10.10.4.66")


@pytest.mark.parametrize(
    ("written", "user", "domain"),
    [("CORP\\Alice", "alice", "CORP"), ("alice@CORP.EXAMPLE", "alice", "CORP.EXAMPLE"),
     ("ALICE", "alice", None), ("WS-07$", "ws-07$", None)],
)  # fmt: skip
def test_every_written_form_of_a_windows_account_is_one_user(parse, written, user, domain):
    (event,) = parse("windows-events", kerberos(4769, TargetUserName=written, ServiceName="svc"))
    assert event.user == user
    assert event.extra_fields.get("user_domain") == domain
    assert event.extra_fields.get("user_original") == (written if written != user else None)


def test_the_forms_of_one_account_are_not_a_password_spray(parse):
    forms = ["CORP\\alice", "alice@corp.example", "ALICE", "alice", "Corp\\Alice"]
    one = [
        kerberos(4625, n, TargetUserName=name, LogonType="3", IpAddress="203.0.113.50")
        for n, name in enumerate(forms)
    ]
    many = [
        kerberos(4625, n, TargetUserName=name, LogonType="3", IpAddress="203.0.113.50")
        for n, name in enumerate(["alice", "bob", "carol", "dave", "erin"])
    ]
    assert rules_fired(parse("windows-events", "\n".join(one))) == {"auth-brute-force"}
    assert "auth-password-spraying" in rules_fired(parse("windows-events", "\n".join(many)))


def test_research_windows_data_keeps_names_and_addresses_as_written(parse):
    """The otrf evaluation dataset is read by the same parser; it must not change."""
    record = {"UtcTime": "2026-12-28 09:00:00.000", "Hostname": "DC-01", "Channel": "Security"}
    fields = {
        "EventID": 4769,
        "TargetUserName": "alice@CORP.EXAMPLE",
        "IpAddress": "::ffff:10.10.4.66",
    }
    (event,) = parse("otrf", json.dumps(record | fields))
    assert event.user == "alice@CORP.EXAMPLE"
    # Still the IPv6 form (its text differs between Python versions, the address does not).
    assert ipaddress.ip_address(str(event.src_ip)) == ipaddress.ip_address("::ffff:10.10.4.66")


def test_the_kerberos_sample_raises_spray_success_and_kerberoasting(parse):
    events = parse("windows-events", (LOGS / "windows-kerberos.jsonl").read_text(encoding="utf-8"))
    assert rules_fired(events) == {
        "auth-brute-force",
        "auth-password-spraying",
        "auth-success-after-failures",
        "windows-kerberoasting",
    }
