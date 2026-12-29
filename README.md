# ICD platform

ICD (Intelligent Cyber Defense) reads security logs, finds suspicious activity with fixed rules, joins related events into incidents, gives each incident a risk score, and lets an AI model explain it with cited evidence. A person decides what to do, and every step is kept in an audit trail.

**Every response is a simulation.** ICD never blocks an address, isolates a computer or changes an account on a real system.

![The ICD dashboard with the four sample logs](docs/images/readme/dashboard.png)

**Contents:** [Install and run](#install-and-run) · [Daily use](#daily-use) · [Settings](#settings) · [Known problems](#known-problems) · [Troubleshooting](#troubleshooting) · [Project status](#project-status) · [For developers](#for-developers) · [Documentation](#documentation)

## Install and run

You need no programming knowledge and no AI model. Everything runs in Docker on your own computer. The steps were checked on 29 December 2026 on Linux with a new, empty installation; ICD also runs with Docker Desktop on Windows. macOS was not tested.

### 1. What you need

| | |
|---|---|
| Computer | Windows 10 or 11, macOS or Linux, with 8 GB of memory or more and about 5 GB of free disk space |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | For Windows and macOS. On Windows, choose the WSL 2 option. On Linux, use [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin. Use an up-to-date version |
| [Git](https://git-scm.com/downloads) | To download ICD |
| Internet | For the first start only, to download the parts |

Start Docker Desktop and wait until it says that the engine is running. This command must end without an error:

```
docker info
```

### 2. Download ICD

Open PowerShell (Windows) or a terminal (macOS, Linux):

```
git clone https://github.com/gradproject27/icd-platform.git
cd icd-platform
```

Run all the commands below in this `icd-platform` folder.

### 3. Create the settings file

This makes your own `.env` file with two random database passwords. You do not need to remember them. Do this **before the first start**: the database keeps the first password it gets.

Windows (PowerShell):

```powershell
Copy-Item .env.example .env
$a = [guid]::NewGuid().ToString('N'); $b = [guid]::NewGuid().ToString('N')
(Get-Content .env) -replace '^POSTGRES_PASSWORD=.*', "POSTGRES_PASSWORD=$a" -replace '^ICD_APP_DB_PASSWORD=.*', "ICD_APP_DB_PASSWORD=$b" | Set-Content .env
```

macOS and Linux:

```bash
cp .env.example .env && chmod 600 .env
sed -i.bak "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/; s/^ICD_APP_DB_PASSWORD=.*/ICD_APP_DB_PASSWORD=$(openssl rand -hex 24)/" .env && rm .env.bak
```

Never share or commit `.env`. Git ignores it.

### 4. Start ICD

```
docker compose up --build --detach --wait
```

The first start downloads and builds everything, which takes several minutes. Later starts take well under a minute. Then check:

```
docker compose ps
```

`db`, `api`, `worker`, `worker-ai` and `web` must all say `(healthy)`. A sixth service, `migrate`, prepares the database and then stops; that is normal.

### 5. Create the first administrator

```
docker compose exec api python -m app.auth create-user admin --role system_administrator
```

The command prints a first password **once**. Copy it.

### 6. Sign in

1. Open **http://localhost:8080**. Write `localhost`, not `127.0.0.1` or the computer's name.
2. Sign in as `admin` with the first password, and choose your own (at least 12 characters).
3. Open **Users** and create an account for each person. You choose each first password; the person changes it at the first sign-in.

The administrator manages accounts and settings but **does not see incidents**. To look at incidents, create a **Security Analyst** and sign in with it, for example in a private browser window.

| Role | What it is for |
|---|---|
| Security Analyst | Upload logs, investigate, decide on a response |
| Security Manager | Hand out cases, close incidents, create reports |
| Risk Owner | Say which servers are important |
| Auditor | Read everything, check the audit trail |
| Platform Administrator | Accounts, assets, connectors |

### 7. Try it with the sample logs

Sign in as the Security Analyst, open **Upload**, and send these files from the folder `fixtures/logs`. They are made up, so they are safe to use.

| Choose this log source | File | You should see |
|---|---|---|
| Web server access log | `web-access.log`, server name `web-01` | 63 records read, 4 alerts |
| Linux authentication log | `linux-auth.log` | 37 read, 36 stored, 1 quarantined (on purpose), 6 alerts |
| Windows event log | `windows-events.jsonl` | 6 read, 4 alerts |
| Wazuh alerts | `wazuh-alerts.json` | 4 read, 2 alerts |

Then open **Incidents**. In a new installation there are 4: High 99, High 96, Medium 68 and Medium 64. Open one to see its timeline, risk, AI report and audit trail.

- **A 60-second countdown can start on a High incident.** If nobody decides in time, ICD escalates the incident to a person, because it does not know these servers.
- **The AI report starts with `[STUB]`.** That is a placeholder, not a real analysis. See [Use a real AI model](#use-a-real-ai-model).

What to do next is in the [user guide](docs/user-guide.md), and every page of the console is described in [docs/console.md](docs/console.md).

## Daily use

| You want to | Command, in the `icd-platform` folder |
|---|---|
| Stop ICD and keep the data | `docker compose down` |
| Start it again | `docker compose up --detach --wait` |
| See what is running | `docker compose ps` |
| Read the messages of a service | `docker compose logs api` (or `migrate`, `worker`, `worker-ai`, `web`, `db`) |
| Set a new password for someone | `docker compose exec api python -m app.auth reset-password NAME` |
| Check that nobody changed the audit trail | `docker compose exec api python -m app.audit verify` |
| **Delete everything**, accounts and incidents too | `docker compose down --volumes` |

**Update to the newest version.** Your data and `.env` stay. For an installation with data you care about, make a [backup](docs/product/ON_PREMISE_DEPLOYMENT.md#backup-and-restore) first.

```
git pull
docker compose up --build --detach --wait
```

## Settings

All settings are in `.env`, and `.env.example` explains each one. After a change, run `docker compose up --detach --wait` again.

### Ports, and a second copy

If port 8080 or 8000 is in use, change `WEB_PORT` or `API_PORT` in `.env` and open ICD at the new port.

To run a second copy beside the first, clone ICD into another folder and give its `.env` other ports **and its own name**. Without the name, both copies use the same containers and the same data.

```
COMPOSE_PROJECT_NAME=icd-second
API_PORT=8011
WEB_PORT=8091
```

### Use a real AI model

ICD detects, joins and scores incidents without a model. For real AI reports, connect a server with an OpenAI-compatible address. This example is for [Ollama](https://ollama.com/) on the same Windows or macOS computer, after `ollama pull qwen3:4b-instruct`:

```
ICD_ANALYSIS_BACKEND=openai_http
ICD_LLM_ENDPOINT=http://host.docker.internal:11434/v1/chat/completions
ICD_LLM_MODEL=qwen3:4b-instruct
ICD_LLM_JSON_SCHEMA=1
```

On Linux, use the computer's own network address instead of `host.docker.internal`, and let Ollama listen on it. This part was **not** tested with this guide. Without a graphics card a report can take many minutes, and how good a real model's reports are inside ICD has not been measured. ICD replaces the host names, addresses and user names it knows with tokens before it sends anything to the model. More: [docs/ai1-runbook.md](docs/ai1-runbook.md).

### Other computers, and live logs

ICD answers only on the computer it runs on. To let other people use it, you need HTTPS: follow [docs/product/ON_PREMISE_DEPLOYMENT.md](docs/product/ON_PREMISE_DEPLOYMENT.md), which also covers backup, upgrade and sizes. Do not put it on the open internet.

Servers can send their logs by themselves with a token from the **Connectors** page: [docs/console.md](docs/console.md#connectors).

## Known problems

Found on `main` on 29 December 2026:

| Problem | What to do |
|---|---|
| `tools/acceptance/run_acceptance.py` stops at step 11 of 17 with "the analysis did not fail" | The test script is out of date, not ICD: its second attack now joins the first incident. Steps 1 to 10 are valid |
| `ICD_ANALYSIS_BACKEND=replay` (recorded answers of the 27B model) gives no AI report: 0 of 13 incidents | Use `stub` or a real model. The recordings no longer match the evidence format |
| Some pictures in the user guide show an older design | The steps are the same; page names may differ |

## Troubleshooting

| You see | Do this |
|---|---|
| `Cannot connect to the Docker daemon`, or an error about `dockerDesktopLinuxEngine` | Start Docker Desktop and wait until the engine is running |
| Docker Desktop asks for WSL | Run `wsl --install` in PowerShell as administrator, then restart the computer |
| `set ICD_APP_DB_PASSWORD in .env` | `.env` is missing or incomplete. Do [step 3](#3-create-the-settings-file) |
| `port is already allocated` or `address already in use` | Change the [port](#ports-and-a-second-copy) |
| `migrate` ends with an error and the log says `password authentication failed` | `POSTGRES_PASSWORD` was changed after the first start. Put the old value back. If there is no data to keep, run `docker compose down --volumes` and start again |
| The build stops at `apt-get`, `pip` or `npm` | The computer must reach `deb.debian.org`, `pypi.org` and `registry.npmjs.org`. Check the internet, VPN or proxy, and start again |
| A service is not `(healthy)` | `docker compose logs migrate api worker worker-ai` |
| You are signed out at once after signing in | Open ICD as `http://localhost:8080`. If it still happens, try Chrome or Edge; other browsers were not tested |
| Sign-in is refused after several wrong passwords | Wait 15 minutes, or set a new password with `reset-password` |
| The administrator cannot see incidents | That is on purpose. Sign in as a Security Analyst |
| "Already uploaded" | The same file is already there. ICD does not count it twice |

## Project status

**The whole path runs in one `docker compose` stack:** upload of ordinary logs, parsing, 17 detection rules, alerts, correlation, risk score, AI analysis, response window, analyst decision, simulated action, case work, closure, an incident report and a tamper-evident audit trail, behind a login with five roles. What is verified, partial or missing is listed in [docs/product/IMPLEMENTATION_STATUS.md](docs/product/IMPLEMENTATION_STATUS.md).

- To install it on one computer: [Install and run](#install-and-run).
- To install it for a team: [docs/product/ON_PREMISE_DEPLOYMENT.md](docs/product/ON_PREMISE_DEPLOYMENT.md).
- To use it: [docs/user-guide.md](docs/user-guide.md).
- To show it: [docs/demo-script.md](docs/demo-script.md).
- What it is for, and what it is not: [docs/product/PRODUCT_STRATEGY.md](docs/product/PRODUCT_STRATEGY.md).

ICD never acts on a real system, and it never acts, even simulated, on a critical, protected or unregistered asset without a person.

| Workstream | On `main` |
|---|---|
| C1 | Compose stack (db, api, worker, web) with healthchecks, CI with secret scan; upload API and Postgres job queue; analysis job after correlation (`stub`, `openai_http`, `hpc_batch` backends); one-command demo reset (`tools/c1/demo_reset.py`); architecture note ([docs/prototype-architecture.md](docs/prototype-architecture.md)) |
| C2 | Dataset profile, licence register, label map; UNSW-NB15 parser, normalizer, quarantine with reasons, intake CLI; full-file run and masking of evidence; ground-truth method and indicative precision/recall ([docs/evaluation.md](docs/evaluation.md)); demo slice manifest and checksum, edge-case tool ([fixtures/demo/](fixtures/demo/README.md)) |
| C3 | Six shared contracts; correlation engine, risk score, levels and factors on every stored incident |
| C4 | React dashboard: upload, incident list, detail, AI report (with grounding), pending decision with server-held countdown, audit trail, review queue, notifications, explanation, graph and configuration views; simulated actions are named as such |
| C5 | Response workflow spec and threat model (v1); response engine: freeze gate, 60-second window, decisions, expiry selection, simulated executor, audit; UNSW testbed ranges (`response-v1`); demo script ([docs/demo-script.md](docs/demo-script.md)) |
| AI1 | Analysis layer for real LLM output: LLM output v0, prompts v0 and v1, grounding check, confidence, mapping onto AnalysisReport 1.0 (`backend/app/analysis/`); answers to the T1-09 review questions; HPC probe and model benchmark (`tools/ai1/`); design note (`docs/ai1-analysis-design.md`). Five local model runs on the fallback path (Ollama on a 4 GB laptop GPU), failures included (`docs/ai1-runs/`): `llama3.2:3b` reached 3 of 3 valid analyses with every flagged event covered but stays shallow; Qwen3-4B-Instruct gives the most complete analysis but 1 of 3 valid (it quoted the injection canary); none meets the 30 s target, which needs the HPC GPU. Week 2: the HPC handoff files and runner for C1 (`icd-hpc-output-v1`, `tools/ai1/icd_analyze.py`), the Incident fields for C5's freeze rule, five test incidents with hand-written expectations and reference answers (`fixtures/ai1/`), and evaluation metrics E1 to E11 (`docs/ai1-report-schema.md`). Local run of the five incidents (14 Nov 2026, `docs/ai1-runs/` runs 6 and 7): Qwen3-4B-Instruct 15 of 15 valid with nothing invented, llama3.2 3B 12 of 15, no wrong freeze decision from either; 27 real reports. Faculty cluster (19 Nov 2026, `docs/ai1-runs/` runs 8 to 10): HPC checks done on the CSIT Compute Pool; its 27B model service gave 36 of 36 valid analyses with every metric met (46 s median, so 30 s is met only for one-event incidents); prompt v1 (context events and attack names). The model's source and licence are asked of the cluster admin. Week 3 ([docs/ai1-week3-analysis.md](docs/ai1-week3-analysis.md)): prompt v2 (the five report parts, prompt-injection hardening) is the default; the analysis service with one schema retry, `stub` and `openai_http` backends and `analyze_incident` for C1's job; a failed analysis never freezes; grounding counts in every report (contracts 1.3, R2); a 20-incident grounding-validation set with 7 injection cases and its tool; the SHA-256 report cache and stored reports (`analysis_reports`, migration 0006); the runbook for C2 ([docs/ai1-runbook.md](docs/ai1-runbook.md)). Re-checking the 81 recorded real answers: the 27B model with prompt v1 had 138 of 138 factual claims supported |
| Enhancements | From the competitor feature study ([docs/research/competitor-feature-study.md](docs/research/competitor-feature-study.md); supervisor note [docs/enhancement-note.md](docs/enhancement-note.md)): incident key facts computed by code with ATT&CK tactics from a reviewed table and count/order markers; simulated IP blocks that end on their own (migration 0007); entity risk roll-up across incidents (Entities page); scenario impact metadata and the decisions of the last 72 hours; ECS 9.5.0 export of an upload's events. None changes the risk score, the freeze gate, the 60-second window or what the model receives. MIT licence ([LICENSE](LICENSE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)) |
| Trusted core (29 Dec 2026) | Login, five roles and a tested permission matrix (`backend/app/auth/`); asset register ([docs/asset-register.md](docs/asset-register.md)); response safety gate (`response-v2`); hash-chained audit trail with signed checkpoints (`backend/app/audit/`); separate workers for uploads and AI with growing retry waits; confidence judged on what the source can record; server-side paging and filters; backup and restore (`tools/ops/`) |
| SOC workflow (29 Dec 2026) | Parsers for Linux sign-in, web access, Windows and Wazuh logs; detection rules ([docs/detection-rules.md](docs/detection-rules.md), `backend/app/detection/`); alerts; cases with owner, notes and verdict; response center with dry run; incident report that an auditor can check (`backend/app/cases/`); dashboard in four areas; [acceptance run](docs/demo-runs/2026-12-29-soc-acceptance.md) of 17 steps (`tools/acceptance/`) |
| Console (29 Dec 2026) | 25 more pages, among them Hunt, Threat Intel, Playbooks, Connectors with push of live logs, Copilot and Compliance ([docs/console.md](docs/console.md), `backend/app/soc/`, migration 0017); one attack that arrives in several files is one incident |
| Evaluation (29 Dec 2026) | Comparison with the official UNSW-NB15 ground-truth file ([docs/evaluation.md](docs/evaluation.md)). It changes nothing in the running platform |

Not built, or not proven yet:

- AI reports of a real model inside ICD: the default is the placeholder `stub`. `openai_http` and `hpc_batch` are built, but the quality of a real model's reports is not measured, and `hpc_batch` was tested on a fake cluster only;
- log collection that fetches by itself, and syslog: ICD reads uploaded files and logs that a server pushes with a token;
- real response actions;
- the 30-second reminder (OD-19).

## For developers

The sections from here to [Documentation](#documentation) are for people who change ICD.

## Services

| Service | What it is | URL |
|---|---|---|
| `migrate` | runs once at each start: applies the migrations as the database owner and gives the application its limited account | none |
| `api` | FastAPI backend | http://localhost:8000/health (`/docs` only with `ICD_AUTH_MODE=dev`) |
| `worker` | runs upload (ingest) jobs from the Postgres queue and expires response windows on its own thread; no way out to the internet | none |
| `worker-ai` | runs the AI analysis jobs, so a slow model never delays an upload | none |
| `db` | PostgreSQL 17 | internal only (`docker compose exec db psql -U icd icd`) |
| `web` | React dashboard on the real API (the dev-only stub is optional, see [Frontend](#frontend)); nginx also proxies `/api` and `/ws` to `api` | http://localhost:8080 |

Startup order is enforced by healthchecks: `db` becomes healthy, then `migrate` applies the migrations and ends, then `api` starts, then `worker`, `worker-ai` and `web` once `api` is healthy. `api` and the workers share the `uploads` volume. Check the state with `docker compose ps`. Every running service should show `(healthy)`.

## Lint and tests

Needs Python 3.12.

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

Expected result without a database: **1769 passed, 432 skipped**. The skipped tests need PostgreSQL (`/health` against a real database, the upload API and the worker); they need `DATABASE_URL` with the migrations applied (`alembic upgrade head`) and run in CI. With a database the result is **2201 passed** (CI on `main`, 29 Dec 2026). The frontend suite (`npm test`) has **483** tests.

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

Needs [Node.js](https://nodejs.org/) 22 or later.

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

**Upload page (Week 2).** `/upload` runs on C1's real upload and job API ([docs/api-upload-jobs.md](docs/api-upload-jobs.md)): choose a dataset source from `GET /datasets` and a file, follow the upload percentage, then the job's processing steps and intake counts (records read, events stored, labelled, unlabelled, quarantined) until it is done or failed. The job ID is kept in the URL (`/upload?job=<job_id>`), so a refresh keeps following the same job and never uploads again. All network code is in `frontend/src/api/`: `request()` for JSON calls and `uploadFile()` (XMLHttpRequest, for upload progress and without the 5-second timeout) for the file. To try it, run the whole stack with `docker compose up --build` and open http://localhost:8080/upload; example files are in `fixtures/logs/`, `fixtures/correlation/events.json` (`fixture`) and `fixtures/ingest/unsw-nb15-sample.csv` (`unsw-nb15`).

**Incident list (Week 2) and the stub server.** `/incidents` lists incidents with time, entities, type, risk, state and analysis status, sorted and filtered in the browser; the filters and the sort stay in the URL (`?level=high&state=awaiting_human_decision&sort=risk`). For offline work and tests, a **dev-only stub server** answers `GET /incidents` and `GET /incidents/{id}` (shape `IncidentSummary` in `frontend/src/api/proposed.ts`, proposed for C3, not a contract) with 13 example incidents, one per incident in C3's correlation fixtures. Every stub answer carries `X-ICD-Stub: 1`, and the page then shows "STUB DATA: scores and states are examples, not C3 results"; the risk values are hand-written placeholders, not C3's scoring. Run `npm run stub:server` (port 8001; add `-- --api http://localhost:8000` to forward every other path, such as uploads, to the real API) and `npm run dev:stub`, then open http://localhost:5173/incidents. `npm run stub:build` regenerates `frontend/dev/stub-data/incidents.json` from the fixtures and the hand-written `overlay.json`; a test fails if it is out of date. The app never imports the stub data: only the proxy target changes.

**Pending decision (Week 2).** `/incidents/:id/decision` shows the response window's countdown from the server's `deadline_at`, the simulated isolation during a freeze, the recommended catalogue scenario, and the three options of [response-workflow-spec.md, section 8](docs/response-workflow-spec.md#8-the-three-analyst-options) with an optional comment and a confirmation step; then the recorded decision, or the server's refusal (409 window expired, 403 not allowed). A compact header shows the incident's ID, state, type, risk, event times and entities (decision D10). After approve or select, the recorded decision carries a simulated `ResponseAction` (the contract as is); the page follows it once a second from Approved to Simulated, succeeded, and the incident to Resolved. A reject during a freeze shows that the simulated isolation was released. The confirmation and the result say that the action is simulated; no real system is changed. The decision endpoints (`GET /incidents/{id}/decision`, `POST /incidents/{id}/decisions`) and the summary's `recommended_scenario_id` are described in `frontend/src/api/proposed.ts` and are not contracts; the real API serves them, and the stub server answers them in memory (`decided_by` is `stub-analyst`, as the stub has no login). Started from the command line, the stub server opens a 60-second window for `inc-stub-01` (`-- --no-window` to skip it, `-- --window-seconds 10` for a shorter one, `-- --execute-ms 3000` for the delay before a simulated action succeeds; `curl.exe -X POST http://localhost:8001/dev/response-windows/inc-stub-01` to open it again). The recommended scenarios are hand-picked placeholders, not C5's catalogue lookup.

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
| Assets & Hosts | `/assets` | `GET /assets` and its history; edit and CSV import | every role; Risk Owner and Platform Administrator edit |
| Alerts | `/alerts`, `/alerts/:id` | `GET /alerts` | everyone who may read incidents |
| Cases | `/cases` | `GET /incidents` by owner, verdict and state | the same |
| AI analysis | `/ai-analysis` | `GET /incidents` by analysis state | the same |
| Response center | `/responses` | `GET /response-actions`, `GET /containments` | the same |
| Incident report | `/incidents/:id/case-report` | `POST /incidents/{id}/report-export` | Security Analyst, Security Manager, Auditor |
| Detection rules | `/rules` | `GET /detection/rules` | every role |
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

## Upload a file with the API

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

ICD's components exchange six contracts: **Event**, **Incident**, **EvidencePackage**, **AnalysisReport**, **ResponseAction** and **AuditRecord**. C3 owns them. They were **frozen at M1 (25 Nov 2026)** and are now at version 1.7 (`SCHEMA_VERSION` `"1.0"` in `backend/app/contracts/common.py`; 1.1 to 1.7 only added optional fields and values). Changes follow the change rule in [contracts/README.md](contracts/README.md).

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

Real backends pass the model's text to `run_analysis` in `backend/app/analysis/` (AI1), which parses it, runs the grounding checks, computes the confidence and maps it onto `AnalysisReport`; see [docs/ai1-analysis-design.md](docs/ai1-analysis-design.md).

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

Revision `0001` is the empty baseline, `0002` adds uploads, jobs, stored events and quarantined records (C1), and `0003` adds the response engine's tables: lifecycle state, status history, response windows, simulated actions and the append-only audit trail (C5), `0004` adds C2's masking maps, `0005` adds stored incidents and their event links (C1, [docs/incident-storage.md](docs/incident-storage.md)), and `0006` adds the stored AI reports, which are also the report cache (AI1, [docs/ai1-week3-analysis.md](docs/ai1-week3-analysis.md) section 8). `0007` adds simulated blocks that end on their own, `0008` the risk assessments, `0011` retry waits and the parts of the confidence, `0012` the asset register, `0013` the audit chain, `0014` accounts and sessions, `0015` alerts, cases and notes, `0016` names the incident that another one continues, and `0017` adds the console's tables. There is no `0009` or `0010`.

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
│   │   ├── deploy.py     migrations and the application's limited database account
│   │   ├── settings.py   upload dir, size limit, worker timings (from the environment)
│   │   ├── storage.py    uploaded files on the shared volume
│   │   ├── api/          upload, job and event endpoints, their shapes (schemas.py) and export.py
│   │   ├── ingest/       parser interface and registry, fixture parser (C1); UNSW-NB15 parser, normalizer, labels, event types, intake CLI (C2)
│   │   ├── jobs/         Postgres job queue and the ingest job
│   │   ├── worker/       the worker process: python -m app.worker
│   │   ├── detection/    the detection rules (rules.toml), the engine and the alerts
│   │   ├── auth/         login, sessions, roles, permissions, accounts
│   │   ├── assets/       the asset register
│   │   ├── audit/        the hash-chained audit trail and its check
│   │   ├── soc/          the console: hunt, indicators, playbooks, connectors, copilot, compliance
│   │   ├── correlation/  incidents and the risk score
│   │   ├── evidence/     the masked evidence package for the model
│   │   ├── cases/        owner, notes, verdict and the incident report
│   │   ├── contracts/    the six shared Pydantic contracts v1 (owned by C3) and export.py
│   │   ├── analysis/     AI1: LLM output v0, prompts v0 to v2, grounding check, confidence, mapper, service, backends, cache, stored reports
│   │   ├── response/     C5: lifecycle table, freeze check, catalogue (response.toml), simulated executor, engine, expiry loop
│   │   └── llm/          LLMAnalyzer protocol (adapter.py) and MockAnalyzer (mock.py)
│   ├── migrations/       Alembic environment and revisions (0001 to 0017)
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
├── tools/ops/            backup and restore
├── docs/                 design documents and notes (see Documentation above); api/ holds the API schemas and examples
├── .github/              CI workflow and PR template
├── docker-compose.yml
├── docker-compose.tls.yml  HTTPS for other computers
├── .env.example          template for local .env (no real secrets)
├── ruff.toml             lint and format rules
└── CONTRIBUTING.md
```

## Licence

ICD's code and documentation are released under the [MIT License](LICENSE). Datasets are **not** covered: each keeps its own licence or terms (for example UNSW-NB15 is for academic research only), recorded in [docs/dataset-licence-register.md](docs/dataset-licence-register.md), and no dataset row is committed. Third-party material reproduced in the repository and its notices are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
