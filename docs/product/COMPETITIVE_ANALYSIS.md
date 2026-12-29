# Competitive analysis

Sources read on 29 December 2026, unless stated. ICD has tested none of these products. No code was copied from any of them.

## How far each statement can be trusted

| Mark | Meaning |
|---|---|
| **V** | Verified implementation: seen in the public source code or in the project's own technical documents |
| **A** | Officially advertised: the vendor says so |
| **C** | Reported by a third party |
| **U** | Unverified marketing claim: no detail that could be checked |
| **?** | Nothing found. This does not mean that the product lacks it |

A part that can be installed locally is not counted as a full on-premise product.

## Open-source products

### AiSOC (closest product found)

Source: [github.com/beenuar/AiSOC](https://github.com/beenuar/AiSOC). Licence AGPL-3.0. About 9,800 stars and 2,330 commits.

| Topic | Finding |
|---|---|
| Customer, deployment | Self-hosted SOC platform on Docker Compose. About 20 services; the core profile has 16 and asks for about 8 GB of memory and 20 GB of disk (V, README) |
| Detection, correlation | 3,027 executable rules of 7,409 listed (V, README); correlation and entity risk roll-up, method not described |
| AI, evidence | Investigation ledger; statements carry citations or are marked "uncited"; signed evidence bundle; local models through Ollama (V, README) |
| Approval | A person approves unless the tenant allows autonomy; the approver may not be the requester (V, README) |
| Audit | Tamper-evident chain in PostgreSQL (V, README) |
| Integrations | 98 connectors (A) |
| Asset criticality in risk | ? |
| Limits it states itself | Its benchmarks only check self-consistency, and "No hosted provider has ever been exercised here" |

### DHRUVA

Source: [github.com/Secure-Sleuths/DHRUVA](https://github.com/Secure-Sleuths/DHRUVA). Licence Apache-2.0. AI triage for Wazuh 4.x. It replaces identifiers with tokens before the model sees them, shows its risk arithmetic, and has roles and PostgreSQL (V, README). Automated response and reporting are in the paid edition (A).

### Wazuh-Autopilot

Source: [github.com/gensecaihq/Wazuh-Autopilot](https://github.com/gensecaihq/Wazuh-Autopilot). Policy-limited autonomy, approvals, roles, audit and Ollama for Wazuh. Only its public summary was read (C).

### DFIR-IRIS

Source: [github.com/dfir-iris/iris-web](https://github.com/dfir-iris/iris-web). Licence LGPL-3.0. Collaborative incident cases, notes, timelines and modules; six Compose services. Stable version 2.4.29; 3.0.0-beta.1 is marked as not for production (V). AI analysis and an audit chain: ?.

### Wazuh

Open-source SIEM and XDR, GPLv2 with some AGPL parts. Version 5.0.0 was released on 15 December 2026: new normalisation engine and schema, and rules written for 4.x must be rewritten (V, release notes). The vendor's sizing for one server is 4 vCPU, 8 GB and 120 GB for 1 to 25 agents, and 8 vCPU, 16 GB and 230 GB for 51 to 100 (A). It is the most likely **source** for ICD, not a rival.

### Security Onion

Free distribution with Suricata, Zeek, the Elastic components and case handling; Elastic License 2.0 for its own parts. The AI assistant, reports and OpenID login belong to the paid Pro licence (A, release notes).

## Commercial products

| Product | Deployment | AI and evidence | Approval | Price | Source |
|---|---|---|---|---|---|
| **TheHive** (StrangeBee) | On-premise or cloud (A) | AI features and audit trail in the top edition (A) | ? | From €26,000 a year on-premise; free Community licence with limits (A) | vendor price page |
| **Imperum** | Cloud, on-premise, air-gapped with "Local AI" (A) | 600+ collectors, host isolation, SIGMA (A); asset and risk method ? | ? | Contact sales | Cybersectools listing; CrowdStrike datasheet |
| **Priam AVA** | "Cloud, on-prem, or private" (U) | Verdict true, false or inconclusive, with evidence, gaps and audit trail (A) | ? | ? | [vendor page](https://priam-marketing.pages.dev) |
| **Sekoia** | Self-hosted edition announced on 27 October 2026 (A) | Requirements ? | Human approval control (A) | ? | [Help Net Security](https://www.helpnetsecurity.com/2026/10/27/sekoia-self-hosted) |
| **SOCFirst AI** | Cloud only (C) | AI triage (C) | ? | ? | itechguides.com |
| **Intezer** | Cloud service (A) | Automated triage; case management is an add-on (A) | ? | By number of endpoints (A) | [intezer.com/pricing](https://intezer.com/pricing) |
| **Radiant** | Not stated on the page read | AI triage, unlimited log retention (A) | Manual or automatic execution (A) | ? | [platform page](https://radiantsecurity.ai/platform.md) |
| **Microsoft Sentinel** | Cloud (A) | Incidents, playbooks, Copilot (A) | In playbooks (A) | By data volume (A) | earlier study, 25 November |

## Could not be identified

**ACI (Autonomous Case Investigator)** and **SOC Beacon**: no product with either name could be confirmed. Similar names exist (Beacon Security, NightBeacon) and were not assumed to be the same.

## Limits of this study

- Everything comes from public pages and source repositories. No product was installed, and no customer was asked.
- Prices and versions change. Check them again before they are used in a decision.
- Earlier studies: [research/competitor-feature-study.md](../research/competitor-feature-study.md).
