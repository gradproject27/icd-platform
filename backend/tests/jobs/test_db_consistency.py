"""BUG-09 and BUG-10 (audit of 30 Nov 2026): one stored incident status, one risk record per
job (migrations 0009 and 0010). Runs the real worker path on the fixture and the fake cluster."""

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.incidents.store import correlate_upload, load_assessments
from app.jobs import ingest
from app.jobs.confidence import run_confidence_job
from app.jobs.queue import claim_next, utcnow
from app.worker import runner
from app.worker.runner import run_once
from tests.jobs.test_confidence_job import NF_SAMPLE, FakeCluster, runners
from tests.jobs.test_worker import FIXTURE_EVENTS


@pytest.fixture
def engine(engine):
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE risk_assessments, analysis_reports, masking_maps, incident_events, "
                "incidents, audit_records, response_actions, response_windows, "
                "incident_status_history, incident_lifecycle RESTART IDENTITY CASCADE"
            )
        )
    return engine


def rows(db, sql: str, **params):
    with db.connect() as connection:
        return connection.execute(text(sql), params).all()


def drain(db, settings) -> None:
    while run_once(db, "worker-test", settings, utcnow, runners(FakeCluster)):
        pass


def test_incidents_have_no_status_column_and_the_view_shows_the_live_status(
    upload, engine, settings
):
    upload(FIXTURE_EVENTS.read_bytes())
    drain(engine, settings)
    columns = rows(
        engine, "SELECT column_name FROM information_schema.columns WHERE table_name = 'incidents'"
    )
    assert "status" not in {c for (c,) in columns}
    current = rows(
        engine,
        """SELECT v.status, l.status AS live FROM incident_current v
                              JOIN incident_lifecycle l USING (incident_id)""",
    )
    assert current and all(r.status == r.live for r in current)


def test_an_untracked_incident_is_new_in_the_view(upload, engine, settings, monkeypatch):
    monkeypatch.setattr(runner, "analysis_jobs_for_upload", lambda *a, **k: [])
    upload(FIXTURE_EVENTS.read_bytes())
    drain(engine, settings)
    assert {s for (s,) in rows(engine, "SELECT status FROM incident_current")} == {"new"}


def test_an_ingest_retry_after_the_store_adds_no_second_record(upload, engine, settings):
    accepted = upload(FIXTURE_EVENTS.read_bytes())
    now = utcnow()
    job = claim_next(engine, "worker-a", now)
    ingest.run_ingest(engine, job, "worker-a", settings, lambda: now)  # stored, then lost
    later = now + timedelta(seconds=settings.lease_seconds + 1)
    assert run_once(engine, "worker-b", settings, lambda: later, runners(FakeCluster))
    per_incident = rows(
        engine,
        """SELECT incident_id, count(*) AS n, min(attempt) AS attempt,
                                          min(job_id) AS job_id
                                   FROM risk_assessments GROUP BY incident_id""",
    )
    incidents = rows(
        engine, "SELECT incident_id FROM incidents WHERE upload_id = :u", u=accepted["upload_id"]
    )
    assert len(per_incident) == len(incidents) > 0
    assert all((r.n, r.attempt, r.job_id) == (1, 1, job.job_id) for r in per_incident)
    states = rows(engine, "SELECT DISTINCT record_state FROM risk_assessments_effective")
    assert states == [("current",)]


def test_a_confidence_retry_after_the_rescore_adds_no_second_final_record(
    upload, engine, settings, monkeypatch
):
    monkeypatch.setenv("ICD_CONFIDENCE_BACKEND", "hpc_batch")
    upload(NF_SAMPLE.read_bytes(), "nf-v3-sample.csv", "nf-unsw-nb15-v3")
    assert run_once(engine, "worker-test", settings, utcnow, runners(FakeCluster))  # ingest
    now = utcnow()
    job = claim_next(engine, "worker-a", now)
    assert job.kind == "confidence"
    run_confidence_job(engine, job, "worker-a", settings, lambda: now, batch_factory=FakeCluster)
    later = now + timedelta(seconds=settings.lease_seconds + 1)
    assert run_once(engine, "worker-b", settings, lambda: later, runners(FakeCluster))
    counts = rows(
        engine,
        """SELECT count(*) FILTER (WHERE phase = 'initial') AS initial,
                                    count(*) FILTER (WHERE phase = 'final') AS final
                             FROM risk_assessments GROUP BY incident_id""",
    )
    assert counts and all((c.initial, c.final) == (1, 1) for c in counts)


def test_records_of_a_failed_ingest_stay_and_are_labelled_discarded(
    upload, engine, settings, monkeypatch
):
    def broken(*args, **kwargs):
        raise RuntimeError("simulated failure after the incidents were stored")

    monkeypatch.setattr(runner, "analysis_jobs_for_upload", broken)
    upload(FIXTURE_EVENTS.read_bytes())
    drain(engine, settings)
    assert rows(engine, "SELECT count(*) FROM incidents") == [(0,)]
    states = rows(
        engine,
        "SELECT record_state, count(*) FROM risk_assessments_effective GROUP BY record_state",
    )
    assert len(states) == 1 and states[0][0] == "discarded_attempt" and states[0][1] > 0


def test_calls_without_a_job_still_append_every_time(upload, engine, settings, monkeypatch):
    monkeypatch.setattr(runner, "analysis_jobs_for_upload", lambda *a, **k: [])
    accepted = upload(FIXTURE_EVENTS.read_bytes())
    drain(engine, settings)
    incident = correlate_upload(engine, accepted["upload_id"], utcnow())[0]
    records = load_assessments(engine, incident.incident_id)
    assert [r["phase"] for r in records] == ["initial", "initial"]
    labels = rows(
        engine,
        "SELECT record_state FROM risk_assessments_effective "
        "WHERE incident_id = :i ORDER BY assessment_id",
        i=incident.incident_id,
    )
    assert [s for (s,) in labels] == ["current", "legacy_or_direct"]


def test_a_record_needs_a_stored_upload(engine):
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO risk_assessments (incident_id, upload_id, phase, score, level, "
                "config_version, computed_at, data) "
                "VALUES ('inc-x', 'no-such-upload', 'initial', 1, 'low', 'v', now(), '{}')"
            )
        )
