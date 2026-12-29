# What we learned from AiSOC

29 December 2026. A study of the public AiSOC project ([repository](https://github.com/beenuar/AiSOC), [documentation](https://beenuar.github.io/AiSOC/)), read at commit `a8cce7b`, version 25.1.0. Paths below are paths in that repository.

**Method.** The code and the documents were read, not run. Statements about what AiSOC does come from its source files. Statements about how well it works come from its own audit reports and were not measured here.

**Licence.** AiSOC is under AGPL-3.0 (releases up to v23.9.0 were MIT, see its `LICENSE.MIT`). ICD copied no code, text, rules, images or styles from either. Only general ideas were taken, most of them common in security products, and they were written again for ICD's own structure. No situation came up where copying was needed.

## 1. What it is

An open-source security operations platform for service providers: many tenants, many connectors, AI agents and real response actions.

| | AiSOC | ICD |
|---|---|---|
| Shape | About 20 services in Go, Python and Node.js, plus a Next.js web application | One FastAPI application in modules, two workers, one React application |
| Data stores | PostgreSQL, Redis, Kafka, ClickHouse, OpenSearch, Qdrant, Neo4j | PostgreSQL |
| Containers in Docker Compose | About 40 | 5, plus one that ends after the migrations |
| Response | Can act on real systems, with levels of autonomy | Simulated only |

ICD must run on one computer with 16 GB of memory, so AiSOC's structure is not a model for it. Its behaviour is.

## 2. How data flows

```mermaid
flowchart LR
  S[Connectors, webhooks, syslog, OTLP] --> I[ingest: common event form]
  I -->|Kafka| F[fusion: detect, remove repeats, correlate, score]
  F --> P[(PostgreSQL: alerts, incidents)]
  F -->|Kafka| G[agents: triage, investigate, report]
  G --> L[(ledger of every AI step)]
  G --> X[actions: approve, act, verify, undo]
  P --> W[web console]
  L --> W
  X --> W
```

## 3. Capability by capability

### Collect and normalise
- **Problem:** every tool writes logs differently.
- **How:** `services/ingest/internal/normalizer/normalizer.go` maps each source to the OCSF form and puts it on a Kafka topic.
- **In / out:** raw records in; one event form out; failures go to a dead-letter queue (`services/fusion/app/services/dlq.py`).
- **Reliable because:** nothing is dropped silently, and a failed record can be replayed.

### Detect
- **Problem:** a log line is not yet a finding, and some attacks show only in several lines.
- **How:** `detection_engine.py` tests one event against a rule. `windowed_detection.py` counts events in a sliding window. Both are in `services/fusion/app/services/`.
- **In / out:** events in; alerts with rule, severity and technique out.
- **Reliable because:** the window uses the time in the event, not the time of arrival, and handling an event twice does not raise a second alert.

### Remove repeats and correlate
- **Problem:** one attack raises many alerts.
- **How:** `deduplicator.py` and `correlator.py`; `entity_risk.py` adds up points for each account, host and address, and the points fade with time.
- **In / out:** alerts in; incidents and a risk per entity out.
- **Reliable because:** every incident keeps its alerts, so a person can check the grouping.

### Asset context
- **Problem:** the same attack matters more on some servers.
- **How:** `asset_context.py` looks the host up in the inventory.
- **In / out:** host or address in; importance out.
- **Reliable because:** an asset that is not found is shown as unknown and adds exactly zero. It is never guessed.

### AI investigation
- **Problem:** reading all the evidence takes an analyst a long time, and a model can invent things.
- **How:** several agents work one after the other (`services/agents/app/`). `investigator/ledger.py` stores every step in order. `investigator/limits.py` limits time and cost. `investigator/prompt_sanitizer.py` treats log text as untrusted. `agents/reviewer.py` may lower a conclusion or pass it to a person, and may not raise it.
- **In / out:** an incident and its evidence in; a conclusion, its reasons and a trace out.
- **Reliable because:** the trace can be read later, and `investigator/run_reaper.py` finds runs that got stuck.

### Response
- **Problem:** acting fast is useful, acting wrongly is harmful.
- **How:** `services/actions/app/live_actions/approval_rules.py` decides from the kind of action and the confidence whether a person must approve. `services/actions/app/services/` holds the approval, the check after the action, the undo and a stop switch.
- **In / out:** a proposed action in; approved, done, checked or undone out.
- **Reliable because:** a rule can only ask for more approval, never less. An action that could not be checked is shown as not verified.

### Cases
- **Problem:** people hand work over between shifts.
- **How:** `services/api/app/api/v1/endpoints/cases.py`: owner, comments, tasks, a fixed order of states.
- **In / out:** an incident and people's work in; a closed case with its history out.
- **Reliable because:** two people cannot take the same case; the second one is refused.

### Evidence and audit
- **Problem:** a report is worth little if it could have been changed.
- **How:** `services/api/app/services/evidence_bundle.py` always builds the same file from the same data and adds a fingerprint and a signature. `audit_hash.py` links every audit record to the one before.
- **In / out:** records in; a file that can be checked out.
- **Reliable because:** the check does not depend on trusting the database.

### Web console
- **Problem:** an analyst must see what to do next.
- **How:** grouped navigation, a work list (mine, nobody's, all), one page per case, a timeline, and a panel with the steps of the AI (`docs/docs/console/investigation-rail.md` under `apps/docs`).
- **Reliable because:** an error looks different from "nothing found", and a number opens the rows behind it.

## 4. The most useful lesson: its own list of faults

AiSOC publishes audits of itself: `docs/audit/REALITY_REPORT.md`, `docs/audit/REPOSITORY_REALITY.md` and `docs/known-gaps.md`. They report, for example:

| What they found in their own product | What ICD does because of it |
|---|---|
| The event store was empty while the pages looked complete, so investigations had thin evidence | The acceptance run sends real log lines through the public address and follows them to the report |
| Some evaluations tested the system against itself | Every rule has one test that must fire and one that must stay silent; results of the stand-in model are never reported as model quality |
| Code for hiding personal data and for approval existed, but nothing called it | Tests go through the API, not only through the function |
| Some Windows rules could never fire, because the field had another name | Rules are tested on the output of the real parser |
| Example data made pages look alive | ICD adds no example data. An empty installation shows empty pages |

Some of these faults were closed later, as the reports themselves say. They are named here as lessons, not as a judgement of the current version.

## 5. What we did not take

Kafka, ClickHouse, OpenSearch, Qdrant and Neo4j; many small services; several tenants; dozens of connectors; free-running agents; real response actions; behaviour models; fake accounts as traps; attack simulation. Each needs more machines, more people or a decision that ICD does not have. [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) lists what may come later.

The comparison with ICD, line by line: [AISOC_TO_ICD_CAPABILITY_MAP.md](AISOC_TO_ICD_CAPABILITY_MAP.md).
