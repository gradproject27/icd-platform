# Incident, response-window and decision API (Step 8)

Owner of the wiring: C4 (Step 8, decision S8-D1), on code owned by C1 (incident storage), C3 (correlation, risk) and C5 (response engine). Reviewers: C1/C5 owner and C3. Shapes: the ones C4 proposed in #22 and #23, adopted under W3-D9; JSON Schemas in [`docs/api/schemas/`](api/schemas/), examples in [`docs/api/examples/`](api/examples/), both generated or checked by `backend/tests/api/test_api_shapes.py`.

The routes in `backend/app/api/incidents.py` only **read and pass on** what is stored. They compute no risk score, pick no scenario and change no rule of the response engine.

## 1. Endpoints

Paths as the API sees them; the dashboard calls them under `/api` (same origin, A2.14). Every error uses C1's shape `{"error": {"code", "message"}}`.

| Method and path | Answer | Source |
|---|---|---|
| `GET /incidents` | `IncidentList`: `{items, total, limit, offset}`. Optional: `upload_id` (incidents that hold events of it), `status` and `risk_level` (repeatable; `risk_level=none` = not scored), `q` (part of the ID or type), `sort` (`-first_event_at` default, `first_event_at`, `-last_event_at`, `-risk_score`, `risk_score`), `limit` (1 to 1000, default 1000), `offset`. `total` counts every match, on all pages | `incidents` table (C1, migration 0005) |
| `GET /incident-counts` | `IncidentCounts`: totals over every stored incident by status, risk level, hour of the first event and configuration version | `incidents` + `incident_lifecycle` |
| `GET /entity-risk?upload_id=` | `EntityRiskList`: per source-side entity of the stored incidents (of one upload if `upload_id` is given): a rank-weighted roll-up of its incidents' risk scores (0-100) with C3's level, its incidents, the distinct ATT&CK tactics of its flagged events and threshold flags; window, thresholds and config versions. **Read-only**: never changes an incident score or starts a response (P3, [correlation-and-risk-design.md](correlation-and-risk-design.md) section 17) | `incidents` + `incident_events` + `events`, `entity_risk` (C3) |
| `GET /incidents/{id}` | `IncidentSummary`: `{incident, entities, recommended_scenario_id, …}`. `upload_count`: log files behind its events. `continues` `{incident_id, reason}` and `continued_by`: the same attack in other incidents (P1); 404 `not_found` | as above |
| `GET /incidents/{id}/events` | `IncidentEventList`: `{items: [{event, role, link_keys}], total, limit, offset}`, oldest first; `limit` 1 to 1000 | `incident_events` + `events` |
| `GET /incidents/{id}/key-facts` | `IncidentKeyFacts`: start (earliest flagged event, its host or internal destination, its external source IP), end, flagged and context counts, and attack types, MITRE ATT&CK tactics (from the reviewed table `tactics.toml`, `tactics_config_version`; never chosen by the model), hosts, internal and external IPs, destination ports and accounts, each with its event count, first time and cited flagged events. Also `patterns`: count and order markers over the same flagged events (`patterns.toml`, P5; markers only, never a flag or a score change). Computed by code from the **flagged events only**, with response.toml's internal networks; never by the model, never sent to it, and nothing is stored or audited. Lists hold at most 20 values (`truncated`), each citing at most 10 events. 404 `not_found` | `incident_events` + `events`, `app/incidents/key_facts.py` (proposal P1 of the competitor feature study, PR #51) |
| `GET /incidents/{id}/events/{event_id}/original` | `OriginalRecord`: `{event_id, record_ref, source_file, line}`; 404 `original_not_available` when the uploaded file is gone or the event's `record_ref` is not a line (the `fixture` dataset) | the uploaded file, `read_original` (C2) |
| `GET /incidents/{id}/report` | `AnalysisReport` (contracts) that the incident's `latest_report_id` names, **un-masked for display**: host, user and IP tokens in the text fields are replaced with the real values from the package's masking map (C2-D7). The stored copy stays masked; the un-masked copy is never stored. Header `X-ICD-Report-Masked: 1` when a token is still in the text (map missing, or a token the model invented) (C4-D1). 404 `report_not_available` until the analysis job has stored a valid report | `analysis_reports` (AI1, migration 0006) via `latest_report`; `masking_maps` via `load_masking_map` + `unmask_report` (C2) |
| `GET /incidents/{id}/evaluation` | `ConfidenceEvidence`: the parts of the analysis confidence, and the register entries behind the latest risk score | `analysis_reports`, `risk_assessments` |
| `POST /incidents/{id}/close` | body `{comment, verdict}` (both optional in the body, but an incident without a verdict cannot be closed) → `IncidentSummary`, now `closed`; 409 `not_resolved` unless it was `resolved` (T13) | C5 `close` |
| `GET /incidents/{id}/audit` | `AuditTrail`: `{items: AuditRecord[]}` in written order | C5 `audit_records` |
| `GET /incidents/{id}/containments` | `ContainmentList`: `{items: SimulatedContainment[]}`, the simulated IP blocks the incident started or last extended, oldest first, each with `ends_at`, `status` (`active`, `reverted`), `offence` and `simulated: true` (P2, [response-engine.md](response-engine.md) section 7a). Empty for an incident without a succeeded S2; 404 `not_found` for an unknown incident | C5 `simulated_containments` (migration 0007) via `containments_of` |
| `GET /response-windows/{id}` | `ResponseWindow`, times with milliseconds (spec section 7); 404 `not_found` when the incident never had a window | C5 `window_of` |
| `GET /incidents/{id}/decision` | `DecisionRecord` of the latest recorded decision; 404 `not_found` when none | C5 audit trail and actions |
| `POST /incidents/{id}/decisions` | body `DecisionRequest` `{decision, scenario_id, window_id, comment}` → **201** `DecisionRecord` | C5 `decide` |
| `WS /ws/response-windows?incident_id=` | `response_window.opened`, `.decided`, `.expired` (fields of spec section 7) | C5 `window_of`, read every 0.5 s |
| `GET /scenarios` | `ScenarioCatalogue`: catalogue v0 from `response.toml` (title, `automatic`, needs) with display metadata from `scenario_meta.toml` (impact, reversible, how it is reverted). **Display only**: the catalogue lookup never reads it (P6, [response-engine.md](response-engine.md) section 7b) | `response.toml`, `scenario_meta.toml` |
| `GET /decisions/recent?hours=` | `RecentDecisionList`: analyst decisions (`decision.recorded`) and system selections at the deadline (`scenario.selected`) of the last `hours` (1 to 168, default 72) by the server clock, newest first, at most 200 (P6) | C5 `audit_records`, read only |
| `GET /me` | `CurrentUser`: `{user, role, permissions, must_change_password}`; 401 `not_authenticated` without a session | `users`, `user_sessions` |
| `GET /notifications?after=&limit=` | `NotificationList`: `{items: AuditRecord[]}`, C5's `notification.sent` records of every incident, newest first, `limit` 1 to 100 (default 50); with `after` (a `record_id`), only records written after it; an unknown `after` is ignored (S8-D8) | C5 `audit_records`, read only |
| `POST /incidents/{id}/analysis` | body `{force}` (optional; `force: true` skips the report cache) → **202** `JobAccepted`, header `Location`; an analysis already queued or running for the incident is returned instead of a second one; 404 `not_found`. The ingest job already queues one analysis per incident, so this is for a re-run (C1 decision F8) | `jobs` (kind `analysis`), [prototype-architecture.md](prototype-architecture.md) |

**Added on 29 Dec 2026** (code: `app/api/alerts.py`, `cases.py`, `responses.py`; who may call what: [SECURITY_MODEL.md](product/SECURITY_MODEL.md)):

| Method and path | Answer |
|---|---|
| `GET /alerts` | `AlertList`, newest first. Filters: `severity`, `rule_id`, `upload_id`, `incident_id`, `q`; `limit`, `offset` |
| `GET /alerts/{alert_id}` | `AlertDetail`: the alert, its events, and the rule's description, advice and known false alarms |
| `GET /detection/rules` | `RuleCatalogue`: the rules in use, their version and fingerprint |
| `GET /case-owners` | Accounts that can own an incident |
| `GET /incidents/{id}/case` | `CaseFile`: owner, verdict, notes |
| `PUT /incidents/{id}/case/assignee` | body `{assignee, expected}`; 409 when somebody else changed the owner in the meantime |
| `POST /incidents/{id}/case/notes` | body `{body}` → 201. A note is never changed or deleted |
| `PUT /incidents/{id}/case/verdict` | body `{verdict, reason}`; `true_positive`, `benign_true_positive` or `false_positive` |
| `POST /incidents/{id}/reopen` | body `{reason}`; back to `awaiting_human_decision` (T18) |
| `GET /incidents/{id}/related` | Other incidents with the same host, account or source address |
| `GET /incidents/{id}/response-preview` | `ResponsePreview`: what each scenario would act on, how it is undone, whether a person must decide. Changes nothing |
| `POST /incidents/{id}/report-export` | `ReportExport`: the report file and its SHA-256; recorded as `incident.report_exported` |
| `GET /response-actions`, `GET /containments` | Simulated actions and blocks of all incidents |
| `GET /audit/exports/{sha256}` | Whether ICD created a report with this fingerprint; 404 when not |

`GET /incidents` also takes `owner` (`mine`, `nobody`), `assignee`, `verdict`, `open_only` and `analysis_status`. `q` also finds an exact host, address or account.

**Entities** are the distinct `host`, `user`, `src_ip` and `dst_ip` values of all the incident's events, flagged and context (as C4's stub did; C3 may restrict them to flagged events).

**Status.** Once C5's engine tracks an incident (`incident_lifecycle`), its status replaces the one stored with the incident, and `recommended_scenario_id` is the engine's catalogue recommendation. Until then the status is the stored one (`new`) and the recommendation is `null`.

## 2. Decisions

- `decision`: `approve` (takes the recommended scenario; a different `scenario_id` is refused), `reject` (no `scenario_id`), `select` (`scenario_id` S1 to S4), or `no_action` (T16, comment required, only without an open window).
- `window_id`: the open window the analyst answers, or null.
- **Who decides.** The signed-in user, who must be a Security Analyst (`soc_analyst`). Nothing in the request can name another person. Every route is checked against `app/auth/permissions.py` ([SECURITY_MODEL.md](product/SECURITY_MODEL.md)).
- An approve or select on a protected or tier 1 or 2 asset needs a `comment` (422 without one).
- An approve or select runs the simulated action at once, so the 201 answer already carries the `ResponseAction` in its final state and the incident `resolved` (or `simulated_failed`).

| Refusal (C5's reason) | HTTP | `error.code` |
|---|---|---|
| not a Security Analyst | 403 | `not_authorized` |
| incident unknown to C5's engine | 404 | `not_found` |
| decision already recorded | 409 | `already_decided` |
| other wrong state (`wrong_state`) | 409 | `not_awaiting_decision` |
| window expired, at or after `deadline_at` | 409 | `window_expired` |
| `window_id` is not the open window | 409 | `window_mismatch` |
| `no_action` while a window is open | 409 | `window_open` |
| bad body, no recommendation, wrong or missing scenario, missing data or comment | 422 | `validation_error` |

Every refusal is also in the audit trail as `decision.refused`.

## 3. Gaps this does not close

- **No configuration read** (`GET /config/risk`: thresholds, weights and other values of `risk.toml` and `correlation.toml`). The configuration view shows only the versions the incidents carry.
- **No 30-second reminder** (`response_window.reminder`, OD-19, proposed).
- **The notification "read" marker is per browser** (`localStorage`), not per user.
- **Every analyst sees every incident.** The owner of a case is a work list, not a permission.
- **Registering an asset does not rescore stored incidents.** They keep the score, and the register entry, they were scored with.
