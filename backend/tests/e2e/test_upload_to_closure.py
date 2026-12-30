"""P0-10: the whole product on network-flow data, through the real API, worker and database.

upload -> parse -> correlate -> asset link -> risk -> AI (the stub model) -> human decision ->
simulated response -> closure -> audit verification, with real logins for each role.
"""

import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text

from app.audit.verify import checkpoint, verify
from app.jobs.queue import utcnow
from app.response.clock import FakeClock
from app.response.engine import ExpiryResult, ResponseEngine

SAMPLE = Path(__file__).resolve().parents[3] / "fixtures" / "ingest" / "unsw-nb15-sample.csv"
KEY = "an-audit-key-kept-on-another-machine"


def destinations() -> list[str]:
    from app.ingest.registry import PARSERS  # the parser's own view of the file

    assert "unsw-nb15" in PARSERS
    lines = SAMPLE.read_text(encoding="utf-8-sig").splitlines()
    return sorted({line.split(",")[2] for line in lines if line[:1].isdigit()})


def test_from_the_upload_to_the_closed_incident(db, people, run_worker):
    analyst, manager = people["soc_analyst"], people["soc_manager"]
    owner, auditor = people["risk_owner"], people["auditor"]
    admin = people["system_administrator"]

    # The risk owner registers what the company has: the attacked servers are tier 2.
    rows = [f"srv-{i},Ann,Billing,2,production,{ip}" for i, ip in enumerate(destinations())]
    header = "asset_id,owner,business_function,criticality_tier,environment,fixed_ips"
    register = {"file": ("assets.csv", "\n".join([header, *rows]) + "\n")}
    assert analyst.post("/assets/import", files=register).status_code == 403
    imported = owner.post("/assets/import", files=register).json()
    assert imported["applied"] is True, imported

    # The analyst uploads the log file; the worker does the rest.
    accepted = analyst.post(
        "/uploads",
        data={"dataset_id": "unsw-nb15"},
        files={"file": (SAMPLE.name, SAMPLE.read_bytes())},
    )
    assert accepted.status_code == 202, accepted.text
    run_worker()
    job = analyst.get(accepted.json()["status_url"]).json()
    assert job["state"] == "done"
    assert job["counts"]["events_stored"] > 0

    # Every incident reached a state in which a person can act; none is left under analysis.
    found = analyst.get("/incidents", params={"sort": "-risk_score"}).json()
    statuses = {i["incident"]["status"] for i in found["items"]}
    assert found["total"] > 0 and statuses <= {"awaiting_human_decision", "escalated"}
    windows = [
        i["incident"]
        for i in found["items"]
        if analyst.get(f"/response-windows/{i['incident']['incident_id']}").status_code == 200
    ]
    assert len(windows) >= 2, "the flow sample must reach the response window (P0-01)"
    first, second = windows[0], windows[1]
    url = f"/incidents/{first['incident_id']}"

    # Three separate judgements: detection (in the risk factors), evidence, and business risk.
    assert first["risk"]["level"] == "high"
    assert "asset_unknown" not in first["risk"]["flags"]
    impact = next(f for f in first["risk"]["factors"] if f["name"] == "impact")
    # Registered, but the Risk Owner has confirmed no impact: High, and shown as assumed.
    assert "assumed: the Risk Owner has not confirmed" in impact["reason"]
    assert "impact_unconfirmed" in first["risk"]["flags"]
    evaluation = analyst.get(f"{url}/evaluation").json()
    assert evaluation["confidence"] >= 0.75
    assert evaluation["basis"] is not None
    assert evaluation["assets"][0]["status"] == "matched"

    # Tier 2: nothing happened by itself, and the approval must say why.
    trail = analyst.get(f"{url}/audit").json()["items"]
    assert not any(r["simulated"] for r in trail)
    assert manager.post(f"{url}/decisions", json={"decision": "approve"}).status_code == 403
    assert analyst.post(f"{url}/decisions", json={"decision": "approve"}).status_code == 422
    decided = analyst.post(
        f"{url}/decisions", json={"decision": "approve", "comment": "Agreed with the owner"}
    )
    assert decided.status_code == 201, decided.text
    assert decided.json()["action"]["simulated"] is True
    assert decided.json()["incident_status"] == "resolved"
    # Closing needs a verdict: what the incident was, and why.
    refused = manager.post(f"{url}/close", json={"comment": "Done"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "verdict_required")
    done = {"comment": "Confirmed with the owner", "verdict": "true_positive"}
    assert manager.post(f"{url}/close", json=done).status_code == 200

    # Nobody decided on the second one: it goes to a person, and nothing runs.
    late = ResponseEngine(db, FakeClock(utcnow() + timedelta(seconds=120)))
    results = {o.result for o in late.expire_due()}
    assert results == {ExpiryResult.ESCALATED}
    state = analyst.get(f"/incidents/{second['incident_id']}").json()["incident"]["status"]
    assert state == "escalated"
    assert late.actions_of(second["incident_id"]) == []

    # The score never moved with the AI or the decision: one assessment, the same as shown.
    with db.connect() as connection:
        scores = connection.scalars(
            text("SELECT score FROM risk_assessments WHERE incident_id = :i"),
            {"i": first["incident_id"]},
        ).all()
    assert scores == [first["risk"]["score"]]

    # The auditor sees who did what, and the chain holds; a changed record is found.
    trail = auditor.get(f"{url}/audit").json()["items"]
    assert {r["actor"] for r in trail} == {"system", "soc-analyst", "soc-manager"}
    assert [r["details"]["new_status"] for r in trail if r["event_type"] == "status_changed"][
        -1
    ] == "closed"
    assert trail[-1]["event_type"] == "case.verdict_recorded"
    check = auditor.get("/audit/verification").json()
    assert check["intact"] is True and check["checked"] > 20
    assert admin.get(url).status_code == 403  # the administrator runs the platform, not the cases
    kept = checkpoint(db, KEY)
    assert verify(db, [kept]).ok
    with db.begin() as connection:
        connection.execute(text("SET LOCAL session_replication_role = 'replica'"))
        connection.execute(
            text("UPDATE audit_records SET actor = 'nobody' WHERE event_type = 'decision.recorded'")
        )
    check = auditor.get("/audit/verification").json()
    assert check["intact"] is False and "was changed" in json.dumps(check["problems"])
