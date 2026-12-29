"""P0-02 and P0-04: whatever happens to an analysis, its incident reaches a person, and a retry
waits, stays bounded and never runs twice. PostgreSQL, the real worker loop, no real model."""

from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.stub import StubGenerator
from app.api.schemas import JobKind
from app.contracts import (
    AnalysisStatus,
    AuditEventType,
    IncidentStatus,
    ScenarioId,
    UserRole,
)
from app.jobs import analysis
from app.jobs.confidence import confidence_job_for_upload
from app.jobs.queue import claim_next, fail, reap_stale, retry_delay, utcnow
from app.models import JobRow
from app.response.engine import DecisionType
from app.response.models import AuditRow
from app.worker import runner
from app.worker.runner import RUNNERS, run_once
from tests.jobs.test_analysis_job import (  # noqa: F401  (engine is a fixture)
    Babbling,
    Silent,
    drain,
    engine,
    incidents,
    jobs,
    lifecycle,
    runners,
)


def ingest_only(upload, fixture_events, engine, settings):  # noqa: F811
    accepted = upload(fixture_events.read_bytes())
    run_once(engine, "w", settings, utcnow, runners(StubGenerator))
    return accepted["upload_id"]


def failures(engine):  # noqa: F811
    with Session(engine) as session:
        rows = session.scalars(
            select(AuditRow).where(AuditRow.event_type == AuditEventType.ANALYSIS_FAILED)
        )
        return {row.incident_id: row.details for row in rows}


def assert_all_escalated_once(engine, reason):  # noqa: F811
    stored, failed = incidents(engine), failures(engine)
    assert stored and set(failed) == {i.incident_id for i in stored}
    for incident in stored:
        assert incident.analysis_status == AnalysisStatus.FAILED
        assert lifecycle(engine, incident.incident_id) == IncidentStatus.ESCALATED
        assert failed[incident.incident_id]["reason"] == reason


def test_the_reason_and_the_attempts_are_recorded(upload, fixture_events, engine, settings):  # noqa: F811
    upload(fixture_events.read_bytes())
    drain(engine, settings, Silent)
    assert_all_escalated_once(engine, "hpc_timeout")
    assert {d["job_attempts"] for d in failures(engine).values()} == {settings.job_max_attempts}


def test_a_rejected_report_names_the_failed_checks(upload, fixture_events, engine, settings):  # noqa: F811
    upload(fixture_events.read_bytes())
    drain(engine, settings, Babbling)
    assert_all_escalated_once(engine, "report_rejected")
    assert {d["checks"] for d in failures(engine).values()} == {"P1"}


def test_an_analyst_decides_on_the_deterministic_evidence_alone(
    upload, fixture_events, client, engine, settings  # noqa: F811
):  # fmt: skip
    upload(fixture_events.read_bytes())
    drain(engine, settings, Silent)
    top = max(incidents(engine), key=lambda i: i.risk.score)
    shown = client.get(f"/incidents/{top.incident_id}").json()
    assert shown["incident"]["status"] == "escalated"
    assert shown["incident"]["risk"]["score"] == top.risk.score  # untouched by the failure
    assert shown["recommended_scenario_id"] == "S2"  # from the catalogue, not from the AI
    assert client.get(f"/incidents/{top.incident_id}/key-facts").status_code == 200
    assert client.get(f"/incidents/{top.incident_id}/report").status_code == 404
    decided = analysis._response_engine(engine).decide(
        top.incident_id,
        DecisionType.SELECT,
        actor="usr-1",
        role=UserRole.SOC_ANALYST,
        scenario_id=ScenarioId.S1,
        comment="decided on the logs; the AI analysis failed",
    )
    assert decided.status == IncidentStatus.RESOLVED and decided.action.simulated is True


def test_a_worker_that_dies_on_every_attempt_leaves_no_incident_behind(
    upload, fixture_events, engine, settings  # noqa: F811
):  # fmt: skip
    ingest_only(upload, fixture_events, engine, settings)
    now = utcnow()
    count = len(jobs(engine, "analysis"))
    for attempt in range(settings.job_max_attempts):
        for _ in range(count):
            assert claim_next(engine, f"dead-{attempt}", now) is not None
        now += timedelta(seconds=settings.lease_seconds + 1)
        if attempt + 1 < settings.job_max_attempts:
            reap_stale(engine, now, settings.lease_seconds)
    # Nothing of T01 or T02 ever happened. The next worker pass finds the incidents.
    assert run_once(engine, "w", settings, lambda: now) is False
    assert_all_escalated_once(engine, "worker_lost")
    assert analysis.escalate_unfinished(engine) == []  # and only once


def test_a_crash_in_the_analysis_code_escalates(upload, fixture_events, engine, settings):  # noqa: F811
    def crash(*_):
        raise RuntimeError("bug")

    upload(fixture_events.read_bytes())
    while run_once(engine, "w", settings, utcnow, RUNNERS | {JobKind.ANALYSIS: crash}):
        pass
    assert_all_escalated_once(engine, "internal_error")


def test_work_finished_before_the_worker_died_is_kept(upload, fixture_events, engine, settings):  # noqa: F811
    """The report was stored; only the hand-over to the response engine was lost."""
    ingest_only(upload, fixture_events, engine, settings)
    incident_id = incidents(engine)[0].incident_id
    response = analysis._response_engine(engine)
    response.register(incidents(engine)[0])
    response.start_analysis(incident_id)
    analysis.analyze_incident(engine, incident_id, StubGenerator(), utcnow)
    with Session(engine) as session, session.begin():
        job = session.scalar(
            select(JobRow).where(JobRow.payload["incident_id"].astext == incident_id)
        )
        job.state, job.error_code = "failed", "worker_lost"
    assert analysis.escalate_unfinished(engine) == [incident_id]
    assert response.status_of(incident_id) == IncidentStatus.AWAITING_HUMAN_DECISION


def test_an_incident_with_a_job_still_open_is_left_alone(upload, fixture_events, engine, settings):  # noqa: F811
    ingest_only(upload, fixture_events, engine, settings)
    assert analysis.escalate_unfinished(engine) == []


def test_a_failed_confidence_job_does_not_strand_the_upload(
    upload, fixture_events, engine, settings  # noqa: F811
):  # fmt: skip
    upload_id = ingest_only(upload, fixture_events, engine, settings)
    with Session(engine) as session, session.begin():
        session.execute(JobRow.__table__.delete().where(JobRow.kind == "analysis"))
        session.add(confidence_job_for_upload(upload_id, utcnow(), 1))
    job = claim_next(engine, "w", utcnow())
    fail(engine, job.job_id, "w", utcnow(), runner.ErrorCode.INTERNAL_ERROR, "crashed")
    drain(engine, settings)
    done = jobs(engine, "analysis")
    assert len(done) == len(incidents(engine)) and {j.state for j in done} == {"done"}


# ---- retries, lanes and stuck jobs (P0-04) ---------------------------------------------------


def test_retry_waits_grow_and_are_capped():
    assert [retry_delay(n, 5, 30).total_seconds() for n in (1, 2, 3, 4, 9)] == [5, 10, 20, 30, 30]


def test_a_retry_is_not_taken_before_its_time(upload, fixture_events, engine, settings):  # noqa: F811
    ingest_only(upload, fixture_events, engine, settings)
    slow = replace(settings, retry_base_seconds=60)
    now = utcnow()
    count = len(jobs(engine, "analysis"))
    for _ in range(count):
        assert run_once(engine, "w", slow, lambda: now, runners(Silent))
    assert run_once(engine, "w", slow, lambda: now + timedelta(seconds=59)) is False
    assert {j.attempts for j in jobs(engine, "analysis")} == {1}
    assert run_once(engine, "w", slow, lambda: now + timedelta(seconds=61), runners(Silent))


def test_an_upload_does_not_wait_behind_analyses(upload, fixture_events, engine, settings):  # noqa: F811
    ingest_only(upload, fixture_events, engine, settings)  # leaves many analysis jobs queued
    second = upload(b"[]")
    lane = runner.lanes_from_env({"ICD_WORKER_LANES": "ingest"})
    assert claim_next(engine, "w", utcnow(), lane).job_id == second["job_id"]
    assert claim_next(engine, "w", utcnow(), lane) is None
    ai = runner.lanes_from_env({"ICD_WORKER_LANES": "ai"})
    assert claim_next(engine, "w", utcnow(), ai).kind == "analysis"


def test_lanes_from_env():
    assert runner.lanes_from_env({}) is None
    assert set(runner.lanes_from_env({"ICD_WORKER_LANES": "ingest, ai"})) == set(JobKind)
    with pytest.raises(ValueError, match="unknown lane"):
        runner.lanes_from_env({"ICD_WORKER_LANES": "fast"})


def test_a_stuck_job_stops_its_worker_and_its_lease(engine, settings):  # noqa: F811
    stopped = []
    short = replace(settings, heartbeat_seconds=0.01, job_max_runtime_seconds=0.03)
    beat = runner._Heartbeat(
        engine, "job-none", "w", short, utcnow, on_stuck=lambda: stopped.append(1)
    )
    beat.engine = None  # a heartbeat error is logged and never hides the limit
    beat.start()
    beat.join(timeout=5)
    # job-none is not held, so the beat ends by itself or by the limit; force the limit path.
    beat = runner._Heartbeat(engine, "j", "w", short, utcnow, on_stuck=lambda: stopped.append(1))
    beat.interval = 0.05
    beat.start()
    beat.join(timeout=5)
    assert stopped
