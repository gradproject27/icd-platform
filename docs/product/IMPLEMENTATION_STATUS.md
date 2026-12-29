# Implementation status

29 December 2026. Branch `claude/project-thread-jiwyi9`, started from `main` at `693fd12`. **Not merged.**

**VERIFIED** means that the tests were run and passed locally on 29 December. The CI result is on the pull request.

## P0

| Task | Status | What exists | What is missing |
|---|---|---|---|
| P0-01 From upload to decision | VERIFIED | Flow data can reach the decision window. The parts of the confidence are stored and shown | Run with a real model |
| P0-02 AI failure | VERIFIED | Each failure ends in `Escalated` with a notification. Forgotten incidents are found | |
| P0-03 Login and permissions | VERIFIED | Five roles, sessions, lockout, tested matrix, user administration | Multi-factor login is P1 |
| P0-04 Workers | VERIFIED | Two lanes, growing waits, longest run, recovery after a crash | |
| P0-05 Git and CI | **BLOCKED** | Inspected: `main` has **no protection** and no rules; CI on `main` is green; pull requests #76 and #77 are open and green | The repository owner must switch protection on and decide on the two pull requests |
| P0-06 Audit | VERIFIED | Hash chain, limited database account, signed checkpoints, check in the dashboard and on the command line | |
| P0-07 Asset register | VERIFIED | Versions, CSV import, matching over time, use in risk and response | A risk owner must confirm what the tiers mean |
| P0-08 Safety gate | VERIFIED | No automatic step on critical, protected, unknown or uncertain targets | The supervisor must agree to the narrower FR-27 |
| P0-09 Risk | VERIFIED | Another incident's time no longer changes a score. The old configuration is kept | Expert ratings |
| P0-10 End-to-end test | VERIFIED | One path from upload to closure through the API, and a walk through the browser | The browser walk is not part of CI |
| P0-11 Lists | VERIFIED | Paging, filters, sorting and totals on the server; measured | |

## On-premise readiness

| Item | Status |
|---|---|
| Compose, health checks, volumes, migrations, limited database account | VERIFIED |
| HTTPS, backup, restore | VERIFIED once by hand; not in CI |
| No way out for `db` and `worker` | VERIFIED |
| Memory limits | IMPLEMENTED BUT UNTESTED under load |
| Structured (JSON) logs, alarms, metrics | NOT STARTED |
| Retention and deletion of old data | NOT STARTED |
| Dependency and image scanning | NOT STARTED |

## P1 and later

| Item | Status |
|---|---|
| Input from a customer's own tool (Wazuh alerts first) | NOT STARTED |
| Grouping of large attacks | PARTIAL: investigated and tested outside the product; the method awaits a decision |
| Case assignment, notes, feedback | NOT STARTED. Closing with a comment exists |
| Real-model evaluation inside the product | PARTIAL: recorded answers only |
| Incident report and evidence export | PARTIAL: ECS export of events only |
| Own detection rules | DEFERRED until the supervisor decides |
| Real response actions | DEFERRED |

## Known limits

- With `risk-v0.1`, an incident on tier 3 or 4 assets alone cannot reach High. So an automatic (simulated) action happens only when a more important asset is part of the same incident. In practice nearly every expired window escalates.
- Registering an asset does not rescore old incidents.
- With the `stub` model, reports are placeholders.
