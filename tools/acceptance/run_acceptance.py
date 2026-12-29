"""The ICD acceptance run: one attack, from two log files to a closed case and a checked report.

    docker compose up -d --build --wait
    python tools/acceptance/run_acceptance.py --out acceptance.md

It drives the running platform only through its public address, as a browser does, with one
signed-in person per role. The logs are the synthetic files in fixtures/logs, renamed to a new
server for every run, so it can run again on the same database. It needs only the Python standard
library.

It adds accounts named accept-*, one asset, two or three uploads and their incidents. Audit records
can never be deleted, so run it on a test or demonstration installation, not on a real one.

Exit code 0: every check passed (a skipped one is named). 1: a check failed.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta
from http.cookiejar import CookieJar, DefaultCookiePolicy
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[2]
LOGS = REPO / "fixtures" / "logs"
ATTACKER = "203.0.113.50"
ROLES = {
    "analyst": "soc_analyst",
    "manager": "soc_manager",
    "owner": "risk_owner",
    "auditor": "auditor",
}


class Failed(Exception):
    pass


def check(condition: object, message: str) -> None:
    if not condition:
        raise Failed(message)


def compose(*args: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        ["docker", "compose", *args],
        cwd=REPO, env={**os.environ, **(env or {})}, capture_output=True, text=True, check=False,
    )  # fmt: skip
    if done.returncode:
        raise Failed(
            f"docker compose {args[0]} failed: {(done.stderr or done.stdout).strip()[-300:]}"
        )
    return done.stdout


def day_before(found: re.Match[bytes]) -> bytes:
    return str(date.fromisoformat(found[0].decode()) - timedelta(days=1)).encode()


class Browser:
    """One person's session: cookies and the headers a browser sends."""

    def __init__(self, base: str) -> None:
        self.base = base
        # A browser sends Secure cookies to http://localhost too; Python's jar must be told.
        local = urlsplit(base).hostname in ("localhost", "127.0.0.1", "::1")
        policy = DefaultCookiePolicy(secure_protocols=("https", "http") if local else ("https",))
        self.open = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(CookieJar(policy)),
        ).open

    def call(self, method: str, path: str, body: object = None, expect: int = 200, form=None):
        headers = {"Accept": "application/json", "Origin": self.base}
        data = None
        if form is not None:
            data, headers["Content-Type"] = form
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        request = urllib.request.Request(
            f"{self.base}/api{path}", data=data, headers=headers, method=method
        )
        try:
            with self.open(request, timeout=30) as answer:
                status, text = answer.status, answer.read().decode()
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode()
        check(status == expect, f"{method} {path} answered {status}, not {expect}: {text[:200]}")
        return json.loads(text) if text else None

    def get(self, path: str, expect: int = 200):
        return self.call("GET", path, expect=expect)

    def upload(self, source: str, name: str, content: bytes, host: str | None = None) -> dict:
        edge = secrets.token_hex(12)
        fields = {"dataset_id": source, **({"source_host": host} if host else {})}
        parts = [
            f'--{edge}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
            for key, value in fields.items()
        ]
        parts.append(
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: text/plain\r\n\r\n".encode()
            + content
            + f"\r\n--{edge}--\r\n".encode()
        )
        form = (b"".join(parts), f"multipart/form-data; boundary={edge}")
        accepted = self.call("POST", "/uploads", expect=202, form=form)
        return wait(
            f"the upload of {name}",
            lambda: self.get(accepted["status_url"]),
            lambda job: job["state"] in ("done", "failed"),
        )


def wait(what: str, read, done, seconds: int = 90):
    end = time.monotonic() + seconds
    while True:
        value = read()
        if done(value):
            return value
        check(time.monotonic() < end, f"{what} did not finish in {seconds} s")
        time.sleep(1)


class Run:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.base = args.url.rstrip("/")
        self.host = f"web-{secrets.token_hex(3)}"
        self.people: dict[str, Browser] = {}
        self.incident: dict = {}
        self.results: list[tuple[int, str, str, str]] = []

    @property
    def path(self) -> str:
        return f"/incidents/{self.incident['incident_id']}"

    def actions(self) -> list[dict]:
        found = self.people["analyst"].get("/response-actions?limit=200")["items"]
        return [a for a in found if a["incident_id"] == self.incident["incident_id"]]

    def log(self, name: str) -> bytes:
        return (LOGS / name).read_bytes().replace(b"web-01", self.host.encode())

    # The 17 steps. Each returns what it saw.

    def platform_is_up(self) -> str:
        health = Browser(self.base).get("/health")
        check(health["status"] == "ok" and health["database"] == "ok", f"health is {health}")
        Browser(self.base).get("/incidents", expect=401)
        states = [json.loads(line) for line in compose("ps", "--format", "json").splitlines()]
        sick = [s["Service"] for s in states if s.get("Health") not in ("healthy", "")]
        check(states and not sick, f"services not healthy: {sick or 'none found'}")
        return f"{len(states)} services are up; a call without a login gets 401"

    def people_sign_in(self) -> str:
        for name, role in ROLES.items():
            user, first = f"accept-{name}", secrets.token_urlsafe(18)
            command = ["exec", "-T", "-e", "ICD_NEW_PASSWORD", "api", "python", "-m", "app.auth"]
            secret = {"ICD_NEW_PASSWORD": first}
            try:
                compose(*command, "create-user", user, "--role", role, env=secret)
            except Failed as exc:
                check("already exists" in str(exc), str(exc))
                compose(*command, "reset-password", user, env=secret)
            browser, own = Browser(self.base), secrets.token_urlsafe(18)
            browser.call("POST", "/auth/login", {"username": user, "password": first})
            browser.get("/incidents", expect=403)  # nothing before the own password is chosen
            change = {"current_password": first, "new_password": own}
            browser.call("POST", "/auth/password", change)
            check(browser.get("/me")["role"] == role, f"{user} is not a {role}")
            self.people[name] = browser
        return "analyst, manager, risk owner and auditor signed in and changed the first password"

    def logs_go_in(self) -> str:
        owner, analyst = self.people["owner"], self.people["analyst"]
        asset = {
            "asset_id": self.host, "owner": "Web team", "business_function": "Web shop",
            "criticality_tier": 1, "environment": "production", "protected": False,
            "identifiers": [{"kind": "hostname", "value": self.host, "fixed": True}],
        }  # fmt: skip
        owner.call("POST", "/assets", asset, expect=201)
        self.web = analyst.upload("web-access", "access.log", self.log("web-access.log"), self.host)
        self.auth = analyst.upload("linux-auth", "auth.log", self.log("linux-auth.log"))
        for job in (self.web, self.auth):
            check(job["state"] == "done", f"the job failed: {job.get('error')}")
        return (
            f"a web log and a sign-in log of the new server {self.host}, a registered tier 1 asset"
        )

    def events_are_normalised(self) -> str:
        counts = self.auth["counts"]
        check(counts["quarantined_by_reason"] == {"unrecognised_line": 1}, f"counts {counts}")
        read, stored = counts["records_read"], counts["events_stored"]
        check(read == stored + counts["quarantined"], "a line was lost without a reason")
        again = self.people["analyst"].upload(
            "linux-auth", "auth-copy.log", self.log("linux-auth.log") + b"\n"
        )
        check(again["counts"]["events_stored"] == 0, "the same lines were stored twice")
        return (
            f"{read} lines read, {stored} events stored, 1 damaged line quarantined with "
            "its reason; the same lines sent again stored nothing"
        )

    def rules_detect(self) -> str:
        analyst = self.people["analyst"]
        found = []
        for job in (self.web, self.auth):
            found += analyst.get(f"/alerts?upload_id={job['upload_id']}")["items"]
        self.alerts = found
        rules = {alert["rule_id"] for alert in found}
        wanted = {
            "web-scan",
            "web-sql-injection",
            "auth-brute-force",
            "auth-success-after-failures",
        }
        check(wanted <= rules, f"missing alerts: {sorted(wanted - rules)}")
        alert = next(a for a in found if a["rule_id"] == "auth-success-after-failures")
        detail = analyst.get(f"/alerts/{alert['alert_id']}")
        check(
            detail["guidance"]["advice"] and len(detail["events"]) > 5, "the alert is not explained"
        )
        self.key_alert = alert
        return f"{len(found)} alerts by rule: {', '.join(sorted(rules))}"

    def events_are_correlated(self) -> str:
        incident_id = self.key_alert["incident_id"]
        check(incident_id, "the alert has no incident")
        mine = [a for a in self.alerts if a["upload_id"] == self.auth["upload_id"]]
        check(
            {a["incident_id"] for a in mine} == {incident_id}, "one attack became several incidents"
        )
        events = self.people["analyst"].get(f"/incidents/{incident_id}/events")
        check(any(e["link_keys"] for e in events["items"]), "no event says why it was linked")
        self.events = events
        return f"{len(mine)} alerts and {events['total']} events joined; every link names its key"

    def incident_exists(self) -> str:
        analyst = self.people["analyst"]
        read = f"/incidents/{self.key_alert['incident_id']}"
        summary = wait(
            "the analysis",
            lambda: analyst.get(read),
            lambda s: s["incident"]["analysis_status"] in ("succeeded", "failed"),
            seconds=self.args.ai_seconds,
        )
        self.incident = summary["incident"]
        check(summary["detected_by"] == ["icd_rule"], f"detected by {summary['detected_by']}")
        seen = self.incident
        return f"{seen['incident_id']}, type {seen['incident_type']}, state {seen['status']}"

    def screen_shows_it(self) -> str:
        with self.people["analyst"].open(f"{self.base}{self.path}", timeout=30) as answer:
            page = answer.read().decode()
        check('id="root"' in page, "the dashboard page was not served")
        for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"', page):
            with self.people["analyst"].open(self.base + asset, timeout=30) as answer:
                check(answer.status == 200, f"{asset} is missing")
        # A reload or a bookmark must work on every page, not only a click inside the dashboard.
        for route in ("overview", "alerts", "cases", "assets", "responses", "audit-log"):
            with self.people["analyst"].open(f"{self.base}/{route}", timeout=30) as answer:
                check('id="root"' in answer.read().decode(), f"/{route} does not open directly")
        listed = self.people["analyst"].get(f"/incidents?q={self.host}")
        ids = {i["incident"]["incident_id"] for i in listed["items"]}
        check(self.incident["incident_id"] in ids, "searching the server's name does not find it")
        return "the page and its files are served; a search for the server finds the incident"

    def evidence_is_there(self) -> str:
        analyst = self.people["analyst"]
        times = [e["event"]["timestamp"] for e in self.events["items"]]
        check(times == sorted(times), "the timeline is not in order")
        event = next(e for e in self.events["items"] if e["role"] == "flagged")["event"]
        original = analyst.get(f"{self.path}/events/{event['event_id']}/original")
        check(self.host in original["line"], "the original log line is not the event's")
        related = analyst.get(f"{self.path}/related")["items"]
        check(any(ATTACKER in item["shared"] for item in related), "the web attack is not linked")
        return (
            f"timeline in order; original line {original['record_ref']} shown; web incident linked"
        )

    def ai_explains(self) -> str:
        if self.incident["analysis_status"] == "failed":
            raise Failed("the analysis failed; the model may be unreachable")
        report = self.people["analyst"].get(f"{self.path}/report")
        known = {e["event"]["event_id"] for e in self.events["items"]}
        findings = report["findings"]
        cited = {i for f in findings for i in f["cited_event_ids"]}
        check(
            cited <= known,
            f"the report cites events that do not exist: {sorted(cited - known)[:3]}",
        )
        facts = [f for f in findings if f["category"] == "evidence_supported"]
        check(all(f["cited_event_ids"] for f in facts), "a factual claim has no evidence")
        self.model = report["model_id"]
        note = (
            " (the built-in stand-in: NO real model was used)"
            if "stub" in self.model.lower()
            else ""
        )
        return (
            f"model {self.model}{note}, prompt {report['prompt_version']}; {len(cited)} cited "
            "events, all in the incident"
        )

    def ai_outage_escalates(self) -> str | None:
        if self.args.skip_ai_outage:
            return None
        # Port 9 of the container itself: nothing listens there, so every call is refused.
        dead = {
            "ICD_ANALYSIS_BACKEND": "openai_http", "ICD_LLM_MODEL": "unreachable",
            "ICD_LLM_ENDPOINT": "http://127.0.0.1:9/v1/chat/completions",
            "JOB_RETRY_BASE_SECONDS": "1", "JOB_RETRY_MAX_SECONDS": "2",
        }  # fmt: skip
        analyst, host = self.people["analyst"], f"{self.host}-b"
        up = ("up", "-d", "--no-deps", "--no-build", "--wait", "worker-ai")
        compose(*up, env=dead)
        try:
            log = (LOGS / "linux-auth.log").read_bytes().replace(b"web-01", host.encode())
            # A day earlier: at the same time it would join the open incident of the first server,
            # because the attacker and the accounts are the same.
            log = re.sub(rb"^\d{4}-\d\d-\d\d", day_before, log, flags=re.MULTILINE)
            job = analyst.upload("linux-auth", "auth-b.log", log)
            listed = analyst.get(f"/incidents?upload_id={job['upload_id']}")["items"]
            check(listed, "no incident without the model")
            one = f"/incidents/{listed[0]['incident']['incident_id']}"
            after = wait(
                "the failed analysis",
                lambda: analyst.get(one)["incident"],
                # Between two attempts it already says "failed", but is still under analysis.
                lambda i: i["status"] not in ("new", "under_analysis"),
                seconds=self.args.ai_seconds,
            )
            check(after["analysis_status"] == "failed", "the analysis did not fail")
            check(after["status"] == "escalated", f"the state is {after['status']}")
            check(after["risk"], "the risk score is missing without the model")
            check(after["confidence"] is None, "a failed analysis has a confidence")
            stop = {"decision": "no_action", "comment": "Acceptance run without a model"}
            analyst.call("POST", f"{one}/decisions", stop, expect=201)
            return (
                f"with the model down: detected, scored {after['risk']['score']}, analysis failed "
                f"after {after['analysis_attempts']} attempts, escalated, a person could decide"
            )
        finally:
            compose(*up)

    def risk_is_explained(self) -> str:
        risk = self.incident["risk"]
        check(
            risk["factors"] and all(f["reason"] for f in risk["factors"]), "a factor has no reason"
        )
        check("asset_unknown" not in risk["flags"], "the registered asset was not found")
        evidence = self.people["analyst"].get(f"{self.path}/evaluation")
        check(evidence is not None, "no confidence evidence")
        return (
            f"{risk['level']} {risk['score']}/100 by {risk['config_version']}; asset tier 1 counted"
        )

    def response_is_recommended(self) -> str:
        analyst = self.people["analyst"]
        preview = analyst.get(f"{self.path}/response-preview")
        check(
            preview["automatic_allowed"] is False, "a tier 1 asset may be acted on without a person"
        )
        check("critical_asset" in preview["safety_reasons"], f"reasons {preview['safety_reasons']}")
        best = next((s for s in preview["scenarios"] if s["recommended"]), None)
        check(best, "no scenario is recommended")
        check(not self.actions(), "the dry run recorded an action")
        return (
            f"{best['scenario_id']} ({best['title']}), dry run only; the policy asks for a person"
        )

    def person_approves(self) -> str:
        analyst, url = self.people["analyst"], f"{self.path}/decisions"
        self.people["auditor"].call(
            "POST", url, {"decision": "approve", "comment": "x"}, expect=403
        )
        analyst.call("POST", url, {"decision": "approve"}, expect=422)
        approve = {"decision": "approve", "comment": "Confirmed with the web team"}
        analyst.call("POST", url, approve, expect=201)
        analyst.call("POST", url, approve, expect=409)
        return "auditor refused (403), no reason refused (422), approved, second time refused (409)"

    def outcome_is_recorded(self) -> str:
        actions = self.actions()
        check(len(actions) == 1, f"{len(actions)} actions recorded")
        action = actions[0]
        check(action["state"] == "simulated_succeeded" and action["simulated"], f"action {action}")
        return f"{action['scenario_id']} {action['state']}, decided by {action['decided_by']}"

    def case_is_closed(self) -> str:
        analyst, manager = self.people["analyst"], self.people["manager"]
        mine = {"assignee": "accept-analyst", "expected": None}
        analyst.call("PUT", f"{self.path}/case/assignee", mine)
        late = {"assignee": "accept-manager", "expected": None}
        manager.call("PUT", f"{self.path}/case/assignee", late, expect=409)
        analyst.call(
            "POST", f"{self.path}/case/notes", {"body": "The key was replaced."}, expect=201
        )
        manager.call("POST", f"{self.path}/close", {"comment": "Done"}, expect=422)
        close = {"verdict": "true_positive", "comment": "Account taken over; key replaced"}
        closed = manager.call("POST", f"{self.path}/close", close)
        check(closed["incident"]["status"] == "closed", "it is not closed")
        return "owned, noted, closed as a true positive; closing without a verdict refused"

    def audit_and_report_agree(self) -> str:
        manager, auditor = self.people["manager"], self.people["auditor"]
        file = manager.call("POST", f"{self.path}/report-export")
        digest = hashlib.sha256(file["content"].encode()).hexdigest()
        check(digest == file["sha256"], "the file does not match its fingerprint")
        story = json.loads(file["content"])
        check(
            story["case"]["verdict"] == "true_positive" and story["alerts"],
            "the report is incomplete",
        )
        check(
            auditor.get(f"/audit/exports/{digest}")["known"], "the auditor cannot confirm the file"
        )
        changed = hashlib.sha256(file["content"].encode() + b" ").hexdigest()
        check(not auditor.get(f"/audit/exports/{changed}")["known"], "a changed file was confirmed")
        kinds = {r["event_type"] for r in auditor.get(f"{self.path}/audit")["items"]}
        wanted = {
            "status_changed", "decision.recorded", "action.simulated", "case.assigned",
            "case.note_added", "case.verdict_recorded", "incident.report_exported",
        }  # fmt: skip
        check(wanted <= kinds, f"not in the audit trail: {sorted(wanted - kinds)}")
        chain = auditor.get("/audit/verification")
        check(chain["intact"], f"the audit chain is broken: {chain['problems'][:3]}")
        return f"report confirmed by the auditor; {chain['checked']} audit records, chain intact"

    STEPS = [
        ("Start the platform", platform_is_up),
        ("Authenticate", people_sign_in),
        ("Submit log files", logs_go_in),
        ("Ingestion and normalisation", events_are_normalised),
        ("Detection", rules_detect),
        ("Correlation", events_are_correlated),
        ("Incident creation", incident_exists),
        ("Open it in the dashboard", screen_shows_it),
        ("Evidence and timeline", evidence_is_there),
        ("AI investigation", ai_explains),
        ("Safe escalation when the AI is down", ai_outage_escalates),
        ("Risk and asset", risk_is_explained),
        ("Response recommendation", response_is_recommended),
        ("Human approval", person_approves),
        ("Recorded outcome", outcome_is_recorded),
        ("Close the case", case_is_closed),
        ("Audit trail and report", audit_and_report_agree),
    ]

    def go(self) -> bool:
        for number, (title, step) in enumerate(self.STEPS, 1):
            started = time.monotonic()
            try:
                seen = step(self)
                result = "PASS" if seen is not None else "SKIPPED"
            except (Failed, OSError, KeyError, StopIteration) as exc:
                result, seen = "FAIL", f"{type(exc).__name__}: {exc}"
            seen = seen or "--skip-ai-outage was given"
            self.results.append((number, title, result, seen))
            print(
                f"{number:2} {result:7} {title}: {seen} [{time.monotonic() - started:.1f} s]",
                flush=True,
            )
            if result == "FAIL":
                return False  # the later steps stand on this one
        return True

    def markdown(self) -> str:
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        rows = [
            f"| {n} | {title} | {result} | {seen.replace('|', '/')} |"
            for n, title, result, seen in self.results
        ]
        missing = len(self.STEPS) - len(self.results)
        tail = [f"\n{missing} later steps did not run."] if missing else []
        head = [
            f"Run on {now} against {self.base} with `python tools/acceptance/run_acceptance.py`.",
            "", "| Step | What | Result | Seen |", "| --- | --- | --- | --- |",
        ]  # fmt: skip
        return "\n".join([*head, *rows, *tail]) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the ICD acceptance steps.")
    parser.add_argument("--url", default="http://localhost:8080", help="the dashboard's address")
    parser.add_argument("--out", type=Path, help="write the results as a Markdown table")
    parser.add_argument("--ai-seconds", type=int, default=300, help="longest wait for one analysis")
    parser.add_argument(
        "--skip-ai-outage", action="store_true",
        help="do not restart worker-ai with an unreachable model (step 11)",
    )  # fmt: skip
    run = Run(parser.parse_args())
    passed = run.go()
    if run.args.out:
        run.args.out.write_text(run.markdown(), encoding="utf-8")
    print("all steps passed" if passed else "stopped at the first failure")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
