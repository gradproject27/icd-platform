"""The console around the incidents, on real data: logs go in, and every page's API answers from
what the worker stored. The roles are real too."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import func, text

from app.detection.rules import active_rules
from app.jobs.queue import utcnow
from app.soc import connectors, copilot, search

ATTACKER = "203.0.113.50"


@pytest.fixture
def world(people, send):
    """Two logs of one day, read by the worker."""
    send("linux-auth", "linux-auth.log")
    send("wazuh-alerts", "wazuh-alerts.json")
    return people


@pytest.fixture
def analyst(world):
    return world["soc_analyst"]


@pytest.fixture
def manager(world):
    return world["soc_manager"]


@pytest.fixture
def admin(world):
    return world["system_administrator"]


def get(browser, path, **params):
    answer = browser.get(path, params=params)
    assert answer.status_code == 200, answer.text
    return answer.json()


def post(browser, path, body=None, status=201, **options):
    answer = browser.post(path, json=body, **options)
    assert answer.status_code == status, answer.text
    return answer.json()


def audit(db, kind):
    with db.connect() as connection:
        return [
            row
            for row in connection.execute(
                text(
                    "SELECT actor, incident_id, details FROM audit_records "
                    "WHERE event_type = :kind ORDER BY seq"
                ),
                {"kind": kind},
            )
        ]


def risks_of(browser, **params):
    items = get(browser, "/incidents", **params)["items"]
    return {i["incident"]["incident_id"]: i["incident"]["risk"] for i in items}


def top_incident(browser):
    return get(browser, "/incidents", sort="-risk_score")["items"][0]["incident"]["incident_id"]


# ---- hunt ------------------------------------------------------------------------------------


def test_hunt_finds_events_by_field_and_says_which_incident_holds_them(analyst, db):
    everything = get(analyst, "/events/search")
    assert everything["total"] > 20 and not everything["capped"]
    found = get(analyst, "/events/search", q=f"src_ip:{ATTACKER} suspicious:yes")
    assert found["total"] > 0
    for item in found["items"]:
        assert item["event"]["src_ip"] == ATTACKER and item["suspicious"]
        assert item["incident_ids"]
    network = get(analyst, "/events/search", q="src_ip:203.0.113.0/24")["total"]
    assert network >= found["total"]
    without = get(analyst, "/events/search", q=f"-src_ip:{ATTACKER}")["total"]
    alone = get(analyst, "/events/search", q=f"src_ip:{ATTACKER}")["total"]
    assert without + alone == everything["total"]
    assert audit(db, "raw_record.viewed")[-1].details["search"] == f"src_ip:{ATTACKER}"


def test_facets_count_the_same_events(analyst):
    facets = get(analyst, "/events/facets", q=f"src_ip:{ATTACKER}")
    assert facets["fields"]["src_ip"] == [{"value": ATTACKER, "count": facets["total"]}]


@pytest.mark.parametrize(
    "query",
    ["nofield:x", "src_ip:not-an-address", "port:x", " ".join("abcdefghijklm")],
)
def test_a_query_that_makes_no_sense_is_explained(analyst, query):
    assert analyst.get("/events/search", params={"q": query}).status_code == 422


@pytest.mark.parametrize("query", ["%", "'; DROP TABLE events; --", 'user:"a\' OR 1=1"', "host:%"])
def test_a_query_is_never_sql(analyst, query):
    assert get(analyst, "/events/search", q=query)["total"] == 0
    assert get(analyst, "/events/search")["total"] > 0


def test_a_search_that_takes_too_long_is_stopped_and_explained(analyst, monkeypatch):
    monkeypatch.setattr(search, "SEARCH_SECONDS", 1)
    monkeypatch.setattr(search, "_wanted", lambda *_: [func.pg_sleep(3).is_not(None)])
    for path in ("/events/search", "/events/facets"):
        answer = analyst.get(path)
        assert answer.status_code == 422
        assert "shorter time range" in answer.json()["error"]["message"]


def test_only_readers_of_log_lines_may_hunt(world):
    for role in ("risk_owner", "system_administrator"):
        for path in ("/events/search", "/events/facets", "/file-changes"):
            assert world[role].get(path).status_code == 403


def test_the_quick_search_shows_a_role_only_what_it_may_open(world, analyst, admin):
    post(analyst, "/indicators", {"kind": "ip", "value": ATTACKER, "source": "test"})
    kinds = {h["kind"] for h in get(analyst, "/search", q=ATTACKER)["items"]}
    begun = {h["kind"] for h in get(analyst, "/search", q=ATTACKER[:9])["items"]}
    assert "alert" in begun  # the beginning of an address is enough
    assert {"incident", "alert", "indicator"} <= kinds
    assert get(admin, "/search", q=ATTACKER)["items"] == []
    assert {h["kind"] for h in get(admin, "/search", q="sign-in")["items"]} == {"rule"}


# ---- detection -------------------------------------------------------------------------------


def test_a_switched_off_rule_raises_nothing_and_can_be_switched_on_again(people, send, db):
    manager = people["soc_manager"]
    path = "/detection/rules/auth-brute-force/state"
    refused = people["soc_analyst"].put(path, json={"enabled": False, "reason": "x"})
    assert refused.status_code == 403
    assert manager.put(path, json={"enabled": False, "reason": " "}).status_code == 422
    answer = manager.put(path, json={"enabled": False, "reason": "Scanner test"})
    state = next(s for s in answer.json()["items"] if s["rule_id"] == "auth-brute-force")
    assert (state["enabled"], state["changed_by"]) == (False, "soc-manager")
    send("linux-auth", "linux-auth.log")
    rules = {a["rule_id"] for a in get(manager, "/alerts", limit=200)["items"]}
    assert rules and "auth-brute-force" not in rules
    assert audit(db, "detection.rule_switched")[0].details["reason"] == "Scanner test"
    # The advisor says so, and switching it on needs a reason as well.
    assert "off-auth-brute-force" in {a["key"] for a in get(manager, "/advice")["items"]}
    assert manager.put(path, json={"enabled": True, "reason": "Done"}).status_code == 200


def test_expected_activity_marks_alerts_and_changes_neither_them_nor_the_risk(world, manager):
    before = get(manager, "/alerts", limit=200)
    risks = risks_of(manager)
    assert before["expected"] == 0
    body = {"field": "src_ip", "value": ATTACKER, "reason": "Our own test", "days": 7}
    assert world["soc_analyst"].post("/expected-activity", json=body).status_code == 403
    entry = post(manager, "/expected-activity", body)["items"][0]
    assert entry["active"] and entry["alert_count"] > 0
    assert manager.post("/expected-activity", json=body).status_code == 409
    after = get(manager, "/alerts", limit=200)
    assert after["total"] == before["total"] and after["expected"] == entry["alert_count"]
    marked = get(manager, "/alerts", expected=True)
    assert marked["total"] == entry["alert_count"]
    assert all(a["expected_by"] == entry["entry_id"] for a in marked["items"])
    assert get(manager, "/alerts", expected=False)["total"] == before["total"] - marked["total"]
    now = risks_of(manager)
    assert now == risks
    post(manager, f"/expected-activity/{entry['entry_id']}/end", status=200)
    assert get(manager, "/alerts", expected=True)["total"] == 0


def test_quality_counts_the_verdicts_that_people_gave(analyst):
    incident = top_incident(analyst)
    answer = analyst.put(
        f"/incidents/{incident}/case/verdict",
        json={"verdict": "false_positive", "reason": "A test of our own"},
    )
    assert answer.status_code == 200, answer.text
    items = get(analyst, "/detection/quality")["items"]
    assert sum(i["alerts"] for i in items) == get(analyst, "/alerts")["total"]
    assert any(i["false_positive"] == 1 for i in items)
    assert all(
        i["incidents"]
        == i["true_positive"] + i["benign_true_positive"] + i["false_positive"] + i["undecided"]
        for i in items
    )


def test_coverage_names_techniques_with_rules_and_with_alerts(analyst):
    coverage = get(analyst, "/detection/coverage")
    techniques = {t["technique_id"]: t for tac in coverage["tactics"] for t in tac["techniques"]}
    assert coverage["rules"] == len(active_rules().rules)  # every shipped rule
    assert techniques["T1110"]["rules"] and techniques["T1110"]["alerts"] > 0
    assert coverage["techniques_with_rule"] == sum(1 for t in techniques.values() if t["rules"])


def test_other_limits_can_be_tried_on_the_past_and_nothing_is_stored(analyst):
    alerts = get(analyst, "/alerts")["total"]
    trial = {"rule_id": "auth-brute-force", "dataset_id": "linux-auth"}
    shipped = post(analyst, "/detection/evaluate", trial, 200)
    assert shipped["as_tried"] == shipped["as_shipped"] > 0
    assert post(analyst, "/detection/evaluate", trial | {"min_events": 5000}, 200)["as_tried"] == 0
    wrong = trial | {"dataset_id": "web-access"}
    assert analyst.post("/detection/evaluate", json=wrong).status_code == 422
    assert get(analyst, "/alerts")["total"] == alerts


# ---- intelligence ----------------------------------------------------------------------------


def test_an_indicator_shows_where_it_was_seen_and_leaves_the_risk_alone(analyst, world):
    incidents = get(analyst, "/incidents", q=ATTACKER)["items"]
    incident_id, risk = incidents[0]["incident"]["incident_id"], incidents[0]["incident"]["risk"]
    body = {"kind": "ip", "value": f" {ATTACKER} ", "source": "Sector list", "severity": "high"}
    made = post(analyst, "/indicators", body)
    assert made["value"] == ATTACKER and made["sightings"] > 0
    assert analyst.post("/indicators", json=body).status_code == 409
    bait = {"purpose": "decoy", "kind": "network", "value": "203.0.113.0/24", "source": "us"}
    decoy = post(analyst, "/indicators", bait)
    context = get(analyst, f"/incidents/{incident_id}/context")
    assert {i["purpose"] for i in context["indicators"]} == {"threat", "decoy"}
    assert get(analyst, "/incidents", q=ATTACKER)["items"][0]["incident"]["risk"] == risk
    switched = analyst.patch(f"/indicators/{decoy['indicator_id']}", json={"active": False})
    assert switched.json()["active"] is False
    assert len(get(analyst, f"/incidents/{incident_id}/context")["indicators"]) == 1
    assert world["auditor"].post("/indicators", json=body).status_code == 403


@pytest.mark.parametrize(
    ("kind", "value"),
    [("ip", "1.2.3"), ("network", "0.0.0.0/0"), ("domain", "no spaces"), ("hash", "xyz"),
     ("url", "ftp://x"), ("url", "javascript:alert(1)")],
)  # fmt: skip
def test_a_value_that_is_not_what_it_says_is_refused(analyst, kind, value):
    body = {"kind": kind, "value": value, "source": "x"}
    assert analyst.post("/indicators", json=body).status_code == 422


def test_an_indicator_list_is_taken_whole_or_not_at_all(analyst):
    def send(content, **params):
        return analyst.post("/indicators/import", params={"source": "list", **params},
                            files={"file": ("l.csv", content)}).json()  # fmt: skip

    good = f"# comment\n{ATTACKER}\nevil[.]example\n{ATTACKER}\n"
    assert send(good, dry_run=True) == {
        "applied": True, "created": 2, "known": 0, "problems": []
    } | {"applied": False}  # fmt: skip
    assert send(good)["created"] == 2
    assert send(good) == {"applied": True, "created": 0, "known": 2, "problems": []}
    bad = send("value,kind\n198.51.100.9,ip\n300.1.1.1,ip\n")
    assert not bad["applied"] and bad["problems"][0]["line"] == 3
    assert get(analyst, "/indicators")["total"] == 2


# ---- vulnerabilities -------------------------------------------------------------------------


@pytest.fixture
def server(world, admin):
    body = {
        "asset_id": "srv-app-01", "owner": "Shop team", "business_function": "Orders",
        "criticality_tier": 1, "environment": "production", "protected": False,
        "identifiers": [{"kind": "hostname", "value": "app-01", "fixed": True}],
    }  # fmt: skip
    post(admin, "/assets", body)
    return admin


def test_vulnerabilities_belong_to_registered_assets(server, analyst):
    body = {"asset_id": "srv-app-01", "cve": "cve-2024-12345", "title": "Example", "cvss": 9.8,
            "severity": "critical", "source": "Scanner"}  # fmt: skip
    assert analyst.post("/vulnerabilities", json=body).status_code == 403
    made = post(server, "/vulnerabilities", body)
    assert (made["cve"], made["status"], made["criticality_tier"]) == ("CVE-2024-12345", "open", 1)
    assert server.post("/vulnerabilities", json=body).status_code == 409
    unknown = server.post("/vulnerabilities", json=body | {"asset_id": "nobody"})
    assert unknown.status_code == 422
    assert "weak-critical" in {a["key"] for a in get(server, "/advice")["items"]}
    path = f"/vulnerabilities/{made['vulnerability_id']}"
    alone = server.put(path, json={"status": "accepted", "note": "Behind a filter"})
    assert alone.status_code == 409, "an acceptance is signed on the risk register"
    assert server.put(path, json={"status": "fixed"}).json()["status"] == "fixed"
    page = get(analyst, "/vulnerabilities")
    assert page["total"] == 1 and page["open_by_severity"]["critical"] == 0


def test_a_scan_is_imported_whole_and_a_repaired_one_comes_back(server):
    def scan(content, **params):
        return server.post("/vulnerabilities/import", params={"source": "Scan", **params},
                           files={"file": ("s.csv", content)}).json()  # fmt: skip

    rows = "asset,cve,title,cvss\nAPP-01,CVE-2024-1000,First,7.5\nsrv-app-01,CVE-2024-1001,,3.1\n"
    assert scan(rows)["created"] == 2
    page = get(server, "/vulnerabilities")
    assert [(v["cve"], v["severity"]) for v in page["items"]] == [
        ("CVE-2024-1000", "high"), ("CVE-2024-1001", "low")
    ]  # fmt: skip
    assert scan(rows)["unchanged"] == 2
    first = page["items"][0]["vulnerability_id"]
    assert server.put(f"/vulnerabilities/{first}", json={"status": "fixed"}).status_code == 200
    assert scan(rows)["updated"] == 1
    assert get(server, "/vulnerabilities", status="open")["total"] == 2
    bad = scan("asset,cve,cvss\napp-01,CVE-2024-2000,5\nother,CVE-2024-2000,5\n")
    assert not bad["applied"] and bad["problems"][0]["line"] == 3
    assert get(server, "/vulnerabilities")["total"] == 2


# ---- playbooks, tasks, deadlines, shifts ----------------------------------------------------


PLAYBOOK = {
    "name": "Password attack",
    "description": "Failed sign-ins",
    "applies_to": {"incident_types": [], "min_level": None},
    "steps": [{"kind": "manual", "title": "Ask"}, {"kind": "decision", "title": "Decide"}],
    "enabled": True,
}


def test_a_playbook_adds_tasks_and_starts_no_action(analyst, manager, db):
    assert analyst.post("/playbooks", json=PLAYBOOK).status_code == 403
    playbook = post(manager, "/playbooks", PLAYBOOK)
    assert playbook["playbook_id"] == "password-attack"
    incident = top_incident(analyst)
    status = get(analyst, f"/incidents/{incident}")["incident"]["status"]
    with db.connect() as connection:
        actions = connection.scalar(text("SELECT count(*) FROM response_actions"))
    path = f"/incidents/{incident}/playbooks"
    work = post(analyst, path, {"playbook_id": "password-attack"})
    assert [t["title"] for t in work["tasks"]] == ["Ask", "Decide"]
    assert analyst.post(path, json={"playbook_id": "password-attack"}).status_code == 409
    task = work["tasks"][0]["task_id"]
    done = analyst.put(f"/incidents/{incident}/tasks/{task}", json={"state": "done", "note": "ok"})
    assert done.json()["tasks"][0]["finished_by"] == "soc-analyst"
    assert get(analyst, f"/incidents/{incident}")["incident"]["status"] == status
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM response_actions")) == actions
    # A started run keeps its steps when the playbook changes, and an old version cannot win.
    change = PLAYBOOK | {"steps": [{"kind": "manual", "title": "Only"}], "version": 1}
    assert manager.put("/playbooks/password-attack", json=change).json()["version"] == 2
    assert manager.put("/playbooks/password-attack", json=change).status_code == 409
    assert len(get(analyst, f"/incidents/{incident}/work")["tasks"]) == 2


def test_a_playbook_is_offered_where_it_fits(analyst, manager):
    incident = top_incident(analyst)
    other = {"incident_types": ["Nothing like this"], "min_level": None}
    post(manager, "/playbooks", PLAYBOOK | {"name": "Other", "applies_to": other})
    post(manager, "/playbooks", PLAYBOOK)
    offered = get(analyst, "/playbooks", incident_id=incident)["items"]
    assert [p["name"] for p in offered] == ["Password attack"]


def test_tasks_and_deadlines_of_an_incident(analyst, world, db):
    incident = top_incident(analyst)
    base = f"/incidents/{incident}"
    assert world["auditor"].post(f"{base}/tasks", json={"title": "x"}).status_code == 403
    post(analyst, f"{base}/tasks", {"title": "Call the owner"})
    start = utcnow().isoformat()
    due = post(analyst, f"{base}/deadlines", {"name": "Report", "starts_at": start, "hours": 72})
    deadline = due["deadlines"][0]
    met = post(analyst, f"{base}/deadlines/{deadline['deadline_id']}/met", status=200)
    assert met["deadlines"][0]["met_by"] == "soc-analyst"
    assert audit(db, "case.deadline_changed")[-1].details["in_time"] is True
    assert audit(db, "case.task_added")[0].incident_id == incident
    assert analyst.get("/incidents/nothing/work").status_code == 404


def test_a_shift_report_cannot_be_changed_afterwards(analyst, db):
    now = utcnow()
    body = {"starts_at": (now - timedelta(hours=8)).isoformat(), "ends_at": now.isoformat(),
            "summary": "Quiet"}  # fmt: skip
    listed = post(analyst, "/shifts", body)
    assert listed["items"][0]["figures"]["new_incidents"] == get(analyst, "/incidents")["total"]
    for change in ("UPDATE shift_handovers SET summary = 'x'", "DELETE FROM shift_handovers"):
        with pytest.raises(Exception, match="append-only|refuse|not allowed"):  # noqa: PT012
            with db.begin() as connection:
                connection.execute(text("SET LOCAL icd.allow_reset = '0'"))
                connection.execute(text(change))


def test_saved_views_are_private_unless_shared(analyst, manager):
    view = {"page": "alerts", "name": "High", "query": "severity=high"}
    post(analyst, "/saved-views", view)
    assert analyst.post("/saved-views", json=view).status_code == 409
    assert get(manager, "/saved-views", page="alerts")["items"] == []
    post(analyst, "/saved-views", view | {"name": "Team", "shared": True})
    seen = get(manager, "/saved-views", page="alerts")["items"]
    assert [v["name"] for v in seen] == ["Team"]
    mine = get(analyst, "/saved-views", page="alerts")["items"]
    private = next(v for v in mine if v["name"] == "High")
    assert manager.delete(f"/saved-views/{private['view_id']}").status_code == 404
    assert analyst.delete(f"/saved-views/{private['view_id']}").status_code == 200


# ---- figures ---------------------------------------------------------------------------------


def test_the_figures_agree_with_the_lists(analyst, manager):
    alerts, incidents = get(analyst, "/alerts")["total"], get(analyst, "/incidents")["total"]
    operations = get(analyst, "/metrics/operations")
    assert (operations["alerts"], operations["incidents"]) == (alerts, incidents)
    assert operations["events"] == get(analyst, "/events/search")["total"]
    insights = get(analyst, "/metrics/insights")
    assert (insights["alerts"], insights["incidents"]) == (alerts, incidents)
    assert sum(t["count"] for t in insights["incident_types"]) == incidents
    digest = get(analyst, "/reports/digest", days=1)
    assert digest["incidents"] == incidents and digest["incidents_before"] == 0
    assert get(manager, "/metrics/team")["without_owner"] == digest["open"]
    assert analyst.get("/metrics/team").status_code == 403


def test_targets_are_the_managers_and_every_scored_incident_has_one(analyst, manager):
    report = get(analyst, "/sla")
    counted = sum(level["incidents"] for level in report["levels"])
    assert counted + report["unscored"] == get(analyst, "/incidents")["total"]
    targets = {"items": [{"level": "high", "take_minutes": 5, "decide_minutes": 50}]}
    assert analyst.put("/sla/targets", json=targets).status_code == 403
    changed = manager.put("/sla/targets", json=targets).json()
    high = next(lv for lv in changed["levels"] if lv["target"]["level"] == "high")
    assert (high["target"]["take_minutes"], high["target"]["changed_by"]) == (5, "soc-manager")
    backwards = {"items": [{"level": "high", "take_minutes": 50, "decide_minutes": 5}]}
    assert manager.put("/sla/targets", json=backwards).status_code == 422


def test_the_graph_and_the_campaigns_join_incidents_only_by_what_they_share(analyst):
    graph = get(analyst, "/attack-graph", open_only=False)
    known = {i["incident_id"] for i in graph["incidents"]}
    assert {link["incident_id"] for link in graph["links"]} <= known
    assert {(e["kind"], e["value"]) for e in graph["entities"]} == {
        (link["kind"], link["value"]) for link in graph["links"]
    }
    for campaign in get(analyst, "/campaigns")["items"]:
        assert len(campaign["incidents"]) > 1 and campaign["shared"]


# ---- connectors ------------------------------------------------------------------------------


def push(browser, connector, token, content):
    return browser.post(f"/ingest/{connector}", content=content,
                        headers={"Authorization": f"Bearer {token}"})  # fmt: skip


def test_a_push_connector_takes_logs_with_its_token_and_nothing_else(people, run_worker, db):
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.e2e.conftest import LOGS

    admin, outside = people["system_administrator"], TestClient(app, base_url="https://icd.test")
    body = {"kind": "push", "name": "App server", "dataset_id": "linux-auth"}
    assert people["soc_analyst"].post("/connectors", json=body).status_code == 403
    made = post(admin, "/connectors", body)
    connector, token = made["connector"]["connector_id"], made["token"]
    content = (LOGS / "linux-auth.log").read_bytes()
    assert push(outside, connector, "wrong", content).status_code == 401
    assert push(outside, "con-unknown", token, content).status_code == 401
    assert outside.post(f"/ingest/{connector}", content=content).status_code == 401
    accepted = push(outside, connector, token, content)
    assert accepted.status_code == 202, accepted.text
    assert push(outside, connector, token, content).status_code == 409  # the same file again
    assert push(outside, connector, token, b"").status_code == 400
    # The token opens no other route.
    headers = {"Authorization": f"Bearer {token}"}
    assert outside.get("/incidents", headers=headers).status_code == 401
    run_worker()
    assert get(people["soc_analyst"], "/incidents")["total"] > 0
    listed = get(admin, "/connectors")["items"][0]
    assert listed["delivered"] == 1 and listed["last_ok_at"]
    assert token not in json.dumps(get(admin, "/connectors"))
    with db.connect() as connection:
        stored = connection.scalar(text("SELECT token_hash FROM connectors"))
    assert stored != token
    actor, _, details = audit(db, "dataset.uploaded")[-1]
    assert (actor, details["connector_id"]) == ("system", connector)
    renewed = post(admin, f"/connectors/{connector}/token", status=200)["token"]
    assert push(outside, connector, token, content).status_code == 401
    admin.patch(f"/connectors/{connector}", json={"enabled": False})
    assert push(outside, connector, renewed, content).status_code == 403


@pytest.mark.parametrize(
    "url",
    [
        "",
        "ftp://x/y",
        "http://169.254.169.254/latest",
        "https://user:pw@example.org/",
        "http://[fe80::1]/",
    ],
)
def test_a_webhook_address_is_checked(people, url):
    body = {"kind": "webhook", "name": "Chat", "url": url}
    assert people["system_administrator"].post("/connectors", json=body).status_code == 422


def test_a_webhook_gets_new_notifications_once_and_without_log_data(world, admin, run_worker, db):
    secret = "https://chat.example.org/hook/very-secret"
    body = {"kind": "webhook", "name": "Chat", "format": "text", "url": secret}
    made = post(admin, "/connectors", body)
    connector = made["connector"]
    assert connector["target"] == "https://chat.example.org" and made["token"] is None
    assert "very-secret" not in admin.get("/connectors").text
    sent = []

    def sender(url, body):
        sent.append((url, json.loads(body)))

    assert connectors.deliver(db, sender=sender) == 0  # older notifications are not sent
    post(admin, f"/connectors/{connector['connector_id']}/test", status=200)
    assert connectors.deliver(db, sender=sender) == 1
    from app.audit.log import append_audit
    from app.contracts import AuditEventType

    incident = top_incident(world["soc_analyst"])
    from sqlalchemy.orm import Session

    with Session(db) as session, session.begin():
        append_audit(session, utcnow(), AuditEventType.NOTIFICATION_SENT,
                     {"reason": "awaiting_decision", "recipient": "soc-analyst"},
                     incident_id=incident)  # fmt: skip

    def broken(url, body):
        raise OSError("refused at https://chat.example.org/hook/very-secret")

    assert connectors.deliver(db, sender=broken) == 0
    state = get(admin, "/connectors")["items"][0]
    assert state["last_error"] and "very-secret" not in state["last_error"]
    assert connectors.deliver(db, sender=sender) == 0  # waits before it tries again
    later = lambda: utcnow() + timedelta(minutes=5)  # noqa: E731
    assert connectors.deliver(db, later, sender) == 1
    assert connectors.deliver(db, later, sender) == 0
    assert set(sent[-1][1]) == {"text"} and incident in sent[-1][1]["text"]
    assert "soc-analyst" not in json.dumps(sent[-1][1])


# ---- posture ---------------------------------------------------------------------------------


def test_setup_advice_and_compliance_come_from_the_database(world, admin, server):
    steps = {s["key"]: s["done"] for s in get(admin, "/setup")["steps"]}
    assert steps["accounts"] and steps["assets"] and steps["logs"]
    assert not steps["model"] and not steps["push"]  # the stub is not a model
    advice = get(world["soc_analyst"], "/advice")["items"]
    assert "missing-web-access" in {a["key"] for a in advice}
    controls = {c["key"]: c["state"] for c in get(admin, "/compliance")["controls"]}
    assert controls["audit"] == "ok" and controls["backup"] == "unknown"
    assert controls["mfa"] == "attention" and controls["access-review"] == "attention"
    assert world["soc_analyst"].get("/compliance").status_code == 403


def test_the_administrator_sees_no_host_names_of_incidents_in_the_advice(world, admin):
    def detail(browser):
        found = [a for a in get(browser, "/advice")["items"] if a["key"] == "unregistered-hosts"]
        return found[0]["detail"]

    host = get(world["soc_analyst"], "/events/facets", q="suspicious:yes")["fields"]["host"][0]
    assert host["value"] in detail(world["soc_analyst"])
    assert host["value"] not in detail(admin)


def test_an_access_review_is_recorded_and_changes_no_account(world, admin, db):
    body = {"username": "soc-analyst", "outcome": "keep"}
    assert world["auditor"].post("/access-review", json=body).status_code == 403
    before = get(admin, "/users")
    items = {a["username"]: a for a in post(admin, "/access-review", body)["items"]}
    assert items["soc-analyst"]["attention"] == []
    assert items["auditor"]["attention"] == ["Never reviewed"]
    wrong = body | {"outcome": "change"}
    assert admin.post("/access-review", json=wrong).status_code == 422
    assert get(admin, "/users") == before
    assert audit(db, "access.reviewed")[0].details["username"] == "soc-analyst"


def test_file_changes_are_what_wazuh_reported(people, send):
    finding = {
        "timestamp": "2026-11-02T10:00:00.000+0000", "agent": {"name": "web-01"},
        "rule": {"id": "550", "level": 7, "description": "Integrity checksum changed.",
                 "groups": ["ossec", "syscheck"]},
        "syscheck": {"path": "/etc/passwd", "event": "modified", "uname_after": "root",
                     "sha256_after": "a" * 64},
    }  # fmt: skip
    send("wazuh-alerts", "fim.json", (json.dumps(finding) + "\n").encode())
    page = get(people["soc_analyst"], "/file-changes", q="passwd")
    assert page["by_change"] == {"modified": 1}
    assert (page["items"][0]["path"], page["items"][0]["changed_by"]) == ("/etc/passwd", "root")
    assert get(people["soc_analyst"], "/file-changes", q="shadow")["items"] == []


# ---- copilot ---------------------------------------------------------------------------------


class Model:
    """Answers with what the test wants. `heard` is what the model was sent."""

    model_id = "test-model"

    def __init__(self, answer):
        self.answer, self.heard = answer, None

    def generate(self, messages, evidence):
        from app.analysis.backends import Generation

        self.heard = messages
        text = self.answer(evidence) if callable(self.answer) else self.answer
        return Generation(text)


def said(text, basis="evidence", cite=True):
    def answer(evidence):
        ids = [evidence.events[0].event_id] if cite is True else cite
        statement = {"text": text, "basis": basis, "cited_event_ids": ids}
        return json.dumps({"statements": [statement]})

    return answer


@pytest.fixture
def ask(analyst, run_worker, monkeypatch):
    monkeypatch.setenv("ICD_ANALYSIS_BACKEND", "openai_http")

    def run(model, question=f"What did {ATTACKER} do?"):
        monkeypatch.setattr(copilot, "generator_from_env", lambda: model)
        incident = get(analyst, "/incidents", q=ATTACKER)["items"][0]["incident"]["incident_id"]
        post(analyst, f"/incidents/{incident}/copilot", {"question": question}, 202)
        run_worker()
        return get(analyst, f"/incidents/{incident}/copilot")["items"][-1]

    return run


def test_without_a_model_nobody_can_ask(analyst):
    incident = top_incident(analyst)
    assert get(analyst, f"/incidents/{incident}/copilot")["available"] is False
    body = {"question": "What happened?"}
    assert analyst.post(f"/incidents/{incident}/copilot", json=body).status_code == 409


def test_a_supported_answer_is_shown_with_real_names_and_the_model_saw_none(ask):
    model = Model(lambda e: said(f"{e.events[0].src_ip or 'Someone'} failed to sign in.")(e))
    turn = ask(model)
    assert turn["status"] == "answered", turn
    assert ATTACKER not in json.dumps(model.heard)
    assert turn["statements"][0]["cited_event_ids"]


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        ("not json", "form"),
        (said("Something", cite=[]), "cites no event"),
        (said("Something", cite=["evt-invented"]), "not in the evidence"),
        (said("host-99 was used."), "not in the evidence"),
        (said("Traffic went to 198.51.100.200."), "not in the evidence"),
        (said("The risk score is 90."), "risk"),
        (said("This is T1110."), "ATT&CK"),
        (said("The host was isolated."), "action"),
        (said("I have blocked the address."), "action"),
    ],
)
def test_an_answer_that_fails_a_check_is_not_shown(ask, answer, why):
    turn = ask(Model(answer))
    assert turn["status"] == "refused" and turn["statements"] == []
    assert why in turn["problem"]


def test_the_thinking_of_a_model_is_left_out_and_its_answer_is_read(ask):
    turn = ask(Model(lambda e: "<think>Is {it} so?</think>\n```json\n" + said("Yes.")(e) + "\n```"))
    assert turn["status"] == "answered", turn
    assert [s["text"] for s in turn["statements"]] == ["Yes."]


def test_a_model_server_gets_the_form_of_the_copilot_and_not_of_the_analysis(ask, monkeypatch):
    from app.analysis.backends import Generation, OpenAIHttpGenerator

    sent = []
    server = OpenAIHttpGenerator("http://model.test/v1", "m", json_schema=True)

    def generate(messages, evidence):
        sent.append(server.body(messages)["response_format"]["json_schema"]["schema"])
        return Generation(said("Yes.")(evidence))

    monkeypatch.setattr(server, "generate", generate)
    assert ask(server)["status"] == "answered"
    assert sent[0]["required"] == ["statements"]


def test_a_model_that_does_not_answer_is_reported(ask):
    from app.analysis.backends import BackendError

    def broken(_):
        raise BackendError("no connection")

    turn = ask(Model(broken))
    assert turn["status"] == "failed" and "no connection" in turn["problem"]
