# Implementation status

29 December 2026. Started from `main` at `693fd12`. Both parts, the trusted core (P0) and the SOC workflow, are in draft pull request #78. **Nothing is merged.**

**VERIFIED** means that the tests were run and passed locally on 29 December. It does not mean that CI passed: there is no complete green CI run of pull request #78 yet ([why](TESTING_AND_EVALUATION.md)).

## The SOC workflow

| Capability | Status | What exists | What is missing |
|---|---|---|---|
| Read ordinary logs | IMPLEMENTED AND VERIFIED | Linux sign-ins, web access, Windows events, Wazuh alerts; repeats left out; bad lines kept | Collection without uploads. Files from a real company were not tested |
| Detection rules | IMPLEMENTED AND VERIFIED | 17 rules, each with a test that fires and one that stays silent | How often they are wrong in a normal network is not measured |
| Alerts, correlation, incidents | IMPLEMENTED AND VERIFIED | Alert list and page, reasons for each link, related incidents. An attack above 500 events becomes the fewest equal parts, which name their group | One view over all parts of a very large attack |
| Risk and assets | IMPLEMENTED AND VERIFIED | Fixed formula with visible parts, asset tiers | Expert ratings; known weaknesses of software |
| AI investigation: path, citations, failure | IMPLEMENTED AND VERIFIED | Checked citations, observed and assumed kept apart, retries, escalation | |
| AI investigation: quality of a real model | IMPLEMENTED BUT NOT FULLY VERIFIED | Prompt v3 with alerts and assets | Prompt v3 was only run with the stand-in model |
| Response with approval | IMPLEMENTED AND VERIFIED (simulation) | Dry run, approval, refusal, simulated action, response center | |
| Real response on a system | NOT IMPLEMENTED | On purpose | An isolated lab and written approval |
| Cases | IMPLEMENTED AND VERIFIED | Owner, notes, verdict, close, open again, work lists | Tasks, attachments |
| Audit and report | IMPLEMENTED AND VERIFIED | Chain, report file that an auditor can check | |
| Dashboard | IMPLEMENTED AND VERIFIED | All areas on the real API, five roles, light and dark, from 390 pixels | Screen reader, other browsers than Chromium |
| Protection of `main` | BLOCKED BY EXTERNAL DECISION | | The owner of the repository must switch it on |
| Own detection rules in the approved scope | BLOCKED BY EXTERNAL DECISION | Built; can be left out by removing rules from the file | The supervisor's agreement |

Evidence: [acceptance run](../demo-runs/2026-12-29-soc-acceptance.md) and [tests](TESTING_AND_EVALUATION.md).

## P0: the trusted core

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

## Later

| Item | Status |
|---|---|
| Grouping of large attacks | PARTIALLY IMPLEMENTED: investigated outside the product; the method awaits a decision |
| Real-model evaluation inside the product | PARTIALLY IMPLEMENTED: recorded answers with older prompts only |
| Live collection, threat intelligence, free search in events | NOT IMPLEMENTED |

## Known limits

- An incident on tier 3 or 4 assets alone cannot reach High. So nearly every expired window goes to a person.
- Registering an asset does not rescore old incidents.
- With the `stub` model, reports are placeholders.
- The numbers for trust in a rule are judgements.
- Web rules see the address of a request, not its body.
- An attack that spans two uploads: the alert belongs to the incident of the newer upload; the older one is shown as related.
- The development stub server for the dashboard does not answer for the new pages. Use the real API for them.
- `alembic check` reports two indexes that exist only in the migrations. This is older than this work and changes nothing in use.
