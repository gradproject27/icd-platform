"""The network device parsers: FortiGate (key=value) and Suricata (EVE JSON)."""

import json
from datetime import UTC, datetime

import pytest

from app.contracts import Event, Severity
from app.ingest.interface import IntakeContext, Quarantined
from app.ingest.registry import PARSERS

NOW = datetime(2026, 12, 29, 6, 0, tzinfo=UTC)
FG_HEAD = 'devname="fw-01" devid="FGVMLAB000000001" logid="0000000013" '


@pytest.fixture
def parse(tmp_path):
    def run(source, *lines):
        path = tmp_path / "x.log"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        context = IntakeContext("upl-1", source, "x.log", NOW)
        return list(PARSERS[source](path, context))

    return run


def one(found):
    (item,) = found
    return item


# ---- FortiGate -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "when",
    [
        "eventtime=1798426805",  # seconds
        "eventtime=1798426805000",  # milliseconds
        "eventtime=1798426805000000000",  # nanoseconds
        'date=2026-12-28 time=05:00:05 tz="+0200"',
        'date=2026-12-27 time=22:00:05 tz="-0500"',
        'date=2026-12-28 time=03:00:05 tz="UTC+00:00"',
    ],
)
def test_fortigate_reads_every_form_of_its_time(parse, when):
    event = one(parse("fortigate", f'{when} {FG_HEAD}type="traffic" action="accept"'))
    assert event.timestamp == datetime(2026, 12, 28, 3, 0, 5, tzinfo=UTC)


def test_fortigate_never_guesses_a_missing_zone(parse):
    found = one(parse("fortigate", f'date=2026-12-28 time=03:00:05 {FG_HEAD}type="traffic"'))
    assert isinstance(found, Quarantined) and found.reason_code == "unknown_time_zone"


def test_fortigate_refuses_a_line_that_is_not_its_log(parse):
    found = one(parse("fortigate", "Dec 28 03:00:05 web-01 sshd[1]: hello type=x"))
    assert isinstance(found, Quarantined) and found.reason_code == "unrecognised_line"


@pytest.mark.parametrize(
    ("action", "event_type", "word"),
    [
        ("deny", "network_connection_blocked", "blocked"),
        ("dropped", "network_connection_blocked", "blocked"),
        ("accept", "network_connection", "allowed"),
        ("close", "network_connection", "allowed"),
    ],
)
def test_fortigate_traffic_is_allowed_or_blocked(parse, action, event_type, word):
    line = (
        f'eventtime=1798426805 {FG_HEAD}type="traffic" subtype="forward" srcip=203.0.113.50 '
        f'srcport=40100 dstip=10.10.1.21 dstport=3389 proto=6 action="{action}" policyid=0 '
        'service="RDP"'
    )
    event = one(parse("fortigate", line))
    assert event.event_type == event_type and event.extra_fields["action"] == word
    addresses = (str(event.src_ip), str(event.dst_ip), event.dst_port)
    assert addresses == ("203.0.113.50", "10.10.1.21", 3389)
    assert (event.host, event.protocol, event.extra_fields["service"]) == ("fw-01", "tcp", "RDP")


@pytest.mark.parametrize(
    ("severity", "expected"),
    [("critical", Severity.CRITICAL), ("high", Severity.HIGH), ("medium", Severity.MEDIUM),
     ("low", None), ("information", None)],
)  # fmt: skip
def test_fortigate_ips_logs_are_findings_from_medium_upwards(parse, severity, expected):
    line = (
        f'eventtime=1798426805 {FG_HEAD}type="utm" subtype="ips" severity="{severity}" '
        'srcip=203.0.113.50 dstip=10.10.1.21 dstport=443 action="dropped" '
        'attack="LAB.HTTP.URI.SQL.Injection" attackid=900001'
    )
    event = one(parse("fortigate", line))
    assert event.event_type == "security_finding"
    found = [(d.rule_id, d.severity, d.source) for d in event.detections]
    assert found == ([("fortigate:900001", expected, "source_tool")] if expected else [])


def test_fortigate_admin_signins_are_signin_events(parse):
    failed, ok = parse(
        "fortigate",
        f'eventtime=1798426805 {FG_HEAD}type="event" subtype="system" logdesc="Admin login failed" '
        'user="admin" srcip=203.0.113.50 action="login" status="failed"',
        f'eventtime=1798426806 {FG_HEAD}type="event" subtype="system" '
        'logdesc="Admin login successful" user="netadmin" srcip=10.10.4.42 action="login"',
    )
    assert (failed.event_type, failed.user) == ("logon_failure", "admin")
    assert str(failed.src_ip) == "203.0.113.50"
    assert (ok.event_type, ok.user) == ("logon_success", "netadmin")


def test_fortigate_quoted_values_keep_their_spaces(parse):
    line = f'eventtime=1798426805 {FG_HEAD}type="event" subtype="system" msg="a \\"quoted\\" text"'
    event = one(parse("fortigate", line))
    assert event.event_type == "system_message"
    assert event.extra_fields["message"] == 'a "quoted" text'


# ---- Suricata ------------------------------------------------------------------------------------


def eve(kind, **more):
    record = {
        "timestamp": "2026-12-28T03:00:05.250000+0000",
        "event_type": kind,
        "src_ip": "203.0.113.50",
        "src_port": 40100,
        "dest_ip": "10.10.1.21",
        "dest_port": 80,
        "proto": "TCP",
        "host": "ids-01",
    }
    return json.dumps(record | more)


def alert(severity, technique=None):
    metadata = {"mitre_technique_id": [technique]} if technique else {}
    return eve(
        "alert",
        alert={"action": "allowed", "signature_id": 9000201, "signature": "LAB WEB SQL injection",
               "category": "Web Application Attack", "severity": severity, "metadata": metadata},
    )  # fmt: skip


@pytest.mark.parametrize(
    ("severity", "expected"), [(1, Severity.HIGH), (2, Severity.MEDIUM), (3, None)]
)
def test_suricata_alerts_are_findings_and_severity_3_stays_an_event(parse, severity, expected):
    event = one(parse("suricata", alert(severity)))
    assert event.event_type == "security_finding" and event.host == "ids-01"
    assert event.timestamp == datetime(2026, 12, 28, 3, 0, 5, 250000, tzinfo=UTC)
    found = [(d.rule_id, d.severity) for d in event.detections]
    assert found == ([("suricata:9000201", expected)] if expected else [])


def test_suricata_takes_the_technique_only_from_the_rule(parse):
    (known,) = one(parse("suricata", alert(1, "T1190"))).detections
    (unknown,) = one(parse("suricata", alert(1, "T9999"))).detections
    assert (known.technique_id, known.attack_type) == ("T1190", "Exploit Public-Facing Application")
    assert (unknown.technique_id, unknown.attack_type) == (None, None)


@pytest.mark.parametrize(
    ("kind", "more", "event_type", "extra"),
    [
        ("drop", {}, "network_connection_blocked", {"action": "blocked"}),
        ("dns", {"dns": {"type": "query", "rrname": "a.lab.example", "rrtype": "A"}},
         "dns_query", {"query": "a.lab.example", "record_type": "A"}),
        ("http", {"http": {"url": "/a%2520b?x=1", "status": 404, "http_method": "GET"}},
         "http_request", {"path": "/a b", "status": 404, "method": "GET"}),
        ("tls", {"tls": {"sni": "x.lab.example"}}, "tls_session", {"sni": "x.lab.example"}),
        ("flow", {"flow": {"bytes_toserver": 10, "state": "closed"}}, "network_connection",
         {"bytes_to_server": 10, "flow_state": "closed"}),
        ("anomaly", {}, "network_connection", {"suricata_event": "anomaly"}),
    ],
)  # fmt: skip
def test_suricata_records_become_network_events(parse, kind, more, event_type, extra):
    event = one(parse("suricata", eve(kind, **more)))
    assert event.event_type == event_type and not event.detections
    assert extra.items() <= event.extra_fields.items()


@pytest.mark.parametrize(
    ("line", "code"),
    [
        (json.dumps({"timestamp": "2026-12-28T03:00:05+0000", "event_type": "stats"}),
         "not_a_network_event"),
        (eve("flow", timestamp="2026-12-28T03:00:05"), "unknown_time_zone"),
        ("{not json", "bad_json"),
    ],
)  # fmt: skip
def test_suricata_refuses_what_is_not_a_network_event(parse, line, code):
    found = one(parse("suricata", line))
    assert isinstance(found, Quarantined) and found.reason_code == code


def test_both_samples_are_events_of_their_own_source(parse):
    from pathlib import Path

    logs = Path(__file__).resolve().parents[3] / "fixtures" / "logs"
    for source, name in (("fortigate", "fortigate.log"), ("suricata", "suricata-eve.json")):
        lines = (logs / name).read_text(encoding="utf-8").splitlines()
        events = [e for e in parse(source, *lines) if isinstance(e, Event)]
        assert {e.provenance.dataset_id for e in events} == {source}
        assert any(e.detections for e in events)
