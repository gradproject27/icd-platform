"""tools/live/send_logs.py: a re-stamped lab line is still read by ICD's own parser, at its new
time; the gaps between lines are kept, shortened or cut as asked."""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.contracts import Event
from app.ingest.interface import IntakeContext
from app.ingest.registry import PARSERS

ROOT = Path(__file__).resolve().parents[3]
LOGS = ROOT / "fixtures" / "logs"
spec = importlib.util.spec_from_file_location("send_logs", ROOT / "tools" / "live" / "send_logs.py")
sender = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sender)

NOW = datetime(2027, 3, 1, 12, 0, tzinfo=UTC)
SAMPLES = [
    ("linux-auth", "linux-auth.log", None),
    ("web-access", "web-access.log", "web-01"),
    ("windows-events", "windows-events.jsonl", None),
    ("windows-events", "windows-kerberos.jsonl", None),
    ("wazuh-alerts", "wazuh-alerts.json", None),
    ("fortigate", "fortigate.log", None),
    ("suricata", "suricata-eve.json", None),
]


def parsed(tmp_path, source, lines, host):
    path = tmp_path / "x.log"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    context = IntakeContext(
        upload_id="upl-1", dataset_id=source, source_file="x.log", ingested_at=NOW, source_host=host
    )
    return list(PARSERS[source](path, context))


@pytest.mark.parametrize(("source", "name", "host"), SAMPLES)
def test_every_sample_line_is_read_at_its_new_time(tmp_path, source, name, host):
    lines = sender.load(LOGS / name, source)
    timed = [line for line in lines if line.at is not None]
    assert len(timed) >= len(lines) - 1  # the linux sample has one damaged line on purpose
    planned = sender.schedule(lines, NOW, speed=60, max_gap=20)
    stamped = [
        sender.restamp(source, line.text, line.at) if line.at else line.text for line in planned
    ]
    before = [
        e
        for e in parsed(tmp_path, source, [line.text for line in lines], host)
        if isinstance(e, Event)
    ]
    after = [e for e in parsed(tmp_path, source, stamped, host) if isinstance(e, Event)]
    assert len(after) == len(before)
    assert [e.event_type for e in after] == [e.event_type for e in before]
    expected = [line.at for line in planned if line.at is not None]
    assert sorted(e.timestamp for e in after) == sorted(expected)[: len(after)]
    assert min(e.timestamp for e in after) == NOW


def test_the_gaps_are_shortened_and_cut():
    start = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
    lines = [
        sender.Line("a", start),
        sender.Line("b", start + timedelta(minutes=10)),  # 600 s / 60 = 10 s
        sender.Line("no time", None),
        sender.Line("c", start + timedelta(hours=5)),  # 5 h / 60 = 300 s, cut to 20 s
        sender.Line("d", start + timedelta(hours=5, seconds=30)),  # 0.5 s: same second
    ]
    planned = sender.schedule(lines, NOW, speed=60, max_gap=20)
    assert [line.at for line in planned] == [
        NOW,
        NOW + timedelta(seconds=10),
        None,
        NOW + timedelta(seconds=30),
        NOW + timedelta(seconds=30),
    ]


def test_the_time_keeps_its_written_form():
    line = '{"timestamp": "2026-12-28T03:40:00.000+0000", "rule": {"level": 3}}'
    out = json.loads(sender.restamp("wazuh-alerts", line, NOW))
    assert out["timestamp"] == "2027-03-01T12:00:00.000+0000"
    auth = "2026-12-28T00:17:00.000000+00:00 web-01 sshd[1]: x"
    assert sender.restamp("linux-auth", auth, NOW).startswith("2027-03-01T12:00:00.000000+00:00 ")
    web = '198.51.100.10 - - [28/Dec/2026:02:30:00 +0000] "GET / HTTP/1.1" 200 1 "-" "x"'
    assert "[01/Mar/2027:12:00:00 +0000]" in sender.restamp("web-access", web, NOW)


def test_the_source_comes_from_the_file_name():
    assert sender.source_of(Path("linux-auth.log")) == "linux-auth"
    assert sender.source_of(Path("windows-events.jsonl")) == "windows-events"
    with pytest.raises(SystemExit):
        sender.source_of(Path("firewall.log"))


def test_a_dry_run_prints_the_lines_and_sends_nothing(capsys):
    code = sender.main(
        ["play", str(LOGS / "web-access.log"), "--dry-run", "--speed", "1e9", "--delay", "0"]
    )
    assert code == 0
    printed = [line for line in capsys.readouterr().out.splitlines() if line.startswith("198.")]
    assert printed and all("[28/Dec/2026:" not in line for line in printed)


def test_a_fortigate_line_gets_its_date_time_and_eventtime_together():
    line = (
        'date=2026-12-28 time=03:00:05 devname="fw-01" eventtime=1798426805000000000 tz="+0200" '
        'type="traffic" action="deny"'
    )
    assert sender.read_time("fortigate", line) == datetime(2026, 12, 28, 3, 0, 5, tzinfo=UTC)
    out = sender.restamp("fortigate", line, NOW)
    assert "date=2027-03-01 time=14:00:00" in out  # the line's own zone, +02:00
    assert f"eventtime={int(NOW.timestamp())}000000000" in out
    assert sender.read_time("fortigate", out) == NOW
    no_epoch = 'date="2026-12-28" time="03:00:05" tz="-0500" type="traffic"'
    assert sender.read_time("fortigate", no_epoch) == datetime(2026, 12, 28, 8, 0, 5, tzinfo=UTC)
    assert 'date="2027-03-01" time="07:00:00"' in sender.restamp("fortigate", no_epoch, NOW)


def test_the_network_samples_are_found_by_their_file_names():
    assert sender.source_of(Path("fortigate.log")) == "fortigate"
    assert sender.source_of(Path("suricata-eve.json")) == "suricata"
    assert sender.source_of(Path("eve.json")) == "suricata"


class _Answers:
    """Stands in for the network: each call takes the next answer (an exception or a body)."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def __call__(self, url, data=None, headers=None, method="GET"):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return 202, json.dumps(answer).encode(), {}


def _http_error(code, body, headers=None):
    import io
    import urllib.error
    from email.message import Message

    message = Message()
    for key, value in (headers or {}).items():
        message[key] = value
    return urllib.error.HTTPError("http://icd/api/ingest/c", code, "x", message, io.BytesIO(body))


CONNECTOR = {"connector_id": "con-1", "token": "t"}


def test_a_lost_answer_then_duplicate_counts_as_delivered(monkeypatch):
    """The first try was stored but its answer timed out; the retry gets 409 duplicate_upload.
    The lines are in ICD, so the sender goes on instead of stopping the demonstration."""
    duplicate = _http_error(
        409,
        b'{"error": {"code": "duplicate_upload"}}',
        {"Location": "/uploads/upl-earlier"},
    )
    network = _Answers(TimeoutError("read timed out"), duplicate)
    monkeypatch.setattr(sender, "_request", network)
    monkeypatch.setattr(sender.time, "sleep", lambda s: None)
    assert sender.push("http://icd", CONNECTOR, b"line\n") == {
        "upload_id": "upl-earlier",
        "duplicate": True,
    }
    assert network.calls == 2


def test_a_full_queue_is_tried_again(monkeypatch):
    network = _Answers(_http_error(429, b"{}"), {"upload_id": "upl-2"})
    monkeypatch.setattr(sender, "_request", network)
    monkeypatch.setattr(sender.time, "sleep", lambda s: None)
    assert sender.push("http://icd", CONNECTOR, b"line\n")["upload_id"] == "upl-2"


def test_any_other_refusal_stops_the_sender(monkeypatch):
    monkeypatch.setattr(sender, "_request", _Answers(_http_error(401, b"bad token")))
    with pytest.raises(SystemExit, match="HTTP 401"):
        sender.push("http://icd", CONNECTOR, b"line\n")


# --- the lab check -------------------------------------------------------------------------


@pytest.mark.parametrize(("source", "name", "_host"), SAMPLES)
def test_every_lab_sample_passes_the_lab_check(source, name, _host):
    sender.check_lab([(LOGS / name, source)])


@pytest.mark.parametrize(
    ("source", "line", "problem"),
    [
        ("linux-auth", "Dec 28 10:00:01 web-01 sshd[1]: Failed password from 192.168.1.23", "192"),
        ("web-access", '172.17.0.1 - - [28/Dec/2026:02:30:00 +0000] "GET / HTTP/1.1" 200 1', "172"),
        ("suricata", '{"src_ip":"fe80::1c2b:3a4d","dest_ip":"10.10.1.21","host":"ids-01"}', "fe80"),
        ("linux-auth", "2026-12-28T10:00:01+00:00 esraa-laptop sudo: x", "esraa-laptop"),
        ("windows-events", '{"Hostname":"DESKTOP-4F2KQ9A","EventID":4624}', "DESKTOP"),
        ("windows-events", '{"Hostname":"pc.company.com","EventID":4624}', "company"),
        ("wazuh-alerts", '{"agent":{"name":"my-server","ip":"10.10.0.5"}}', "my-server"),
        ("fortigate", 'date=2026-12-28 devname="FGT60F-HOME" srcip=10.10.1.1', "FGT60F"),
    ],
)
def test_a_line_from_outside_the_lab_is_named(source, line, problem):
    found = sender.outside_lab(source, line)
    assert len(found) == 1 and problem in found[0]


@pytest.mark.parametrize(
    "line",
    [
        '198.51.100.10 - - [28/Dec/2026:02:30:00 +0000] "GET / HTTP/1.1" 200 1 "-" "Chrome/120.0.0.0"',  # noqa: E501
        '{"IpAddress":"::ffff:10.10.4.66","Hostname":"DC-01.corp.example"}',
        '{"src":"[2001:db8::7]:443","at":"2026-12-28T10:00:01.123+02:00","v":"10.0.19041.1"}',
        '{"IpAddress":"127.0.0.1","bind":"0.0.0.0","mac":"aa:bb:cc:dd:ee:ff","time":"12:34:56"}',
    ],
)
def test_versions_times_and_loopback_are_not_taken_for_outside_addresses(line):
    assert sender.outside_lab("windows-events", line) == []


def test_nothing_is_sent_when_a_line_is_outside_the_lab(tmp_path, monkeypatch, capsys):
    path = tmp_path / "linux-auth.log"
    path.write_text("2026-12-28T10:00:01+00:00 web-01 sshd[1]: from 192.168.1.23\n", "utf-8")
    monkeypatch.setattr(sender, "push", lambda *a: pytest.fail("nothing may be sent"))
    with pytest.raises(SystemExit, match=r"linux-auth\.log:1: address 192\.168\.1\.23"):
        sender.main(["play", str(path), "--delay", "0"])
    assert "linux-auth.log as" not in capsys.readouterr().out


def test_other_lab_names_can_be_added(tmp_path):
    path = tmp_path / "linux-auth.log"
    path.write_text("2026-12-28T10:00:01+00:00 lab-gateway sshd[1]: from 172.20.0.9\n", "utf-8")
    sender.main(
        [
            "play",
            str(path),
            "--dry-run",
            "--delay",
            "0",
            "--lab-network",
            "172.20.0.0/16",
            "--lab-host",
            "LAB-GATEWAY",
        ]
    )


# --- the demonstration's attacks -----------------------------------------------------------


def test_every_scenario_names_lab_samples_the_sender_knows():
    assert {"recon", "web", "kerberos"} <= set(sender.SCENARIOS)
    for item in sender.SCENARIOS.values():
        for name in item.files:
            assert (LOGS / name).exists()
            sender.source_of(LOGS / name)
        assert item.expect, item.title


def test_scenario_alone_lists_them_and_sends_nothing(capsys):
    sender.main(["scenario"])
    out = capsys.readouterr().out
    assert all(name in out for name in sender.SCENARIOS)


def test_a_scenario_plays_its_files_together(monkeypatch, capsys):
    monkeypatch.setattr(sender.time, "sleep", lambda _s: None)
    sender.main(
        ["scenario", "web", "--dry-run", "--delay", "0", "--speed", "1e9", "--max-gap", "0"]
    )
    out = capsys.readouterr().out
    assert "web-access.log as web-access: 63 lines" in out
    assert "suricata-eve.json as suricata: 22 lines" in out


@pytest.mark.parametrize("name", list(sender.SCENARIOS))
def test_a_scenario_raises_the_alerts_it_promises(name, tmp_path):
    from app.detection.engine import Detector
    from app.detection.rules import active_rules

    fired = set()
    for file in sender.SCENARIOS[name].files:
        source = sender.source_of(LOGS / file)
        host = dict((s, h) for s, _f, h in SAMPLES).get(source)
        detector = Detector(active_rules(), source)
        for item in parsed(tmp_path, source, (LOGS / file).read_text("utf-8").splitlines(), host):
            if isinstance(item, Event):
                detector.add(item)
        fired |= {f.detection.rule_id for f in detector.findings()}
    assert fired == set(sender.SCENARIOS[name].expect)
