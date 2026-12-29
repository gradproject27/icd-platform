"""The SOC workflow on real log formats: a web and a Linux sign-in log go in; alerts, incidents,
a decision, a verdict and a report that can be checked come out."""

import hashlib
import json
from pathlib import Path

LOGS = Path(__file__).resolve().parents[3] / "fixtures" / "logs"
ATTACKER = "203.0.113.50"


def rules_of(browser, **params):
    return {a["rule_id"] for a in browser.get("/alerts", params=params).json()["items"]}


def test_an_attack_from_the_log_file_to_the_checked_report(people, send):
    analyst, manager, auditor = (people[r] for r in ("soc_analyst", "soc_manager", "auditor"))
    register = {
        "asset_id": "web-01", "owner": "Ann", "business_function": "Web shop",
        "criticality_tier": 1, "environment": "production", "protected": False,
        "identifiers": [{"kind": "hostname", "value": "web-01", "fixed": True}],
    }  # fmt: skip
    assert people["risk_owner"].post("/assets", json=register).status_code == 201

    # An access log does not name its server, so the upload must.
    refused = analyst.post(
        "/uploads", data={"dataset_id": "web-access"}, files={"file": ("a.log", b"x")}
    )
    assert refused.status_code == 422 and "server" in refused.json()["error"]["message"]
    web, _ = send("web-access", "web-access.log", host="web-01")
    auth, counts = send("linux-auth", "linux-auth.log")
    assert counts["quarantined_by_reason"] == {"unrecognised_line": 1}
    assert counts["alerts"] == 6 and counts["flagged"] == 0  # no label anywhere: rules found it

    assert rules_of(analyst, upload_id=web) == {
        "web-scan", "web-sql-injection", "web-path-traversal", "web-secret-file-read"
    }  # fmt: skip
    assert rules_of(analyst, upload_id=auth, severity="high") == {
        "auth-success-after-failures", "linux-sudo-sensitive", "privileged-group-change"
    }  # fmt: skip
    # Every alert leads to its events, its incident and the rule's advice.
    found = analyst.get("/alerts", params={"rule_id": "auth-success-after-failures"}).json()
    alert = analyst.get(f"/alerts/{found['items'][0]['alert_id']}").json()
    assert [e["role"] for e in alert["events"]] == ["before"] * 12 + ["match"]
    assert alert["guidance"]["advice"]
    assert alert["alert"]["entities"] == {"host": "web-01", "src_ip": ATTACKER}
    incident_id = alert["alert"]["incident_id"]
    url = f"/incidents/{incident_id}"

    # One incident per attack and upload; the administrators' own work is not in it.
    listed = analyst.get("/incidents", params={"q": ATTACKER}).json()
    assert listed["total"] == 2
    summary = analyst.get(url).json()
    assert summary["detected_by"] == ["icd_rule"] and summary["alert_count"] == 6
    risk = summary["incident"]["risk"]
    assert risk["level"] == "high" and "asset_unknown" not in risk["flags"]
    assert any("rule " in c["reason"] for c in risk["top_contributors"])
    related = analyst.get(f"{url}/related").json()["items"]
    assert [r["shared"] for r in related] == [[ATTACKER, "web-01"]]

    # The AI saw masked evidence with the reason and the asset, and its prompt version is stored.
    report = analyst.get(f"{url}/report").json()
    assert report["prompt_version"] == "ai1-prompt-v3"

    # Ownership: the second person is told, not overwritten.
    claim = {"assignee": "soc-analyst", "expected": None}
    assert analyst.put(f"{url}/case/assignee", json=claim).json()["assignee"] == "soc-analyst"
    late = manager.put(f"{url}/case/assignee", json={"assignee": "soc-manager", "expected": None})
    assert late.status_code == 409 and "soc-analyst" in late.json()["error"]["message"]
    mine = analyst.get("/incidents", params={"owner": "mine"}).json()
    assert [i["incident"]["incident_id"] for i in mine["items"]] == [incident_id]
    nobody = {"assignee": "auditor", "expected": "soc-analyst"}
    assert manager.put(f"{url}/case/assignee", json=nobody).status_code == 422
    note = analyst.post(f"{url}/case/notes", json={"body": "  The deploy key is not ours. "})
    assert note.json()["notes"][0]["body"] == "The deploy key is not ours."
    assert auditor.post(f"{url}/case/notes", json={"body": "x"}).status_code == 403

    # Dry run, then the approval on a tier 1 asset, which must say why.
    preview = analyst.get(f"{url}/response-preview").json()
    assert preview["automatic_allowed"] is False and "critical_asset" in preview["safety_reasons"]
    block = next(s for s in preview["scenarios"] if s["scenario_id"] == "S2")
    assert block["possible"] and block["target"]["ip"] == ATTACKER and block["comment_required"]
    assert analyst.get("/response-actions").json()["total"] == 0, "a dry run records no action"
    assert analyst.post(f"{url}/decisions", json={"decision": "approve"}).status_code == 422
    approve = {"decision": "approve", "comment": "Confirmed with Ann"}
    assert analyst.post(f"{url}/decisions", json=approve).status_code == 201
    done = analyst.get("/response-actions").json()["items"]
    assert [(a["state"], a["simulated"]) for a in done] == [("simulated_succeeded", True)]

    # Close, find out that it is not over, reopen, and close again. Nothing is lost.
    close = {"verdict": "true_positive", "comment": "Account taken over"}
    assert manager.post(f"{url}/close", json=close).json()["incident"]["status"] == "closed"
    verdict = {"verdict": "false_positive", "reason": "no"}
    assert analyst.put(f"{url}/case/verdict", json=verdict).status_code == 409
    again = analyst.post(f"{url}/reopen", json={"comment": "The new account is still there"})
    assert again.json()["incident"]["status"] == "awaiting_human_decision"
    assert again.json()["verdict"] is None
    no_action = {"decision": "no_action", "comment": "Removed by hand"}
    assert analyst.post(f"{url}/decisions", json=no_action).status_code == 201
    assert manager.post(f"{url}/close", json=close).status_code == 200

    # The report holds the whole story, and the auditor can prove which file was exported.
    exported = manager.post(f"{url}/report-export").json()
    assert hashlib.sha256(exported["content"].encode()).hexdigest() == exported["sha256"]
    story = json.loads(exported["content"])
    assert story["incident"]["status"] == "closed" and len(story["alerts"]) == 6
    assert story["case"]["verdict"] == "true_positive" and len(story["case"]["notes"]) == 1
    assert len(story["response_actions"]) == 1 and story["analysis"] is not None
    states = [r["details"]["new_status"] for r in story["audit"] if "new_status" in r["details"]]
    assert states.count("closed") == 2
    check = auditor.get(f"/audit/exports/{exported['sha256']}").json()
    assert check["known"] and check["record"]["actor"] == "soc-manager"
    assert auditor.get(f"/audit/exports/{'0' * 64}").json()["known"] is False
    assert people["risk_owner"].post(f"{url}/report-export").status_code == 403
    assert auditor.get("/audit/verification").json()["intact"] is True


def test_a_log_that_grew_is_not_counted_twice_and_still_completes_an_alert(people, send):
    """The failures arrive in one file; the successful sign-in only in the next, longer one."""
    lines = (LOGS / "linux-auth.log").read_text(encoding="utf-8").splitlines(keepends=True)
    cut = next(i for i, line in enumerate(lines) if "Accepted password for deploy" in line)
    _, first = send("linux-auth", "auth.log", "".join(lines[:cut]).encode())
    upload, second = send("linux-auth", "auth.log", "".join(lines).encode())
    assert second["quarantined_by_reason"]["already_ingested"] == first["events_stored"]
    assert second["events_stored"] == len(lines) - cut
    assert "auth-success-after-failures" in rules_of(people["soc_analyst"], upload_id=upload)


def test_the_sources_own_findings_and_windows_logs_raise_alerts(people, send):
    analyst = people["soc_analyst"]
    upload, _ = send("wazuh-alerts", "wazuh-alerts.json")
    found = analyst.get("/alerts", params={"upload_id": upload}).json()
    assert {(a["rule_id"], a["source"], a["severity"]) for a in found["items"]} == {
        ("wazuh:5712", "source_tool", "medium"), ("wazuh:550", "source_tool", "high")
    }  # fmt: skip
    assert found["by_severity"]["high"] == 1
    upload, _ = send("windows-events", "windows-events.jsonl")
    assert rules_of(analyst, upload_id=upload) == {
        "windows-encoded-powershell", "windows-lsass-dump", "windows-lsass-access",
        "windows-log-cleared",
    }  # fmt: skip
    listed = analyst.get("/incidents", params={"upload_id": upload}).json()
    assert listed["items"][0]["incident"]["incident_type"] == "Indicator Removal"


def test_a_dataset_label_never_raises_an_alert(people, send):
    sample = LOGS.parent / "ingest" / "unsw-nb15-sample.csv"
    upload, counts = send("unsw-nb15", sample.name, sample.read_bytes())
    assert counts["flagged"] > 0 and "alerts" not in counts
    analyst = people["soc_analyst"]
    assert analyst.get("/alerts").json()["total"] == 0
    listed = analyst.get("/incidents", params={"upload_id": upload}).json()["items"]
    assert {tuple(i["detected_by"]) for i in listed} == {("dataset_label",)}


def test_the_same_line_from_two_servers_is_two_events(people, send):
    """A health check hits both servers in the same second; neither copy is a replay."""
    _, first = send("web-access", "web-access.log", host="web-01")
    _, second = send("web-access", "web-access.log", host="web-02")
    assert second["events_stored"] == first["events_stored"]
    grown = (LOGS / "web-access.log").read_bytes() + b"\n"
    _, again = send("web-access", "web-access.log", grown, host="web-02")
    assert again["events_stored"] == 0


def alerts_everywhere(manager, incident_id):
    """The number of alerts in the list, on the incident and in its report."""
    one = manager.get(f"/incidents/{incident_id}").json()
    listed = manager.get("/alerts", params={"incident_id": incident_id}).json()["total"]
    file = manager.post(f"/incidents/{incident_id}/report-export").json()
    return one["alert_count"], listed, len(json.loads(file["content"])["alerts"])


def test_an_attack_seen_from_two_servers_is_one_incident(people, send):
    """The same address and account in the same minutes, one file per server."""
    log = (LOGS / "linux-auth.log").read_bytes()
    manager = people["soc_manager"]
    first, _ = send("linux-auth", "a.log", log)
    second, _ = send("linux-auth", "b.log", log.replace(b"web-01", b"web-02"))
    listed = manager.get("/incidents").json()["items"]
    assert len(listed) == 1 and listed[0]["entities"]["hosts"] == ["web-01", "web-02"]
    assert alerts_everywhere(manager, listed[0]["incident"]["incident_id"]) == (12, 12, 12)


def test_two_incidents_of_one_attack_keep_their_alerts_apart(people, send):
    """The second server's alert looks back at the first one's events; the first incident was
    decided already, so it stays as it was."""
    log = (LOGS / "linux-auth.log").read_bytes()
    manager = people["soc_manager"]
    ids = []
    for content in (log, log.replace(b"web-01", b"web-02")):
        upload, _ = send("linux-auth", f"{len(ids)}.log", content)
        (one,) = manager.get("/incidents", params={"upload_id": upload}).json()["items"]
        ids.append(one["incident"]["incident_id"])
        window = manager.get(f"/response-windows/{ids[-1]}").json()
        done = {"decision": "reject", "window_id": window["window_id"]}
        answer = people["soc_analyst"].post(f"/incidents/{ids[-1]}/decisions", json=done)
        assert answer.status_code == 201, answer.text
    assert ids[0] != ids[1]
    assert [alerts_everywhere(manager, i) for i in ids] == [(6, 6, 6), (6, 6, 6)]
