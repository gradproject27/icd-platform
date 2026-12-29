# Implementation roadmap

29 December 2026. The order is fixed by dependency and by what a first pilot needs. No dates are promised.

## 0. Before anything new

| Step | Who |
|---|---|
| Review and merge the pull request of this work | Team |
| Protect `main`: pull request, one review and the five CI checks required | Repository owner |
| Merge or close #76 and #77. If #76 goes first, set `down_revision` in migration `0011` to `"0010"` and settle three small conflicts (`ci.yml`, `incidents/models.py`, `incidents/store.py`) | Owner, then this branch |
| Agree FR-27: only tier 3 and 4 may be acted on automatically | Supervisor |

## 1. Ready for a first pilot

| # | Work | Done when |
|---|---|---|
| 1 | **Read Wazuh alerts.** First a parser for the alert file (`alerts.json`), then collection. Settle first how a rule level becomes "flagged" | A real alert file becomes incidents; unknown lines are kept aside with a reason; the version (4.x or 5.x) is stated |
| 2 | **Group large attacks correctly.** Choose the method from the December study, then link the parts | Wrong merges and B-cubed F1 on both UNSW files are published before and after |
| 3 | **Evaluate a real model in the product** | A fixed set of incidents, wrong and missing statements counted by a person, results for each model version |
| 4 | **Case work:** assignee, notes, and a verdict of true or false alarm | An analyst can hand an incident over without another tool |
| 5 | **Incident report** for a manager, and evidence that an auditor can check | One file; its hashes match the audit trail |
| 6 | **Operate it:** JSON logs, metrics, retention, dependency and image scan in CI | A stopped worker is noticed without looking at the dashboard |
| 7 | **Outside security review** | No open serious finding |

Work on 1 to 4 can start in parallel. Interviews ([MARKET_VALIDATION.md](MARKET_VALIDATION.md)) should start now and may change this order.

## 2. After the first pilot

Multi-factor login and single sign-on; faster entity-risk page; analysis with asset and ATT&CK context; second approver for very critical assets; risk before and after an action; export to DFIR-IRIS or TheHive.

## 3. Only if a pilot asks for it

Fixed detection rules; known vulnerabilities in the risk; a small risk register; real response through one tested product, tier 4 first and always with approval.

## Not planned

An attack engine, a compliance suite, a machine-learned detector, a cloud or multi-tenant edition, Kubernetes, microservices.
