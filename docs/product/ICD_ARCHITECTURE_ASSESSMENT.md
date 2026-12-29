# ICD as it is today

29 December 2026. Branch `claude/project-thread-jiwyi9` at `5d657fe`. `main` is at `693fd12`.

## 1. State of the repository

| Item | State |
|---|---|
| Branch | 7 commits ahead of `main`, merge base `693fd12` |
| Pull requests | #78 (draft, this branch), #76 (database fixes), #77 (evaluation). None merged |
| CI of `5d657fe` | All five jobs green, the first complete run of this branch |
| Migrations | `0001` to `0015`. `0009` and `0010` are missing on purpose; #76 uses them |
| **Safe to merge** | **No.** See section 7 |

## 2. What was read

| Part | Files | How |
|---|---|---|
| `backend/app` | 24,613 lines, 23 modules | The purpose of every module; the main path, security, AI and response code in full |
| `backend/tests` | 1,967 tests | Names and coverage by area; all run |
| `frontend/src` | 24,088 lines, 25 pages | Routes, navigation, incident pages, tokens; all tests run |
| Configuration, Compose, CI, migrations | all | Read |
| `docs/` | 50+ documents | Product and design documents |
| Left out | `docs/ai1-runs` (recorded model answers), schemas and types that are generated, images, `node_modules` | Counted only |

No file with secrets is in the repository; `.env.example` holds only placeholders.

## 3. The path of an attack

| # | Step | Code | Stored in |
|---|---|---|---|
| 1 | `POST /uploads`: size and type check, SHA-256, duplicate check, job | `api/routes.py`, `api/duplicates.py`, `jobs/queue.py` | `uploads`, `jobs` |
| 2 | Parse 4 log formats or a dataset; bad lines aside; repeats out | `ingest/`, `jobs/ingest.py` | `events`, `quarantined_records` |
| 3 | 17 rules in event time | `detection/engine.py`, `rules.toml` | `alerts`, `alert_events` |
| 4 | Link by host, address pair and account, 15 minutes, 30 after a serious step | `correlation/engine.py` | `incidents`, `incident_events` |
| 5 | Find the asset at that time | `assets/matching.py` | `assets` |
| 6 | Risk by formula | `correlation/risk.py`, `risk.toml` | `risk_assessments` |
| 7 | Up to 50 events, masked | `evidence/builder.py`, `masking.py` | `masking_maps` |
| 8 | One model answer, checked: form, citations, injection | `analysis/service.py`, `grounding.py` | `analysis_reports` |
| 9 | Response window, 60 seconds, only if risk is High and evidence confidence at least 0.75 | `response/freeze.py` | `response_windows` |
| 10 | Safety gate; person or expiry decides; action simulated | `response/safety.py`, `engine.py` | `response_actions` |
| 11 | Owner, notes, verdict, closing, reopening | `cases/store.py` | `incident_cases`, `case_notes` |
| 12 | Report with fingerprint; audit chain | `cases/report.py`, `audit/chain.py` | `audit_records`, `audit_chain` |

The paths are below `backend/app/`. The screens are `frontend/src/pages/`: Upload, Alerts, Incidents, Incident (details, AI report, explanation, graph, audit, report), Decision, Review queue, Cases, Response center, Audit log.

## 4. Modules

| Module | Job and public part | Needs | Guard and failure | Limit |
|---|---|---|---|---|
| `contracts` | Six data contracts, versions 1.x | nothing | Unknown fields refused, records immutable | Changes need the owners |
| `api` | 57 routes and one WebSocket | almost all | One error form; permission per route | Paging with offset |
| `auth` | Login, sessions, five roles, one matrix | `db`, `audit` | A route without an entry cannot be called; lockout | No MFA, no single sign-on |
| `ingest` | Parsers, one interface | `contracts` | A bad line never stops the file | Upload only, no live source |
| `detection` | Rules file, engine, alerts | `ingest` events | Broken rule file refused at start | 17 rules; error rate not measured |
| `correlation` | Grouping, risk, entity risk, patterns | `contracts`, `assets` | Same input gives same output | **One upload at a time:** the same attack in five files gives five incidents; 500 events per incident, parts are linked, not joined |
| `assets` | Register with history, CSV import, matching | `audit` | Unknown stays unknown | No discovery, no vulnerabilities |
| `evidence` | Selection and masking | `incidents` | A leak stops the package | 50 events per incident |
| `analysis` | Prompts, checks, cache, backends | `evidence` | An unsupported claim refuses the report | One question, no tools, no steps |
| `llm`, `opinion`, `confidence`, `hpc` | Mock model; studies for event confidence; cluster jobs | `analysis` | Off by default | Research code, not in the normal path |
| `response` | States, windows, gate, simulation, notifications | `assets`, `audit` | Row locks, one decision only | Three scenarios, simulated |
| `cases` | Owner, notes, verdict, report | `response` | One owner; notes cannot be changed | No tasks, no attachments |
| `audit` | One writer, hash chain, checkpoints | `db` | Database right and trigger stop changes | One writer at a time |
| `jobs`, `worker` | Queue in PostgreSQL, two lanes, leases, retries | `db` | A lost lease cannot write | One process per lane |

**Direction of dependencies.** `contracts` is at the bottom. Two knots exist: `api.schemas` is imported by many inner modules (`jobs`, `detection`, `correlation`, `ingest`), and `audit` imports `response`. Both work, but new modules should not add to them.

## 5. Security boundaries

- One permission check for every route (`auth/access.py`), tested for every role on every route.
- Raw log text only with `incidents.read_raw`, and each view audited (also `extra_fields`, only with `include_raw=true`, `backend/app/auth/access.py`).
- The application's database account cannot change audit records (`deploy.py`, migration `0013`).
- `db` and `worker` have no way out of the network; only `worker-ai` reaches the model.
- The model has no tool, no account and no path to the response.
- There is one organisation and no team or customer split. So object-level access means role plus route, not "whose incident".

## 6. What must be kept

Checked citations that **refuse** a report. Three measures that are never merged (detection confidence, evidence confidence, business risk). Safety gate and expiry rule. Incidents stored in the database with a reason for each link. Fixed, readable risk. Masking before the model. Audit chain with outside checkpoints. Five small containers, about 280 MB in use while idle. No made-up data in the dashboard.

## 7. Open problems

State of 29 December 2026, after the second round of corrections.

| ID | Problem | State |
|---|---|---|
| B1 | Test name of 2 MB stopped CI | **Closed.** Proven by the complete CI run of `5d657fe` |
| B2 | Regular attacks broke into fragments | **Closed**, with tests |
| H1 | Risk Owner could read raw text | **Closed**, with tests |
| H2, M1, M2, M4, M6 | Names in the AI input, severity order, repeated lines, documents | **Closed** |
| H3 | Own detection rules, and automatic steps only for tier 3 and 4 (FR-27) | **Needs written approval of the supervisor** |
| H4 | A web address over 2,000 characters passes the web rules unseen | **Closed**, with tests. The rules read the whole address and command |
| M3 | Two ingest workers could lose an attack | **Closed**: one upload of a source at a time, by a lock in the database |
| M5 | Web rules fired on harmless addresses | **Improved** (`detection-v2`), tested with our own examples. The rate on real traffic is not measured |
| M8 | One bad Wazuh line failed the file | **Closed**, also for broken characters |
| M9 | The order of uploads could hide a break-in | **Closed** for the alert. The late events do not join the incident yet (P1) |
| M10 | Real repeats are left out as already known | **Made visible**, not solved: ICD cannot know whether a file grew or is new. A live source with a stored position solves it (P2) |
| N2 (new) | Rows left by a stopped worker could hide events from the next upload | **Closed**, with tests |
| M7 | `main` is not protected | Open, repository owner |
| L1 to L9 | Low findings of the audit round | Open |
| N1 (new) | A backup taken while analyses ran got an audit checkpoint newer than its database copy. The restore then reported "audit trail not intact" although nothing was changed | **Closed** in `5d657fe`: the checkpoint is taken first |

## 8. What ICD cannot do yet

An incident does not continue over uploads: 300 failed sign-ins in one file give 1 incident; the same lines in five files gave 5 incidents and 5 alerts (measured on 29 December 2026). No live source. No search over events. An investigation is one question to a model, without steps or tools. No threat intelligence. No known weaknesses of software. No tasks in a case. No costs, no metrics, no alarms. The incident page is one long page: with 45 events it is about 8,800 pixels high.
