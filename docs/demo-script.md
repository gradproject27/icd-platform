# Prototype demo script: paths A and B (C5, tracker task 30)

| | |
|---|---|
| **Owner** | C5 (Response and Security) |
| **Status** | v1, 24 Nov 2026 (decision C5-D4). Rehearsal is tracker task 25 (all members) |
| **Backed by** | `backend/tests/response/test_demo_paths_db.py` (Postgres): the same steps, from stored events to the simulated action, pass in CI |
| **Depends on** | C1's analysis job and demo reset (PR #47: registers incidents with the response engine and runs the analysis after correlation; `tools/c1/demo_reset.py`). Until #47 is on `main`, steps 3 to 5 cannot be shown in the browser; the test above shows them. Checked 24 Nov: this branch merged with #47 passes all 1,025 backend tests |

The demo shows the one thing that makes ICD different: a High, confidently analysed incident **freezes** and a **60-second response window** opens. Then either an analyst decides in time (path A) or nobody does and ICD escalates instead of acting on an asset it does not know (path B). Every action is **simulated**; nothing reaches a real system.

## Main demonstration: from a log file to a closed case (29 Dec 2026)

About 8 minutes, with the synthetic logs in [fixtures/logs](../fixtures/logs/README.md) and the default stand-in model. All results below were seen on the running system on 29 December 2026.

**Before:** start the stack; create one account for a Risk Owner, a Security Analyst, a Security Manager and an Auditor; sign in once with each and choose a password. Use a separate browser profile for each role.

| # | Who and where | Do | What is seen | Say |
|---|---|---|---|---|
| 1 | Risk Owner, **Assets** | Add `web-01`, tier 1, production, host name `web-01` | The asset, version 1 | Risk needs to know what matters |
| 2 | Analyst, **Upload** | `web-access`, server `web-01`, file `web-access.log` | 63 lines read, 63 stored, 4 alerts | These are ordinary web server lines, without labels |
| 3 | Analyst, **Alerts** | Open "Configuration or secret file downloaded" | The rule, the advice, the log line | A fixed rule found it, not the AI |
| 4 | Analyst, **Upload** | `linux-auth`, file `linux-auth.log` | 37 read, 36 stored, 1 set aside with its reason, 6 alerts | Nothing disappears silently |
| 5 | Analyst, **Incidents** | Open the High incident (96) | Attack timeline: failed sign-ins, a successful one, password file read, new account with administrator rights | Six alerts, one story. The web attack from the same address is under related incidents |
| 6 | same, **AI report** | Click an event number in a statement | The event it rests on | The AI must cite. With the stand-in the text starts with `[STUB]`: say so |
| 7 | same, **Pending decision** | Show the dry run | S2 recommended; a person must decide, because the asset is tier 1 | **A 60-second countdown started when the analysis ended.** After it, ICD does nothing on this server and escalates. Both ways can be shown |
| 8 | same | Assign the case to yourself, add a note, approve S2 with a reason | "Simulated, succeeded" | No system was changed |
| 9 | Manager, the same incident | Close as true positive, with a sentence | Closed | Without a verdict it is refused |
| 10 | Manager, **Incident report** | Create and download the JSON file | The report | Its fingerprint is now in the audit trail |
| 11 | Auditor, **Audit log** | Check the file, then the chain | "Genuine.", "Intact." | Change one letter in the file and check again: it is refused |

**More, if there is time:** `windows-events.jsonl` gives 4 alerts and a High incident (99) with S3 recommended; `wazuh-alerts.json` gives 2 alerts found by the source tool and a Medium incident (64). To show a model failure, stop the model or run the acceptance script, which does it in step 11.

**Questions to expect.** Is the action real? No. Did a real model write this? Only if one is connected; prompt v3 has not been evaluated with one. How often are the rules wrong? Not measured. Why no automatic action here? Because the server is critical.

**To repeat it,** `python tools/c1/demo_reset.py --no-upload` (section 0) empties incidents, assets and the audit trail and keeps the accounts. The same demonstration without a browser: `python tools/acceptance/run_acceptance.py`.

The sections below are the November demonstration of the countdown with the fixture dataset. They still work.

## 0. Before the audience arrives

1. `cp .env.example .env` and create a Security Analyst ([how-to-run-prototype.md](how-to-run-prototype.md), section 2) and sign in.
2. Choose the model:
   - **HPC/cluster available:** `ICD_ANALYSIS_BACKEND=openai_http` and the variables the runbook names ([ai1-runbook.md](ai1-runbook.md) §2 and §3).
   - **HPC fallback (default for the demo):** `ICD_ANALYSIS_BACKEND=replay` with `ICD_RISK_CONFIG` empty (NIST) or `risk-v0.3.toml` (the earlier formula): the answers were recorded for both (30 Dec 2026). Each incident is answered with the 27B model's answer recorded for it on the cluster, and the answer goes through the same checks (schema, grounding, confidence, freeze gate). The report page shows the model as `replay:<model>`. Say this out loud: the answers were written by the real model earlier and are replayed because the cluster is not reachable from the room. Only the recorded files (the fixture and C2's demo slice) have answers; any other file's analysis fails and nothing freezes ([ai1-demo-replay.md](ai1-demo-replay.md)).
   - **No recording either:** `ICD_ANALYSIS_BACKEND=stub` (the default): schema-valid `[STUB]` reports with computed confidence. The analysis is real code, the model is the stand-in.
   - The analysis model is set by `ICD_ANALYSIS_BACKEND`, not `LLM_BACKEND` (an older setting that stays `mock`). The report cache does **not** help here: the reset empties it and incident IDs change with every upload.
3. Start the stack (`docker compose up -d --build --wait`), then reset with C1's command: `python tools/c1/demo_reset.py --no-upload` (empties every app table and stored upload; the schema stays). Use `--no-upload` for the live demo: without it the reset uploads the fixture itself and incident A's 60-second window opens at once, before the audience sees the upload. Without C1's tool (before PR #47 is merged): `docker compose down --volumes && docker compose up --build`.
4. Open http://localhost:8080 in one window and keep a terminal open.

## 1. Data used

`fixtures/correlation/events.json` (dataset `fixture`). It gives 13 incidents. **Since `nist-v1` (30 Dec 2026)** five are High (80) and eight Medium (50), because no fixture host is in the asset register and the impact is assumed High. With the stub model three open a window. Import the assets and confirm them to see other levels. The table is the November output:

| Incident starts at | Risk | Confidence | Freezes? | Why not |
|---|---|---|---|---|
| **fx-002 (incident A, Backdoors)** | **High (100)** | **0.93** | **yes** | |
| fx-038 (Backdoors) | High (96) | 0.73 | no | confidence below 0.75 (OD-16) |
| fx-025 (DoS) | Medium | 1.00 | no | risk not High |
| other 10 | Low/Medium | 0.60 to 0.87 | no | risk not High (and some low confidence) |

Incident A's targets: host `web-01`, external source IP `203.0.113.10`, account `svc-db` → recommended scenario **S2** (isolate the host and block the source IP).

With a UNSW-NB15 file instead (`unsw-nb15`), incidents can freeze too since config `response-v1`: the victim (`149.171.126.0/24`) becomes the host and the attacker (`175.45.176.0/24`) the source IP ([response-engine.md](response-engine.md) §3). With the stub model, C2's demo slice gives two High incidents at confidence 0.73, so neither freezes (checked 24 Nov 2026, [demo-runs/2026-11-24-paths-a-b.md](demo-runs/2026-11-24-paths-a-b.md) §4); use the fixture for paths A and B until a real model runs.

## 2. Common opening (both paths), about 2 minutes

| Step | Screen | Do | Say |
|---|---|---|---|
| 1 | `/upload` | Choose dataset `fixture`, file `fixtures/correlation/events.json`, upload | Logs are parsed, normalised and labelled; bad rows are quarantined with a reason |
| 2 | `/upload?job=…` | Wait for `done` | The worker stored the events, then C3 correlated them into incidents and scored each one |
| 3 | `/incidents` | Point at incident A (High) and at fx-038 (also High) | The risk score is explainable: open "why grouped" if asked |
| 4 | `/incidents/<A>/report` | Show the AI report | Masked evidence went to the model; the report is checked against the evidence (grounding) and gets a confidence |
| 5 | `/incidents/<A>/decision` | The countdown is running | High risk + valid report + confidence ≥ 0.75 → **freeze**. `web-01` is not isolated by itself, because it is not in the asset register. The deadline is held by the server, not the browser |

Then show that fx-038 did **not** freeze (its decision page has no countdown): same High risk, but confidence 0.73 is under the threshold, so a human decides with no timer. This is the safety rule (FR-43, OD-16).

## 3. Path A: the analyst decides in time (about 1 minute)

| Step | Screen | Do | Expected |
|---|---|---|---|
| A1 | `/incidents/<A>/decision` | Within 60 s, click **Approve recommended action (S2)** | Status `resolved`; action S2 `simulated_succeeded`, trigger `analyst_decision`, decided by you |
| A2 | same | Wait past the deadline | Nothing else happens: the window is `decided`, expiry selects nothing |
| A3 | `/incidents/<A>/audit` | Scroll the trail | `status_changed` (New, Under Analysis, Awaiting with cause "freeze started"), `response_window.opened`, `decision.recorded`, `action.simulated` (S2) with label `SIMULATED` |

Variations if asked: **Reject** keeps the incident open for a human; **Select** another scenario (S1, S3 or S4); a decision one millisecond after the deadline is refused (409).

## 4. Path B: nobody decides, ICD escalates (about 1.5 minutes)

Changed on 29 Dec 2026: silence never authorises an action on an asset that is critical, protected or not registered.

Reset (step 0.3) and repeat steps 1 to 5. Then:

| Step | Screen | Do | Expected |
|---|---|---|---|
| B1 | `/incidents/<A>/decision` | Do nothing; let the countdown reach 0 | Within about a second the page shows the window `expired` |
| B2 | same | | Status `escalated`; nothing was executed |
| B3 | `/incidents/<A>/audit` | | `response_window.expired`, `response.safety_escalated` with the reason (`asset_unknown`), `notification.sent` |
| B4 | terminal (optional) | `docker compose restart worker` while a window is open, then wait | After restart the overdue window is expired **once** |

Say: `web-01` is not in the asset register, so ICD does not know what stopping it would cost, and it asks a person instead of guessing. Automatic selection exists only for registered tier 3 and 4 assets that are not protected.

## 5. If something goes wrong on stage

| Problem | Fallback |
|---|---|
| Model/HPC unreachable | `ICD_ANALYSIS_BACKEND=replay` in `.env` (step 0.2), then `docker compose up -d worker` and reset. Without recordings, `stub`: incident A still freezes and the report says it came from the stub |
| Decision refused with 403 | You are not signed in as a Security Analyst |
| No countdown on incident A | In the incident's audit trail, the `status_changed` record with cause "analysed, no freeze" lists the failed preconditions in `reasons` (e.g. `analysis_not_valid`, `confidence_below_threshold`, `no_target_host`) |
| Browser shows a stale countdown | Refresh: the page reads the deadline from the server again |
| Nothing works in the browser | From `backend/` with Postgres reachable: `DATABASE_URL=… pytest -q tests/response/test_demo_paths_db.py` (the `api` image has no tests). It runs the same paths from stored events to the simulated action |

## 6. What the demo does not claim

- No real system is touched: every action record carries the label `SIMULATED` (response spec §10), and the screens say "simulated" in words.
- The 30-second reminder (OD-19) is not built (W5).
- The response catalogue is v0 (OD-20, formal approval W7).
