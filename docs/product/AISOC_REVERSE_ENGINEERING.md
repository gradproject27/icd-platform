# How AiSOC works inside

29 December 2026. [Repository](https://github.com/beenuar/AiSOC), commit `a8cce7b9` (same day), version 25.1.0. Paths are paths in that repository. This replaces the shorter study of the same day.

## How this was studied

| Method | What it covers |
|---|---|
| Read | Agents, fusion, API, actions, connectors and web code; its own audits. The repository has 16,678 files; detection content, tests and marketing pages were counted and sampled, not read one by one |
| Run | PostgreSQL, Redis, Kafka, `ingest`, `fusion`, `agents`, `api` and the web console, started from source on a test machine |
| Not run | Any language model, ClickHouse, Neo4j, OpenSearch, Qdrant, `actions`, `connectors`, `enrichment`, `threatintel`, `realtime`. No outside product was connected. The published container images could not be downloaded here |

**Labels:** RUN = seen working here. CODE = found in code with a caller, not run. OWN AUDIT = stated by its own audit. DOCS = only described.

**Licence.** AGPL-3.0. ICD takes ideas only, and no code, text, rules, images or styles.

## 1. Architecture

About 20 services in Go, Python and TypeScript, and a Next.js console. `docker-compose.yml` defines 31 services; the core profile starts 16 and asks for about 8 GB of memory, the full profile 22 and about 12 GB (`README.md`).

| Part | Job | Code |
|---|---|---|
| `ingest` (Go) | Takes batches over HTTP, checks the token, maps to the OCSF form, writes to Kafka | `services/ingest/internal/normalizer/normalizer.go` |
| `fusion` (Python) | Reads Kafka: rules, repeats, correlation, scoring; writes alerts | `services/fusion/app/workers/consumer.py` |
| `agents` (Python) | Reads fused alerts: triage, investigation, reports, chat, playbooks | `services/agents/app/workers/fused_alert_consumer.py` |
| `api` (Python) | 658 paths in `docs/openapi.yaml`, cases, users, audit | `services/api/app/api/v1/endpoints/` |
| `connectors` | Polls outside products, stores a position per source | `services/connectors/app/scheduler.py` |
| `actions` | Approvals and response in other products | `services/actions/app/live_actions/` |
| `apps/web` | 64 console pages, 9 pages for responders on a phone | `apps/web/src/app/` |

PostgreSQL holds the records (243 tables and views after the migrations, RUN). Redis holds windows, repeat keys and **incidents**. Kafka joins the services. ClickHouse holds all events but only in the full profile. Neo4j, OpenSearch and Qdrant are optional.

**When something fails.** Redis down: alerts continue without correlation (`correlator.py`). Bad message: dead-letter table, can be replayed (`dlq.py`, `dlq_replay.py`). Dead investigation: closed by `run_reaper.py`.

## 2. From a log to a case

Its own end-to-end check passed 10 of 10 here (RUN): an event was accepted, became an alert, and was read back through the API. A request without a token was refused with 401.

1. **Collect.** A connector polls a product and gives the event a common form (`fetch_alerts`, `normalize` in `base.py`). Raw HTTP, syslog, OTLP, Kafka and webhooks are also possible.
2. **Detect.** `detection_engine.py` tests single events, `windowed_detection.py` counts events in time.
3. **Remove repeats.** `deduplicator.py`: 40 equal Wazuh findings became 1 alert (RUN).
4. **Correlate.** Key = tenant + entity + tactic, window one hour (`RawAlert.correlation_key`, `correlator.py`).
5. **Score.** `confidence.py` adds weighted factors and stores each one. `entity_risk.py` adds points per account, host and address with a half-life of 4 hours.
6. **Triage.** `fused_alert_consumer.py` starts for every alert. Without a model a fixed method answers (RUN).
7. **Case.** A **person** opens a case and attaches alerts. In the code, new rows in `aisoc_cases` come from the API, from a threat-intelligence action and from the demo data; fusion never creates one.

### What the test attacks showed (RUN)

| Test | Result |
|---|---|
| 60 failed sign-ins for **one** account from **one** address on one host | 4 alerts with 3 different incident numbers. Correct: "Brute-force". Wrong: "Password spray across many accounts" and "Many distinct source IPs". The rules `wd-password-spray` and `wd-impossible-travel-volume` count events, not different accounts or addresses |
| Where the incident is kept | Only in Redis, with an expiry of one hour. PostgreSQL has no incident table, only its number on the alert |
| The alert page with 0 incidents | Shows "Alert to incident 15:0" with a check mark for reaching 50:1 |

The events were written by hand in the form the rules expect, so this says how the rules count, not how often it happens at a customer.

## 3. The AI

There are **three** paths, not one:

| Path | Start | What it does |
|---|---|---|
| Auto triage | Every alert | Fixed method, or a model when one is set. Verdict and confidence. May close an alert from 0.85 confidence (`auto_triage_agent.py`, `closure/policy.py`) |
| Tool loop | After an escalated triage | The model chooses read-only tools, at most 6 rounds, 120 seconds, 60,000 tokens and 0.50 USD (`deep_investigation.py`) |
| Case investigation | A person presses "Investigate with agent" | A fixed chain of four model calls: recon, forensic, responder, report writer (`investigator/orchestrator.py`). It does not use the tool loop |

A separate router can add specialists for phishing, identity, cloud and insider cases (`orchestrator/router.py`).

**Tools.** `tools/registry.py` is the only door. For each call it checks, in this order: who asks, whether the tool exists, whether this agent may use it (`AGENT_TOOL_SCOPES` in `security/agent_identity.py`), and whether the arguments fit the schema. Every call gives an audit row. General tools: file hash lookup, permissions of an account, recent changes, indicator search, ATT&CK lookup. Investigation tools: processes, network, sign-ins, timeline, mailbox and others (`tools/investigation.py`); they need the event store, which the core profile does not start.

**Plans.** `strategies.py` gives the model a plan per kind of alert and a minimum number of steps. The model still chooses.

**Memory.** Earlier verdicts are kept per tenant. Only a verdict confirmed by a **person** may hide a later alert (`memory/outcomes.py`), because otherwise an attacker could teach the system.

**Truth checks.** `confidence/groundedness.py` counts how many named addresses, hashes and techniques are in the evidence. `claim_support.py` checks statements that would allow closing. A weak result lowers the confidence and adds a warning; the text is still shown.

**Protection.** Text from logs is cut, cleaned and marked as untrusted (`prompt_sanitizer.py`); names are replaced before a call (`privacy/redactor.py`); prompts have versions and hashes (`prompt_registry.py`).

**Money.** Limits per tenant with a stop (`cost_governor.py`). A price that was not measured is shown as "not measured", never as zero (`cost_telemetry.py`).

**Ledger.** Every step has a number, a kind, hashes and a time (`investigator/ledger.py`), shown in the case with a player and an export (RUN).

**A person decides.** Investigation never acts. Its response plan is a dry run (`responder_agent.py`).

**A second copy**, on another computer with a local model (read only): idle, its 16 containers used 2,736 MiB. All recorded tool lookups returned nothing or failed, because no source was connected. One report still named phishing as the cause with confidence 0.8. ICD's design therefore requires that failed and empty lookups are listed as unknown.

**What the run showed.** Without a model the case investigation failed in 20 ms with a clear message in the ledger. But the API answered `"status": "completed"` for the same run that its list and database call `failed`. One case says little about answer quality, and its own audit says the live model path was not exercised either (`docs/audit/REPOSITORY_REALITY.md`, "Unverified").

## 4. Connectors

102 connector classes, all with `schema`, `test_connection`, `fetch_alerts` and `normalize`. Counted by script, so an approximate picture:

| Point | Finding |
|---|---|
| Sources | SIEM (Splunk, Sentinel, QRadar, Elastic, Wazuh), endpoint, identity, cloud, network, mail, SaaS, ticket systems, vulnerability scanners |
| Sign-in to the source | OAuth client credentials, API keys, basic, AWS keys, service accounts; stored encrypted (`credential_vault.py`) |
| Position between polls | All, through the base class |
| Own handling of limits or retries | The words retry, backoff or 429 appear in 15 of 102 files; the rest rely on the scheduler |
| Tests | 32 connectors are not named in any test of the service, apart from the schema test that covers all |
| Tested against the real product | Not by CI (OWN AUDIT, `REALITY_REPORT.md`). **So "102 connectors" means 102 written, not 102 proven** |

The Wazuh connector was called here with a made-up record from the Wazuh index: title, host, technique and severity came out right (RUN, only its mapping).

## 5. Detection content

7,410 rules on disk, 3,525 of them loaded by the engine according to its console (RUN); the rest are in languages that it cannot run. The windowed engine has 3 built-in and 90 more rules. Each native rule has one example that must fire and one that must not.

## 6. Response

`docs/audit/executor-arms.json` lists 183 adapters for 43 products and 71 kinds of action (CODE; none was run). `approval_rules.py` joins impact and confidence, and may only ask for **more** approval. Without credentials an action is simulated and says so. Unattended actions are a dry run by default (`autonomy_safety.py`). After an action it can check the effect and undo it (`verification.py`, `rollback.py`).

## 7. Console

| Area in the menu | Pages |
|---|---|
| Top | Dashboard, insights, operations |
| Threat operations | Alerts, queue, cases, campaigns, AI attack agents, hunt, federated search, access review, evaluate, explore, rules, catalog, coverage, tuning, shifts |
| Intelligence | Threat intelligence, attack graph, copilot, coverage advice, exposure |
| Automation | Playbooks, cloud containment, marketplace, file integrity, traps, attack simulation, training |
| Manage | Connectors, hosts, users, roles, MFA, compliance, SLA, reports, costs, audit, settings |

What works well, seen in the running console:

- **Alert list with a side panel.** Choosing a row opens story, evidence, entities, last events and suggested steps next to the list. The analyst does not lose the place.
- **Work queue** with "mine", "unassigned", "all" and a deadline per row.
- **Case page** with tabs: overview, investigation, attack path, chain, timeline, ledger, report.
- **Command search** on Ctrl K, saved views, one time range for all pages.
- **Honest states.** "The entity graph is not part of this deployment. This is not a report that there is nothing to show."

What works less well:

- 49 menu entries in one long list. In a core installation several lead to a page that says the service is missing (graph, hosts, cloud containment: RUN).
- The status and severity of the same alert appear with two different words next to each other ("MED" and "High").
- The case page starts with chat rooms and regulatory clocks. What happened comes later.
- Case names are long random numbers.

Look: dark by default, blue accent, cards with thin borders, dense tables, Inter as typeface. A light theme covers only part of the console (`apps/web/src/app/globals.css`).

## 8. Really there, or only described?

| Capability | State |
|---|---|
| Event to alert to console | RUN |
| Rules, windows, repeats, scoring | RUN |
| Incidents | RUN, but short-lived; the lasting object is the case |
| Triage without a model | RUN |
| Triage and investigation with a model | CODE, not verified by us or by its audit |
| Ledger, cases, audit list, roles, users | RUN |
| Connectors to real products | CODE, not verified |
| Real response | CODE, not verified |
| Threat feeds (KEV, MISP, OpenCTI, OTX, TAXII) | CODE |
| Event search, graph, host list | Need the full profile |
| Accuracy of the live agent | Not published as a result; the checks in CI test the fixed parts (`apps/docs/docs/benchmark.md`) |
| Compliance pages | CODE; what they prove was not studied |

## 9. Lessons for ICD

| Lesson | Why |
|---|---|
| One door for all tools, with identity, scope and schema | A check that an agent makes on itself can be talked away |
| Keep a ledger of steps, and say "not measured" | Auditors and analysts need the same record |
| Side panel instead of a page change | Saves a click for every alert |
| Only people may teach the system to ignore | Otherwise attackers can |
| Count **different** accounts for a password spray | Its rule does not; ICD must keep doing it |
| Store the incident in the database | A finding must not expire after an hour |
| Do not list what is not installed | A long menu with empty pages costs trust |
| Publish your own faults | Its audits were the most useful files in the repository |
