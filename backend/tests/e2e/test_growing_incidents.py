"""P1: one attack is one incident, whatever the number, the size and the order of the files.

Through the real API, worker and database. Times are fixed, so every run gives the same answer.
"""

import json
import random
from datetime import UTC, datetime, timedelta
from threading import Thread

import pytest
from sqlalchemy import text

from app.api.schemas import JobKind
from app.audit.verify import verify
from app.jobs.queue import claim_next, reap_stale, utcnow
from app.response.clock import DatabaseClock
from app.response.engine import ResponseEngine
from app.settings import get_settings
from app.worker.runner import run_job, run_once

IP = "203.0.113.50"
START = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


def failed(second, ip=IP, host="web-01", user="root"):
    at = (START + timedelta(seconds=second)).isoformat()
    return f"{at} {host} sshd[{second}]: Failed password for {user} from {ip} port 22 ssh2\n"


def accepted(second, ip=IP, host="web-01"):
    at = (START + timedelta(seconds=second)).isoformat()
    return f"{at} {host} sshd[{second}]: Accepted password for root from {ip} port 22 ssh2\n"


def attack(first, count, step=2, **kwargs):
    return "".join(failed(first + n * step, **kwargs) for n in range(count))


@pytest.fixture
def log(send):
    """log(text) uploads one sign-in log, with the worker run after it."""
    count = iter(range(1000))
    return lambda content: send("linux-auth", f"auth-{next(count)}.log", content.encode())[0]


@pytest.fixture
def incidents(people):
    return lambda **params: people["soc_analyst"].get("/incidents", params=params).json()["items"]


def audit(people, incident_id, kind=None):
    items = people["soc_analyst"].get(f"/incidents/{incident_id}/audit").json()["items"]
    return [i for i in items if kind is None or i["event_type"] == kind]


def links(db, incident_id):
    with db.connect() as connection:
        return connection.execute(
            text("SELECT event_id, upload_id, role FROM incident_events WHERE incident_id = :i"),
            {"i": incident_id},
        ).all()


def shuffled(files):
    random.Random(7).shuffle(files)
    return files


@pytest.mark.parametrize("order", [list, lambda f: f[::-1], shuffled], ids=["in", "back", "mixed"])
@pytest.mark.parametrize("files", [1, 5, 50])
def test_300_failed_signins_are_one_incident(people, log, incidents, db, files, order):
    size = 300 // files
    pieces = [attack(n * size * 2, size) for n in range(files)]
    uploads = [log(piece) for piece in order(pieces)]
    found = incidents()
    assert len(found) == 1
    one = found[0]
    events = one["incident"]["events"]
    assert (len(events), one["upload_count"]) == (300, files)
    assert {e["role"] for e in events} == {"flagged"}
    assert datetime.fromisoformat(one["incident"]["first_event_at"]) == START
    assert datetime.fromisoformat(one["incident"]["last_event_at"]) == START + timedelta(
        seconds=598
    )
    # The stored links, the contract JSON and the alerts say the same.
    incident_id = one["incident"]["incident_id"]
    assert {u for _, u, _ in links(db, incident_id)} == set(uploads)
    assert {e for e, _, _ in links(db, incident_id)} == {e["event_id"] for e in events}
    alerts = people["soc_analyst"].get("/alerts").json()["items"]
    assert alerts and {a["incident_id"] for a in alerts} == {incident_id}
    assert one["alert_count"] == len(alerts)
    # Every file that added something left a line and a new risk score.
    grown = audit(people, incident_id, "incident.updated")
    assert len(grown) == files - 1
    assert sum(g["details"]["suspicious_events_added"] for g in grown) == 300 - size
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM risk_assessments")) == files
    assert verify(db).ok


def test_the_score_is_the_one_of_a_single_file(log, incidents, db):
    whole = attack(0, 40) + accepted(100)
    log(whole)
    single = incidents()[0]["incident"]["risk"]
    with db.begin() as connection:
        for table in ("alerts", "incidents", "events", "jobs", "uploads"):
            connection.execute(text(f"TRUNCATE {table} CASCADE"))
    lines = whole.splitlines(keepends=True)
    for start in range(0, len(lines), 10):
        log("".join(lines[start : start + 10]))
    (one,) = incidents()
    risk = one["incident"]["risk"]
    assert (risk["score"], risk["level"]) == (single["score"], single["level"])


def test_an_unrelated_attack_stays_apart(log, incidents):
    log(attack(0, 10))
    log(attack(5, 10, ip="198.51.100.9", host="db-01", user="admin"))  # the same minute
    log(attack(4 * 3600, 10))  # the same attacker, hours later
    assert [len(i["incident"]["events"]) for i in incidents()] == [10, 10, 10]
    assert all(i["continues"] is None and i["upload_count"] == 1 for i in incidents())


def test_normal_lines_alone_change_nothing(people, log, incidents):
    log(attack(0, 10))
    before = incidents()
    log(accepted(700, ip="192.0.2.4"))
    assert incidents() == before
    assert audit(people, before[0]["incident"]["incident_id"], "incident.updated") == []


def test_normal_lines_of_an_earlier_file_become_context(log, incidents, db):
    """Three failures are not an attack yet. The next file makes them part of one."""
    first = log(attack(0, 3))
    assert incidents() == []
    log(attack(6, 4))
    (one,) = incidents()
    roles = {
        (upload == first, role) for _, upload, role in links(db, one["incident"]["incident_id"])
    }
    assert roles == {(True, "context"), (False, "flagged")}
    assert len(one["incident"]["events"]) == 7


def test_the_size_cap_holds_and_the_next_incident_continues(log, incidents):
    """1,200 lines in 12 files: incidents of at most 500 events, each naming the one before."""
    for n in range(12):
        log(attack(n * 100, 100, step=1))
    found = sorted(incidents(), key=lambda i: i["incident"]["first_event_at"])
    assert [len(i["incident"]["events"]) for i in found] == [500, 500, 200]
    ids = [i["incident"]["incident_id"] for i in found]
    assert [i["continues"] for i in found] == [
        None,
        {"incident_id": ids[0], "reason": "size_cap"},
        {"incident_id": ids[1], "reason": "size_cap"},
    ]
    assert [i["continued_by"] for i in found] == [[ids[1]], [ids[2]], []]


# ---- what a person has decided never changes -----------------------------------------------------


def state(people, incident_id):
    analyst = people["soc_analyst"]
    return {
        name: analyst.get(f"/incidents/{incident_id}{path}").json()
        for name, path in {"summary": "", "events": "/events", "audit": "/audit"}.items()
    }


def finish(people, incident_id):
    url = f"/incidents/{incident_id}"
    reason = {"decision": "no_action", "comment": "Own scan"}
    answer = people["soc_analyst"].post(f"{url}/decisions", json=reason)
    assert answer.status_code == 201, answer.text


def close(people, incident_id):
    finish(people, incident_id)
    body = {"verdict": "false_positive", "comment": "Own scan"}
    answer = people["soc_analyst"].post(f"/incidents/{incident_id}/close", json=body)
    assert answer.status_code == 200, answer.text


def reopen(people, incident_id):
    close(people, incident_id)
    body = {"comment": "Not our scan"}
    answer = people["soc_analyst"].post(f"/incidents/{incident_id}/reopen", json=body)
    assert answer.status_code == 200, answer.text


def approve(people, incident_id):
    body = {"decision": "approve", "scenario_id": "S2", "comment": "Block it"}
    answer = people["soc_analyst"].post(f"/incidents/{incident_id}/decisions", json=body)
    assert answer.status_code == 201, answer.text


@pytest.mark.parametrize("decide", [finish, close, reopen, approve])
def test_a_decided_incident_never_changes(people, log, incidents, decide):
    log(attack(0, 10))
    old = incidents()[0]["incident"]["incident_id"]
    decide(people, old)
    before = state(people, old)
    log(attack(60, 10))
    after = state(people, old)
    new = next(i for i in incidents() if i["incident"]["incident_id"] != old)
    assert len(incidents()) == 2 and len(new["incident"]["events"]) == 10
    assert new["continues"] == {"incident_id": old, "reason": "decided"}
    assert after["summary"].pop("continued_by") == [new["incident"]["incident_id"]]
    before["summary"].pop("continued_by")
    assert after == before
    # The next file joins the new one.
    log(attack(120, 10))
    assert sorted(len(i["incident"]["events"]) for i in incidents()) == [10, 20]
    assert people["soc_analyst"].get(f"/incidents/{old}/events").json()["total"] == 10


def test_a_decision_during_the_job_wins(people, log, incidents, db, monkeypatch):
    """The upload was compared with the open incident; before it is written, a person decides."""
    from app.incidents.growth import Growth

    log(attack(0, 10))
    old = incidents()[0]["incident"]["incident_id"]
    real = Growth.apply

    def late(self, session):
        if self.plan.grown:
            finish(people, old)
        return real(self, session)

    monkeypatch.setattr(Growth, "apply", late)
    log(attack(60, 10))
    new = next(i for i in incidents() if i["incident"]["incident_id"] != old)
    assert new["continues"] == {"incident_id": old, "reason": "decided"}
    assert people["soc_analyst"].get(f"/incidents/{old}/events").json()["total"] == 10


# ---- risk, analysis and the decision window ------------------------------------------------------


def steps(people, incident_id):
    return [a["details"]["transition_id"] for a in audit(people, incident_id, "status_changed")]


def test_new_evidence_is_analysed_and_judged_again(people, log, incidents):
    """Failed sign-ins, and in the next file the one that worked: medium risk becomes high, so the
    incident is judged once more and gets its response window."""
    log(attack(0, 10))
    (one,) = incidents()
    incident_id, before = one["incident"]["incident_id"], one["incident"]
    assert before["risk"]["level"] == "medium"
    assert steps(people, incident_id) == ["T01", "T02", "T04"]
    log(accepted(60))
    (one,) = incidents()
    now = one["incident"]
    assert (now["incident_id"], now["risk"]["level"]) == (incident_id, "high")
    assert (now["analysis_status"], now["analysis_attempts"]) == ("succeeded", 2)
    assert steps(people, incident_id) == ["T01", "T02", "T04", "T19", "T03"]
    line = audit(people, incident_id, "incident.updated")[-1]["details"]
    assert (line["previous_risk_score"], line["risk_score"]) == (
        before["risk"]["score"], now["risk"]["score"],
    )  # fmt: skip
    assert (line["previous_risk_level"], line["risk_level"]) == ("medium", "high")


def test_more_of_the_same_does_not_take_the_incident_away(people, log, incidents):
    """An attacker who never stops must not keep an incident under analysis for ever."""
    for n in range(4):
        log(attack(n * 60, 10))
    (one,) = incidents()
    assert one["incident"]["analysis_attempts"] == 4, "every file refreshed the report"
    assert steps(people, one["incident"]["incident_id"]) == ["T01", "T02", "T04"]


def test_a_running_window_keeps_its_deadline_and_target(people, log, incidents, db):
    log(attack(0, 10) + accepted(60))
    incident_id = incidents()[0]["incident"]["incident_id"]
    what = text(
        "SELECT window_id, deadline_at, w.status, w.recommended_scenario_id, target_host, "
        "target_source_ip, target_account FROM response_windows w JOIN incident_lifecycle l "
        "USING (incident_id) WHERE incident_id = :i"
    )

    def window():
        with db.connect() as connection:
            return connection.execute(what, {"i": incident_id}).all()

    before = window()
    assert len(before) == 1 and before[0].status == "open"
    log(attack(70, 10, ip="198.51.100.9"))
    (one,) = incidents()
    assert len(one["incident"]["events"]) == 21
    assert window() == before
    approve(people, incident_id)
    log(attack(120, 10))
    assert len(incidents()) == 2, "after the decision a new incident starts"


def test_an_escalated_incident_grows_and_stays_with_its_person(people, log, incidents, db):
    log(attack(0, 10) + accepted(60))
    incident_id = incidents()[0]["incident"]["incident_id"]
    with db.begin() as connection:
        connection.execute(
            text(
                "UPDATE response_windows SET started_at = started_at - interval '2 minutes', "
                "deadline_at = deadline_at - interval '2 minutes'"
            )
        )
    assert ResponseEngine(db, DatabaseClock(db)).expire_due()
    before = steps(people, incident_id)
    assert before[-1] == "T17"
    log(attack(70, 10))
    (one,) = incidents()
    assert (one["incident"]["status"], len(one["incident"]["events"])) == ("escalated", 21)
    assert steps(people, incident_id) == before


def test_a_person_works_on_an_incident_that_grows(people, log, incidents):
    log(attack(0, 10))
    incident_id = incidents()[0]["incident"]["incident_id"]
    url = f"/incidents/{incident_id}"
    analyst = people["soc_analyst"]
    assert (
        analyst.put(
            f"{url}/case/assignee", json={"assignee": "soc-analyst", "expected": None}
        ).status_code
        == 200
    )
    assert analyst.post(f"{url}/case/notes", json={"body": "Looking at it"}).status_code == 201
    log(attack(60, 10))
    (one,) = incidents()
    assert one["assignee"] == "soc-analyst" and len(one["incident"]["events"]) == 20
    exported = json.loads(analyst.post(f"{url}/report-export").json()["content"])
    assert len(exported["sources"]) == 2 and exported["source"] == exported["sources"][0]
    assert len(exported["risk_history"]) == 2 and len(exported["case"]["notes"]) == 1


def test_an_upload_shows_the_incident_it_added_to(log, incidents):
    first, second = log(attack(0, 10)), log(attack(60, 10))
    assert incidents(upload_id=first) == incidents(upload_id=second) == incidents()


# ---- jobs that fail, and two workers -------------------------------------------------------------


def queue(people, *contents):
    for n, content in enumerate(contents):
        answer = people["soc_analyst"].post(
            "/uploads",
            data={"dataset_id": "linux-auth"},
            files={"file": (f"q{n}.log", content.encode())},
        )
        assert answer.status_code == 202, answer.text


@pytest.mark.parametrize("error", [RuntimeError, SystemExit], ids=["failed", "killed"])
@pytest.mark.parametrize("step", ["link_alerts", "analysis_jobs_for"])
def test_a_job_that_ends_in_the_middle_changes_no_incident(
    people, log, incidents, db, run_worker, monkeypatch, error, step
):
    log(attack(0, 10))
    incident_id = incidents()[0]["incident"]["incident_id"]
    before = state(people, incident_id)
    queue(people, attack(60, 10))

    def stop(*args, **kwargs):
        raise error("stop")

    job = claim_next(db, "w", utcnow(), [JobKind.INGEST])
    with monkeypatch.context() as patched:
        patched.setattr(f"app.jobs.ingest.{step}", stop)
        if error is SystemExit:
            with pytest.raises(SystemExit):
                run_job(db, job, "w", get_settings(), utcnow)
        else:
            run_job(db, job, "w", get_settings(), utcnow)
    assert state(people, incident_id) == before
    if error is SystemExit:  # another worker takes the job back, once
        reap_stale(db, utcnow() + timedelta(hours=1), 60)
        run_worker()
        (one,) = incidents()
        assert len(one["incident"]["events"]) == 20 and one["upload_count"] == 2
        assert len(audit(people, incident_id, "incident.updated")) == 1


def test_two_workers_make_one_incident(people, db, incidents, run_worker):
    queue(people, *[attack(n * 20, 10) for n in range(10)])

    def work(name):
        while run_once(db, name, get_settings(), utcnow, kinds=[JobKind.INGEST]):
            pass

    threads = [Thread(target=work, args=(f"w{n}",)) for n in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    run_worker()
    (one,) = incidents()
    assert len(one["incident"]["events"]) == 100 and one["upload_count"] == 10
    assert one["incident"]["analysis_attempts"] == 1, "one analysis of everything, not ten"


def test_a_labelled_dataset_keeps_its_incidents_per_upload(people, send, incidents):
    from tests.e2e.conftest import LOGS

    events = (LOGS.parent / "correlation" / "events.json").read_bytes()
    first, _ = send("fixture", "a.json", events)
    second, _ = send("fixture", "b.json", events + b"\n")
    one, two = incidents(upload_id=first), incidents(upload_id=second)
    assert one and len(one) == len(two)
    assert {i["incident"]["incident_id"] for i in one}.isdisjoint(
        i["incident"]["incident_id"] for i in two
    )


def test_the_original_line_of_an_event_from_a_later_file(people, log, incidents, db):
    """An incident that grew over two files shows each event's line from its own file. The route
    looked in the incident's first upload only, so an event of the second file answered 500."""
    first = log(attack(0, 10))
    second = log(attack(100, 10) + accepted(130))
    (one,) = incidents()
    incident_id = one["incident"]["incident_id"]
    by_upload = {upload: event for event, upload, _ in links(db, incident_id)}
    assert set(by_upload) == {first, second}
    analyst = people["soc_analyst"]
    for upload, event_id in by_upload.items():
        answer = analyst.get(f"/incidents/{incident_id}/events/{event_id}/original")
        assert answer.status_code == 200, (upload, answer.text)
        assert IP in answer.json()["line"]
