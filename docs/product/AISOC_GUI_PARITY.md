# Page by page: AiSOC's console and ICD's

29 December 2026. AiSOC at `a8cce7b9` (version 25.1.0), read in the source (`apps/web/src/app`) and, for 24 screens, seen in a running copy. ICD on the branch `claude/aisoc-parity`, seen in a running copy in Docker with the synthetic logs of `fixtures/logs`. "Seen" means that both screens were photographed at 1440 pixels and compared by eye. There was no pixel comparison, and ICD does not claim to look identical.

**Result.** AiSOC's console has 64 signed-in pages. 41 have a working page, or a working part of a page, in ICD; 2 only forward to another page; 21 have none, each with its reason below. ICD's menu has 39 pages.

## How the look was rebuilt

No file, style sheet, icon, text or picture of AiSOC was copied ([licence](AISOC_PARITY_REPORT.md#licence)). The look was measured from the running console and written new in plain CSS.

| Part | AiSOC | ICD | Difference that stays |
|---|---|---|---|
| Frame | 240 px menu in groups, 64 px top bar, dark page with a faint grid | The same | Confirmations, outcomes and audit events say in words that a response was simulated |
| Menu | 49 entries, icon and name, active entry blue; collapses | 39 entries, the same groups, order and names where the page exists; collapses; a drawer on a phone | Each role sees only what it may use |
| Top bar | Page name, search with Ctrl K, time range, tenant, role, clock, theme, bell, account | The same, with "API online" instead of the tenant | One organisation, so no tenant |
| Type and colour | Inter and a monospaced font; near-black page, blue action, coloured figures | Inter and JetBrains Mono, served by ICD itself; the same scheme | ICD's text colours meet WCAG AA contrast, checked by a test, so a few greys are lighter |
| Light theme | Covers a part of the console | Covers every page | ICD is more complete |
| Building blocks | Figure cards, cards, chips, segments, badges, side panel, empty states with a round icon, saved views, green "Ask Copilot" button | All of them | |
| Keys | Ctrl K, Ctrl J, `?`, `g` and a letter | The same | |
| Phone | Drawer, and 9 separate pages for a person on call | Drawer; every page works from 390 px | No separate pages for a person on call |
| Sign in | Card with name and password, links to single sign-on | Card with name and password | No single sign-on |

## Pages that ICD has

| AiSOC page | ICD page | Compared | What still differs |
|---|---|---|---|
| `/dashboard` | Dashboard | Seen | Funnel, efficiency report, pipeline health, figure row, distribution: present. ICD adds what needs a decision now |
| `/dashboards/soc-insights` | SOC Insights | Source | Charts of ICD's own figures |
| `/dashboards/operations` | SOC Operations | Seen | Pipeline stages, sources, refused records, failed jobs. No figures per tenant |
| `/alerts` | Alerts | Seen | Figures, saved views, chips, side panel, switch to entities: present. No bulk change: an ICD alert has no state of its own, its incident has |
| `/alerts/[id]` | Alert | Source | Why, what to do, evidence |
| `/queue` | Investigation Queue | Seen | Mine, nobody's, all. Groups by reason instead of one list |
| `/cases` | Cases | Seen | Views, search, chips. A table instead of cards; a case is not made by hand, it is an incident that somebody took |
| `/cases/[id]` | Incident, 8 tabs | Seen | Tabs for overview, report, chain, graph, audit, tasks, Copilot. No chat rooms and no link for outsiders |
| `/campaigns` | Campaigns | Source | Joined only by what incidents share |
| `/hunt`, `/explore`, `/investigate` | Hunt | Seen | Query, facets, side panel, saved views, ready questions. No translation from a sentence to a query |
| `/access-review` | Access Review | Source | Accounts of ICD, not of other systems |
| `/evaluate` | Evaluate on History | Source | One rule at a time |
| `/detection`, `/detection/catalog` | Detection Rules | Seen | Cards with a switch; one list, because every rule is loaded |
| `/detection/[id]` | Rule | Source | Explains; the text of a rule is not edited in the browser |
| `/detection/coverage` | MITRE Coverage | Seen | Matrix with a side panel |
| `/detection/tuning`, `/noise-tuning` | Detection Tuning | Seen | Figures per rule; ICD proposes no change by itself |
| `/shifts` | Shifts | Source | |
| `/threat-intel` | Threat Intel | Seen | Own list; no feeds |
| `/graph` | Attack Graph | Seen (AiSOC's needs a service that its core lacks) | ICD's works in every installation |
| `/copilot` | AI Copilot | Seen | One incident per talk |
| `/coverage-advisor` | Coverage Advisor | Source | Gaps of this installation |
| `/playbooks`, `/playbooks/[id]` | Playbooks | Seen | Lists of steps; no drawing board, no automatic step |
| `/fim` | File Integrity | Source | From Wazuh |
| `/honeytokens` | Honeytokens | Source | ICD registers a decoy that you made; it does not place one |
| `/onboarding` | Get Started | Source | |
| `/connectors` | Connectors | Seen | 2 kinds: receive logs, send to a webhook |
| `/hosts` | Assets & Hosts | Seen | Registered assets; unknown hosts are named by the Coverage Advisor |
| `/settings/users` | Users | Source | |
| `/settings/rbac` | Roles & Permissions | Seen | Five fixed roles; no new roles |
| `/settings/expected-activity` | Expected Activity | Source | |
| `/settings/business-context` | Assets & Hosts | Source | Importance, owner and purpose of each asset |
| `/compliance`, `/compliance/[framework]` | Compliance | Source | 12 checks of ICD itself against ISO 27001 and NIST CSF |
| `/analytics/team`, `/sla`, `/reports/digest` | Team Analytics, SLA Tracking, Executive Digest | Source | |
| `/audit` | Audit Log | Seen | ICD can also prove that the log is unchanged; CSV export |
| `/settings` | Settings | Seen | Read-only: thresholds are reviewed files of the release |
| `/login` | Sign in | Seen | |

ICD has pages that AiSOC has not: Vulnerabilities as a list per asset, Response Center for simulated actions, Pending decision with a server-side countdown, Explanation of a score, AI Analysis, and the check that a report file is genuine.

## Pages that ICD does not have

| AiSOC page | Reason |
|---|---|
| `/mssp`, `/admin/tenants`, `/admin/waitlist` | ICD serves one organisation |
| `/purple-team` | Left out by decision of the project owner |
| `/response/cloud` | ICD acts on no real system; this needs a lab and a written approval |
| `/settings/mfa` | Changes how people sign in: needs the owner's explicit approval. The Compliance page says that it is missing |
| `/federated-search`, `/detection/siem-content` | Needs other SIEM systems to ask; none is available to test against |
| `/easm` | Scans from outside; ICD sends nothing out by itself |
| `/agentic`, `/detection/coverage/ai-threats`, `/ai-estate`, `/a2a` | Need detection content and log sources (web firewall, cloud, DNS, model gateways) that ICD does not read |
| `/threat-informed` | Needs data on attacker groups per sector. The Coverage Advisor names the gaps without that ranking |
| `/identity/permissions` | Needs the accounts of cloud and directory systems |
| `/compliance/soc2` | Evidence for service providers that sell to others |
| `/marketplace`, `/training` | Need a public catalogue and a library of exercises; no use for the first customers |
| `/detection/new`, `/detection/proposals` | ICD's rules are fixed, reviewed files; own rules in the browser are the next larger step |
| `/costs` | The model runs on the customer's computer and has no price; its numbers are on SOC Operations |

The 9 pages of the responder app, the public tools and the marketing pages are not part of the console and were not rebuilt.

## Checks on the pages

- Every page of the menu is opened by a test with the server's own answers, and once more with a failing server; it must name the failure and offer **Retry** (`frontend/src/pages/console.test.tsx`).
- 50 screens were opened on the running product in the five roles: no error in the browser, nothing wider than the window at 390, 820 and 1440 pixels.
- 21 workflows were clicked through on the running product, from "take the incident" to "decide" and "check the audit chain" ([report](AISOC_PARITY_REPORT.md#tests)).
- Not checked: screen readers, browsers other than Chromium.
