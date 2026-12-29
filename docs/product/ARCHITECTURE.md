# Architecture

29 December 2026. One application in modules, one PostgreSQL database, two worker lanes, a web server. No message broker, no microservices.

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| W[web: nginx]
  W --> A[api: FastAPI]
  A --> D[(PostgreSQL)]
  A --> U[/uploads volume/]
  I[worker: uploads, deadlines] --> D
  I --> U
  M[worker-ai: analysis] --> D
  M --> L[Your model server]
  G[migrate: runs once at start] --> D
```

`db` and `worker` are on an internal network with no way out. `worker-ai` is the only worker that can reach another system.

## From a file to a closed incident

| # | Step | Module |
|---|---|---|
| 1 | Store the file, refuse duplicates, queue a job | `app/api/uploads.py`, `app/jobs/queue.py` |
| 2 | Parse to one event form; keep bad rows aside with a reason; leave out lines that ICD already has | `app/ingest/`, `app/jobs/ingest.py` |
| 3 | Judge ordinary logs with 17 rules, raise alerts, mark the matching events | `app/detection/` |
| 4 | Group suspicious events into incidents | `app/correlation/` |
| 5 | Find the asset of each event | `app/assets/` |
| 6 | Score the risk by a fixed formula, and keep every assessment | `app/correlation/risk.py`, `risk.toml` |
| 7 | Choose up to 50 events, add what the rules found, replace names and addresses with tokens | `app/evidence/` |
| 8 | Ask the model; check the form, the citations and prompt injection | `app/analysis/` |
| 9 | Compute the evidence confidence | `app/analysis/confidence.py` |
| 10 | Open a response window when risk is High and confidence is at least 0.75 | `app/response/freeze.py` |
| 11 | Ask the safety gate before anything automatic; show a person a dry run | `app/response/safety.py`, `app/api/responses.py` |
| 12 | Record the decision and simulate the action | `app/response/engine.py` |
| 13 | Owner, notes, verdict, closing, opening again | `app/cases/` |
| 14 | Build the incident report and write its fingerprint into the audit trail | `app/cases/report.py` |

A research dataset with labels skips step 3: its own flags mark the events, and the rules do not judge it.

Every step that matters writes an audit record (`app/audit/`). Every request passes one permission check (`app/auth/access.py`).

## Components

| Component | Job | Talks to |
|---|---|---|
| `web` (nginx) | Serves the React dashboard, passes `/api` and `/ws` on, ends TLS | `api` |
| `api` (FastAPI) | Login, permissions, every read and every decision | database, uploads volume |
| `worker` | Parsing, detection, correlation, scoring; the clock of the response windows | database, uploads volume; no way out |
| `worker-ai` | AI analyses | database, the model server |
| `migrate` | Updates the database as its owner, then ends | database |
| `db` (PostgreSQL 17) | All data and the job queue | nobody |

The dashboard holds no rules of its own. It shows what the API returns; an empty installation shows empty pages.

## Database

26 tables. Every primary key that a person sees is a readable text such as `inc-…` or `alr-…`. Times are stored in UTC.

```mermaid
erDiagram
  uploads ||--o{ events : holds
  uploads ||--o{ quarantined_records : "set aside"
  uploads ||--o{ jobs : "worked on by"
  uploads ||--o{ alerts : raised
  uploads ||--o{ incidents : gave
  alerts ||--o{ alert_events : "rests on"
  events ||--o{ alert_events : ""
  incidents |o--o{ alerts : explains
  incidents ||--o{ incident_events : "made of"
  events ||--o{ incident_events : ""
  incidents ||--o{ risk_assessments : "scored by"
  incidents ||--o{ analysis_reports : "explained by"
  incidents ||--o| incident_lifecycle : "state in"
  incidents ||--o| incident_cases : "worked on in"
  incidents ||--o{ case_notes : has
  incident_lifecycle ||--o{ response_windows : opens
  incident_lifecycle ||--o{ response_actions : simulates
  response_actions ||--o{ simulated_containments : starts
  assets ||--o{ asset_identifiers : "known as"
  assets ||--o{ asset_revisions : "was before"
  audit_records ||--|| audit_chain : "sealed by"
  users ||--o{ user_sessions : "signed in as"
```

| Group | Tables | Note |
|---|---|---|
| Intake | `uploads`, `jobs`, `events`, `quarantined_records` | `jobs` is the queue |
| Detection | `alerts`, `alert_events` | An alert stores the rule version and the fingerprint of the rule file |
| Incidents | `incidents`, `incident_events`, `risk_assessments` | Every link names its keys; assessments can only be added |
| AI | `analysis_reports`, `masking_maps` | The map from tokens to real names stays in the database |
| Response | `incident_lifecycle`, `incident_status_history`, `response_windows`, `response_actions`, `simulated_containments` | |
| Cases | `incident_cases`, `case_notes` | Notes can only be added |
| Assets | `assets`, `asset_identifiers`, `asset_revisions` | |
| Trust | `audit_records`, `audit_chain`, `users`, `user_sessions`, `login_failures` | Records can only be added, by trigger and by right |

`risk_assessments`, `masking_maps`, `incident_lifecycle`, `incident_cases`, `case_notes` and `audit_records` name their incident without a foreign key, so that the history of a decision never blocks or follows a change of the incident. The diagram shows the meaning of these links. The definitions are in `backend/migrations/versions/`, the newest is `0015`.

## Three measures, never merged

| Measure | Question | Comes from |
|---|---|---|
| Detection confidence | Can the source's flag be trusted? | The rule that raised the alert, or a value per source (`C` in the risk formula) |
| Evidence confidence | Does the AI report rest on the evidence? | Checked claims and the fields that the source can record |
| Business risk | How much would it matter here? | Severity, outcome, time and the asset register |

## When something fails

| Failure | What happens |
|---|---|
| The model is slow or down | Uploads continue in the other lane. The analysis is tried again with growing waits, then the incident is escalated and people are notified |
| The model's answer fails a check | One more try when only the form is wrong; never for a wrong citation. Then the same escalation. The bad text is never shown as a report |
| A worker dies | Its lease runs out and the job starts again. A second writer is refused |
| The worker is down when a window ends | The window is handled once, after the restart |
| The database is down | `/health` gives 503. Nothing is decided |

## Configuration

`rules.toml` (detection), `correlation.toml`, `risk.toml`, `response.toml` and `evidence_profiles.toml` each have a version. The version is stored with every result it produced, so an old decision can be explained with the rules of its day. Older risk configurations stay in the repository and can be selected.

## Why it is built this way

- **PostgreSQL as the queue:** one system to back up, and the job and its result are committed together.
- **Deadlines in the database clock:** no browser or worker clock can shorten or extend a window.
- **Opaque sessions, not tokens:** a disabled account stops at its next request.
- **Six frozen contracts** ([contracts](../../contracts/README.md)) keep parsing, risk, AI and response independent of each other.

More detail: [detection rules](../detection-rules.md), [correlation and risk](../correlation-and-risk-design.md), [AI analysis](../ai1-analysis-design.md), [response workflow](../response-workflow-spec.md), [asset register](../asset-register.md), [API](../api-incidents.md).
