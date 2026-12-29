"""What the AI gets from a detected incident, and what happens when it gives nothing back."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.analysis import build_messages
from app.analysis.backends import BackendError, Generation
from app.contracts import EvidencePackage
from app.evidence.store import load_incident_events
from app.jobs import analysis, ingest
from app.jobs.queue import reap_stale, utcnow
from app.worker import runner
from tests.e2e.conftest import LOGS

SECRETS = ["203.0.113.50", "web-01", "deploy", "/etc/shadow", "Ann", "Web shop"]


class Backend:
    generated_by, model_id = "local", "test-model"
    seen: list[EvidencePackage] = []

    def __init__(self, answer):
        self.answer = answer

    def generate(self, messages, evidence):
        Backend.seen.append(evidence)
        Backend.text = json.dumps(messages)
        if isinstance(self.answer, Exception):
            raise self.answer
        return Generation(self.answer(evidence) if callable(self.answer) else self.answer)


@pytest.fixture
def model(monkeypatch):
    """model(answer): every analysis job uses this backend instead of the stub."""

    def use(answer):
        real = analysis.run_analysis_job
        Backend.seen = []

        def job(engine, row, worker_id, settings, clock):
            return real(
                engine, row, worker_id, settings, clock, generator_factory=lambda: Backend(answer)
            )

        monkeypatch.setitem(runner.RUNNERS, "analysis", job)

    return use


def the_incident(people):
    items = people["soc_analyst"].get("/incidents").json()["items"]
    assert len(items) == 1
    return items[0]


def test_the_model_sees_the_reason_and_the_asset_but_no_name(people, send, model):
    asset = {
        "asset_id": "web-01", "owner": "Ann", "business_function": "Web shop",
        "criticality_tier": 1, "environment": "production", "protected": True,
        "identifiers": [{"kind": "hostname", "value": "web-01", "fixed": True}],
    }  # fmt: skip
    assert people["risk_owner"].post("/assets", json=asset).status_code == 201
    model(BackendError("not needed"))
    send("linux-auth", "linux-auth.log")
    package = Backend.seen[0]
    # The host is tier 1 and protected; who owns it stays on the application's side.
    (host,) = package.assets
    assert (host.registered, host.criticality_tier, host.protected) == (True, 1, True)
    assert host.name.startswith("host-")
    rules = {rule for event in package.events for rule in event.detected_by}
    assert "ICD rule auth-success-after-failures" in {r.split(":")[0] for r in rules}
    assert all(bool(e.detected_by) == (e.role == "flagged") for e in package.events)
    for secret in SECRETS:
        assert secret not in Backend.text, secret
    assert build_messages(package)[0]["content"].count("15. Assets.") == 1


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (BackendError("hpc_timeout: no answer within 1 s"), "hpc_timeout"),
        (BackendError("hpc_unreachable: refused"), "hpc_unreachable"),
        ("I think that this is fine.", "P1"),
        ('{"output_version": "ai1-output-0.1", "summary": ', "P1"),
    ],
    ids=["timeout", "unavailable", "not JSON", "cut off"],
)
def test_without_a_usable_answer_the_incident_goes_to_a_person(
    people, send, run_worker, model, answer, problem, db
):
    model(answer)
    send("linux-auth", "linux-auth.log")
    # A retry waits its time; the test moves the clock of the queue instead of sleeping.
    for _ in range(5):
        with db.begin() as connection:
            connection.execute(text("UPDATE jobs SET not_before = NULL"))
        run_worker()
    item = the_incident(people)
    incident = item["incident"]
    url = f"/incidents/{incident['incident_id']}"
    analyst = people["soc_analyst"]
    assert (incident["status"], incident["analysis_status"]) == ("escalated", "failed")
    failed = analyst.get("/incidents", params={"analysis_status": "failed"}).json()
    assert (
        failed["total"]
        == 1
        == analyst.get("/incident-counts").json()["by_analysis_status"]["failed"]
    )
    assert incident["confidence"] is None and incident["risk"]["level"] == "high"
    assert analyst.get(f"{url}/report").status_code in (404, 409)
    trail = json.dumps(analyst.get(f"{url}/audit").json())
    assert problem in trail or problem in json.dumps(incident)
    # The evidence, the alerts and the decision do not need the AI.
    assert item["alert_count"] == 6
    approve = {"decision": "approve", "scenario_id": "S2", "comment": "Clear without the AI"}
    assert analyst.post(f"{url}/decisions", json=approve).status_code == 201
    exported = json.loads(analyst.post(f"{url}/report-export").json()["content"])
    assert exported["analysis"] is None and "failed" in exported["analysis_missing_reason"]


def test_a_job_that_dies_after_detection_leaves_no_double_alerts(
    people, send, run_worker, db, monkeypatch
):
    real, calls = ingest.link_alerts, []

    def dies_once(*args):
        calls.append(args)
        if len(calls) == 1:
            raise KeyboardInterrupt  # the process is killed
        return real(*args)

    monkeypatch.setattr(ingest, "link_alerts", dies_once)
    analyst = people["soc_analyst"]
    files = {"file": ("auth.log", (LOGS / "linux-auth.log").read_bytes())}
    accepted = analyst.post("/uploads", data={"dataset_id": "linux-auth"}, files=files).json()
    with pytest.raises(KeyboardInterrupt):
        run_worker()
    reap_stale(db, utcnow() + timedelta(hours=1), 60)
    run_worker()
    job = analyst.get(accepted["status_url"]).json()
    assert (job["state"], len(calls), job["counts"]["alerts"]) == ("done", 2, 6)
    alerts = analyst.get("/alerts").json()
    assert alerts["total"] == 6 and all(a["incident_id"] for a in alerts["items"])
    assert the_incident(people)["alert_count"] == 6


def test_every_event_of_the_incident_says_why_it_is_suspicious(people, send, db):
    send("linux-auth", "linux-auth.log")
    incident, events = load_incident_events(db, the_incident(people)["incident"]["incident_id"])
    roles = {link.event_id: link.role.value for link in incident.events}
    assert all(bool(e.detections) == (roles[e.event_id] == "flagged") for e in events)
