# Acceptance run: from log lines to a checked report

29 December 2026, on a new installation (all volumes removed before the start). One attack on a web server, in two synthetic log files from [fixtures/logs](../../fixtures/logs/README.md).

```bash
docker compose down --volumes
docker compose up -d --build --wait
python tools/acceptance/run_acceptance.py --out acceptance.md
```

The script uses only the public address, with one signed-in person per role. Exit code 0, in 34 seconds.

Run on 2026-12-29 05:31 UTC against http://localhost:8080 with `python tools/acceptance/run_acceptance.py`.

| Step | What | Result | Seen |
| --- | --- | --- | --- |
| 1 | Start the platform | PASS | 5 services are up; a call without a login gets 401 |
| 2 | Authenticate | PASS | analyst, manager, risk owner and auditor signed in and changed the first password |
| 3 | Submit log files | PASS | a web log and a sign-in log of the new server web-2687f3, a registered tier 1 asset |
| 4 | Ingestion and normalisation | PASS | 37 lines read, 36 events stored, 1 damaged line quarantined with its reason; the same lines sent again stored nothing |
| 5 | Detection | PASS | 10 alerts by rule: account-created, auth-brute-force, auth-password-spraying, auth-success-after-failures, linux-sudo-sensitive, privileged-group-change, web-path-traversal, web-scan, web-secret-file-read, web-sql-injection |
| 6 | Correlation | PASS | 6 alerts and 19 events joined; every link names its key |
| 7 | Incident creation | PASS | inc-a3856458ee8c2ad4, type Abuse Elevation Control Mechanism, state awaiting_human_decision |
| 8 | Open it in the dashboard | PASS | the page and its files are served; a search for the server finds the incident |
| 9 | Evidence and timeline | PASS | timeline in order; original line auth.log:12 shown; web incident linked |
| 10 | AI investigation | PASS | model ai1-stub-v1 (the built-in stand-in: NO real model was used), prompt ai1-prompt-v3; 16 cited events, all in the incident |
| 11 | Safe escalation when the AI is down | PASS | with the model down: detected, scored 96, analysis failed after 3 attempts, escalated, a person could decide |
| 12 | Risk and asset | PASS | high 96/100 by risk-v0.2; asset tier 1 counted |
| 13 | Response recommendation | PASS | S2 (Isolate the host and block the source IP), dry run only; the policy asks for a person |
| 14 | Human approval | PASS | auditor refused (403), no reason refused (422), approved, second time refused (409) |
| 15 | Recorded outcome | PASS | S2 simulated_succeeded, decided by accept-analyst |
| 16 | Close the case | PASS | owned, noted, closed as a true positive; closing without a verdict refused |
| 17 | Audit trail and report | PASS | report confirmed by the auditor; 45 audit records, chain intact |

The number of audit records depends on what was done before on the same installation.

## What it does not show

- **No real model ran.** The built-in stand-in writes fixed sentences with real citations. Step 10 proves the path and the checks, not the quality of an analysis.
- The actions are simulated.
- The build was made with a small change for the test computer: its certificate was added, and `ssh` was left out of the API image because the package server was not reachable. `ssh` is only needed by the `hpc_batch` backend.
- It ran on Linux with 4 cores and 15 GB of memory, not on Windows with Docker Desktop.

## In the browser

A second script opened every page with all five roles in Chromium, in both the desktop size and at 390 and 768 pixels: read the alert, take the case, add a note, approve, close with a verdict, create and download the report, and let the auditor check the file ("Genuine.") and the chain ("Intact."). No page error, no sideways scrolling. It is not part of CI.
