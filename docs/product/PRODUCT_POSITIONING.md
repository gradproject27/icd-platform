# Product positioning

29 December 2026. The market statements are hypotheses. The product statements can be checked in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

**For** small security teams that must keep their data on their own server,
**who** cannot check every alert and must explain their decisions later,
**ICD** is an investigation and decision tool
**that** turns flagged events into incidents with checked evidence, a risk that reflects the business, and a controlled, recorded decision.
**Unlike** a SIEM or an autonomous AI analyst, it shows exactly why it says something, and it asks a person whenever acting would be risky.

## Beside the tools a team already has

| Tool | It answers | ICD adds |
|---|---|---|
| SIEM, for example Wazuh | What was logged? What matched a rule? | Which of it belongs together, how much it matters here, what to do |
| EDR | What happened on this device? | The wider incident, and the decision record |
| Case tool, for example DFIR-IRIS | Who is working on what? | The checked analysis and the risk before a case starts |

## What may be said today

- "Every AI statement must cite events from the incident, or the report is refused."
- "The risk score comes from a published formula. The AI cannot change it."
- "ICD never acts by itself on a critical, protected or unregistered asset."
- "Changes to the audit trail can be detected, also when the database administrator made them, if checkpoints are kept elsewhere."
- "It runs on one server with Docker Compose."

## What may not be said

| Not allowed | Why |
|---|---|
| "Detects attacks" | ICD investigates what a source flagged |
| "Blocks" or "isolates" without "simulated" | Every action is simulated |
| "Reduces response time by …" or "saves … hours" | Not measured |
| "Accurate" with a number | The only accuracy numbers are indicative, on test data |
| "Works with Wazuh", or with any other product | No connector exists yet |
| "Trusted by", "customers say" | There are none |
| "The only product that …" | A comparable open-source product exists |
| "Compliant with …" | Not assessed |
