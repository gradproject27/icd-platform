# AiSOC and ICD: capability by capability

29 December 2026. AiSOC at `a8cce7b9`, ICD at `5d657fe`. How AiSOC was studied, and what "RUN" and "CODE" mean, is in [AISOC_REVERSE_ENGINEERING.md](AISOC_REVERSE_ENGINEERING.md). ICD's own state is in [ICD_ARCHITECTURE_ASSESSMENT.md](ICD_ARCHITECTURE_ASSESSMENT.md).

A status compares what was seen or read, for a small team with one server. It is not a measurement of quality: nobody has measured either product on the same real data.

## Overview

| # | Area | Status | Priority |
|---|---|---|---|
| 1 | [Platform architecture](#1-platform-architecture) | ICD stronger (for its purpose) | - |
| 2 | [Data ingestion](#2-data-ingestion) | ICD weaker | P2 |
| 3 | [SIEM functionality](#3-siem-functionality) | Missing in ICD | P1 |
| 4 | [Log normalization](#4-log-normalization) | Comparable | P2 |
| 5 | [Detection engine](#5-detection-engine) | ICD partially implemented | P0 repairs S; import P5 |
| 6 | [Correlation engine](#6-correlation-engine) | Comparable | P1 |
| 7 | [Alert management](#7-alert-management) | ICD weaker | P4 |
| 8 | [Incident management](#8-incident-management) | ICD stronger | P4 |
| 9 | [AI investigation](#9-ai-investigation) | ICD partially implemented | P3 |
| 10 | [Agent orchestration](#10-agent-orchestration) | ICD partially implemented | P3 |
| 11 | [Tool calling](#11-tool-calling) | Missing in ICD | P3 |
| 12 | [Investigation memory](#12-investigation-memory) | Missing in ICD | P5 |
| 13 | [Evidence management](#13-evidence-management) | ICD stronger | P4 |
| 14 | [Threat intelligence](#14-threat-intelligence) | Missing in ICD | P5 |
| 15 | [Asset management](#15-asset-management) | ICD stronger | P5 |
| 16 | [Vulnerability context](#16-vulnerability-context) | Missing in ICD | P5 |
| 17 | [Response (SOAR)](#17-response-soar) | ICD weaker by decision | P6 |
| 18 | [Human approval](#18-human-approval) | ICD stronger | P6 |
| 19 | [Case management](#19-case-management) | ICD partially implemented | P6 |
| 20 | [Audit trail](#20-audit-trail) | ICD stronger | P0 |
| 21 | [Reporting](#21-reporting) | Comparable | P7 |
| 22 | [Connectors](#22-connectors) | Missing in ICD | P2 |
| 23 | [User and role management](#23-user-and-role-management) | Comparable | P7 |
| 24 | [System administration](#24-system-administration) | ICD weaker | P7 |
| 25 | [Notifications](#25-notifications) | ICD weaker | P6 |
| 26 | [Observability](#26-observability) | ICD weaker | P7 |
| 27 | [AI usage and cost](#27-ai-usage-and-cost) | ICD partially implemented | P3 limits; P7 page |
| 28 | [Deployment](#28-deployment) | ICD stronger (for one server) | P7 |
| 29 | [Scalability](#29-scalability) | ICD weaker, enough for its aim | P8 |
| 30 | [Interface](#30-interface) | ICD weaker | P4 |

**Count of 30:** ICD stronger 7, comparable 4, ICD partially implemented 5, ICD weaker 8, missing in ICD 6. "Not verified in either project" applies to one question above all: how good the answers of a real model are.

Priorities P0 to P8 are the milestones of the [roadmap](ICD_PRODUCT_ROADMAP.md). Size: S one part of the code, M several, L a new area with interface and database.

## 1 Platform architecture

**ICD stronger (for its purpose).** No milestone; keep as it is.

| | |
|---|---|
| AiSOC | 31 services defined, 16 in the core profile, about 8 GB (`docker-compose.yml`, `README.md`) |
| ICD | 5 containers and PostgreSQL, 347 MiB idle; AiSOC's core profile 2,736 MiB on the same computer |
| What differs | AiSOC scales further; ICD runs on one computer |
| Security | Fewer parts to protect in ICD |
| Use | None |
| Plan for ICD | Keep. New work goes into modules and into the existing worker lanes |
| Done when, and tests | No new required service; idle memory below 600 MB without a model. Test: Compose smoke |

## 2 Data ingestion

**ICD weaker.** P2; size L; needs: P0.

| | |
|---|---|
| AiSOC | `services/ingest`: HTTP, syslog, OTLP, Kafka, webhooks; token per source (RUN for HTTP) |
| ICD | Upload of files only, `backend/app/ingest/` |
| What differs | No continuous source in ICD |
| Security | AiSOC binds a token to a source; ICD needs the same |
| Use | AiSOC shows sources and errors |
| Plan for ICD | A push address `POST /ingest/{source}` with a token per source, and a watched folder. Both write to the same job path |
| Done when, and tests | A new line becomes an alert within 60 s without a person; a repeat is counted once; a wrong token gives 401 and is audited. Tests: ingest, restart in the middle, volume |

## 3 SIEM functionality

**Missing in ICD.** P1; size M; needs: none.

| | |
|---|---|
| AiSOC | ClickHouse store and search, only in the full profile (CODE) |
| ICD | Events are listed per incident |
| What differs | ICD has no search over all events |
| Security | Search must follow the right for raw text |
| Use | Hunt page with saved questions |
| Plan for ICD | Search over `events` in PostgreSQL: time, host, account, address, type, rule. Months as partitions later |
| Done when, and tests | Typical filter over 5 million events below 2 s on a 16 GB machine; without the right, log text stays hidden. Tests: rights, speed |

## 4 Log normalization

**Comparable.** P2; size S each; needs: ingestion.

| | |
|---|---|
| AiSOC | OCSF form, many sources (`normalizer.go`) |
| ICD | Own Event contract, ECS export; 4 log formats and research data |
| What differs | AiSOC knows more formats; ICD keeps the exact line |
| Security | ICD keeps bad lines with a reason |
| Use | None |
| Plan for ICD | Keep the contract. Add formats together with sources (Suricata, Windows by forwarder) |
| Done when, and tests | Each format has good, bad and hostile samples |

## 5 Detection engine

**ICD partially implemented.** P0 repairs S; import P5; size L; needs: none.

| | |
|---|---|
| AiSOC | 3,525 loaded rules, 93 windowed (RUN); two window rules count events instead of different accounts |
| ICD | 17 rules, each tested both ways; `backend/app/detection/` |
| What differs | Large content against small and checked |
| Security | ICD's rules read whole lines, so filler does not hide an attack |
| Use | AiSOC has catalog, coverage and tuning pages |
| Plan for ICD | Import of single-event Sigma rules, switched off until a person allows them. Rule page with hits and share of wrong alerts |
| Done when, and tests | Each rule fires and stays silent on samples through the real parser; upload order changes nothing. Tests: rules, order, attack at 499 to 8,000 lines |

## 6 Correlation engine

**Comparable.** Each has a serious limit. P1; size M; needs: P0.

| | |
|---|---|
| AiSOC | Key entity and tactic, one hour, in Redis (`correlator.py`); one attack gave 3 incident numbers (RUN) |
| ICD | Host, address pair, account; every link has a reason; stored. Continues over uploads of one log source, and splits above 500 events |
| What differs | ICD's incident lasts and explains itself. 300 failed sign-ins give one incident in 1, 5 or 50 files (tested on 29 December 2026). AiSOC joins alerts that arrive later, for one hour, and also from different tools; ICD does not join two kinds of logs yet |
| Security | A lost Redis drops AiSOC's incidents |
| Use | ICD shows why events belong together |
| Plan for ICD | Growing over uploads is built. Next: show the parts of one attack as one group, with one decision for the group |
| Done when, and tests | 2,000 regular events appear as one line in the list. Measure pairwise recall again on UNSW-NB15 |

## 7 Alert management

**ICD weaker.** P4; size M; needs: none.

| | |
|---|---|
| AiSOC | List, side panel, bulk work, states, saved views (RUN) |
| ICD | List and page, no states (`backend/app/api/alerts.py`) |
| What differs | ICD has no work on many alerts at once |
| Security | Same |
| Use | The side panel is the biggest difference |
| Plan for ICD | Side panel, filters in the address, saved views. State stays on the incident, so two truths cannot arise |
| Done when, and tests | From list to evidence in one click; back keeps the place. Tests: component, keyboard |

## 8 Incident management

**ICD stronger.** P4; size M; needs: none.

| | |
|---|---|
| AiSOC | Incidents expire in Redis; the case is made by hand (RUN) |
| ICD | States T01 to T19, history, decision, reopening |
| What differs | ICD's incident is a record with rules |
| Security | Every change is audited in both |
| Use | ICD's page is too long |
| Plan for ICD | Keep. New workspace (area 30) |
| Done when, and tests | Existing state tests stay green |

## 9 AI investigation

**ICD partially implemented.** P3; size L; needs: P0 and search.

| | |
|---|---|
| AiSOC | Tool loop after triage; four fixed calls for a case (CODE) |
| ICD | One checked answer over at most 50 events |
| What differs | AiSOC can look further. ICD proves what it says |
| Security | ICD refuses unsupported claims; AiSOC lowers confidence |
| Use | AiSOC shows steps |
| Plan for ICD | One investigator that asks for more evidence through tools ([design](ICD_AI_INVESTIGATION_DESIGN.md)) |
| Done when, and tests | On a fixed set of incidents, more expected facts are found than with one answer and no unsupported claim is shown. Tests: tools, limits, hostile text, real model |

## 10 Agent orchestration

**ICD partially implemented.** P3; size M; needs: ledger.

| | |
|---|---|
| AiSOC | Four-step chain, router with four specialists (`orchestrator/router.py`) |
| ICD | A job in the AI lane with retries |
| What differs | More agents are not shown to give better answers |
| Security | One agent has fewer ways to go wrong |
| Use | None |
| Plan for ICD | One agent, stored state, continues after a crash |
| Done when, and tests | A killed worker continues the same run without repeating a finished step |

## 11 Tool calling

**Missing in ICD.** P3; size M; needs: none.

| | |
|---|---|
| AiSOC | One registry with identity, scope and schema (`tools/registry.py`) |
| ICD | None |
| What differs | - |
| Security | ICD must check rights on the server, for each call |
| Use | Tools seen in the ledger |
| Plan for ICD | Typed registry of 9 reading tools |
| Done when, and tests | Unknown tool, wrong argument, other incident, too many rows: refused and recorded |

## 12 Investigation memory

**Missing in ICD.** P5; size S; needs: tools.

| | |
|---|---|
| AiSOC | Earlier verdicts, similar cases (`memory/`) |
| ICD | Related incidents, verdicts stored |
| What differs | ICD does not give earlier verdicts to the model |
| Security | Only a person's verdict may count, and it never hides an alert |
| Use | None |
| Plan for ICD | Tool `similar_incidents`: earlier verdicts by people, shown as information |
| Done when, and tests | A verdict by a person appears with name and date; it changes no score |

## 13 Evidence management

**ICD stronger.** P4; size M; needs: none.

| | |
|---|---|
| AiSOC | Checks of names in the text; signed export (`evidence_bundle.py`) |
| ICD | Citations required, original line kept, report fingerprint in the audit chain |
| What differs | ICD ties each claim to a line |
| Security | Raw text by right, audited |
| Use | ICD has no place to browse evidence |
| Plan for ICD | Evidence view in the workspace: which claim rests on which event |
| Done when, and tests | Each claim opens its lines; each line shows the claims that use it |

## 14 Threat intelligence

**Missing in ICD.** P5; size M; needs: ingestion.

| | |
|---|---|
| AiSOC | KEV, MISP, OpenCTI, OTX, TAXII (CODE) |
| ICD | None |
| What differs | Known bad addresses are unknown to ICD |
| Security | Asking an outside service about an address tells it what you look at |
| Use | Lookup page, value of feeds |
| Plan for ICD | Import of lists (file or TAXII) into PostgreSQL, compared locally. No lookups outside by default |
| Done when, and tests | An event with a listed address carries source and date of the entry; an old entry stops matching. Risk changes only after an approved new risk version |

## 15 Asset management

**ICD stronger.** P5; size S; needs: ingestion.

| | |
|---|---|
| AiSOC | Inventory, host list from events (needs full profile) |
| ICD | Register with history, tiers, protection, matching in time |
| What differs | ICD uses the asset in risk and safety |
| Security | Unknown asset means a person decides |
| Use | AiSOC flags hosts that went silent |
| Plan for ICD | Suggest assets seen in events but not registered; warn when a source is silent |
| Done when, and tests | A new host appears as a suggestion, never as an entry |

## 16 Vulnerability context

**Missing in ICD.** P5; size M; needs: assets.

| | |
|---|---|
| AiSOC | KEV, scanners (CODE) |
| ICD | None |
| What differs | - |
| Security | Import only, no scanning |
| Use | None |
| Plan for ICD | Import of a scanner's CSV and the KEV list, shown at the asset |
| Done when, and tests | The incident shows known weaknesses of its asset with date and source. Not part of the risk at first |

## 17 Response (SOAR)

**ICD weaker by decision.** P6; size M; needs: approval of supervisor.

| | |
|---|---|
| AiSOC | 183 adapters (CODE), playbooks, undo |
| ICD | Three simulated scenarios |
| What differs | ICD does not change real systems |
| Security | Real action needs a lab, approval and an undo |
| Use | AiSOC shows available actions by cloud |
| Plan for ICD | Keep simulated. Prepare an adapter form with preview, check and undo, and only a simulated adapter |
| Done when, and tests | Simulation tests forbid network and shell. A real adapter is a separate decision |

## 18 Human approval

**ICD stronger.** P6; size S; needs: none.

| | |
|---|---|
| AiSOC | Impact and confidence, only stricter (`approval_rules.py`) |
| ICD | Safety gate, reason for critical assets, window, dry run |
| What differs | ICD also covers what happens when nobody answers |
| Security | One role decides |
| Use | ICD has queue and countdown |
| Plan for ICD | Second person for tier 1; approval list by deadline |
| Done when, and tests | One person cannot approve twice; tests with two at the same time |

## 19 Case management

**ICD partially implemented.** P6; size M; needs: none.

| | |
|---|---|
| AiSOC | Tasks, comments, deadlines, sharing, chat rooms |
| ICD | Owner, notes, verdict, reopening |
| What differs | No tasks, no deadlines, no files in ICD |
| Security | Notes in ICD cannot be changed |
| Use | AiSOC's case page has too much on top |
| Plan for ICD | Tasks with owner and state; target times per risk level |
| Done when, and tests | Open tasks are shown before closing; late cases are visible. Tests: rights, two at once |

## 20 Audit trail

**ICD stronger.** P0; size S; needs: none.

| | |
|---|---|
| AiSOC | Hash chain, trigger, filters, CSV (RUN: list) |
| ICD | Hash chain, limited account, outside checkpoints, restore check |
| What differs | ICD also finds a cut-off end |
| Security | A false alarm after a backup under load is repaired |
| Use | AiSOC exports a list |
| Plan for ICD | Export of a period with check file |
| Done when, and tests | A backup taken while jobs run restores as intact. Test: writes during the backup |

## 21 Reporting

**Comparable.** P7; size M; needs: verdicts.

| | |
|---|---|
| AiSOC | Digests, PDF, bundles |
| ICD | Report per incident, JSON and print |
| What differs | ICD has no report over time |
| Security | Report needs a right in ICD |
| Use | None |
| Plan for ICD | Weekly report: alerts, verdicts, times, wrong alerts per rule |
| Done when, and tests | Every number can be opened as a list; empty data gives 'no data' |

## 22 Connectors

**Missing in ICD.** P2; size L; needs: ingestion.

| | |
|---|---|
| AiSOC | 102 classes, none proven in CI against a product |
| ICD | None |
| What differs | - |
| Security | Secrets must be encrypted; address checks against misuse |
| Use | Good form made from a schema, with 'test' before saving |
| Plan for ICD | One real source: Wazuh through its index, with a stored position. Then a generic push |
| Done when, and tests | Against a real Wazuh: no gap and no repeat after a restart of either side; a wrong password is visible within a minute |

## 23 User and role management

**Comparable.** P7; size M; needs: approval (sign-in policy).

| | |
|---|---|
| AiSOC | Free roles, SSO, SCIM, MFA, passkeys |
| ICD | Five fixed roles, tested matrix, sessions, lockout |
| What differs | AiSOC fits large firms; ICD's roles are tested for each route |
| Security | ICD lacks MFA |
| Use | None |
| Plan for ICD | MFA by app code. Single sign-on after a pilot asks |
| Done when, and tests | Without the second code there is no session; recovery is audited |

## 24 System administration

**ICD weaker.** P7; size M; needs: none.

| | |
|---|---|
| AiSOC | Settings, health, retention, health check tool |
| ICD | Users, read-only configuration, command-line tools |
| What differs | ICD needs a shell for much |
| Security | Changing rules by file keeps a review |
| Use | AiSOC's pages fail openly when a part is missing |
| Plan for ICD | Status page: queue, lanes, last job, disk, backup, model |
| Done when, and tests | A stopped worker is shown within a minute |

## 25 Notifications

**ICD weaker.** P6; size S; needs: approval (data leaves ICD).

| | |
|---|---|
| AiSOC | Slack, Teams, mail, phone, push |
| ICD | Inside the dashboard |
| What differs | A deadline can pass unseen |
| Security | Message must hold no log text |
| Use | None |
| Plan for ICD | Mail or webhook for a new decision, an escalation and a failure; off by default |
| Done when, and tests | A decision that waits is sent once, without names of hosts |

## 26 Observability

**ICD weaker.** P7; size S; needs: none.

| | |
|---|---|
| AiSOC | Prometheus, traces, dashboards (monitoring profile) |
| ICD | Health checks, text logs |
| What differs | No numbers over time in ICD |
| Security | Metrics must hold no names |
| Use | Pipeline status on the dashboard |
| Plan for ICD | `/metrics` for the internal network, JSON logs, duration per step |
| Done when, and tests | Queue length, failures, duration per step are measured. Test: names never appear |

## 27 AI usage and cost

**ICD partially implemented.** P3 limits; P7 page; size S; needs: none.

| | |
|---|---|
| AiSOC | Costs per run and tenant, stop at a limit, 'not measured' instead of zero |
| ICD | Tokens and seconds are recorded per try, without a page |
| What differs | ICD has the data for one answer only |
| Security | A limit protects against a flood of alerts |
| Use | Clear cost page in AiSOC |
| Plan for ICD | Tokens, time and money per investigation; price from the configuration |
| Done when, and tests | At the limit the next step does not start and the incident goes to a person. No price means 'not measured' |

## 28 Deployment

**ICD stronger (for one server).** P7; size M; needs: none.

| | |
|---|---|
| AiSOC | Compose, Helm, Terraform, offline package |
| ICD | Compose, TLS, backup, restore |
| What differs | AiSOC has an offline package |
| Security | ICD's database has no way out |
| Use | None |
| Plan for ICD | Upgrade guide with a test from the version before; image archive for installation without internet |
| Done when, and tests | An upgrade keeps all data; restore works on a second machine |

## 29 Scalability

**ICD weaker, enough for its aim.** P8; size M; needs: search.

| | |
|---|---|
| AiSOC | Several workers per topic, load tests |
| ICD | One worker per lane; 10,000 incidents and 200,000 events measured |
| What differs | ICD's upper limit is not known |
| Security | - |
| Use | - |
| Plan for ICD | Measure first: events per second and a day of 1 million events. Then partitions |
| Done when, and tests | Numbers for one named machine are published |

## 30 Interface

**ICD weaker.** P4; size L; needs: P3.

| | |
|---|---|
| AiSOC | Side panel, command search, saved views, dense tables (RUN); long menu, some empty pages |
| ICD | 25 pages, five roles, both themes, short menu; long incident page |
| What differs | The analyst jumps between pages in ICD |
| Security | Menu by right in both |
| Use | See the [specification](ICD_UI_UX_SPECIFICATION.md) |
| Plan for ICD | Investigation workspace, side panel, command search, time range |
| Done when, and tests | Five tasks done by three analysts, times written down. Tests: keyboard, 390 and 1440 pixels, all states |
