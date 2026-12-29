"""Attacks that got past ICD in the audit: hidden in a long address, sent in an unlucky order,
sharing a file with a broken line, or arriving while another upload was being read."""

import json
from threading import Thread

import pytest
from sqlalchemy import text

from app.api.schemas import JobKind
from app.jobs.queue import claim_next, utcnow
from app.settings import get_settings
from app.worker.runner import run_job, run_once
from tests.e2e.conftest import LOGS

IP = "203.0.113.50"


def request(url, second=0):
    return (
        f'{IP} - - [28/Dec/2026:09:00:{second:02}] "GET {url} HTTP/1.1" 200 12 "-" "x"\n'.replace(
            "] ", " +0000] ", 1
        )
    )


def failed(minute, second=0):
    return (
        f"2026-12-28T09:{minute:02}:{second:02}+00:00 web-01 sshd[{minute}{second:02}]: "
        f"Failed password for root from {IP} port 22 ssh2\n"
    )


ACCEPTED = (
    f"2026-12-28T09:10:00+00:00 web-01 sshd[9]: Accepted password for root from {IP} port 22 ssh2\n"
)


def alerts(people, **params):
    return people["soc_analyst"].get("/alerts", params=params).json()["items"]


@pytest.mark.parametrize("filler", [0, 1990, 2000, 5000, 60000])
@pytest.mark.parametrize(
    ("attack", "rule"),
    [
        ("?q={}&id=1%27%20UNION%20ALL%20SELECT%20password", "web-sql-injection"),
        ("?q={}&f=../../../etc/passwd", "web-path-traversal"),
        ("?q={}&h=1.1.1.1;id", "web-command-injection"),
        ("{}/.env", "web-secret-file-read"),
    ],
)
def test_filler_does_not_hide_a_web_attack(people, send, filler, attack, rule):
    log = request("/a" + attack.format("x" * filler))
    _, counts = send("web-access", "access.log", log.encode(), host="web-01")
    assert (counts["events_stored"], counts["quarantined"]) == (1, 0)
    assert [a["rule_id"] for a in alerts(people)] == [rule]


def finding(**changes):
    rule = {"id": "5712", "level": 10, "description": "sshd: brute force", "groups": ["sshd"]}
    record = {
        "timestamp": "2026-12-28T09:00:00.000+0000",
        "rule": rule,
        "agent": {"name": "web-01"},
        "data": {"srcip": IP},
    }
    return record | changes | {"rule": rule | changes.get("rule", {})}


@pytest.mark.parametrize(
    "changes",
    [
        {"rule": {"groups": 5}},
        {"rule": {"groups": {"a": 1}}},
        {"rule": {"mitre": {"id": [["T1110"], 5, None]}}},
        {"rule": {"mitre": 7, "description": ["x"]}},
        {"rule": {"description": "broken \ud800 text"}},
        {"rule": {"level": 10**30}},
        {"full_log": "\udfff"},
        {"agent": {"name": "\ud800"}},
        {"data": {"srcport": "9" * 5000, "srcip": 5}},
        {"location": 1},
    ],
)
def test_one_broken_wazuh_line_never_stops_the_file(people, send, changes):
    lines = [finding(), finding(**changes), finding(timestamp="2026-12-28T09:01:00.000+0000")]
    log = "".join(json.dumps(line) + "\n" for line in lines)
    _, counts = send("wazuh-alerts", "alerts.json", log.encode())
    assert counts["records_read"] == 3
    assert counts["events_stored"] >= 2
    assert counts["events_stored"] + counts["quarantined"] == 3
    assert {a["rule_id"] for a in alerts(people)} == {"wazuh:5712"}


def test_the_order_of_the_uploads_does_not_hide_a_break_in(people, send):
    """The successful sign-in is uploaded first, the failures that make it suspicious later."""
    send("linux-auth", "today.log", ACCEPTED.encode())
    assert alerts(people) == []
    upload, _ = send("linux-auth", "before.log", "".join(failed(m) for m in range(5)).encode())
    found = {a["rule_id"]: a for a in alerts(people)}
    assert set(found) == {"auth-brute-force", "auth-success-after-failures"}
    late = found["auth-success-after-failures"]
    assert late["upload_id"] == upload
    assert late["incident_id"] == found["auth-brute-force"]["incident_id"] is not None
    detail = people["soc_analyst"].get(f"/alerts/{late['alert_id']}")
    assert detail.status_code == 200, detail.text

    # More failures from before do not report the same sign-in again.
    earlier = "".join(failed(m, 30) for m in range(5))
    send("linux-auth", "more.log", earlier.encode())
    rules = [a["rule_id"] for a in alerts(people)]
    assert rules.count("auth-success-after-failures") == 1


def test_failures_around_an_earlier_upload_are_counted_together(people, send):
    send("linux-auth", "b.log", "".join(failed(m) for m in (4, 5)).encode())
    send("linux-auth", "a.log", "".join(failed(m) for m in (1, 2, 3)).encode())
    assert [a["rule_id"] for a in alerts(people)] == ["auth-brute-force"]


def queue_two(people, first, second):
    for name, content in (("one.log", first), ("two.log", second)):
        answer = people["soc_analyst"].post(
            "/uploads", data={"dataset_id": "linux-auth"}, files={"file": (name, content.encode())}
        )
        assert answer.status_code == 202, answer.text


def test_two_workers_do_not_lose_an_attack(people, db):
    """Two files that share lines, read at the same time by two workers."""
    filler = "".join(
        f"2026-12-28T08:{n // 60 % 60:02}:{n % 60:02}+00:00 web-01 app[{n}]: tick {n}\n"
        for n in range(3000)
    )
    attack = "".join(failed(m) for m in range(5)) + ACCEPTED
    queue_two(people, filler + attack, filler + attack + failed(50))
    threads = [
        Thread(target=run_once, args=(db, f"w{n}", get_settings(), utcnow, ),
               kwargs={"kinds": [JobKind.INGEST]})
        for n in range(2)
    ]  # fmt: skip
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    with db.connect() as connection:
        states = connection.scalars(text("SELECT state FROM jobs WHERE kind = 'ingest'")).all()
        stored = connection.scalar(text("SELECT count(*) FROM events"))
        distinct = connection.scalar(text("SELECT count(DISTINCT event_id) FROM events"))
    assert states == ["done", "done"]
    assert stored == distinct == 3000 + 7, "no line is lost or counted twice"
    found = {a["rule_id"] for a in alerts(people)}
    assert found == {"auth-brute-force", "auth-success-after-failures"}


def test_what_a_dead_worker_left_behind_hides_nothing(people, db, monkeypatch):
    """The worker stops after it stored the lines; the next file holds them too. Those lines may
    be judged as known only when the first upload is really done."""
    attack = "".join(failed(m) for m in range(5))
    queue_two(people, attack, attack + ACCEPTED)
    first = claim_next(db, "dead", utcnow(), [JobKind.INGEST])

    def stop(*args, **kwargs):
        raise SystemExit

    with monkeypatch.context() as patched:
        patched.setattr("app.jobs.ingest.detect_upload", stop)
        with pytest.raises(SystemExit):
            run_job(db, first, "dead", get_settings(), utcnow)
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM events")) == 5, "left behind"
    assert run_once(db, "alive", get_settings(), utcnow, kinds=[JobKind.INGEST])
    assert {a["rule_id"] for a in alerts(people)} == {
        "auth-brute-force", "auth-success-after-failures"
    }  # fmt: skip


def test_a_failed_job_and_its_rows_go_together(people, db, monkeypatch):
    queue_two(people, "".join(failed(m) for m in range(5)), failed(30))

    def crash(*args, **kwargs):
        raise RuntimeError("defect")

    monkeypatch.setattr("app.jobs.ingest.correlate_upload", crash)
    # Even when the worker stops right after it marked the job as failed.
    monkeypatch.setattr("app.jobs.queue.clear_upload_rows", crash)
    first = claim_next(db, "w", utcnow(), [JobKind.INGEST])
    run_job(db, first, "w", get_settings(), utcnow)
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM events")) == 0
        assert connection.scalar(text("SELECT count(*) FROM alerts")) == 0


def test_repeats_of_an_earlier_file_are_reported_not_silently_dropped(people, send):
    """3 equal lines, then a file with 4: ICD cannot know whether the file grew or is new."""
    send("linux-auth", "a.log", (failed(1) * 3).encode())
    upload, counts = send("linux-auth", "b.log", (failed(1) * 4).encode())
    assert counts["events_stored"] == 1
    assert counts["quarantined_by_reason"] == {"already_ingested": 3}
    page = people["soc_analyst"].get(f"/uploads/{upload}/quarantine").json()
    assert "different file" in page["items"][0]["reason"]


def test_filler_does_not_hide_a_windows_command(people, send):
    record = json.loads((LOGS / "windows-events.jsonl").read_text(encoding="utf-8").splitlines()[0])
    record |= {
        "EventID": 1,
        "Channel": "Microsoft-Windows-Sysmon/Operational",
        "User": "CORP\\\ud800",
        "CommandLine": "\ud800" + "x" * 20000 + " procdump64.exe -ma lsass.exe out.dmp",
    }
    _, counts = send("windows-events", "w.jsonl", (json.dumps(record) + "\n").encode())
    assert counts["events_stored"] == 1, counts
    assert "windows-lsass-dump" in {a["rule_id"] for a in alerts(people)}
