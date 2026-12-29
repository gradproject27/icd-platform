# Function by function: AiSOC and ICD

29 December 2026. AiSOC at `a8cce7b9`; ICD on the branch `claude/aisoc-parity`. How AiSOC was studied is in [AISOC_REVERSE_ENGINEERING.md](AISOC_REVERSE_ENGINEERING.md); pages are compared in [AISOC_GUI_PARITY.md](AISOC_GUI_PARITY.md).

**How to read the class.** It says how far **ICD** covers what AiSOC does.

| Class | Meaning |
|---|---|
| 1 | Implemented and verified: automated tests through the real API and database, and used in the running product |
| 2 | Partly implemented: works and is tested, but covers less than AiSOC |
| 3 | Missing |
| 4 | Not applicable to ICD, with the reason |
| 5 | Cannot be verified here |

A class file, a route or a page alone was never counted. For AiSOC, RUN means used here in a running copy and CODE means only read. Tests are in `backend/tests`; `console` stands for `e2e/test_console.py`.

**Count: 1: 31 · 2: 14 · 3: 11 · 4: 7 · 5: 2.** ICD does not reach full functional parity. The largest gaps are connectors to other products, detection content, and real response.

## Data in

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Upload of log files | HTTP batches (RUN) | Upload with progress, limits, repeats, refused lines kept | None for files | None | `ingest`, `incidents/test_large_uploads.py` | 1 |
| Continuous intake | HTTP, syslog, OTLP, Kafka; token per source (HTTP RUN) | Push over HTTPS with a token per source; 200 waiting files at most | No syslog, no OTLP | Syslog receiver | `console::test_a_push_connector_takes_logs_with_its_token_and_nothing_else`; done in the running product | 2 |
| Connectors that fetch from products | 102 written; none proven against a real product (CODE) | None | All | Wazuh API first: it already brings other products | - | 3 |
| Formats | OCSF, many sources | Linux sign-in, web access, Windows events, Wazuh, 3 research datasets | Firewall, DNS, mail, cloud | Suricata, DNS | `ingest` | 2 |
| Health of sources | Per connector (RUN) | Last delivery, errors, silent sources | - | None | `console::test_setup_advice_and_compliance_come_from_the_database` | 1 |

## Detection

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Rule engine, single events and windows | 3,525 rules loaded, 93 windows (RUN) | 17 rules, each tested to fire and to stay silent | Amount of content | Import of Sigma rules, switched off until approved | `detection` | 2 |
| Rule life: switch on and off, with reason | RUN | Security Manager, reason needed, in the audit log | - | None | `console::test_a_switched_off_rule_raises_nothing_and_can_be_switched_on_again` | 1 |
| Write or change a rule in the browser | CODE | No: rules are reviewed files | Editor, proposals | Needs the supervisor's decision on own rules first | - | 3 |
| Try a rule on history | CODE | With other limits; stores nothing | One rule at a time | None | `console::test_other_limits_can_be_tried_on_the_past_and_nothing_is_stored` | 1 |
| ATT&CK coverage | RUN | Matrix from rules and alerts | - | None | `console::test_coverage_names_techniques_with_rules_and_with_alerts` | 1 |
| Quality per rule | Suggestions and automatic tuning (CODE) | Share of wrong alerts from verdicts, from 5 verdicts on; changes nothing by itself | No suggestions | None: a person decides | `console::test_quality_counts_the_verdicts_that_people_gave` | 1 |
| Expected activity | RUN | Marks alerts for a limited time; hides nothing, changes no risk | On purpose no suppression | None | `console::test_expected_activity_marks_alerts_and_changes_neither_them_nor_the_risk` | 1 |
| Unusual behaviour of users (UEBA) | CODE | None | All | Needs weeks of real data | - | 3 |
| Detection of AI attack agents | RUN, empty without web data | None | All | After more log sources | - | 3 |

## Alerts, incidents, cases

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Alert list, filters, saved views, side panel | RUN | Same | No bulk change | None: an alert has no state in ICD | `console::test_saved_views_are_private_unless_shared`, `pages/soc.test.tsx` | 1 |
| Removing repeats | RUN | Lines and alerts that ICD has are not counted twice | - | None | `ingest`, `e2e/test_growing_incidents.py` | 1 |
| Correlation into incidents | In memory for one hour (RUN) | Stored, across files of the same source, each link explained | Not across different log sources | Joining across sources; meanwhile Campaigns shows shared addresses | `correlation`, `e2e/test_growing_incidents.py` | 1 |
| Campaigns | CODE | Incidents that share an address or account | - | None | `console::test_the_graph_and_the_campaigns_join_incidents_only_by_what_they_share` | 1 |
| Risk score | Weighted points per alert and entity (RUN) | Fixed formula with visible parts; confidence kept apart | Expert ratings are open | Ratings by experts | `evaluation`, `correlation` | 1 |
| Cases: owner, notes, verdict, close, open again | RUN | Same, with rights per role | No attachments | Attachments | `cases` | 1 |
| Tasks and deadlines | Regulatory clocks (RUN) | Tasks with done or skipped, deadlines with a name and hours | No ready list of laws | None | `console::test_tasks_and_deadlines_of_an_incident` | 1 |
| Chat rooms, links for outsiders | CODE | None | All | Outsiders need a decision on who may see log data | - | 3 |
| Shift handover | CODE | Figures plus text; never changed afterwards | No duty roster | None | `console::test_a_shift_report_cannot_be_changed_afterwards` | 1 |
| Service targets | RUN | Per risk level, set by the manager | - | None | `console::test_targets_are_the_managers_and_every_scored_incident_has_one` | 1 |

## AI

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Explanation of an incident with sources | Statements counted, text shown with a warning | Every statement cites events; an answer that fails the checks is refused | - | None | `analysis` | 1 |
| Copilot | Free chat with tools (CODE) | Questions about one incident, checked like the analysis; no tools | No questions over everything | None soon: more reach needs a tool gate | `console::test_an_answer_that_fails_a_check_is_not_shown` and others; one cited answer of a real small model, see the [report](AISOC_PARITY_REPORT.md#tests) | 2 |
| Investigation with tools by itself | 6 rounds, read-only tools (CODE) | None | All | Read-only tools behind one gate ([design](ICD_AI_INVESTIGATION_DESIGN.md)) | - | 3 |
| Automatic closing of alerts by AI | From 0.85 confidence (CODE) | None | On purpose | None: a person decides | - | 4 |
| Ledger of AI steps | RUN | Prompt, model, versions and time of each report; questions in the audit log | No step player: there is one step | None | `analysis`, `audit` | 2 |
| Masking and hostile text | CODE | Names masked before the call; log text fenced as data | - | None | `evidence`, `analysis` | 1 |
| Quality of answers on real incidents | Not published | Not measured for prompt v3 | Both | Evaluation with the team's model | - | 5 |
| Cost page | RUN | Runs and failures per model; no price | Prices | None: local model | - | 4 |

## Search and intelligence

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Hunt over all events | Needs ClickHouse (CODE) | PostgreSQL: fields, networks, exclusions, facets; stops after 20 s | Slower above some million events; no sentence to query | Months as partitions when measured | `console::test_hunt_*`, `test_a_query_*`, `test_a_search_*`; timed with 500,000 events | 1 |
| Search over other SIEMs | CODE | None | All | Needs such a system | - | 3 |
| Own indicators, import, matches | RUN | Same; a match changes no risk | - | None | `console::test_an_indicator_*` | 1 |
| Threat feeds (KEV, MISP, OTX, TAXII) | CODE | Import of a file | No automatic feed | KEV and TAXII with a switch, as they open a way out | - | 2 |
| Decoys | Places them (CODE) | Registers and watches decoys that you made | Placement | None | `console`, seen in the running product | 2 |
| Attack graph | Needs Neo4j (not in the core, RUN) | From PostgreSQL, in every installation | - | None | `console::test_the_graph_*` | 1 |
| File integrity | Own agent (CODE) | What Wazuh reports | No own agent | None | `console::test_file_changes_are_what_wazuh_reported` | 2 |
| Exposure from outside (EASM) | CODE | None | All | Not planned: ICD sends nothing out by itself | - | 3 |

## Assets and vulnerabilities

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Asset register | Hosts from events (needs full profile) | Versions, owners, tiers, import; used in risk and in the safety gate | Unknown hosts are only named | None | `assets` | 1 |
| Vulnerabilities per asset | Scanners by connector (CODE) | By hand and CSV; shown on the incident | No scanner connector | With connectors | `console::test_a_scan_is_imported_whole_and_a_repaired_one_comes_back` | 2 |

## Response

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Approval by a person | RUN | Only a Security Analyst; dry run first; written reason for important assets | - | None | `response` | 1 |
| Action on real systems | 183 adapters (CODE, not run) | Simulated only | All | Lab and written approval | - | 4 |
| Cloud containment | CODE | None | All | As above | - | 4 |
| Playbooks | Drawing board, automatic steps (RUN) | Lists of steps by people, with versions | No automatic step | Only after real response is approved | `console::test_a_playbook_adds_tasks_and_starts_no_action` | 2 |
| Safety on critical or unknown targets | Asks more approval (CODE) | Never automatic; the system asks a person | - | None | `response/test_safety_gate.py` | 1 |

## Audit, people, administration

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Audit log | List, export (RUN) | Chain of hashes, signed checkpoints, limited database account, check in the browser, CSV | - | None | `audit`; deletion refused by the database in the running product | 1 |
| Protected original lines | Not studied | Rights per role, every reading recorded | - | None | `e2e/test_raw_log_access.py` | 1 |
| Roles | 3 fixed and own roles (RUN) | 5 fixed roles, compared with the server by a test | No own roles | None: separation of duties | `auth/test_permissions.py` | 1 |
| Access review | CODE | Accounts of ICD | Not of other systems | None | `console::test_an_access_review_is_recorded_and_changes_no_account` | 2 |
| Second factor, single sign-on | CODE | None | All | **Needs your approval**: it changes how people sign in | - | 3 |
| Many tenants (MSSP) | RUN | None | - | One organisation | - | 4 |
| Notifications | Mail, chat, push (CODE) | In the console and to a webhook | No mail | Mail | `console::test_a_webhook_gets_new_notifications_once_and_without_log_data` | 2 |
| Reports | Report builder (CODE) | Incident report with proof of origin, digest, print and PDF, CSV | No builder | None | `cases`, `console` | 1 |
| Compliance | Several frameworks (CODE) | 12 checks of ICD itself, two frameworks | Depth of AiSOC not studied | None | `console::test_setup_advice_and_compliance_come_from_the_database` | 2 |
| Team figures, insights, digest | RUN | From the database | - | None | `console::test_the_figures_agree_with_the_lists` | 1 |
| Attack simulation | RUN | None | - | Decision of the owner | - | 4 |
| Marketplace, training | CODE | None | - | No use for the first customers | - | 4 |
| Programming interface for others (keys, SDK, MCP) | CODE | Documented API; no keys | All | Keys with narrow rights | - | 3 |

## Running it

| Capability | AiSOC | ICD | Gap | Next action | Evidence | Class |
|---|---|---|---|---|---|---|
| Installation | 16 services in the core, 2,736 MiB idle | 5 containers and a database, 308 MiB idle | - | None | Compose run of 29 December | 1 |
| Upgrade, backup, restore | Not studied | Older database upgraded with every row; damaged data restored, chain intact | - | None | [Report](AISOC_PARITY_REPORT.md#tests) | 1 |
| Metrics and alarms | Prometheus and others (CODE) | SOC Operations page, health checks | No alarms outside | Metrics address | `console::test_the_figures_agree_with_the_lists` | 2 |
| Deleting old data | CODE | None | All | Needs a rule on how long evidence is kept | - | 3 |
| Very large volumes | Kafka, ClickHouse (CODE) | One server | Not measured above 500,000 events in this work | Measure 5 million | - | 5 |
