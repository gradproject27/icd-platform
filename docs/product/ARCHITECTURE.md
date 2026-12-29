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
| 2 | Parse to one event form; keep bad rows aside with a reason | `app/ingest/` |
| 3 | Group flagged events into incidents | `app/correlation/` |
| 4 | Find the asset of each event | `app/assets/` |
| 5 | Score the risk by a fixed formula, and keep every assessment | `app/correlation/risk.py`, `risk.toml` |
| 6 | Choose up to 50 events and replace names and addresses with tokens | `app/evidence/` |
| 7 | Ask the model; check the form, the citations and prompt injection | `app/analysis/` |
| 8 | Compute the evidence confidence | `app/analysis/confidence.py` |
| 9 | Open a response window when risk is High and confidence is at least 0.75 | `app/response/freeze.py` |
| 10 | Ask the safety gate before anything automatic | `app/response/safety.py` |
| 11 | Record the decision, simulate the action, close the incident | `app/response/engine.py` |

Every step that matters writes an audit record (`app/audit/`). Every request passes one permission check (`app/auth/access.py`).

## Three measures, never merged

| Measure | Question | Comes from |
|---|---|---|
| Detection confidence | Can the source's flag be trusted? | Configuration, per source (`C` in the risk formula) |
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

`correlation.toml`, `risk.toml`, `response.toml` and `evidence_profiles.toml` each have a version. The version is stored with every result it produced, so an old decision can be explained with the rules of its day. Older risk configurations stay in the repository and can be selected.

## Why it is built this way

- **PostgreSQL as the queue:** one system to back up, and the job and its result are committed together.
- **Deadlines in the database clock:** no browser or worker clock can shorten or extend a window.
- **Opaque sessions, not tokens:** a disabled account stops at its next request.
- **Six frozen contracts** ([contracts](../../contracts/README.md)) keep parsing, risk, AI and response independent of each other.

More detail: [correlation and risk](../correlation-and-risk-design.md), [AI analysis](../ai1-analysis-design.md), [response workflow](../response-workflow-spec.md), [asset register](../asset-register.md), [API](../api-incidents.md).
