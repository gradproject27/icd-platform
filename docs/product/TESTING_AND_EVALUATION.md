# Testing and evaluation

29 December 2026, on the branch that started from `main` at `693fd12`. Machine: 4 cores, 15 GB of memory.

## Results

| Check | Result |
|---|---|
| Backend tests with PostgreSQL | 1,560 passed, 0 failed (about 1 minute in four parallel parts) |
| Backend tests without a database | 1,299 passed, 261 skipped |
| Dashboard tests | 361 passed, 0 failed |
| Ruff, ESLint, TypeScript, contract drift, production build | clean |
| CI for this work | see the pull request |

Before this work, `main` had 1,150 backend and 246 dashboard tests in its README.

## What the important tests prove

| Claim | Test |
|---|---|
| One upload can go through the API to a closed incident, with the right audit records | `backend/tests/e2e/test_upload_to_closure.py` |
| Every role is allowed or refused on every route | `backend/tests/auth/test_permissions.py` |
| Login, lockout, expiry, Origin and session rules | `backend/tests/auth/test_login.py` |
| Critical, protected, unknown and uncertain targets are never acted on automatically | `backend/tests/response/test_safety_gate.py` |
| A failed analysis always reaches a person, and an incident is never forgotten | `backend/tests/jobs/test_analysis_exit.py` |
| Changes to the audit trail are found | `backend/tests/audit/test_audit_chain.py` |
| Earlier audit records are taken into the chain | `backend/tests/audit/test_migrations.py` |

## Checked on the running system

All roles in a real browser: first password, menus per role, users, asset import and history, an incident from the list to a decision and closure, the audit check, a refused page, sign-out. Also: HTTPS with TLS 1.2 and 1.3 only; a foreign origin refused; the upload worker cannot reach the internet; a killed worker recovered; backup, damage and restore with an intact audit trail; a change made by the database owner was found.

## Speed

10,000 incidents and 200,000 events, one user. Repeat it with `tools/perf/measure_reads.py` on an **empty** database.

| Read | Median |
|---|---|
| First 50 incidents | 26 ms (slowest 95 ms) |
| Sorted by risk | 29 ms |
| Filter High and new | 34 ms |
| Page 200 | 25 ms |
| 1,000 incidents in one answer | 401 ms, 3.7 MB |
| 100 events of an incident | 10 ms |
| Entity risk over the latest 1,000 incidents | 1,023 ms |

The audit trail takes 332 records a second one after the other, and is verified at 49,417 records a second. These numbers hold for this machine and this data.

## Quality of the results

| Question | What is known | What is not |
|---|---|---|
| Are related events grouped? | UNSW-NB15 file 1, November, not changed since: pairwise precision 0.479, recall 0.041. The size limit cuts large attacks into parts ([evaluation.md](../evaluation.md)) | Any customer's data |
| Are AI statements supported? | 81 recorded real answers. With the 27B model and prompt v1, 138 of 138 factual claims were supported ([runs](../ai1-runs/)) | "Supported" means that the cited events contain the names, not that the conclusion is right. The model was not run again for this work |
| Is the risk level right? | The formula does what it says | Whether experts agree. No expert ratings exist |
| Is 0.75 the right limit? | It is a chosen value | Not calibrated |

Labels in a dataset are used to test. They are never a production detection.

One effect to know: the evidence confidence now looks only at fields that a source can record. Network flow incidents can therefore reach 0.75, which was impossible before. The limit itself was not lowered.

## Not tested

A real model inside this version, load by many users, a screen reader, other browsers than Chromium, an outside security test, and the items at the end of [ON_PREMISE_DEPLOYMENT.md](ON_PREMISE_DEPLOYMENT.md).

## Run the tests

```bash
cd backend && pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://...    # an empty test database
alembic upgrade head && pytest -q
cd ../frontend && npm ci && npm test && npm run lint && npm run build
```
