# The console, page by page

29 December 2026. What each page does, which API it reads and who may use it. How to work an incident is in the [user guide](user-guide.md). Every figure comes from the database at the moment of the request; nothing on a page is a fixed or invented number. A page that cannot be filled says why.

**Never by the console:** no page changes a risk score or a finished decision, and none acts on a real system. The rights are checked by the server on every request (`backend/app/auth/permissions.py`); the menu only leaves out what would be refused.

## Pages added on 29 December 2026

| Page | Address | API | Read by | Changed by |
|---|---|---|---|---|
| SOC Insights | `/insights` | `GET /metrics/insights` | who may read incidents | |
| SOC Operations | `/operations` | `GET /metrics/operations` | everyone with `uploads.read` | |
| Campaigns | `/campaigns` | `GET /campaigns` | who may read incidents | |
| Hunt | `/hunt` | `GET /events/search`, `/events/facets` | who may read log lines | |
| Evaluate on History | `/evaluate` | `POST /detection/evaluate` (stores nothing) | Analyst, Manager | |
| Detection Rules | `/rules` | `GET /detection/rules`, `/detection/rule-states` | everyone | Security Manager switches, with a reason |
| MITRE Coverage | `/coverage` | `GET /detection/coverage` | everyone | |
| Detection Tuning | `/tuning` | `GET /detection/quality` | who may read incidents | |
| Expected Activity | `/expected-activity` | `/expected-activity` | who may read incidents | Security Manager |
| Shifts | `/shifts` | `/shifts` | who may read incidents | Analyst, Manager; never edited afterwards |
| Threat Intel, Honeytokens | `/threat-intel`, `/decoys` | `/indicators` | who may read incidents | Analyst, Manager |
| Attack Graph | `/graph` | `GET /attack-graph` | who may read incidents | |
| AI Copilot | `/copilot` and a tab of the incident | `/incidents/{id}/copilot` | who may read incidents | Analyst, Manager ask |
| Coverage Advisor | `/advisor` | `GET /advice` | everyone; host names only with the right to read incidents | |
| Vulnerabilities | `/vulnerabilities` | `/vulnerabilities` | who may read assets | Risk Owner, Administrator |
| Risk Register (30 Dec) | `/risk-register`, and a box on the incident | `/risk-register`, `GET /incidents/{id}/risk-after-response` | who may read incidents | Analyst, Manager, Risk Owner propose; a second Risk Owner signs or closes ([rules](risk-register.md)) |
| Response Team (30 Dec) | `/response-team`, and the breach box and review of the incident | `/csirt`, `/incidents/{id}/breach`, `/incidents/{id}/review`, `/metrics/response-times` | who may read incidents | Manager; Manager and Risk Owner confirm a breach ([rules](after-the-incident.md)) |
| Governance (30 Dec) | `/governance` | `/governance/...` | Manager, Risk Owner, Auditor, Administrator | Manager, Risk Owner write; a second person, a Risk Owner, approves ([rules](governance.md)) |
| Blind Rating (30 Dec) | `/blind-rating` | `/rating-rounds` | who may read risks | Manager starts and closes; Analyst, Manager, Risk Owner rate ([rules](blind-rating.md)) |
| Playbooks | `/playbooks` | `/playbooks`, `/incidents/{id}/playbooks`, `/incidents/{id}/tasks` | everyone | Manager writes them; Analyst and Manager start them |
| File Integrity | `/file-integrity` | `GET /file-changes` | who may read log lines | |
| Get Started | `/get-started` | `GET /setup` | everyone | ICD checks each step itself |
| Connectors | `/connectors` | `/connectors`, `POST /ingest/{id}` | everyone | Administrator |
| Roles & Permissions | `/roles` | fixed table, compared with the server by a test | everyone | nobody |
| Access Review | `/access-review` | `/access-review` | who may read compliance | Administrator records |
| Compliance | `/compliance` | `GET /compliance` | Manager, Risk Owner, Auditor, Administrator | |
| Team Analytics | `/team` | `GET /metrics/team` | Security Manager | |
| SLA Tracking | `/sla` | `/sla` | who may read incidents | Security Manager sets targets |
| Executive Digest | `/digest` | `GET /reports/digest` | who may read incidents | |

The time range at the top of the window applies to every page that counts. The figures of Insights, Operations, SLA and the digest count by the time ICD received the data; Hunt and the alert list count by the time in the log.

## Hunt: how to write a query

Words are looked for in the summary and the fields of an event. Every part must match.

| Write | Finds |
|---|---|
| `failed` | the word, anywhere |
| `"sudo su"` | the exact text |
| `host:web-01`, `user:root`, `type:logon_failure`, `source:linux-auth` | one field |
| `src_ip:203.0.113.50`, `dst_ip:10.0.0.0/8`, `ip:…` | an address or a network |
| `port:22`, `suspicious:yes` | port; only what a rule, a tool or a dataset label reported |
| `-host:web-01` | everything except this |

A query becomes bound database parameters, never SQL text. At most 12 parts. A search stops after 20 seconds and asks for a shorter time range. Measured on 29 December with 500,000 stored events on a computer with 4 processors: a field about 0.4 s, a free word over all time about 5 s. Opening results is recorded in the audit log together with the query.

## Connectors

**A log source pushes to ICD.** The administrator adds it on the page and gets a token once; ICD keeps only its hash.

```bash
curl --fail --data-binary @new-lines.log \
  -H "Authorization: Bearer $ICD_TOKEN" -H "Content-Type: text/plain" \
  https://icd.example.org/api/ingest/<connector id>
```

A token belongs to one source and one log format. It can only add logs: it opens no other route. Lines that ICD already has are not counted twice, so a script may send the whole file again. A connector with more than 200 unread deliveries gets an error and must try again later.

**ICD notifies a webhook.** The message names the incident and what happened, as text for a team chat or as JSON. It holds no log lines, host names or addresses. ICD follows no redirect, and tries again with growing waits. The address may be inside your own network. An outside address needs a way out for `worker-ai`, the only service on the outer network besides `api` and `web`.

**Not connected directly:** firewalls, endpoint tools, cloud services and identity providers. What Wazuh reports about them arrives through the Wazuh source.

## Playbooks

A playbook is a list of steps for a kind of incident. Started on an incident, it becomes a task list at that version. A step is done by a person: a playbook starts no action and approves nothing. The step "Decision by a person" leads to the decision page, where only a Security Analyst decides. Four starter playbooks are installed; change them for your team.

## Threat intelligence, decoys and vulnerabilities

The lists are your own: entered by hand or imported as CSV. ICD asks no outside service, so no address of yours leaves the network. A match with an indicator or a decoy is a hint and **does not change the risk**.

A weakness is *reported* until a person verifies it: how it was checked, and which attacks use it. Only a verified one can change a risk ([asset-register.md](asset-register.md)). CVSS says how bad a weakness is, EPSS how likely someone uses it within 30 days. Both are shown with the weakness and never enter the risk.

## AI Copilot

The Copilot answers a question about one incident, from the masked evidence package and nothing else. It has no tools. ICD shows an answer only when every statement names events of the package, names nothing that is not in it, states no risk score, no level and no technique of its own, and claims no action. An answer that fails is not shown; the page says which check failed. Each question is recorded in the audit log.

Without a model the page says **No language model is configured**. To connect one: `ICD_ANALYSIS_BACKEND=openai_http` with `ICD_LLM_ENDPOINT` and `ICD_LLM_MODEL` ([ON_PREMISE_DEPLOYMENT.md](product/ON_PREMISE_DEPLOYMENT.md)).

## Keys

**Ctrl K** search and commands, **Ctrl J** Copilot, **?** all keys, **g** and then a letter for a page. Single keys do nothing while you type.
