# After the incident

30 December 2026. The breach clock, the response team, the review, the times and the record for a GRC tool. Code: `backend/app/soc/breach.py` and `aftermath.py`, migration 0021.

## Breach of personal data

- ICD shows which attacked assets hold personal data. It never decides that a breach happened. A Security Manager or a Risk Owner confirms it, with the laws that apply, on the tab **Tasks and playbooks** of the incident. A person can also withdraw it with a reason.
- The clocks start at the moment the company became aware, which a person enters.
- ICD sends no report. It keeps the deadlines and who met them.

| Law | Duty | Time |
|---|---|---|
| Egypt, Law 151 of 2020, Art. 7 | Tell the Personal Data Protection Centre | 72 hours; at once when national security is concerned |
| Egypt, Law 151 of 2020, Art. 7 | Tell the affected people | 3 working days after the report to the Centre |
| GDPR, Art. 33 | Tell the authority | 72 hours |
| GDPR, Art. 34 | Tell the affected people when their risk is high | Without undue delay, no number in the law |

Working days leave out Friday and Saturday. ICD does not know public holidays. **A lawyer must confirm which law applies.**

Decree 816 of 2025 holds the executive regulations of the Egyptian law. By its Article 5 the report goes through the portal or the hotline of the centre. The Egyptian law has no lowest level of risk: every breach is reported. Source: summaries of law firms (Baker McKenzie, Andersen, A&O Shearman; read 30 Dec 2026), not the Arabic text.

## Response team

Page `/response-team`: six roles with a person, a deputy and how to reach them. The Security Manager fills it in. An incident shows whom to call now; ICD calls nobody.

## Review

Tab **Review** of an incident. Fixed rules draft what went well and what to improve from the stored records; the AI has no part in it. The team writes the root cause, the lessons and the actions. A Security Manager who did not write it approves it. A later change needs a new approval.

## Times

| Name | From | To |
|---|---|---|
| Detect (MTTD) | First event of the attack | ICD has the incident |
| Contain (MTTC) | ICD has the incident | Isolation, **simulated** |
| End of the case (MTTR) | ICD has the incident | Resolved |

Start targets, which the Security Manager can change: High 1 h, 4 h, 24 h; Medium 4 h, 24 h, 3 days; Low 24 h, 3 days, 7 days. They are our own proposal. An old log file gives a long time to detect.

## Record for a GRC tool

`GET /incidents/{id}/grc-record` gives one JSON file with the incident, its risk, the breach, the review and the times. ICD does not push it anywhere.
