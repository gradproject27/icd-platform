"""The dashboard's incident, window and decision endpoints on PostgreSQL (Step 8, W3-D9).

C3's correlation and risk score over the fixture are stored as C1 stores them, and C5's engine
runs on a FakeClock injected through the `response_engine` dependency, so no test waits.
"""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.analysis.grounding import MASKED_TOKEN
from app.analysis.store import analyze_incident, load_report
from app.analysis.stub import StubGenerator
from app.api.incidents import _window_events, response_engine
from app.contracts import (
    AnalysisReport,
    AnalysisStatus,
    AuditEventType,
    Event,
    Incident,
    IncidentStatus,
)
from app.correlation import correlate, load_config, load_risk_config, score_incidents
from app.db import get_engine
from app.incidents.store import store_incidents
from app.jobs.ingest import _event_row
from app.jobs.queue import new_id
from app.main import app
from app.models import EventRow, UploadRow
from app.response.clock import FakeClock
from app.response.engine import DecisionType, ResponseEngine

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "correlation"
EVENTS = [
    Event.model_validate(e)
    for e in json.loads((FIXTURES / "events.json").read_text(encoding="utf-8"))
]
NOW = datetime(2026, 1, 15, 20, 20, tzinfo=UTC)
T0 = datetime(2026, 11, 17, 9, 0, 0, tzinfo=UTC)
INCIDENTS = score_incidents(
    correlate(EVENTS, load_config(), NOW).incidents,
    EVENTS,
    evaluated_at=NOW,
    config=load_risk_config(assets_path=FIXTURES / "assets.toml"),
)
# Fixture incident A starts at fx-002: High, hosts web-01, db-01 and file-01.
A = next(i for i in INCIDENTS if i.events[0].event_id == "fx-002")


@pytest.fixture(autouse=True)
def _needs_database():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("DATABASE_URL is not set")


@pytest.fixture
def stored(monkeypatch, tmp_path):
    """The fixture upload with its events and C3's incidents stored. Returns the upload ID."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE analysis_reports, masking_maps, audit_records, response_actions, "
                "response_windows, incident_cases, "
                "incident_status_history, incident_lifecycle, incident_events, incidents, "
                "quarantined_records, events, jobs, uploads RESTART IDENTITY CASCADE"
            )
        )
    upload_id = new_id("upl")
    with Session(engine) as session, session.begin():
        session.add(
            UploadRow(
                upload_id=upload_id,
                dataset_id="fixture",
                filename="events.json",
                size_bytes=1,
                sha256="0" * 64,
                received_at=T0,
            )
        )
        session.flush()
        session.execute(EventRow.__table__.insert(), [_event_row(upload_id, e) for e in EVENTS])
    store_incidents(engine, upload_id, INCIDENTS, "test")
    return upload_id


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def response(clock):
    return ResponseEngine(get_engine(), clock)


@pytest.fixture
def client(stored, response, register_asset):
    for host in sorted({e.host for e in EVENTS if e.host}):
        register_asset(host)  # tier 3: the safety gate lets the system act (P0-08)
    app.dependency_overrides[response_engine] = lambda: response
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def analyst(monkeypatch):
    monkeypatch.setenv("ICD_DEV_USER", "analyst-dev")
    monkeypatch.setenv("ICD_DEV_ROLE", "soc_analyst")


def freeze(response: ResponseEngine, incident: Incident = A) -> None:
    """Take an incident through C5's engine to an open 60 s window (T01, T02, T03)."""
    response.register(incident)
    response.start_analysis(incident.incident_id)
    analysed = Incident.model_validate(
        incident.model_dump()
        | {
            "status": IncidentStatus.UNDER_ANALYSIS,
            "analysis_status": AnalysisStatus.SUCCEEDED,
            "analysis_attempts": 1,
            "latest_report_id": f"rep-{incident.incident_id}",
            "confidence": 0.9,
        }
    )
    outcome = response.record_analysis(analysed, EVENTS)
    assert outcome.froze


def error_code(answer) -> str:
    return answer.json()["error"]["code"]


# ---- incidents -------------------------------------------------------------------------------


def test_list_has_every_stored_incident_newest_first(client):
    items = client.get("/incidents").json()["items"]
    assert len(items) == len(INCIDENTS)
    firsts = [item["incident"]["first_event_at"] for item in items]
    assert firsts == sorted(firsts, reverse=True)
    assert all(item["incident"]["status"] == "new" for item in items)
    assert all(item["recommended_scenario_id"] is None for item in items)


def test_entities_come_from_the_incident_events(client):
    summary = client.get(f"/incidents/{A.incident_id}").json()
    assert {"web-01", "db-01", "file-01"} <= set(summary["entities"]["hosts"])
    assert summary["entities"]["users"] == sorted(summary["entities"]["users"])
    assert summary["incident"]["risk"] == A.risk.model_dump(mode="json")


def test_list_by_upload(client, stored):
    assert len(client.get("/incidents", params={"upload_id": stored}).json()["items"]) == len(
        INCIDENTS
    )
    assert client.get("/incidents", params={"upload_id": "upl-none"}).json() == {
        "items": [],
        "total": 0,
        "limit": 1000,
        "offset": 0,
    }


def test_unknown_incident_is_404_in_the_error_shape(client):
    for path in ("", "/events", "/key-facts", "/report", "/audit", "/decision", "/containments"):
        answer = client.get(f"/incidents/inc-unknown{path}")
        assert answer.status_code == 404, path
        assert error_code(answer) == "not_found"


def test_entity_risk_rolls_up_the_stored_incidents(client, stored):
    # P3: read-only roll-up per source-side entity; ws-80 reaches the tactic threshold.
    answer = client.get("/entity-risk", params={"upload_id": stored}).json()
    assert answer["config_version"] == "entity-risk-v1"
    assert (answer["score_threshold"], answer["tactics_threshold"]) == (70, 3)
    items = {item["entity"]: item for item in answer["items"]}
    assert items["203.0.113.10"]["score"] == 50 and items["203.0.113.10"]["level"] == "medium"
    assert items["ws-80"]["tactics"] == ["TA0001", "TA0003", "TA0011", "TA0043"]
    assert items["ws-80"]["flags"] == ["tactic_threshold"]
    assert [i["score"] for i in items["ws-80"]["incidents"]] == [32, 10, 10]
    # A read: the incidents keep their own scores.
    assert client.get(f"/incidents/{A.incident_id}").json()["incident"]["risk"]["score"] == 100


def test_ecs_export_streams_one_ecs_document_per_event(client, stored):
    # P7: an export view; the stored events stay as they are.
    answer = client.get(f"/uploads/{stored}/ecs")
    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("application/x-ndjson")
    assert f'filename="{stored}-ecs.ndjson"' in answer.headers["content-disposition"]
    docs = [json.loads(line) for line in answer.text.splitlines()]
    assert len(docs) == len(EVENTS)
    times = [d["@timestamp"] for d in docs]
    assert times == sorted(times)
    by_id = {d["event"]["id"]: d for d in docs}
    assert by_id["fx-007"]["event"]["kind"] == "alert"
    assert by_id["fx-007"]["threat"]["tactic"]["id"] == ["TA0001"]
    assert by_id["fx-003"]["event"]["kind"] == "event"
    assert {d["ecs"]["version"] for d in docs} == {"9.5.0"}


def test_ecs_export_of_an_unknown_upload_is_404(client):
    answer = client.get("/uploads/upl-none/ecs")
    assert answer.status_code == 404
    assert error_code(answer) == "not_found"


def test_entity_risk_of_an_upload_without_incidents_is_empty(client):
    answer = client.get("/entity-risk", params={"upload_id": "upl-none"}).json()
    assert answer["items"] == [] and answer["window_end"] is None


def test_events_oldest_first_with_role_and_link_keys(client):
    items = client.get(f"/incidents/{A.incident_id}/events").json()["items"]
    assert [i["event"]["event_id"] for i in items] == sorted(
        (link.event_id for link in A.events),
        key=lambda eid: next(e.timestamp for e in EVENTS if e.event_id == eid),
    )
    roles = {i["event"]["event_id"]: i["role"] for i in items}
    assert roles == {link.event_id: link.role.value for link in A.events}


def test_key_facts_of_incident_a(client):
    facts = client.get(f"/incidents/{A.incident_id}/key-facts").json()
    assert facts["incident_id"] == A.incident_id
    assert facts["first_flagged_event_id"] == "fx-002"
    assert facts["started_on"] == "web-01"
    assert facts["origin_ip"] == "203.0.113.10"
    attack_types = [i["value"] for i in facts["attack_types"]]
    assert attack_types == ["Reconnaissance", "Exploits", "Backdoors"]
    assert facts["network_config_version"] == "response-v2"
    # Only flagged events: context fx-003 (10.10.5.5, port 80) is not an indicator.
    assert "10.10.5.5" not in [i["value"] for i in facts["internal_ips"]]
    assert "fx-003" not in {e for i in facts["destination_ports"] for e in i["event_ids"]}


def test_key_facts_change_nothing(client):
    # A read: no audit record, no lifecycle row, the stored incident as it was.
    before = client.get(f"/incidents/{A.incident_id}").json()
    assert client.get(f"/incidents/{A.incident_id}/key-facts").status_code == 200
    assert client.get(f"/incidents/{A.incident_id}").json() == before
    assert client.get(f"/incidents/{A.incident_id}/audit").json()["items"] == []


def test_original_record_reads_the_uploaded_line(client, stored, tmp_path):
    first = A.events[0].event_id
    # The fixture's record_ref is the event ID, so there is no line to read.
    answer = client.get(f"/incidents/{A.incident_id}/events/{first}/original")
    assert answer.status_code == 404
    assert error_code(answer) == "original_not_available"
    assert client.get(f"/incidents/{A.incident_id}/events/fx-999/original").status_code == 404


def test_original_record_for_a_line_reference(client, stored, tmp_path):
    first = A.events[0].event_id
    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE events SET data = jsonb_set(data, '{provenance,record_ref}', "
                "'\"events.json:2\"') WHERE event_id = :e"
            ),
            {"e": first},
        )
    (tmp_path / stored).write_text("line one\nline two\n", encoding="utf-8")
    body = client.get(f"/incidents/{A.incident_id}/events/{first}/original").json()
    assert body == {
        "event_id": first,
        "record_ref": "events.json:2",
        "source_file": "events.json",
        "line": "line two",
    }


def test_no_report_before_the_analysis_ran(client):
    answer = client.get(f"/incidents/{A.incident_id}/report")
    assert answer.status_code == 404
    assert error_code(answer) == "report_not_available"


class _Ticks:
    def __init__(self):
        self.now = T0

    def __call__(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now


def _analyse(incident: Incident = A):
    """C1's analysis job call (AI1's analyze_incident) with the stub model."""
    return analyze_incident(get_engine(), incident.incident_id, StubGenerator(), _Ticks())


def test_report_is_the_latest_valid_one_un_masked_for_display(client):
    stored_report = _analyse().result.report
    assert "web-01" not in json.dumps(stored_report.model_dump(mode="json"))
    answer = client.get(f"/incidents/{A.incident_id}/report")
    assert answer.status_code == 200
    shown = AnalysisReport.model_validate(answer.json())
    summary = client.get(f"/incidents/{A.incident_id}").json()
    assert shown.report_id == summary["incident"]["latest_report_id"] == stored_report.report_id
    text_fields = json.dumps(answer.json())
    assert "web-01" in text_fields
    assert MASKED_TOKEN.search(text_fields) is None
    assert "X-ICD-Report-Masked" not in answer.headers
    # IDs, categories and numbers are the stored ones; only text changes.
    assert shown.evidence_package_id == stored_report.evidence_package_id
    assert shown.confidence == stored_report.confidence
    assert [f.cited_event_ids for f in shown.findings] == [
        f.cited_event_ids for f in stored_report.findings
    ]


def test_the_stored_report_stays_masked(client):
    report_id = _analyse().result.report.report_id
    client.get(f"/incidents/{A.incident_id}/report")
    assert "web-01" not in json.dumps(load_report(get_engine(), report_id).model_dump(mode="json"))


def test_missing_masking_map_shows_tokens_and_says_so(client):
    _analyse()
    with get_engine().begin() as connection:
        connection.execute(text("DELETE FROM masking_maps"))
    answer = client.get(f"/incidents/{A.incident_id}/report")
    assert answer.status_code == 200
    assert answer.headers["X-ICD-Report-Masked"] == "1"
    assert "web-01" not in json.dumps(answer.json())
    assert MASKED_TOKEN.search(answer.json()["summary"] + json.dumps(answer.json()["sequence"]))


# ---- window, decisions, audit ------------------------------------------------------------------


def test_window_after_a_freeze(client, response):
    assert client.get(f"/response-windows/{A.incident_id}").status_code == 404
    freeze(response)
    window = client.get(f"/response-windows/{A.incident_id}").json()
    assert window["status"] == "open"
    assert window["deadline_at"] == "2026-11-17T09:01:00.000Z"
    assert window["server_time"] == "2026-11-17T09:00:00.000Z"
    summary = client.get(f"/incidents/{A.incident_id}").json()
    assert summary["incident"]["status"] == "awaiting_human_decision"
    assert summary["recommended_scenario_id"] == window["recommended_scenario_id"]


def test_decision_needs_an_identity(client, response, monkeypatch):
    monkeypatch.delenv("ICD_DEV_USER", raising=False)
    freeze(response)
    answer = client.post(f"/incidents/{A.incident_id}/decisions", json={"decision": "reject"})
    assert answer.status_code == 401
    assert error_code(answer) == "not_authenticated"


def test_approve_records_the_decision_and_the_simulated_action(client, response, analyst):
    freeze(response)
    window = client.get(f"/response-windows/{A.incident_id}").json()
    answer = client.post(
        f"/incidents/{A.incident_id}/decisions",
        json={"decision": "approve", "window_id": window["window_id"], "comment": "ok"},
    )
    assert answer.status_code == 201, answer.text
    record = answer.json()
    assert record["decision"] == "approve"
    assert record["decided_by"] == "analyst-dev"
    assert record["scenario_id"] == window["recommended_scenario_id"]
    assert record["window_id"] == window["window_id"]
    assert record["action"]["simulated"] is True
    assert record["action"]["state"] in ("simulated_succeeded", "simulated_failed")
    assert client.get(f"/incidents/{A.incident_id}/decision").json() == record
    assert client.get(f"/response-windows/{A.incident_id}").json()["status"] == "decided"

    again = client.post(f"/incidents/{A.incident_id}/decisions", json={"decision": "reject"})
    assert again.status_code == 409
    assert error_code(again) == "already_decided"

    types = [
        r["event_type"] for r in client.get(f"/incidents/{A.incident_id}/audit").json()["items"]
    ]
    assert "decision.recorded" in types
    assert "action.simulated" in types


def test_containments_show_the_simulated_ip_block_and_its_end(client, response, clock, analyst):
    # P2: approving S2 blocks the external source IP (simulated) for 60 minutes (D5).
    assert client.get(f"/incidents/{A.incident_id}/containments").json() == {"items": []}
    freeze(response)
    window = client.get(f"/response-windows/{A.incident_id}").json()
    client.post(
        f"/incidents/{A.incident_id}/decisions",
        json={"decision": "approve", "window_id": window["window_id"]},
    )
    [held] = client.get(f"/incidents/{A.incident_id}/containments").json()["items"]
    assert (held["kind"], held["target"], held["status"]) == ("block_ip", "203.0.113.10", "active")
    assert (held["offence"], held["simulated"], held["reverted_at"]) == (1, True, None)
    started = datetime.fromisoformat(held["started_at"])
    assert datetime.fromisoformat(held["ends_at"]) - started == timedelta(minutes=60)

    clock.advance(60 * 60)
    assert len(response.revert_due()) == 1
    [held] = client.get(f"/incidents/{A.incident_id}/containments").json()["items"]
    assert held["status"] == "reverted" and held["reverted_at"] is not None
    trail = client.get(f"/incidents/{A.incident_id}/audit").json()["items"]
    reverted = [r for r in trail if r["details"].get("trigger") == "containment_expiry"]
    assert [r["event_type"] for r in reverted] == ["action.simulated"]
    assert len(reverted) == 1 and reverted[0]["simulated"] is True


def test_scenarios_carry_impact_and_how_they_are_reverted(client):
    # P6: display metadata beside response.toml's catalogue; nothing selects from it.
    answer = client.get("/scenarios").json()
    assert (answer["config_version"], answer["meta_version"]) == ("response-v2", "scenario-meta-v1")
    items = {item["scenario_id"]: item for item in answer["items"]}
    assert list(items) == ["S1", "S2", "S3", "S4"]
    assert (items["S2"]["impact"], items["S2"]["needs"], items["S2"]["automatic"]) == (
        "high",
        ["source_ip"],
        True,
    )
    assert items["S4"]["automatic"] is False and items["S4"]["impact"] == "low"
    assert "ends on its own" in items["S2"]["revert"]


def test_recent_decisions_list_analysts_and_the_system(client, response, clock, analyst):
    # P6: the analyst approves A; another incident's window expires and the system selects.
    freeze(response)
    window = client.get(f"/response-windows/{A.incident_id}").json()
    client.post(
        f"/incidents/{A.incident_id}/decisions",
        json={"decision": "approve", "window_id": window["window_id"], "comment": "seen"},
    )
    other = A.model_copy(update={"incident_id": "inc-a-other"})
    freeze(response, other)
    clock.advance(61)
    response.expire_due()

    answer = client.get("/decisions/recent").json()
    assert answer["hours"] == 72
    assert [
        (i["incident_id"], i["by"], i["decision"], i["scenario_id"]) for i in answer["items"]
    ] == [
        ("inc-a-other", "system", "system_selection", "S2"),
        (A.incident_id, "analyst", "approve", "S2"),
    ]
    assert answer["items"][1]["comment"] == "seen"
    assert answer["items"][1]["actor_role"] == "soc_analyst"

    clock.advance(73 * 60 * 60)
    assert client.get("/decisions/recent").json()["items"] == []
    assert len(client.get("/decisions/recent", params={"hours": 168}).json()["items"]) == 2
    assert client.get("/decisions/recent", params={"hours": 0}).status_code == 422


def test_reject_keeps_the_incident_awaiting_and_releases_isolation(client, response, analyst):
    freeze(response)
    record = client.post(
        f"/incidents/{A.incident_id}/decisions", json={"decision": "reject"}
    ).json()
    assert record["action"] is None
    assert record["incident_status"] == "awaiting_human_decision"
    trail = response.audit_trail(A.incident_id)
    assert AuditEventType.ISOLATION_RELEASED in [r.event_type for r in trail]


def test_decision_after_the_deadline_is_window_expired(client, response, clock, analyst):
    freeze(response)
    window_id = response.window_of(A.incident_id).window_id
    clock.advance(60)
    answer = client.post(
        f"/incidents/{A.incident_id}/decisions",
        json={"decision": "reject", "window_id": window_id},
    )
    assert answer.status_code == 409
    assert error_code(answer) == "window_expired"


def test_decision_on_an_incident_not_awaiting(client, analyst):
    answer = client.post(f"/incidents/{A.incident_id}/decisions", json={"decision": "reject"})
    assert answer.status_code == 404  # not tracked by C5's engine yet
    response = ResponseEngine(get_engine(), FakeClock(T0))
    response.register(A)
    answer = client.post(f"/incidents/{A.incident_id}/decisions", json={"decision": "reject"})
    assert answer.status_code == 409
    assert error_code(answer) == "not_awaiting_decision"


def test_bad_decision_bodies_are_422(client, response, analyst):
    freeze(response)
    for body in (
        {"decision": "maybe"},
        {"decision": "select"},
        {"decision": "select", "scenario_id": "S9"},
        {"decision": "reject", "scenario_id": "S1"},
    ):
        answer = client.post(f"/incidents/{A.incident_id}/decisions", json=body)
        assert answer.status_code == 422, body
        assert error_code(answer) == "validation_error"


# ---- notifications (S8-D8) ---------------------------------------------------------------------


def test_notifications_are_c5s_notification_records(client, response):
    assert client.get("/notifications").json() == {"items": []}
    freeze(response)
    items = client.get("/notifications").json()["items"]
    assert len(items) == 1
    sent = items[0]
    assert sent["event_type"] == "notification.sent"
    assert sent["incident_id"] == A.incident_id
    assert sent["details"] == {"reason": "freeze_started", "recipients": "soc_analyst,soc_manager"}
    trail = client.get(f"/incidents/{A.incident_id}/audit").json()["items"]
    assert sent in trail


def test_notifications_after_a_record_and_limit(client, response):
    freeze(response)
    seen = client.get("/notifications").json()["items"][0]["record_id"]
    assert client.get("/notifications", params={"after": seen}).json() == {"items": []}
    # An unknown marker, for example from before a database reset, is ignored.
    assert len(client.get("/notifications", params={"after": "aud-gone"}).json()["items"]) == 1
    assert client.get("/notifications", params={"limit": 0}).status_code == 422
    assert client.get("/notifications", params={"limit": 101}).status_code == 422


# ---- WebSocket -------------------------------------------------------------------------------


WINDOW_SOCKET = f"/ws/response-windows?incident_id={A.incident_id}"
OUR_ORIGIN = {"Origin": "http://testserver"}


def test_socket_sends_opened_then_decided(client, response):
    freeze(response)
    with client.websocket_connect(WINDOW_SOCKET, headers=OUR_ORIGIN) as ws:
        opened = ws.receive_json()
        assert opened["type"] == "response_window.opened"
        assert opened["deadline_at"] == "2026-11-17T09:01:00.000Z"
        response.decide(A.incident_id, DecisionType.REJECT, actor="analyst-dev", role="soc_analyst")
        decided = ws.receive_json()
        assert decided == {
            "type": "response_window.decided",
            "incident_id": A.incident_id,
            "window_id": opened["window_id"],
            "server_time": decided["server_time"],
        }


def test_socket_sends_opened_when_a_window_opens_later(client, response):
    with client.websocket_connect(WINDOW_SOCKET, headers=OUR_ORIGIN) as ws:
        freeze(response)
        assert ws.receive_json()["type"] == "response_window.opened"


def test_window_events_between_two_reads(stored, response, clock):
    response_engine_ = response
    freeze(response_engine_)
    opened = response_engine_.window_of(A.incident_id)
    assert _window_events(None, None) == []
    assert [e["type"] for e in _window_events(None, opened)] == ["response_window.opened"]
    assert _window_events(opened, opened) == []
    clock.advance(61)
    response_engine_.expire_due()
    expired = response_engine_.window_of(A.incident_id)
    assert [e["type"] for e in _window_events(opened, expired)] == ["response_window.expired"]


# ---- pages, filters and order (P0-11) --------------------------------------------------------


def listed(client, **params):
    answer = client.get("/incidents", params=params)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    return [i["incident"]["incident_id"] for i in body["items"]], body["total"]


@pytest.mark.parametrize("sort", ["-first_event_at", "first_event_at", "-risk_score", "risk_score"])
def test_pages_cover_every_incident_once(client, sort):
    everything, total = listed(client, sort=sort)
    assert total == len(everything) == len(INCIDENTS)
    paged = []
    for offset in range(0, total, 2):
        page, of = listed(client, sort=sort, limit=2, offset=offset)
        assert of == total
        paged += page
    assert paged == everything


def test_filters_and_total_agree(client, response):
    high = {i.incident_id for i in INCIDENTS if i.risk.level == "high"}
    found, total = listed(client, risk_level="high", limit=1)
    assert total == len(high) and set(found) <= high
    assert listed(client, status="new")[1] == len(INCIDENTS)
    freeze(response)
    assert listed(client, status="awaiting_human_decision") == ([A.incident_id], 1)
    assert listed(client, status="new")[1] == len(INCIDENTS) - 1
    assert listed(client, status=["new", "awaiting_human_decision"])[1] == len(INCIDENTS)
    assert listed(client, q=A.incident_id[4:].upper()) == ([A.incident_id], 1)
    assert listed(client, q="%")[1] == 0
    assert client.get("/incidents", params={"sort": "actor"}).status_code == 422
    assert client.get("/incidents", params={"limit": 1001}).status_code == 422


def test_event_pages(client):
    everything = client.get(f"/incidents/{A.incident_id}/events").json()
    assert everything["total"] == len(everything["items"]) == len(A.events)
    second = client.get(f"/incidents/{A.incident_id}/events", params={"limit": 1, "offset": 1})
    assert second.json()["items"] == everything["items"][1:2]
    assert second.json()["total"] == everything["total"]


# ---- closure (T13) ---------------------------------------------------------------------------


def test_only_a_resolved_incident_can_be_closed(client, response):
    url = f"/incidents/{A.incident_id}/close"
    assert error_code(client.post(url)) == "not_resolved"
    freeze(response)
    assert client.post(url).status_code == 409
    client.post(f"/incidents/{A.incident_id}/decisions", json={"decision": "approve"})
    assert error_code(client.post(url, json={"comment": "Host checked"})) == "verdict_required"
    done = {"comment": "Host checked", "verdict": "true_positive"}
    answer = client.post(url, json=done)
    assert answer.status_code == 200
    assert answer.json()["incident"]["status"] == "closed"
    assert answer.json()["verdict"] == "true_positive"
    *_, last, verdict = client.get(f"/incidents/{A.incident_id}/audit").json()["items"]
    assert verdict["event_type"] == "case.verdict_recorded"
    assert (last["actor"], last["details"]["transition_id"]) == ("analyst-dev", "T13")
    assert last["details"]["comment"] == "Host checked"
    assert client.post(url).status_code == 409


def test_counts_cover_every_incident(client, response):
    freeze(response)
    counts = client.get("/incident-counts").json()
    assert counts["total"] == len(INCIDENTS) == sum(counts["by_status"].values())
    assert counts["by_status"]["awaiting_human_decision"] == 1
    assert counts["by_status"]["closed"] == 0
    for level, count in counts["by_risk_level"].items():
        assert listed(client, risk_level=level)[1] == count
    assert sum(h["count"] for h in counts["by_hour"]) == len(INCIDENTS)
    assert sum(counts["risk_config_versions"].values()) == len(INCIDENTS)
    assert set(counts["correlation_config_versions"]) <= {
        i.correlation_config_version for i in INCIDENTS
    }
