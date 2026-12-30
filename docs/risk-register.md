# Risk register

30 December 2026. Which risks are on the register, what can be decided about them, and who signs. Code: `backend/app/soc/risks.py`, tables `risks` and `risk_treatments` (migration 0020), page `/risk-register`.

## What is on it

A person puts a risk on the register, from an incident or from a weakness. ICD adds none by itself.

| Source | Risk now |
|---|---|
| Incident | The incident's own risk ([method](correlation-and-risk-design.md), section 9B), and the projected risk after its response |
| Weakness | A person gives the likelihood. The impact is the one the Risk Owner confirmed for the asset, or High when none is confirmed. NIST SP 800-30 Table I-2 gives the risk |

The level is read again at every look, never copied. The owner of the asset is the owner of the risk, unless another name is given.

## The four treatments

| Treatment | Needs | Counts |
|---|---|---|
| Mitigate | What will be done, by which day | At once |
| Transfer | The same, and who takes the risk | At once |
| Avoid | The same | At once |
| Accept | Why, and until which day | After a second person signs |

A new treatment ends the one before. Nothing is deleted: the page shows the earlier ones. **A treatment never changes a risk.** Only a repair, a confirmed impact or new evidence does.

## Accepting a risk

1. An Analyst, a Security Manager or a Risk Owner proposes it. The state is *Waits for a signature*, and a treatment that was in force stays in force.
2. **Another person, with the role Risk Owner,** signs or refuses, with a written reason. To sign, that person also gives the last day, at most 365 days ahead. If the risk changed since the page was opened, ICD refuses the signature and shows the new level.
3. It ends by itself after its last day, or when the risk is higher than the one that was signed. The worker checks this every minute. The risk is then on the register without a treatment again.

The rule of the second person is checked by the server and by the database. The Vulnerabilities page cannot accept a weakness any more.

## Closing

A risk whose treatment is finished is closed by a Risk Owner who did not choose that treatment, with a note on how it was checked. An accepted risk is still there, so it cannot be closed. Repairing a weakness closes its risk.

## Who may do what

| | Analyst | Manager | Risk Owner | Auditor | Administrator |
|---|---|---|---|---|---|
| Read | Yes | Yes | Yes | Yes | No |
| Put a risk on it, choose a treatment | Yes | Yes | Yes | No | No |
| Sign, refuse, close | No | No | Yes, never one's own proposal | No | No |

Every step is in the audit log, and for an incident also in the audit trail of the incident.

## Limits

- Two accounts of one person would count as two people. The access review is there to find them.
- An installation needs two Risk Owners to accept a risk that a Risk Owner proposed. With one, an Analyst or Manager proposes and the Risk Owner signs.
- An Administrator can still mark a weakness as repaired without proof. The record names that person.
- The register does not pick the cheapest set of controls and holds no money values.
