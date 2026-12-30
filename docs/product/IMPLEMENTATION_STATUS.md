# Implementation status

29 December 2026. Started from `main` at `693fd12`. Both parts, the trusted core (P0) and the SOC workflow, are in draft pull request #78; one attack across files is in #79. **Nothing is merged.**

**VERIFIED** means that the tests were run and passed locally on 29 December. The same tests passed in CI on pull request #78, commit `5d657fe`, 29 December 2026 ([details](TESTING_AND_EVALUATION.md)).

## The console, and what is compared with AiSOC

On the branch `claude/aisoc-parity`, on top of pull request #79. Not merged; CI results are on its pull request. The details are in the [report](AISOC_PARITY_REPORT.md) and the [table of 65 capabilities](AISOC_FEATURE_PARITY.md).

| Capability | Status | What is missing |
|---|---|---|
| Hunt, indicators, decoys, vulnerabilities, rule life, tasks, playbooks, handover, targets, figures, compliance | IMPLEMENTED AND VERIFIED | See the table |
| Push connectors and webhooks | IMPLEMENTED AND VERIFIED | Syslog and connectors that fetch from products |
| Copilot for one incident | IMPLEMENTED BUT NOT FULLY VERIFIED | The quality of its answers is not measured |

## The SOC workflow

| Capability | Status | What exists | What is missing |
|---|---|---|---|
| Read ordinary logs | IMPLEMENTED AND VERIFIED | Linux sign-ins, web access, Windows events, Wazuh alerts; repeats left out; bad lines kept | Collection without uploads. Files from a real company were not tested |
| Detection rules | IMPLEMENTED AND VERIFIED | 17 rules, each with a test that fires and one that stays silent | How often they are wrong in a normal network is not measured |
| Alerts, correlation, incidents | IMPLEMENTED AND VERIFIED | Alert list and page, reasons for each link, related incidents. An attack above 500 events becomes the fewest equal parts, which name their group | One view over all parts of a very large attack |
| Risk and assets | IMPLEMENTED AND VERIFIED | Rating by NIST SP 800-30 with visible parts, business profile, verified weaknesses, projected risk after a response, risk register with signed acceptance | Ratings by several people to check the scales |
| After the incident | IMPLEMENTED AND VERIFIED | Breach clock, response team, review, mean times, record for a GRC tool | A lawyer has to confirm the laws; public holidays are not known; no push into a GRC tool |
| Governance | IMPLEMENTED AND VERIFIED | Standards and gaps, mappings, new regulation from PDF, policies, AI model register, budget, recovery sites, contract check | Clause numbers compared with the originals; a test with a real law; real costs |
| Blind rating | IMPLEMENTED AND VERIFIED (the tool) | Rounds with hidden levels and agreement figures | Real ratings by three or more people. Until then the accuracy of the risk is not known |
| AI investigation: path, citations, failure | IMPLEMENTED AND VERIFIED | Checked citations, observed and assumed kept apart, retries, escalation | |
| AI investigation: quality of a real model | IMPLEMENTED BUT NOT FULLY VERIFIED | Prompt v3 with alerts and assets | Prompt v3 was only run with the stand-in model |
| Response with approval | IMPLEMENTED AND VERIFIED (simulation) | Dry run, approval, refusal, simulated action, response center | |
| Real response on a system | NOT IMPLEMENTED | On purpose | An isolated lab and written approval |
| Cases | IMPLEMENTED AND VERIFIED | Owner, notes, verdict, close, open again, work lists | Attachments |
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
| Connectors that fetch by themselves, syslog, automatic threat feeds | NOT IMPLEMENTED |

## Known limits

- An incident on tier 3 or 4 assets alone cannot reach High. So nearly every expired window goes to a person.
- Registering an asset does not rescore old incidents; confirming its impact rescores the undecided ones.
- The certainty and harm scales of the risk method are the team's own judgement. They have not been compared with expert ratings yet.
- With the `stub` model, reports are placeholders.
- The numbers for trust in a rule are judgements.
- Web rules see the address of a request, not its body.
- An attack that spans two uploads: the alert belongs to the incident of the newer upload; the older one is shown as related.
- The development stub server for the dashboard does not answer for the new pages. Use the real API for them.
- `alembic check` reports two indexes that exist only in the migrations. This is older than this work and changes nothing in use.
