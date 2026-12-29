# Team contributions

29 December 2026. Taken only from what the repository already records: the workstreams in the README, the owner lines in the documents and the Git history. **The team should check and complete it.**

## By workstream

| Workstream | Area | Main results | Where |
|---|---|---|---|
| C1 | Platform and integration | Docker Compose, CI, upload API, job queue, workers, incident storage | `backend/app/api/`, `jobs/`, `worker/`, [incident-storage.md](../incident-storage.md) |
| C2 | Data and ingestion | Dataset profile, licences, parsers, quarantine, masking of evidence | `backend/app/ingest/`, `evidence/`, [ingestion.md](../ingestion.md) |
| C3 | Correlation and risk | Six contracts, correlation, risk score | `backend/app/contracts/`, `correlation/`, [design](../correlation-and-risk-design.md) |
| C4 | Dashboard | React application, countdown, incident pages | `frontend/`, [wireframes](../wireframes.md) |
| C5 | Response and security | Response workflow, safety, simulated actions, threat model | `backend/app/response/`, [specification](../response-workflow-spec.md) |
| AI1 | AI analysis | Prompts, checks of citations, confidence, model runs | `backend/app/analysis/`, [design](../ai1-analysis-design.md) |

## December 2026, across all workstreams

| Work | Area it belongs to |
|---|---|
| Login, roles, audit chain, asset register, safety gate | C5, C1, C3 |
| Parsers for ordinary logs, detection rules | C2, C3 |
| Alerts, cases, incident report | C1, C5 |
| Dashboard areas and work lists | C4 |
| Prompt v3 | AI1 |

This work was written with an AI coding assistant at the request of the project owner. The owners of the areas have **not reviewed it yet**. A person can be named as its author only after the team has decided that.

## What is not recorded

- Which person held C1, C2, C4 and C5. Most commits come from one shared account, so Git does not show it.
- Hours or shares of work.
