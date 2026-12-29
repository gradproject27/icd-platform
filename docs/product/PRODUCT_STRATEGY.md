# Product strategy

29 December 2026. Statements marked **hypothesis** have not been checked with any customer.

## The product in one sentence

ICD is evidence-driven incident investigation, risk prioritization and controlled response for small and medium-sized security teams, installed on their own server.

## Who it is for

**Hypothesis:** organisations of about 50 to 250 employees with one to five people responsible for security, who already collect logs or alerts, may not send them to a cloud service, and cannot run a large platform. [MARKET_VALIDATION.md](MARKET_VALIDATION.md) says how to test this.

## The problem

**Hypothesis:** these teams do not lack alerts. They lack the time to decide which few matter, a reason they can defend, and a record of who decided what.

## What ICD does about it

| Promise | How it is kept | State |
|---|---|---|
| Every statement can be checked | Each AI claim must cite events of the incident. Claims are tested against those events, and a report that fails is refused | Verified by tests; real model quality is measured on 81 recorded answers only |
| Priority reflects the business | The risk score is a fixed formula that uses the asset register. The AI cannot change it | Verified by tests |
| Doubt stays visible | Detection confidence, evidence confidence and business risk are three separate values | Verified by tests |
| Nothing important happens without a person | Critical, protected and unknown assets are never acted on automatically | Verified by tests |
| Decisions can be defended later | Actor, time, evidence, policy version, asset, reason and result are kept in a tamper-evident audit trail | Verified by tests and on the running system |
| Data stays inside | Docker Compose on one server. Only the AI worker can leave the network, and only when you give it a model address | Verified on the running system |

## What ICD is not

- **Not a SIEM.** It does not collect live logs, keep years of data or replace search.
- **Not an EDR.** It does not watch endpoints, and every response action is a simulation.
- **Not a detector, yet.** It investigates what a source already flagged. Unflagged data produces no incident.
- **Not an autonomous analyst.** The AI explains. A person decides.

It also will not become an attack tool, a compliance suite, a multi-tenant cloud service or a Kubernetes platform.

## Rules that do not change

1. The AI never invents evidence, changes a score, bypasses a response policy, gives itself a permission, runs a disruptive action or approves its own advice.
2. The three measures are never merged into one number.
3. Silence is not approval.
4. No number is published that was not measured, with how it was measured.

## The largest risk

**ICD cannot yet be fed by a customer's own tools.** It reads files in the formats of six datasets. A pilot needs one real input, most likely Wazuh alerts. This matters more than any other feature and is the next product step ([IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md)).
