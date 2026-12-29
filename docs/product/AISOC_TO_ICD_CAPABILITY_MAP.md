# AiSOC and ICD: capability map

29 December 2026. "Before" is ICD at commit `d23ed9a`. "Now" is the working version described in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md). How AiSOC does each item, with its inputs and outputs, is in [AISOC_REVERSE_ENGINEERING.md](AISOC_REVERSE_ENGINEERING.md). AiSOC paths are short: `fusion/` means `services/fusion/app/services/`, and so on.

**Priority:** P0 needed for the complete workflow; P1 makes it useful for a team; P2 later; "no" not planned.

| AiSOC capability | AiSOC reference | ICD before | Gap | ICD implementation | Priority | Test |
|---|---|---|---|---|---|---|
| Collect logs | `services/ingest` (Go), 69 connectors by its own count | Upload of research datasets | No real log formats | **Done:** Linux sign-in log, web server log, Windows events, Wazuh alerts, by upload (`app/ingest/`). Not done: live collection | P0; live P2 | `tests/ingest/`, `tests/e2e/test_logs_to_report.py` |
| One event form | `normalizer.go` (OCSF) | Own Event contract, ECS export | None | Kept | - | `tests/contracts/` |
| Bad records and repeats | `fusion/dlq.py`, idempotent handling | Quarantine with reason | The same line sent twice counted twice | **Done:** `already_ingested`, also inside a longer file | P0 | `tests/e2e/test_logs_to_report.py` |
| Rules on one event and over time | `fusion/detection_engine.py`, `windowed_detection.py` | Only flags of the source | ICD found nothing itself | **Done:** 17 rules in one readable file, event time windows ([detection-rules.md](../detection-rules.md)) | P0 | `tests/detection/` |
| Alerts | `fusion/alert_sink.py` | None | No step between event and incident | **Done:** alert list and page with rule, evidence, advice | P0 | `tests/api/`, `pages/soc.test.tsx` |
| Join alerts to incidents | `fusion/correlator.py`, `deduplicator.py` | Link by address, host and account with time limits | Rule results not used | **Done:** `correlation-v3`; related incidents shown | P0 | `tests/correlation/` |
| Risk per entity | `fusion/entity_risk.py` | Entity page | None | Kept | - | `tests/api/` |
| Asset context, unknown stays unknown | `fusion/asset_context.py` | Asset register with uncertain matches | None | Kept; assets now also in the evidence for the AI | P1 | `tests/assets/` |
| Explained risk | `fusion/confidence.py` | Fixed formula with factors | Severity came only from the technique | **Done:** `risk-v0.2` uses the rule's severity; thresholds not changed | P0 | `tests/correlation/` |
| AI investigation | `services/agents` (several agents) | One checked analysis with citations | The model did not see which rule fired | **Done:** prompt v3 gives the alert and asset facts. One analysis, no free-running agents | P0 | `tests/analysis/` |
| Defence against text in logs | `prompt_sanitizer.py` | Markup removal, injection check | None | Kept | - | `tests/analysis/` |
| Trace of AI work | `investigator/ledger.py` | Report, model, prompt version, tries, checks | No place to see all analyses | **Done:** AI analysis page. Not done: every single step | P1 | `pages/soc.test.tsx` |
| Stuck runs | `run_reaper.py` | Leases, retries, escalation | None | Kept; checked with the model switched off | P0 | acceptance step 11 |
| Approval that can only become stricter | `approval_rules.py` | Safety gate | People could not see it in advance | **Done:** dry run before the decision | P0 | `tests/response/`, acceptance 13 and 14 |
| Real actions, check, undo | `live_actions/`, `verification.py`, `rollback.py` | Simulated; blocks end by themselves | Real execution | Not done on purpose. The response center says "simulated" | no, without a lab and approval | the executor test for forbidden imports |
| Owner, notes, verdict | `endpoints/cases.py` | Close with a comment | No case work | **Done:** owner, notes that cannot be changed, verdict, reopen, work lists. Not done: tasks | P0; tasks P2 | `tests/cases/`, acceptance 16 |
| Evidence file | `evidence_bundle.py` | Export of events | No report of an incident | **Done:** report as JSON and for print; its fingerprint is in the audit trail | P0 | `tests/cases/`, acceptance 17 |
| Audit chain | `audit_hash.py` | Hash chain and signed checkpoints | None | Kept; now also cases, verdicts and exports | - | `tests/audit/` |
| Navigation, timeline, work list | `apps/web` | Incident pages | No clear order of work | **Done:** four groups, attack timeline, cases, filters in the address. Own design | P0 | `frontend/src`, browser check |
| Several tenants | PostgreSQL row rules | One organisation | - | Not planned | no | - |
| Threat intelligence | `services/threatintel` | ATT&CK names | Known bad addresses, known weaknesses | Later | P2 | - |
| Search in all events | ClickHouse, OpenSearch | Search in incidents | No free search | Later, in PostgreSQL first | P2 | - |
| Behaviour models, traps, attack simulation | `ueba`, `honeytokens`, `purple-team` | None | - | Not planned | no | - |
