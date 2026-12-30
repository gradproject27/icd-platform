"""incidents.read_raw guards every place where the text of a log can come out, not one route.

The logs hold a marker in their raw text only. Every GET route is called as every role, also with
include_raw, so a new route or field that shows the marker fails here without being named."""

import json

import pytest

from app.auth.permissions import ROUTES, Permission

MARKER = "rawmarker7391"
LINUX = f"""2026-12-28T09:00:00+00:00 web-01 sudo: deploy : TTY=pts/0 ; PWD=/ ; USER=root ; COMMAND=/usr/bin/cat /etc/shadow {MARKER}
2026-12-28T09:01:00+00:00 web-01 sudo: deploy : TTY=pts/0 ; PWD=/ ; USER=root ; COMMAND=/usr/bin/id {MARKER}
this is not a syslog line {MARKER}
"{MARKER}" 2026-12-28T09:01:00 web-01 sshd[1]: x
2026-99-99T{MARKER} web-01 sshd[1]: x
"""  # noqa: E501
WAZUH = json.dumps(
    {
        "timestamp": "2026-12-28T09:02:00.000+0000",
        "rule": {"id": "5712", "level": 10, "description": "sshd brute force", "groups": []},
        "agent": {"name": "web-01"},
        "data": {"srcip": "203.0.113.50"},
        "full_log": f"sshd: {MARKER}",
        "location": f"/var/log/{MARKER}",
    }
)
WEB = f'203.0.113.50 - - [28/Dec/2026:09:03:00 +0000] "GET /?id=1+UNION+SELECT+{MARKER} HTTP/1.1" 200 5 "-" "{MARKER}"\n'  # noqa: E501


@pytest.fixture
def places(people, send):
    """Every value that a path can need, taken from the stored data."""
    uploads = [
        send("linux-auth", "auth.log", LINUX.encode())[0],
        send("wazuh-alerts", "alerts.json", WAZUH.encode())[0],
        send("web-access", "access.log", WEB.encode(), host="web-01")[0],
    ]
    analyst = people["soc_analyst"]
    alerts = analyst.get("/alerts").json()["items"]
    incidents = [i["incident"] for i in analyst.get("/incidents").json()["items"]]
    assert len({a["upload_id"] for a in alerts}) == 3 == len(incidents)
    jobs = [analyst.get(f"/uploads/{u}").json()["job_id"] for u in uploads]
    paths = {}
    for (method, route), permission in ROUTES.items():
        if method != "GET":
            continue
        urls = []
        for number, incident in enumerate(incidents):
            values = {
                "incident_id": incident["incident_id"],
                "event_id": incident["events"][0]["event_id"],
                "upload_id": uploads[number],
                "job_id": jobs[number],
                "asset_id": "a",
                "sha256": "0" * 64,
                "playbook_id": "a",
                "regulation_id": 1,
                "round_id": 1,
            }
            urls += [
                route.format(**values, alert_id=a["alert_id"])
                for a in (alerts if "{alert_id}" in route else alerts[:1])
            ]
        paths[route] = (permission, sorted(set(urls)))
    return paths


def answers(browser, places, **params):
    for route, (_, urls) in places.items():
        for url in urls:
            yield route, browser.get(url, params=params)


@pytest.mark.parametrize("role", ["risk_owner", "system_administrator"])
@pytest.mark.parametrize("params", [{}, {"include_raw": "true"}], ids=["plain", "include_raw"])
def test_no_route_shows_raw_text_to_a_role_that_may_not_read_it(people, places, role, params):
    seen = 0
    for route, answer in answers(people[role], places, **params):
        assert MARKER not in answer.text, route
        seen += answer.status_code == 200
    assert seen > 10  # the routes did answer


def test_without_asking_nobody_gets_raw_text_inside_incidents_and_alerts(people, places):
    shown = {r for r, a in answers(people["soc_analyst"], places) if MARKER in a.text}
    # These routes are nothing but log lines, and need incidents.read_raw themselves.
    assert shown == {
        "/uploads/{upload_id}/events",
        "/incidents/{incident_id}/events/{event_id}/original",
        "/events/search",
    }
    assert all(places[route][0] == Permission.READ_RAW for route in shown)


@pytest.mark.parametrize("role", ["soc_analyst", "soc_manager", "auditor"])
def test_a_reader_who_asks_gets_it(people, places, role):
    shown = {r for r, a in answers(people[role], places, include_raw="true") if MARKER in a.text}
    assert {
        "/alerts/{alert_id}",
        "/incidents/{incident_id}/events",
        "/uploads/{upload_id}/quarantine",
    } < shown


def test_asking_without_the_right_is_refused_and_recorded(people, places):
    auditor = people["auditor"]
    for role, route in [
        ("risk_owner", "/alerts/{alert_id}"),
        ("risk_owner", "/incidents/{incident_id}/events"),
        ("system_administrator", "/uploads/{upload_id}/quarantine"),
    ]:
        url = places[route][1][0]
        assert people[role].get(url).status_code == 200
        refused = people[role].get(url, params={"include_raw": "true"})
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "not_authorized"
        newest = auditor.get("/audit/records", params={"limit": 1}).json()["items"][0]["record"]
        assert (newest["event_type"], newest["result"]) == ("access.refused", "refused")
        assert newest["actor_role"] == role
        assert newest["details"] == {
            "method": "GET", "route": route, "permission": "incidents.read_raw"
        }  # fmt: skip


def test_every_view_of_raw_text_leaves_one_record_and_nothing_else_does(people, places):
    auditor, analyst = people["auditor"], people["soc_analyst"]

    def views():
        page = auditor.get("/audit/records", params={"event_type": "raw_record.viewed"}).json()
        return [item["record"] for item in page["items"]]

    for route in ("/alerts/{alert_id}", "/incidents/{incident_id}/events",
                  "/uploads/{upload_id}/quarantine"):  # fmt: skip
        asked = {"include_raw": "true"}
        url = next(u for u in places[route][1] if MARKER in analyst.get(u, params=asked).text)
        before = len(views())
        analyst.get(url)
        assert len(views()) == before, route
        analyst.get(url, params=asked)
        assert len(views()) == before + 1, route
    # Counted values and file paths, no log text (the test above proves it): nothing to record.
    without_text = {"/events/facets", "/file-changes"}
    assert all(places[route][0] == Permission.READ_RAW for route in without_text)
    for route, (permission, urls) in places.items():
        if permission == Permission.READ_RAW and route not in without_text:
            answer = next(a for a in map(analyst.get, urls) if a.status_code == 200)
            before = len(views())
            assert analyst.get(answer.url.path).status_code == 200
            assert len(views()) == before + 1, route
    assert MARKER not in json.dumps(views())
    assert auditor.get("/audit/verification").json()["intact"] is True
