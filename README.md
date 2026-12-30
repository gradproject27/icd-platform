# ICD platform

ICD (Intelligent Cyber Defense) ingests security logs, normalizes them into events, correlates them into incidents, scores risk deterministically, and asks an LLM to explain each incident with cited evidence for an analyst. **All response actions are simulated, labelled as simulated, and audited. Nothing touches a real host.**

## Project status

**The whole path runs in one `docker compose` stack:** upload of ordinary logs, parsing, 17 detection rules, alerts, correlation, risk score, AI analysis, response window, analyst decision, simulated action, case work, closure, an incident report and a tamper-evident audit trail, behind a login with five roles. What is verified, partial or missing is listed in [docs/product/IMPLEMENTATION_STATUS.md](docs/product/IMPLEMENTATION_STATUS.md).

- To install it for a team: [docs/product/ON_PREMISE_DEPLOYMENT.md](docs/product/ON_PREMISE_DEPLOYMENT.md).
- To use it: [docs/user-guide.md](docs/user-guide.md).
- To show it: [docs/demo-script.md](docs/demo-script.md); to start it: [docs/how-to-run-prototype.md](docs/how-to-run-prototype.md).
- What it is for, and what it is not: [docs/product/PRODUCT_STRATEGY.md](docs/product/PRODUCT_STRATEGY.md).

ICD never acts on a real system, and it never acts, even simulated, on a critical, protected or unregistered asset without a person.

| Workstream | On `main` |
|---|---|
| C1 | Compose stack (db, api, worker, web) with healthchecks, CI with secret scan; upload API and Postgres job queue; analysis job after correlation (`stub`, `openai_http`, `hpc_batch` backends); one-command demo reset (`tools/c1/demo_reset.py`); architecture note ([docs/prototype-architecture.md](docs/prototype-architecture.md)) |
| C2 | Dataset profile, licence register, label map; UNSW-NB15 parser, normalizer, quarantine with reasons, intake CLI; full-file run and masking of evidence; ground-truth method and indicative precision/recall ([docs/evaluation.md](docs/evaluation.md)); demo slice manifest and checksum, edge-case tool ([fixtures/demo/](fixtures/demo/README.md)) |
| C3 | Six shared contracts; correlation engine, risk score, levels and factors on every stored incident |
| C4 | React dashboard: upload, incident list, detail, AI report (with grounding), pending decision with server-held countdown, audit trail, review queue, notifications, explanation, graph and configuration views; every response label says SIMULATED |
| C5 | Response workflow spec and threat model (v1); response engine: freeze gate, 60-second window, decisions, expiry selection, simulated executor, audit; UNSW testbed ranges (`response-v1`); demo script ([docs/demo-script.md](docs/demo-script.md)) |
| AI1 | Analysis layer for real LLM output: LLM output v0, prompts v0 and v1, grounding check, confidence, mapping onto AnalysisReport 1.0 (`backend/app/analysis/`); answers to the T1-09 review questions; HPC probe and model benchmark (`tools/ai1/`); design note (`docs/ai1-analysis-design.md`). Five local model runs on the fallback path (Ollama on a 4 GB laptop GPU), failures included (`docs/ai1-runs/`): `llama3.2:3b` reached 3 of 3 valid analyses with every flagged event covered but stays shallow; Qwen3-4B-Instruct gives the most complete analysis but 1 of 3 valid (it quoted the injection canary); none meets the 30 s target, which needs the HPC GPU. Week 2: the HPC handoff files and runner for C1 (`icd-hpc-output-v1`, `tools/ai1/icd_analyze.py`), the Incident fields for C5's freeze rule, five test incidents with hand-written expectations and reference answers (`fixtures/ai1/`), and evaluation metrics E1 to E11 (`docs/ai1-report-schema.md`). Local run of the five incidents (14 Nov 2026, `docs/ai1-runs/` runs 6 and 7): Qwen3-4B-Instruct 15 of 15 valid with nothing invented, llama3.2 3B 12 of 15, no wrong freeze decision from either; 27 real reports. Faculty cluster (19 Nov 2026, `docs/ai1-runs/` runs 8 to 10): HPC checks done on the CSIT Compute Pool; its 27B model service gave 36 of 36 valid analyses with every metric met (46 s median, so 30 s is met only for one-event incidents); prompt v1 (context events and attack names). The model's source and licence are asked of the cluster admin. Week 3 ([docs/ai1-week3-analysis.md](docs/ai1-week3-analysis.md)): prompt v2 (the five report parts, prompt-injection hardening) is the default; the analysis service with one schema retry, `stub` and `openai_http` backends and `analyze_incident` for C1's job; a failed analysis never freezes; grounding counts in every report (contracts 1.3, R2); a 20-incident grounding-validation set with 7 injection cases and its tool; the SHA-256 report cache and stored reports (`analysis_reports`, migration 0006); the runbook for C2 ([docs/ai1-runbook.md](docs/ai1-runbook.md)). Re-checking the 81 recorded real answers: the 27B model with prompt v1 had 138 of 138 factual claims supported |
| Enhancements | From the competitor feature study ([docs/research/competitor-feature-study.md](docs/research/competitor-feature-study.md); supervisor note [docs/enhancement-note.md](docs/enhancement-note.md)): incident key facts computed by code with ATT&CK tactics from a reviewed table and count/order markers; simulated IP blocks that end on their own (migration 0007); entity risk roll-up across incidents (Entities page); scenario impact metadata and the decisions of the last 72 hours; ECS 9.5.0 export of an upload's events. None changes the risk score, the freeze gate, the 60-second window or what the model receives. MIT licence ([LICENSE](LICENSE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)) |
| Trusted core (29 Dec 2026) | Login, five roles and a tested permission matrix (`backend/app/auth/`); asset register ([docs/asset-register.md](docs/asset-register.md)); response safety gate (`response-v2`); hash-chained audit trail with signed checkpoints (`backend/app/audit/`); separate workers for uploads and AI with growing retry waits; confidence judged on what the source can record; server-side paging and filters; backup and restore (`tools/ops/`) |
| SOC workflow (29 Dec 2026) | Parsers for Linux sign-in, web access, Windows and Wazuh logs; detection rules ([docs/detection-rules.md](docs/detection-rules.md), `backend/app/detection/`); alerts; cases with owner, notes and verdict; response center with dry run; incident report that an auditor can check (`backend/app/cases/`); dashboard in four areas; [acceptance run](docs/demo-runs/2026-12-29-soc-acceptance.md) of 17 steps (`tools/acceptance/`) |

Not built yet (later weeks of the roadmap):

- real-model reports inside the app: the analysis job runs with the deterministic `stub` model until compute is available (`openai_http` and `hpc_batch` are built; `hpc_batch` is tested on a fake cluster only);
- live log collection: ICD reads uploaded files, also the alert file of Wazuh;
- real response actions;
- the 30-second reminder (OD-19).

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) with the WSL 2 backend (Windows), or Docker Engine with the Compose plugin (Linux)
- [Git](https://git-scm.com/)
- Python 3.12, only if you run lint and tests outside Docker
- [Node.js](https://nodejs.org/) 22 or later, only if you run the frontend outside Docker

## Start everything

```powershell
git clone https://github.com/gradproject27/icd-platform.git
cd icd-platform
Copy-Item .env.example .env      # Linux/macOS: cp .env.example .env
docker compose up --build --detach --wait
docker compose exec api python -m app.auth create-user admin --role system_administrator
```

Change both database passwords in `.env` first. Never commit `.env`. The last command prints a first password once; sign in at http://localhost:8080, choose your own, and create the other accounts on the Users page.

| Service | What it is | URL |
|---|---|---|
| `migrate` | runs once at each start: applies the migrations as the database owner and gives the application its limited account | none |
| `api` | FastAPI backend | http://localhost:8000/health (`/docs` only with `ICD_AUTH_MODE=dev`) |
| `worker` | runs upload (ingest) jobs from the Postgres queue and expires response windows on its own thread; no way out to the internet | none |
| `worker-ai` | runs the AI analysis jobs, so a slow model never delays an upload | none |
| `db` | PostgreSQL 17 | internal only (`docker compose exec db psql -U icd icd`) |
| `web` | React dashboard on the real API (the dev-only stub is optional, see [Frontend](#frontend)); nginx also proxies `/api` and `/ws` to `api` | http://localhost:8080 |

Startup order is enforced by healthchecks: `db` becomes healthy, then `migrate` applies the migrations and ends, then `api` starts, then `worker`, `worker-ai` and `web` once `api` is healthy. `api` and the workers share the `uploads` volume. Check the state with `docker compose ps`. Every running service should show `(healthy)`.

Stop with `Ctrl+C`, then `docker compose down`. Add `--volumes` to wipe the database.

## Lint and tests

```powershell
cd backend
python -m venv .venv             # Windows: use py if python opens the Microsoft Store
.venv\Scripts\Activate.ps1       # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
cd ..
ruff check .
ruff format --check .
cd backend
pytest -q
```

Expected result without a database: **1748 passed, 432 skipped**. The skipped tests need PostgreSQL (`/health` against a real database, the upload API and the worker); they need `DATABASE_URL` with the migrations applied (`alembic upgrade head`) and run in CI. With a database the result is **2180 passed**, measured on 29 Dec 2026. The frontend suite (`npm test`) has **483** tests.

The tests cover:

- the health check, with the database reachable and unreachable;
- the LLM mock: schema-valid output, citations limited to the input event IDs, deterministic output;
- the AI1 analysis layer: a good sample output becomes a valid report, 15 broken outputs each fail for the intended check (including a different risk score or level), confidence, mapping, prompts v0 to v2 and the benchmark harness (stub backend, flagged-event coverage, the request it sends to an OpenAI-compatible server, the prompt version and thinking setting); Week 2: the five test packages are current, every reference answer meets its expectations, the HPC output file and runner, the Incident fields C5 reads, the metrics and the evaluation script; Week 3: prompt v2 and its markup removal, the schema retry and failed analyses (none freezes), grounding counts, the 20-package grounding set, the report cache (memory, file and database), the model backends against a local test server, the runbook command and the re-check of recorded cluster answers;
- every contract, with valid payloads and with invalid payloads that must be rejected;
- schema drift: the committed JSON Schemas must match the models, and the examples must match the schemas;
- the dataset label mapping (`contracts/label-mapping.json`): every value maps to a valid `EventLabel` status, and every source is in the licence register;
- the API shapes in `docs/api/` (schema drift, one valid example per state, consistency rules);
- the upload API (202 at once, refused files store nothing, file names never used as paths) and the worker (end-to-end ingest, quarantine and counts, every failure reason, a crashed worker's job retried from scratch, `worker_lost` after 3 attempts);
- the response engine (C5): every transition of the lifecycle table, each freeze precondition, targets and catalogue lookup, the simulated executor (no import that can reach a network), and with PostgreSQL and a fake clock: early decision, expiry, decision at the deadline, failed report, low confidence, reject, no match, simulated failure, double and concurrent expiry, worker restart, authorization and the append-only audit trail;
- login, sessions, lockout, Origin check and the whole permission matrix, every route against every role; the asset register; the safety gate; the audit chain, with tampering; and one upload followed to closure through the API (`tests/e2e`);
- the detection rules (each fires on its attack and stays silent on normal lines), cases, and an attack followed from the log file to a checked report.

CI (`.github/workflows/ci.yml`) runs five jobs on every pull request and every push to `main`:

| Job | What it does |
|---|---|
| `lint` | `ruff check .` and `ruff format --check .` |
| `test` | `alembic upgrade head` and `pytest` against a PostgreSQL service |
| `frontend` | in `frontend/`: `npm ci`, contract types drift check, ESLint, type check, Vitest, production build |
| `secret-scan` | gitleaks over the full git history |
| `compose-smoke` | starts the stack, waits for every healthcheck, calls `/health`, checks the migration revision and that the worker started the response expiry loop, checks that `web` serves the dashboard and proxies `/api/health`, then runs the C1 Week 2 demo through nginx (`tools/c1/week2_demo.py`: the fixture and the UNSW-NB15 sample, quarantined records, a failure with a reason, refused files) and a worker crash test (stop the worker, upload, the job waits `queued`, start the worker, the job finishes `done`) |

## Frontend

The dashboard (C4) is a React + Vite + TypeScript app in `frontend/`. It only presents data: risk values, deadlines and decisions always come from the backend.

```powershell
cd frontend
npm ci
npm run dev
```

`npm run dev` needs the API on port 8000, for example `docker compose up db api`. Open http://localhost:5173. The browser only calls its own origin: the Vite dev server proxies `/api` and `/ws` to `http://localhost:8000` (with `/api` removed), and in Docker nginx does the same, so no CORS is needed ([auth-and-threat-model.md, A2.14](docs/auth-and-threat-model.md#a214-same-origin-for-dashboard-and-api)).

Checks (the same ones CI runs):

```powershell
npm run contracts:check
npm run lint
npm run typecheck
npm test
npm run build
```

The TypeScript types of the six contracts in `frontend/src/api/contracts/` are generated from `contracts/schemas/` and never edited by hand. The types of C1's API shapes (upload, job, dataset list, error) in `frontend/src/api/c1/` are generated the same way from `docs/api/schemas/`, and kept apart from the contracts. After C3 or C1 changes a schema, run `npm run contracts:gen` and commit the result; `npm run contracts:check` fails CI if either folder is out of date.

**Upload page (Week 2).** `/upload` runs on C1's real upload and job API ([docs/api-upload-jobs.md](docs/api-upload-jobs.md)): choose a dataset source from `GET /datasets` and a file, follow the upload percentage, then the job's processing steps and intake counts (records read, events stored, labelled, unlabelled, quarantined) until it is done or failed. The job ID is kept in the URL (`/upload?job=<job_id>`), so a refresh keeps following the same job and never uploads again. All network code is in `frontend/src/api/`: `request()` for JSON calls and `uploadFile()` (XMLHttpRequest, for upload progress and without the 5-second timeout) for the file. To try it, run the whole stack with `docker compose up --build` and open http://localhost:8080/upload; the `fixture` dataset (for example `fixtures/correlation/events.json`) and `unsw-nb15` (for example `fixtures/ingest/unsw-nb15-sample.csv`) have parsers.

**Incident list (Week 2, stub until Step 8).** `/incidents` lists incidents with time, entities, type, risk, state and analysis status, sorted and filtered in the browser; the filters and the sort stay in the URL (`?level=high&state=awaiting_human_decision&sort=risk`). For offline work and tests, a **dev-only stub server** answers `GET /incidents` and `GET /incidents/{id}` (shape `IncidentSummary` in `frontend/src/api/proposed.ts`, proposed for C3, not a contract) with 13 example incidents, one per incident in C3's correlation fixtures. Every stub answer carries `X-ICD-Stub: 1`, and the page then shows "STUB DATA: scores and states are examples, not C3 results"; the risk values are hand-written placeholders, not C3's scoring. Run `npm run stub:server` (port 8001; add `-- --api http://localhost:8000` to forward every other path, such as uploads, to the real API) and `npm run dev:stub`, then open http://localhost:5173/incidents. `npm run stub:build` regenerates `frontend/dev/stub-data/incidents.json` from the fixtures and the hand-written `overlay.json`; a test fails if it is out of date. The app never imports the stub data: only the proxy target changes.

**Pending decision (Week 2).** `/incidents/:id/decision` shows the response window's countdown from the server's `deadline_at`, the simulated isolation during a freeze, the recommended catalogue scenario, and the three options of [response-workflow-spec.md, section 8](docs/response-workflow-spec.md#8-the-three-analyst-options) with an optional comment and a confirmation step; then the recorded decision, or the server's refusal (409 window expired, 403 not allowed). A compact header shows the incident's ID, state, type, risk, event times and entities (decision D10). After approve or select, the recorded decision carries a simulated `ResponseAction` (the contract as is); the page follows it once a second from Approved to Simulated, succeeded, and the incident to Resolved. A reject during a freeze shows that the simulated isolation was released. The confirmation and the result say that the action is simulated; no real system is changed. The decision endpoints (`GET /incidents/{id}/decision`, `POST /incidents/{id}/decisions`) and the summary's `recommended_scenario_id` are **proposed for C5** in `frontend/src/api/proposed.ts`, not contracts; until C5 builds them, the stub server answers them in memory (`decided_by` is `stub-analyst`, as there is no login yet). Started from the command line, the stub server opens a 60-second window for `inc-stub-01` (`-- --no-window` to skip it, `-- --window-seconds 10` for a shorter one, `-- --execute-ms 3000` for the delay before a simulated action succeeds; `curl.exe -X POST http://localhost:8001/dev/response-windows/inc-stub-01` to open it again). The recommended scenarios are hand-picked placeholders, not C5's catalogue lookup.

**On the real API (Step 8).** With the API's incident endpoints ([docs/api-incidents.md](docs/api-incidents.md)), `npm run dev` (or the Docker stack) shows real data and the STUB banner never appears:

- `/incidents`: every stored incident from `GET /incidents`, with its entities and the status C5's engine tracks.
- `/incidents/:id`: the incident detail (wireframes 4.4): header, risk score, risk level and confidence in three separate boxes, C3's factor table with each factor's reason and the strongest evidence, and the related events as a timeline (oldest first, offset from the first event, FLAGGED or context, linked by which keys, host, IPs, user, label). "Show original record" reads the uploaded line the event came from.
- `/incidents/:id/report`: the AI report panel (wireframes 4.5): summary, attack sequence, findings by category, cited event IDs (each a link to the event on the detail page), explanation (`risk_justification`), weaknesses, impact, mitigations (advice only, never buttons) and uncertainty, with risk score, risk level and confidence in separate boxes. It says "No AI report yet" until the analysis job has stored one.
- `/incidents/:id/decision`: the countdown on the real WebSocket and the server's `deadline_at`, and the decisions sent to C5's engine (`decided_by` is the signed-in user). Without an open window it also offers "No response needed" (`no_action`, comment required); on an escalated incident it offers approve, select and no response needed, never reject. Other roles see it read-only.

**Step 8 views ([docs/c4-step8-views-decisions.md](docs/c4-step8-views-decisions.md), S8-D8 to S8-D16).** Every view reads the API; none has example data of its own. The role comes from `GET /me`. The dashboard hides what a role may not use; the server checks every request against the same matrix.

| View | Path | Reads | Who sees it |
|---|---|---|---|
| Notifications | header button, toasts | `GET /notifications` every 3 s (C5's `notification.sent` records); the "read up to" marker in `localStorage` | everyone, filtered to the recipient roles |
| Investigation Queue | `/review` | `GET /incidents`: Medium, High below 0.75 and Low incidents awaiting a decision with no timer, oldest first; Escalated as a fourth group | everyone who may read incidents; Escalated for Security Analyst and Security Manager |
| Audit trail | `/incidents/:id/audit` | `GET /incidents/{id}/audit`, filters by event group, actor and result in the URL; simulated actions named as such | Security Analyst, Security Manager, Auditor, Platform Administrator |
| Explanation | `/incidents/:id/explanation` | the incident, its events, its audit trail (C5's freeze-gate record) and the report: why this score, why these events, why a window or none | everyone |
| Settings | `/configuration` | `GET /incidents`: risk and correlation configuration versions in use; the fixed 60 s window and catalogue v0. No thresholds: the API does not serve them | every role |
| Assets & Hosts | `/assets` | `GET /assets` and its history; the company and its services; edit and CSV import | every role; Risk Owner and Platform Administrator edit; Risk Owner confirms the impact |
| Alerts | `/alerts`, `/alerts/:id` | `GET /alerts` | everyone who may read incidents |
| Cases | `/cases` | `GET /incidents` by owner, verdict and state | the same |
| AI analysis | `/ai-analysis` | `GET /incidents` by analysis state | the same |
| Response center | `/responses` | `GET /response-actions`, `GET /containments` | the same |
| Incident report | `/incidents/:id/case-report` | `POST /incidents/{id}/report-export` | Security Analyst, Security Manager, Auditor |
| Detection rules | `/rules` | `GET /detection/rules` | every role |
| Risk Register | `/risk-register` | `GET /risk-register`; treatments, signed acceptance, closing | Analyst, Manager, Risk Owner, Auditor read; a second Risk Owner signs |
| Response Team | `/response-team` | `GET /csirt`; roles, deputies, how to reach them | Who may read incidents; Manager changes it |
| Governance | `/governance` | `GET /governance` and its parts: standards, mappings, regulations, policies, AI models, budget, recovery | Manager, Risk Owner, Auditor, Administrator read |
| Blind Rating | `/blind-rating` | `GET /rating-rounds`; people rate incidents without ICD's level | Analyst, Manager, Risk Owner rate; Auditor reads |
| Audit log | `/audit-log` | `GET /audit/records`, `GET /audit/verification` | Auditor and Platform Administrator |
| Users | `/users` | `GET /users` | Platform Administrator |
| Entity graph | `/incidents/:id/graph` | `GET /incidents/{id}/events`: events against the hosts, users and IPs they name, in plain SVG, with a table of every line | everyone |

The 25 pages added on 29 December 2026 (Hunt, Threat Intel, Playbooks, Connectors, Copilot, Compliance and others) are listed with their API and roles in [docs/console.md](docs/console.md).

| Page | Backend | Run |
|---|---|---|
| all pages | the real API | `npm run dev` with the API on port 8000, or `docker compose up --build` and http://localhost:8080 |
| list and decision on example data | the dev-only stub server | `npm run stub:server` and `npm run dev:stub` |

**Countdown prototype (T1-11).** The pending-decision page shows the response window's countdown from the server's `deadline_at`; the browser never runs its own 60-second timer. Until the backend has response windows, a local test server plays its role: `npm run countdown:server` (port 8001, `-- --skew-ms 90000` to skew its clock), `npm run dev:countdown` (the dev server proxied to it), and `npm run countdown:measure` (accuracy table). See [docs/countdown-prototype.md](docs/countdown-prototype.md).

## Health check

`GET /health` runs `SELECT 1` against the database:

| Database | Status | Body |
|---|---|---|
| reachable | 200 | `{"status":"ok","database":"ok"}` |
| unreachable | 503 | `{"status":"degraded","database":"unavailable"}` |

The engine is created on first use, so the app starts even when `DATABASE_URL` is unset.

## Upload a file

`POST /uploads` stores the file, queues a job and answers **202** with a job ID at once; the worker processes it. With the stack running:

```bash
export ICD_COOKIE=$(ICD_USER=analyst ICD_PASSWORD=... python tools/c1/login.py)
curl -H "Cookie: $ICD_COOKIE" -H "Origin: http://localhost:8080" -F dataset_id=fixture -F file=@fixtures/correlation/events.json http://localhost:8080/api/uploads
curl -H "Cookie: $ICD_COOKIE" http://localhost:8080/api/jobs/<job_id>
curl -H "Cookie: $ICD_COOKIE" "http://localhost:8080/api/uploads/<upload_id>/events?label_status=flagged"
```

The job goes `queued`, `running` (with a `stage`), then `done` with the intake counts (records read, flagged, unflagged, unlabelled, quarantined), or `failed` with a reason code. The last stage, `correlating`, runs C3's correlation over the stored events and stores the upload's incidents ([docs/incident-storage.md](docs/incident-storage.md)); the job is `done` only once they are stored. A job never stays `running`: if the worker dies, the job is retried, and after 3 attempts it fails with `worker_lost`. Every endpoint, state and error code, with examples, is in [docs/api-upload-jobs.md](docs/api-upload-jobs.md).

**Demo.** With the stack running, `python tools/c1/week2_demo.py` (standard library only) uploads the fixture and C2's UNSW-NB15 sample and watches their jobs, lists quarantined records, shows a dataset without a parser failing with a reason, and shows refused files. It ends with `every step behaved as expected` (exit code 0) or says what failed. CI runs the same script through nginx. To show a worker crash by hand: `docker compose stop worker`, upload a file (the job stays `queued`), `docker compose start worker`, and the job finishes `done` within a few seconds.

The parsers are registered in `backend/app/ingest/registry.py` and described in [docs/ingestion.md](docs/ingestion.md); an upload for another dataset is stored and its job fails with `no_parser`. To run the UNSW-NB15 parser on a local file without the stack: `cd backend` then `python -m app.ingest.cli unsw-nb15 <path>/UNSW-NB15_1.csv`. Files are limited to 512 MB (`MAX_UPLOAD_MB`) and `.csv .json .jsonl .log .txt`.

**Correlation report (C3, Week 3).** `cd backend` then `python -m app.correlation.report unsw-nb15 <path>/UNSW-NB15_1.csv --out correlation-report` correlates a dataset file with the size cap (500 events per incident, larger groups cut at their largest time gap), scores every incident and writes `report.json` (size distribution, splits, over-merge markers, risk levels) and `incidents.csv`, counts only and no addresses. No database is needed. See [docs/correlation-and-risk-design.md](docs/correlation-and-risk-design.md), section 7.4.

**Evidence packages (C2, Week 3).** `backend/app/evidence/` builds the masked `EvidencePackage` the AI receives for one incident: up to 50 events, flagged first, then the nearest context; host, IP and user values replaced by per-incident tokens (`host-01`, `ip-01`, `user-01`) before anything leaves the app host. Try it with `cd backend` then `python -m app.evidence.cli ../fixtures/correlation/events.json`. See [docs/evidence-package.md](docs/evidence-package.md).

## Shared contracts

ICD's components exchange six contracts: **Event**, **Incident**, **EvidencePackage**, **AnalysisReport**, **ResponseAction** and **AuditRecord**. C3 owns them. They were **frozen at M1 (25 Nov 2026)** and are now at version 1.6 (`SCHEMA_VERSION` `"1.0"` in `backend/app/contracts/common.py`; 1.1 to 1.6 only added optional fields and values). Changes follow the change rule in [contracts/README.md](contracts/README.md).

| What | Where | Edited by hand |
|---|---|---|
| Pydantic v2 models (the source of truth) | `backend/app/contracts/` | yes |
| JSON Schemas, one per contract | `contracts/schemas/<name>.schema.json` | **no, generated** |
| One valid synthetic example per contract | `contracts/examples/<name>.example.json` | yes |

Python code imports the models from `app.contracts`. Other languages read the JSON Schemas. Nobody redefines the contracts.

After any model change, regenerate the schemas and commit the changed files:

```powershell
cd backend
python -m app.contracts.export
```

A drift test (`backend/tests/contracts/test_schemas.py`) fails CI if a committed schema differs from what the models generate.

After the freeze, a contract change goes through a PR reviewed by C3, lists the affected contracts, regenerates the schemas, and bumps the version if it is not backward compatible. The full rule is in [contracts/README.md](contracts/README.md), and every field is described in [docs/contracts-v1.md](docs/contracts-v1.md).

## LLM adapter

Everything that needs an incident explanation depends on the `LLMAnalyzer` protocol in `backend/app/llm/adapter.py`, never on a concrete backend. `LLMAnalyzer.analyze(evidence)` takes an `EvidencePackage` and returns an `AnalysisReport`, both from `app.contracts`:

```python
from app.llm.adapter import get_analyzer, uncited_event_ids

report = get_analyzer().analyze(evidence)  # EvidencePackage -> AnalysisReport
assert uncited_event_ids(report, evidence) == []  # every cited event ID must exist in the evidence
```

`uncited_event_ids` checks the citations of every finding and every sequence step.

Real backends will pass the model's text to `run_analysis` in `backend/app/analysis/` (AI1), which parses it, runs the grounding checks, computes the confidence and maps it onto `AnalysisReport`; see [docs/ai1-analysis-design.md](docs/ai1-analysis-design.md).

`get_analyzer()` picks the backend from `LLM_BACKEND`. Only `mock` exists for now; any other value raises `ValueError`. `MockAnalyzer` (`backend/app/llm/mock.py`) is deterministic, with no clock, randomness or network. It cites only event IDs that are in the evidence, marks its text `[MOCK]` and its recommendations `[SIMULATED]`, so the rest of ICD runs with no LLM or HPC.

## Response engine

The response engine (C5, `backend/app/response/`) decides when an incident freezes, holds the 60-second deadline in PostgreSQL and runs only simulated actions, with an audit record for every step. It follows [docs/response-workflow-spec.md](docs/response-workflow-spec.md); how to call it is in [docs/response-engine.md](docs/response-engine.md).

- **Freeze** only when the analysis is valid, the risk level is High (`is_high` from C3) and the confidence is at least 0.75 (`response.toml`). Otherwise the incident waits for a human with no timer, and the reasons are audited.
- **Deadline** = database time + 60 s, stored in `response_windows`. The dashboard only displays it.
- **Safety gate** (`safety.py`): a critical, protected, unknown or ambiguous target is never acted on without a person; its expired window escalates.
- **Expiry** runs on its own thread in the `worker` container and closes each window exactly once (conditional update); a lost race writes `expiry_duplicate_ignored`.
- **Executor**: S1 to S4 are simulations. Every action and its audit record carry `SIMULATED`, and the `audit_records` table refuses UPDATE and DELETE.

## Database migrations

The schema is managed by [Alembic](https://alembic.sqlalchemy.org/) in `backend/migrations`. The URL always comes from `DATABASE_URL`; it is never written in `alembic.ini`. The `migrate` service runs `alembic upgrade head` before the `api` starts, so `docker compose up` always brings the schema up to date.

Revision `0001` is the empty baseline, `0002` adds uploads, jobs, stored events and quarantined records (C1), and `0003` adds the response engine's tables: lifecycle state, status history, response windows, simulated actions and the append-only audit trail (C5), `0004` adds C2's masking maps, `0005` adds stored incidents and their event links (C1, [docs/incident-storage.md](docs/incident-storage.md)), and `0006` adds the stored AI reports, which are also the report cache (AI1, [docs/ai1-week3-analysis.md](docs/ai1-week3-analysis.md) section 8). `0011` adds retry waits and the parts of the confidence, `0012` the asset register, `0013` the audit chain, `0014` accounts and sessions, `0015` alerts, cases and notes, and `0016` names the incident that another one continues.

Add ORM models as subclasses of `app.db.Base`, then create a revision:

```powershell
docker compose exec api alembic revision --autogenerate -m "add incidents table"   # then review the file
docker compose run --rm migrate   # the application's own account may not change the schema
docker compose exec db psql -U icd -d icd -tAc "SELECT version_num FROM alembic_version"
```

Files written inside the container are not on your disk, so you can also run Alembic from `backend/` with your venv and `$env:DATABASE_URL` pointing at a reachable database.

## Documentation

| File | Owner | Task | What it is |
|---|---|---|---|
| [docs/product/](docs/product/PRODUCT_STRATEGY.md) | All | Dec 2026 | Strategy, competitors, positioning, market validation, architecture, roadmap, status, security model, installation, tests, team contributions; the AiSOC study, capability map and plan |
| [docs/user-guide.md](docs/user-guide.md) | All | Dec 2026 | How to work with ICD in the browser, for every role |
| [docs/detection-rules.md](docs/detection-rules.md) | All | Dec 2026 | The 17 rules: what they find, when they are wrong, how to change them |
| [docs/demo-runs/2026-12-29-soc-acceptance.md](docs/demo-runs/2026-12-29-soc-acceptance.md) | All | Dec 2026 | The 17-step acceptance run with its results |
| [docs/asset-register.md](docs/asset-register.md) | All | Dec 2026 | The asset register: fields, CSV import, how an event finds its asset |
| [docs/how-to-run-prototype.md](docs/how-to-run-prototype.md) | C1 | Week 4 | How to run the prototype: start the stack, reset, demo paths A and B, the UNSW demo slice, troubleshooting |
| [docs/demo-runs/2026-11-24-paths-a-b.md](docs/demo-runs/2026-11-24-paths-a-b.md) | All | Week 4 (task 25) | Rehearsal record of demo paths A and B through the browser, with the audit rows |
| [docs/demo-runs/2026-11-26-workstation-replay.md](docs/demo-runs/2026-11-26-workstation-replay.md) | AI1 | Week 4 (tasks 25, 31) | Prototype run on the faculty workstation (rootless Podman) with the 27B model's replayed answers: fixture 13 of 13 analysed, incident A freezes, path B completes; UNSW demo slice 6 of 6 analysed, none freezes |
| [docs/contracts-v1.md](docs/contracts-v1.md) | C3 | T1-07 | Shared data contracts v1: every field of the six contracts, decisions applied, review questions |
| [docs/risk-register.md](docs/risk-register.md) | C3, C5 | Dec 2026 | Risk register: the four treatments, acceptance signed by a second person |
| [docs/after-the-incident.md](docs/after-the-incident.md) | C5 | Dec 2026 | Breach clock, response team, review, times, record for a GRC tool |
| [docs/governance.md](docs/governance.md) | C3, C5 | Dec 2026 | Laws and standards, mappings, policies, AI models, budget, recovery sites, contract check |
| [docs/blind-rating.md](docs/blind-rating.md) | C3 | Dec 2026 | How people check ICD's risk levels, and what the figures mean |
| [docs/correlation-and-risk-design.md](docs/correlation-and-risk-design.md) | C3 | T1-08 | Correlation and risk score design: relatedness keys, time window, grouping, risk formula, evaluation |
| [docs/response-workflow-spec.md](docs/response-workflow-spec.md) | C5 | T1-13 | Response workflow specification: lifecycle states, transitions, freeze, 60-second window, simulated catalogue |
| [docs/response-engine.md](docs/response-engine.md) | C5 | Week 2 | Response engine v0: how to call it, tables, clock, expiry worker, what C4 reads, decisions D1 to D12 |
| [docs/auth-and-threat-model.md](docs/auth-and-threat-model.md) | C5 | T1-14 | Authentication approach and MVP threat model: sessions, roles and permissions, threats TM-01 to TM-13 |
| [docs/dataset-profile.md](docs/dataset-profile.md) | C2 | T1-05 | Dataset profile: inventory, field mapping to the Event contract, labels, data quality, ground truth, first development subset |
| [docs/dataset-licence-register.md](docs/dataset-licence-register.md) | C2 | T1-06 | Licence register: licence or terms per source, evidence, redistribution, citation, status; rules for using the data |
| [contracts/label-mapping.json](contracts/label-mapping.json) | C2 | T1-06 | Label mapping v1: every dataset label value mapped to an `EventLabel` status |
| [docs/wireframes.md](docs/wireframes.md) | C4 | T1-12 | Low-fidelity dashboard wireframes: every screen with its loading, empty and error states, the simulation wording rule |
| [docs/countdown-prototype.md](docs/countdown-prototype.md) | C4 | T1-11 | Server-driven countdown prototype: offset maths, test server, accuracy results, what the real backend must provide |
| [docs/ai1-analysis-design.md](docs/ai1-analysis-design.md) | AI1 | T1-09 | AI analysis design: HPC feasibility, batch vs. service, model pinning and licence, run record, LLM output v0 mapping, answers to the T1-09 review questions, valid analysis and confidence, prompt v0, validation |
| [tools/ai1/README.md](tools/ai1/README.md) | AI1 | | HPC probe, model benchmark and the runbook command: how to run them on the cluster and locally with Ollama |
| [docs/ai1-report-schema.md](docs/ai1-report-schema.md) | AI1 | Week 2 | AI report schema v1: evidence file, HPC output file and runner for C1, report and Incident fields for C5, evaluation metrics E1 to E11, the five test incidents |
| [docs/ai1-week3-analysis.md](docs/ai1-week3-analysis.md) | AI1 | Week 3 | Report schema v2 (AnalysisReport 1.3 with grounding counts), prompt v2 and injection hardening, schema retry and failure handling, the 20-incident grounding validation, the report cache, evaluation and ablation design, decisions AI1-W3-D1 to D9 |
| [docs/ai1-runbook.md](docs/ai1-runbook.md) | AI1, for C2 | Week 3 | How to run the AI analysis without AI1: backend, model, package, run, schema check, grounding review, dry-run record |
| [docs/ai1-demo-replay.md](docs/ai1-demo-replay.md) | AI1 + C2 | Week 4 (task 31) | Demo fallback without the cluster: record the 27B model's answers for the demo files, replay them through the normal checks; decisions AI1-W4-D1 to D4 |
| [docs/ai1-llm-opinion.md](docs/ai1-llm-opinion.md) | AI1, for C3 | risk-v1 | LLM opinion `p_llm` per evidence group for C3's event confidence: label-blind view, samples or logprob, Platt calibration, output format, decisions AI1-OP-D1 to D6 |
| [docs/ai1-runs/README.md](docs/ai1-runs/README.md) | AI1 | | Model-run records, failures included, with the raw answers and what each run showed: seven local runs (`llama3.2:3b`, Qwen3-4B-Instruct; runs 6 and 7 are the Week 2 evaluation), the 27B model on the faculty cluster with prompts v0 and v1 (runs 8 and 9), and Qwen3-4B with prompt v1 (run 10) |
| [docs/ingestion.md](docs/ingestion.md) | C2 | Week 2 | Ingestion: UNSW-NB15 parser, field mapping, normalizer rules, event types, quarantine reason codes, intake summary, original-record link |
| [contracts/event-types.json](contracts/event-types.json) | C2 | Week 2 | `event_type` vocabulary and the source column each dataset maps it from |
| [docs/incident-storage.md](docs/incident-storage.md) | C1 | Week 3 | Incident storage: `incidents` and `incident_events` tables (migration 0005), `store_incidents()` for C3, `correlate_upload()`, open decisions D1 to D3 |
| [docs/api-upload-jobs.md](docs/api-upload-jobs.md) | C1 | Week 2 | Upload, job status and analysis API: endpoints, request and response examples for every state, error codes, parser interface for C2 |
| [docs/api-incidents.md](docs/api-incidents.md) | C4 (wiring), C1, C5 | Step 8 | Incident, events, original record, report, audit, response-window and decision endpoints and the WebSocket the dashboard uses; error codes; gaps |
| [docs/github-setup.md](docs/github-setup.md) | C1 | | GitHub setup: manual steps to create the repo, add members and protect `main` |
| [docs/scope-change-note.md](docs/scope-change-note.md) | C1 | T1-02 | Scope-change note: roadmap vs. approved specification, for the supervisor (draft, not yet sent) |
| [contracts/README.md](contracts/README.md) | C3 | T1-07 | Where the contract models, schemas and examples live; how to regenerate; change rule |
| [CONTRIBUTING.md](CONTRIBUTING.md) | C1 | | Branch names, pull requests, ownership and rules |

## Open team decisions

These are written down but not yet agreed:

| Decision | Who | Where |
|---|---|---|
| Review of EvidencePackage and AnalysisReport (T1-09): AI1's answers are written, C3 to agree | AI1, C3 | [ai1-analysis-design.md, section 6](docs/ai1-analysis-design.md#6-report-schema-llm-output-v0-mapped-onto-analysisreport-10) |
| Agreement on each contract: Event and EvidencePackage (C2); ResponseAction, AuditRecord and Incident (C5); Incident (C1) | C2, C5, C1 | [contracts-v1.md, section 7](docs/contracts-v1.md#7-agreement-checklist) |
| Response window API for the dashboard: REST and WebSocket paths, one socket per incident or per user, reads after a refresh. The countdown prototype already follows spec section 7 | C1, C5 | [countdown-prototype.md, sections 7 and 8](docs/countdown-prototype.md#8-open-questions-for-c1-and-c5) |
| API shapes the screens need: upload stages, event details, risk factor labels, decision type | C1, C2, C3, C5 | [wireframes.md, section 6](docs/wireframes.md#6-open-questions) |
| C4's proposed shapes: `IncidentSummary` with entities and `recommended_scenario_id` (C3), and the decision call `POST /incidents/{id}/decisions` with `GET /incidents/{id}/decision` (C5) | C3, C5 | [frontend/src/api/proposed.ts](frontend/src/api/proposed.ts), PR #23 |
| Which CSV dataset (UNSW-NB15 or CIC-IDS2017), and Precinct6 used as an agreement check only, not ground truth | Whole team | [dataset-profile.md, section 10](docs/dataset-profile.md#10-open-questions-and-review) |
| Unresolved dataset licences (OTRF, EPSS, CIRCL, NVD) and which NIST resource the data plan means | C2, whole team, supervisor | [dataset-licence-register.md, section 4](docs/dataset-licence-register.md#4-open-licence-questions) |
| Analysis confidence and valid-analysis rules for the freeze: AI1's proposal is written, C5 to agree | AI1, C5 | [ai1-analysis-design.md, section 7](docs/ai1-analysis-design.md#7-valid-analysis-and-confidence-response-spec-section-5) |

Each document also marks its own proposals "(proposed, needs team agreement)", for example transition T16 "no response needed" in the response workflow. They are listed in each document's open questions:

- [contracts-v1.md, section 9](docs/contracts-v1.md#9-open-questions)
- [correlation-and-risk-design.md, section 15](docs/correlation-and-risk-design.md#15-review-and-open-questions)
- [response-workflow-spec.md, section 13](docs/response-workflow-spec.md#13-agreement-checklist-and-open-questions)
- [auth-and-threat-model.md, Part C](docs/auth-and-threat-model.md#part-c-open-questions)
- [dataset-profile.md, section 10](docs/dataset-profile.md#10-open-questions-and-review)
- [wireframes.md, section 6](docs/wireframes.md#6-open-questions)
- [countdown-prototype.md, section 8](docs/countdown-prototype.md#8-open-questions-for-c1-and-c5)
- [ai1-analysis-design.md, section 10](docs/ai1-analysis-design.md#10-open-questions)
- [api-upload-jobs.md, section 8](docs/api-upload-jobs.md#8-open-questions)

## Branches and pull requests

The rule for `main` (branch protection is not switched on at the moment, see [status](docs/product/IMPLEMENTATION_STATUS.md)): every change goes through a PR with one approval and green CI. Branch names follow `feature/c2-parser`. See [CONTRIBUTING.md](CONTRIBUTING.md) for the full rules and [docs/github-setup.md](docs/github-setup.md) for how the repo was configured.

## Project structure

```
icd-platform/
├── backend/
│   ├── app/
│   │   ├── main.py       FastAPI app, /health, upload size guard
│   │   ├── db.py         lazy SQLAlchemy engine, DeclarativeBase
│   │   ├── models.py     tables: uploads, jobs, events, quarantined_records
│   │   ├── settings.py   upload dir, size limit, worker timings (from the environment)
│   │   ├── storage.py    uploaded files on the shared volume
│   │   ├── api/          upload, job and event endpoints, their shapes (schemas.py) and export.py
│   │   ├── ingest/       parser interface and registry, fixture parser (C1); UNSW-NB15 parser, normalizer, labels, event types, intake CLI (C2)
│   │   ├── jobs/         Postgres job queue and the ingest job
│   │   ├── worker/       the worker process: python -m app.worker
│   │   ├── detection/    the detection rules (rules.toml), the engine and the alerts
│   │   ├── cases/        owner, notes, verdict and the incident report
│   │   ├── contracts/    the six shared Pydantic contracts v1 (owned by C3) and export.py
│   │   ├── analysis/     AI1: LLM output v0, prompts v0 to v2, grounding check, confidence, mapper, service, backends, cache, stored reports
│   │   ├── response/     C5: lifecycle table, freeze check, catalogue (response.toml), simulated executor, engine, expiry loop
│   │   └── llm/          LLMAnalyzer protocol (adapter.py) and MockAnalyzer (mock.py)
│   ├── migrations/       Alembic environment and revisions (0001 baseline, 0002 uploads and jobs, 0003 response engine, 0004 masking maps, 0005 incidents, 0006 AI reports)
│   ├── alembic.ini
│   └── tests/            health, LLM mock, label mapping, contracts/, api/ (shapes), jobs/ (upload API and worker), analysis/ (AI1), response/ (C5), ingest/ (C2 parser)
├── frontend/             React + Vite + TypeScript dashboard (C4)
│   ├── src/              pages, components, API client, generated contract types, countdown
│   ├── dev/              countdown test server and accuracy script (dev and test only)
│   └── nginx.conf        serves the build and proxies /api and /ws to api
├── contracts/            owned by C3
│   ├── schemas/          generated JSON Schemas, one per contract
│   ├── examples/         one valid synthetic example per contract
│   ├── ai1/              AI1's own generated schemas (LLM output, HPC output file, expected incident)
│   ├── label-mapping.json  dataset labels to EventLabel (owned by C2)
│   └── event-types.json    event_type vocabulary (owned by C2)
├── tools/ai1/            AI1 HPC probe, analysis runner, model benchmark, evaluation and synthetic samples
├── tools/acceptance/     the 17-step acceptance run
├── tools/c1/             week2_demo.py: the C1 Week 2 demo, also run by CI
├── docs/                 design documents and notes (see Documentation above); api/ holds the API schemas and examples
├── .github/              CI workflow and PR template
├── docker-compose.yml
├── .env.example          template for local .env (no real secrets)
├── ruff.toml             lint and format rules
└── CONTRIBUTING.md
```

## Licence

ICD's code and documentation are released under the [MIT License](LICENSE). Datasets are **not** covered: each keeps its own licence or terms (for example UNSW-NB15 is for academic research only), recorded in [docs/dataset-licence-register.md](docs/dataset-licence-register.md), and no dataset row is committed. Third-party material reproduced in the repository and its notices are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
