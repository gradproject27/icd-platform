# Competitive gap analysis

29 December 2026. Based on [COMPETITIVE_ANALYSIS.md](COMPETITIVE_ANALYSIS.md) and on ICD's code and tests.

## What ICD does well

| Strength | Evidence | Do others have it? |
|---|---|---|
| A report with a wrong or missing citation is **refused**, not only marked | Grounding tests; 81 recorded real answers re-checked | AiSOC marks statements as "uncited" |
| Three separate measures, each explained | Assessment box on the incident; tests | Not found described elsewhere |
| Asset importance in a published formula, with a cautious value for unknown assets | `risk.toml`, tests | Not found in AiSOC's documents; others do not say |
| A response window that ends in escalation when acting would be unsafe | Safety gate tests | Approval is common. This rule was not found described |
| Identifiers are masked before the model sees them | Masking tests | DHRUVA does this too |
| Tamper-evident audit with checkpoints kept elsewhere | Tamper tests, restore test | AiSOC has a chain too |
| Six small services, about 280 MB of memory in use while idle | Measured on the test machine, without a model | AiSOC's core asks for about 8 GB, for much more function |

## What others do better

| Gap | Who | Importance for ICD |
|---|---|---|
| Live collection and connectors | Wazuh, AiSOC, Imperum, all SIEMs | **Blocks a pilot** |
| Detection rules | Wazuh, AiSOC, Security Onion | High. Take over the source's alerts first |
| Case work: assignment, notes, tasks, handover | DFIR-IRIS, TheHive | **High** for daily use |
| Reports to give to a manager or an auditor | TheHive, AiSOC | High |
| Real response | Most commercial products | Deliberately later |
| Single sign-on, multi-factor login | Security Onion Pro, commercial products | High before wide use |
| Users, community, references | All of them | Cannot be built. It must be earned |

## Integrate, do not rebuild

- **Wazuh** for collection, agents and detection.
- **Suricata and Zeek** for network sensors, through Wazuh or their files.
- **DFIR-IRIS** or **TheHive** when a team already manages cases there: export to it.
- **Ollama or any OpenAI-compatible server** for the model.
- **The customer's own identity provider** for single sign-on.

## Do not build

A log store with search, endpoint agents, a threat-intelligence platform, a playbook designer, a compliance suite, an attack engine, a machine-learned anomaly detector, a cloud edition, a Kubernetes edition.

## Differences worth testing with customers

1. Refusing unsupported AI statements.
2. "Not registered" and "critical" always mean "ask a person".
3. An audit trail that an outside auditor can check without trusting the administrator.
4. Small enough for one server and one part-time administrator.

None is proven to matter to a buyer. An open-source rival, AiSOC, is close on 1 and 3, so ICD's case rests on 2, on 4 and on the quality of the investigation.

## Gaps that block commercial use

| # | Gap | State |
|---|---|---|
| 1 | No input from a customer's own tools | Not started |
| 2 | AI quality on real incidents is not measured inside the product | Partial: 81 recorded answers, two test sets |
| 3 | Large attacks are split into many incidents (pairwise recall 0.041 on UNSW-NB15 file 1) | Investigated; a method is proposed and awaits a decision |
| 4 | No case assignment, notes or feedback | Not started |
| 5 | No multi-factor login or single sign-on | Not started |
| 6 | No outside security test | Not started |
| 7 | No customer has used it | See [MARKET_VALIDATION.md](MARKET_VALIDATION.md) |
