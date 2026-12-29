# AiSOC parity: report of the work

29 December 2026. This branch starts from `9cc626f` (draft pull request #79). It is a draft pull request of its own and is not merged.

**Result.** ICD now has a console of the same extent and order as AiSOC's for everything that ICD does, and 31 of 65 compared capabilities are fully covered and tested. **Full parity is not reached.** 14 are covered in part, 11 are missing, 7 do not apply and 2 cannot be verified here. The largest gaps are connectors to real products, the amount of detection rules, and real response.

- [Page by page](AISOC_GUI_PARITY.md)
- [Function by function](AISOC_FEATURE_PARITY.md)
- [What each new page does](../console.md)

## Implementation

| Part | What was added |
|---|---|
| Server | Package `backend/app/soc`: search, indicators and decoys, vulnerabilities, connectors, rule life and quality, attack graph, tasks, playbooks, handover, targets, figures, setup, compliance, copilot, file changes |
| Interfaces | `backend/app/api/intake.py` (upload and push), `export.py` (CSV); contracts 1.7, only additions |
| Database | Migration `0017_console`: 14 new tables, one more job kind; no existing table or row is changed or removed |
| Console | Shell with side menu, command palette and keys; 26 new pages; `styles/console.css`; changed dashboard, queue, cases, incident, assets, audit |
| New dependencies | Server: none. Console: two fonts, `@fontsource-variable/inter` 5.3.2 and `jetbrains-mono` 5.3.1, under OFL-1.1. They are served by ICD, so that no page asks another server |

Two things behave differently from before:

- The console opens dark. Before, it followed the system. A saved choice is kept.
- The jump field in the header is now part of the search window (Ctrl K).

## Tests

Machine: 4 cores, 16 GB, PostgreSQL 16 for the tests and PostgreSQL 17 in Docker.

| Command | Result |
|---|---|
| `python -m pytest` in `backend`, with `DATABASE_URL`, in 7 parts | 2,180 passed, 0 failed |
| `ruff check .` and `ruff format --check .` | clean |
| `npx vitest run` | 483 passed, 0 failed |
| `npm run lint`, `npx tsc -b`, `npm run contracts:check`, `npm run build` | clean |
| `docker compose build`, `docker compose up -d --wait` | 5 containers healthy |

No server test was removed. Ten console tests were replaced: two for the jump field and eight for the theme, because both behave differently now. Seven new ones cover the new behaviour.

**In the running product (Docker):**

| Check | Result |
|---|---|
| 50 pages in five roles, 1,440 pixels wide; main pages at 390, 768 and 820 | No page failed and none was wider than the window |
| 21 tasks from start to end, such as taking an incident, a playbook, an import, a hunt, a handover, a decision, a connector | All worked |
| Old database (migration 0015) upgraded | 5 uploads, 111 events, 33 incidents and 134 audit records were all kept |
| Backup, deliberate damage, restore | Every count came back; the audit chain and a checkpoint were intact |
| Application account tries to delete audit records | Refused by the database |
| 500,000 events | Free word over all time: 4.6 to 5.9 s. Other hunts: under 1.3 s. Other pages: under 0.2 s |
| Memory without work | 308 MiB |
| Copilot with a real model (Qwen3-4B on the processor of the test machine) | Three answers: one was correct and cited its event, two were refused because of their form. An answer took 2 to 4 minutes. This says nothing about quality |

The trial with the real model showed four faults, which were repaired:

- The copilot refused answers in which the model wrote its thinking first.
- With the strict answer form switched on, it sent the form of the analysis instead of its own.
- Docker Compose did not pass that switch on.
- A connection that the model server cuts was not reported as "no answer".

The strict form was not confirmed with a real server: the one used here crashed on it.

**Not tested:** screen readers, browsers other than Chromium, a real Wazuh server, more than 500,000 events, many people at the same time, how often the rules are wrong in a real network, and the quality of AI answers. CI results are on the pull request.

**Skipped or blocked:** no test was skipped. Nothing was tested against real products of other makers, because none is available here.

## Safety

| Rule | How it is kept |
|---|---|
| AI invents nothing and decides nothing | Copilot answers cite events and pass the same checks as reports. An answer that fails is not shown. It has no tools and changes nothing |
| Detection does not depend on AI | Rules and formula are fixed code. Indicators, vulnerabilities and expected activity are shown beside an incident and never change its score |
| People approve | Playbooks only add tasks. No new way to approve or run a response exists. Responses stay simulated |
| Log text stays protected | Hunt and file changes need the right to read raw logs. The search window, notifications, webhooks and CSV files hold no log text for others |
| Evidence and history stay | New tables only. A shift report and an access review cannot be changed. A new text of a playbook is a new version |
| Changes are recorded | Every change made on a new page writes an audit record in the same transaction. The only exception is a saved view, which holds filters |

**One new way in needs your attention.** Log sources can now send files to `POST /ingest/{connector_id}` with a token instead of a login. The token is stored only as a hash, works for one source, can only deliver files and can be replaced. Without a connector, which only an administrator can create, the address accepts nothing. People's login and rights are unchanged.

**Remaining risks**

- A webhook sends the event, the incident's number, the reason and the time to the address that the administrator enters. It never sends hosts, accounts, addresses or log lines. There is no list of permitted addresses, so an administrator can name any server that the network lets ICD reach.
- Old data is never deleted automatically.
- There is no second factor at login.
- The supervisor has not yet agreed to ICD's own detection rules and the narrower FR-27.

## Licence

- AiSOC states AGPL-3.0 for the studied version (25.1.0). Its file `LICENSE.MIT` says that releases up to 23.9.0 were under MIT. Its trademark file forbids the use of its name and logo.
- **No code, text, rule, picture or style file of AiSOC is in ICD.** The pages and functions were written new. Ideas, page order and function names in general use were taken as a reference.
- AiSOC was only run for study, outside this repository. Its pictures are not in this repository.
- A resemblance in appearance is intended. This is an engineer's assessment and not legal advice. Before selling ICD, a lawyer should look at it.
- Using the older MIT version directly would need such a check first. It was not used.

## Status

**Complete:** the pages for everything that ICD does; 31 capabilities.

**In part:** 14 capabilities, each with its gap in the [table](AISOC_FEATURE_PARITY.md).

**Remaining, in this order:**

1. Syslog receiver and a connector to the Wazuh API.
2. Import of Sigma rules, switched off until a person approves them.
3. Read-only tools for the copilot behind one gate, after an evaluation with the team's model.
4. Threat feeds, mail, attachments, deletion of old data by a rule.
5. After approval only: second factor and single sign-on; response on real systems in a lab.

**Next action:** read the draft pull request and its CI run, and try the branch on the team's computer.
