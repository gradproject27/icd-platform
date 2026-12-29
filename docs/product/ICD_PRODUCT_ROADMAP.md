# Product roadmap

29 December 2026. The order from "trustworthy" to "comparable with AiSOC for one organisation on one server". It replaces the order in [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) after approval. **P0 is partly done. The first part of P1 is built (incidents that continue over uploads); nothing in P2 to P8 has started.**

| # | Milestone | Needs | Who must agree first |
|---|---|---|---|
| P0 | Make today's build trustworthy | - | Supervisor: H3 |
| P1 | Complete the way from log to incident | P0 | - |
| P2 | Real source, without a person | P0, and the first part of P1 | Owner: new way out of the network |
| P3 | Investigation with steps | P0, search of P1 | Owner: real model for the test |
| P4 | Workspace for the analyst | P1; the steps tab needs P3 | - |
| P5 | Context | P2 | Risk owner, if lists shall change the risk |
| P6 | Response and cases | P0 | Owner: messages leave ICD |
| P7 | Run it as a product | P1 | Owner: sign-in rules |
| P8 | Bigger and further, only when measured | P7 | Supervisor: real response |

Rules for all: small steps through all layers, each with tests and a way back. Database changes only add. No test is removed or weakened. Response stays simulated until P8. No AGPL code.

**P3 does not start before P0 is closed.** P2 and P4 can run side by side with different people.

No dates are given, because the speed of the team was not measured. If time is short: P0, P1, P2 and the first half of P4 already give a demonstration with a live source. P3 is the part that shows most of the research.

## P0 Make today's build trustworthy

| | |
|---|---|
| Scope | Finish the audit corrections. Repair H4, M3, M5, M7 to M10, N1. Green CI |
| Architecture | None |
| Files and modules | `detection/engine.py`, `ingest/`, `jobs/ingest.py`, `correlation/engine.py`, `auth/access.py`, `tools/ops/backup.sh`, `.github/workflows/ci.yml` |
| Database | None expected |
| API | Raw fields only on request and by right. This changes the answer for clients that read them today, documented in the pull request |
| Interface | Risk Owner sees no raw text |
| Security | Closes two leaks and one way around the web rules |
| Tests | Attack in the usual size and around each limit; upload in any order; one bad line; backup under load; all routes with all roles |
| Accepted when | **One complete green CI run.** 2,000 regular events give parts with a common group, not fragments. H3 has a written answer |
| Way back | Go back to `c6eac4c`; no database change |

**P0 in steps**

| # | Step | State |
|---|---|---|
| 1 | Audit corrections B1, B2, H1, H2, M1, M2, M4, M6 | done, `c9b32d5` |
| 2 | Backup order (N1) | done, `5d657fe` |
| 3 | One complete green CI run | done, `5d657fe` |
| 4 | Repair H4, M3, M5, M8, M9, each with a test that fails before; make M10 visible | done |
| 4b | Protect `main` (M7) | open, owner |
| 5 | Measure `docs/evaluation.md` again, because the splitting rule changed | open |
| 6 | Supervisor answers H3 in writing: own detection rules, and automatic steps only for certain, unprotected targets of tier 3 and 4 | open |
| 7 | Decide about pull requests #76 and #77 | open, owner |

## P1 Complete the way from log to incident

| | |
|---|---|
| Scope | **First: one attack is one incident, also when it arrives in pieces.** **Built on 29 December 2026** for the live log sources: 300 failed sign-ins in 1, 5 or 50 files, in any order, give one incident (before: five files, five incidents). Not covered: one attack over two kinds of logs. Then: search over events; one line for the parts of an attack; measure the grouping again |
| Architecture | New module `search` |
| Files and modules | `app/search/`, `correlation/`, `detection/store.py`, `jobs/ingest.py`, `incidents/store.py` and `models.py`, `pages/HuntPage.tsx` |
| Database | `incidents.upload_id` stays as the first upload; the links already name the upload of each event; `incidents.continues_incident_id` (done, `0016`); `incident_groups`; indexes on `events` |
| API | `GET /events/search`, `GET /incident-groups/{id}` |
| Interface | Hunt page; group in the incident list |
| Security | Fields from a fixed list, time limit, raw text by right, audit of each search with raw text |
| Tests | The same attack as 1, 5 and 50 files, in and out of order; a retry; a closed incident gets no silent change; rights, speed at 5 million events, no free SQL, pairwise recall on both UNSW files |
| Accepted when | A typical search below 2 s at 5 million events on a named 16 GB machine; an attack of 2,000 events is one line; the five files above give one incident |
| Way back | Hide the page; new table can stay |

## P2 Real source, without a person

| | |
|---|---|
| Scope | Watched folder; Wazuh through its index; push with token |
| Architecture | New lane `worker-sources` |
| Files and modules | `app/sources/`, `jobs/`, `docker-compose.yml`, `pages/SourcesPage.tsx` |
| Database | `sources`, `source_runs` |
| API | `/sources` (administrator), `POST /ingest/{source}` (token) |
| Interface | Sources with health and test button |
| Security | Way out only for this lane; encrypted secrets, never shown again; fixed address; token per source; size and rate limits |
| Tests | Real Wazuh in a container; restart on both sides; wrong password; slow or huge answer; forbidden address |
| Accepted when | A test attack on a machine with Wazuh becomes an incident within 60 s; after restarts nothing is missing and nothing is counted twice |
| Way back | Switch the source off; uploads still work |

## P3 Investigation with steps

| | |
|---|---|
| Scope | Investigator, nine reading tools, ledger, limits |
| Architecture | New module `investigation` |
| Files and modules | `app/investigation/`, `analysis/backends.py`, `worker.py` |
| Database | `investigations`, `investigation_steps` (no right to update) |
| API | `POST /incidents/{id}/investigations`, `GET /investigations/{id}`, `POST …/cancel` |
| Interface | Tab with steps, marked experimental |
| Security | Rights checked per call, masked data, hostile text, no action |
| Tests | Each refusal; killed worker; ledger not writable; limits; 30 fixed incidents with a real model |
| Accepted when | More expected facts than the single answer and no unsupported statement shown, with a named model. Without a model the fixed steps still work |
| Way back | Setting back to the single answer |

## P4 Workspace for the analyst

| | |
|---|---|
| Scope | New incident screen, side panel, Ctrl K, saved views |
| Architecture | None in the server |
| Files and modules | `frontend/src/pages/incident/`, `components/SidePanel` |
| Database | `saved_views` |
| API | `GET /incidents/{id}/timeline`, `/saved-views`, `/search` |
| Interface | See the [specification](ICD_UI_UX_SPECIFICATION.md) |
| Security | Search shows only what the role may see; views belong to one person |
| Tests | Keyboard, sizes, themes, states, five tasks with three people |
| Accepted when | All 11 questions answered on one screen; the five tasks are faster than today |
| Way back | Old pages stay reachable for one version |

## P5 Context

| | |
|---|---|
| Scope | Lists of bad addresses, known weaknesses, suggested assets, Sigma import, earlier verdicts |
| Architecture | New module `enrichment` |
| Files and modules | `app/enrichment/`, `assets/`, `detection/` |
| Database | `intel_lists`, `intel_entries`, `vulnerabilities` |
| API | `/intel/lists`, `/assets/suggestions`, `/detection/import` |
| Interface | Threat intelligence; asset page; rule page |
| Security | Import checks size and form; nothing is asked outside; imported rules start switched off |
| Tests | Old entry, wrong file, huge file, rule that matches everything, licence of each list |
| Accepted when | A listed address in a log shows source and date. The risk formula stays, until a new version is approved |
| Way back | Switch lists off; no old record changes |

## P6 Response and cases

| | |
|---|---|
| Scope | Second person, tasks, target times, message outside, form for adapters |
| Architecture | None |
| Files and modules | `response/`, `cases/`, `notifications` |
| Database | `case_tasks`, `response_approvals` |
| API | `/incidents/{id}/tasks`, decision with a second approval |
| Interface | Review queue by deadline; tasks |
| Security | Nobody approves twice; messages hold no names; **response stays simulated** |
| Tests | Two at once; same person; expiry between two approvals; failed message |
| Accepted when | A tier 1 action needs two people; a waiting decision is sent once |
| Way back | Setting back to one approval |

## P7 Run it as a product

| | |
|---|---|
| Scope | Report over time, AI use, status page, metrics, MFA, upgrade test, keeping and deleting data |
| Architecture | New module `metrics` |
| Files and modules | `app/metrics/`, `auth/`, `cases/report.py`, `tools/ops/` |
| Database | `metric_points`; second factor on `users` |
| API | `/reports/period`, `/usage`, `/status`, `/metrics` (inside only) |
| Interface | Reports, AI use, System status |
| Security | Change of sign-in needs approval; deletion never touches the audit trail; metrics hold no names |
| Tests | Upgrade from the version before; restore on another machine; full disk; stopped worker |
| Accepted when | A stopped worker is visible within a minute; an upgrade keeps all records |
| Way back | Backup before each upgrade, restore tested |

## P8 Bigger and further, only when measured

| | |
|---|---|
| Scope | Partitions, second worker, single sign-on, one real response in a lab |
| Architecture | Decided by numbers |
| Files and modules | To be decided |
| Database | Partitions of `events` |
| API | None planned |
| Interface | None planned |
| Security | A real action needs approval of supervisor and owner |
| Tests | 1 million events in a day; 72 hours without a stop |
| Accepted when | Published numbers with machine, data and version |
| Way back | Per change |

## Risks

| Risk | Sign | Answer |
|---|---|---|
| Supervisor refuses own detection rules | H3 stays open | Findings of Wazuh stay as alerts; the 17 rules can be switched off by the rules file |
| No fast model for the test | P3 cannot be proven | Build and test with the stand-in, keep "experimental", publish no quality number |
| A small model cannot use tools | Test call fails | Fixed steps and one answer, already designed |
| PostgreSQL is too slow for search | Above 2 s at real volume | Partitions; only then another store |
| Too much for the team | Milestone not done | Stop after a milestone; each one is useful alone |
