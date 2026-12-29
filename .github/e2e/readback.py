"""Read the results back through ICD's public API and print them (test run only).

--fixture uploads fixtures/correlation/events.json first and approves the incident whose
response window opens.
"""

import json
import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "acceptance"))
from run_acceptance import Browser, Failed, compose  # noqa: E402

BASE = "http://localhost:8080"


def person(name: str, role: str) -> Browser:
    first, own = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
    compose(
        "exec", "-T", "-e", "ICD_NEW_PASSWORD", "api", "python", "-m", "app.auth",
        "create-user", name, "--role", role, env={"ICD_NEW_PASSWORD": first},
    )  # fmt: skip
    browser = Browser(BASE)
    browser.call("POST", "/auth/login", {"username": name, "password": first})
    browser.call("POST", "/auth/password", {"current_password": first, "new_password": own})
    return browser


def show(title: str, read) -> object:
    print(f"\n== {title}", flush=True)
    try:
        value = read()
    except Failed as exc:
        print(f"NOT AVAILABLE: {exc}")
        return None
    print(json.dumps(value, indent=1, ensure_ascii=False), flush=True)
    return value


def fixture_run(analyst: Browser) -> None:
    content = (ROOT / "fixtures" / "correlation" / "events.json").read_bytes()
    job = analyst.upload("fixture", "events.json", content)
    print("upload:", job["state"], json.dumps(job["counts"]))
    approved, end = False, time.monotonic() + 240
    while time.monotonic() < end:
        items = [i["incident"] for i in analyst.get("/incidents")["items"]]
        for one in items:
            path = f"/incidents/{one['incident_id']}"
            try:
                analyst.get(f"/response-windows/{one['incident_id']}")
            except Failed:
                continue
            if not approved:
                body = {"decision": "approve", "comment": "End-to-end run on GitHub"}
                analyst.call("POST", f"{path}/decisions", body, expect=201)
                approved = True
                print("response window opened and approved:", one["incident_id"])
        if items and all(i["analysis_status"] in ("succeeded", "failed") for i in items):
            break
        time.sleep(1)
    print("a response window opened:", approved)


def main() -> None:
    analyst, auditor = person("e2e-analyst", "soc_analyst"), person("e2e-auditor", "auditor")
    if "--fixture" in sys.argv:
        fixture_run(analyst)
        time.sleep(3)

    alerts = analyst.get("/alerts?limit=100")
    print("\n== alerts:", alerts.get("total", len(alerts["items"])))
    for a in alerts["items"]:
        print(f"{a['severity']:8} | {a['title']} | {a['rule_id']} | {a['incident_id']}")

    incidents = [i["incident"] for i in analyst.get("/incidents")["items"]]
    print("\n== incidents:", len(incidents))
    for i in incidents:
        risk = i["risk"] or {}
        print(
            f"{i['incident_id']} | {i['incident_type']} | {i['status']} | risk {risk.get('level')} "
            f"{risk.get('score')} | confidence {i['confidence']} | analysis {i['analysis_status']}"
        )

    actions = analyst.get("/response-actions?limit=200")["items"]
    decided = {a["incident_id"] for a in actions if a.get("decided_by")}
    order = sorted(
        incidents,
        key=lambda i: (
            i["incident_id"] in decided,
            i["analysis_status"] == "succeeded",
            (i["risk"] or {}).get("score") or 0,
        ),
        reverse=True,
    )
    if order:
        main_id = order[0]["incident_id"]
        path = f"/incidents/{main_id}"
        print("\nMAIN INCIDENT", main_id)
        print("\n== risk score\n" + json.dumps(order[0]["risk"], indent=1))
        show("AI report", lambda: analyst.get(f"{path}/report"))
        show("AI report evaluation", lambda: analyst.get(f"{path}/evaluation"))
        show("response decision", lambda: analyst.get(f"{path}/decision"))
        show("case", lambda: analyst.get(f"{path}/case"))
        print("\n== audit trail of the incident")
        for r in auditor.get(f"{path}/audit")["items"]:
            print(json.dumps(r, ensure_ascii=False)[:300])
    show("audit verification", lambda: auditor.get("/audit/verification"))


if __name__ == "__main__":
    main()
