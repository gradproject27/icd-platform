# Testing and evaluation

29 December 2026, on the branch that started from `main` at `693fd12`. Machine: 4 cores, 15 GB of memory.

## Results

| Check | Result |
|---|---|
| Backend tests with PostgreSQL | 2,180 passed, 0 failed, run in parts, on the branch `claude/aisoc-parity` |
| Backend tests without a database | 1,748 passed, 432 skipped |
| Dashboard tests | 483 passed, 0 failed |
| Ruff, ESLint, TypeScript, contract drift, production build | clean |
| Acceptance run on a new installation | 17 of 17 steps ([record](../demo-runs/2026-12-29-soc-acceptance.md)) |
| CI | **All five jobs green** on pull request #78, commit `5d657fe`, 29 December 2026: lint, dashboard, secret scan, backend tests (1,846 passed in 3 minutes) and the Compose smoke test |

Before this work, `main` had 1,150 backend and 246 dashboard tests in its README.

## What the important tests prove

| Claim | Test |
|---|---|
| One upload can go through the API to a closed incident, with the right audit records | `backend/tests/e2e/test_upload_to_closure.py` |
| An attack goes from the log file to a checked report | `backend/tests/e2e/test_logs_to_report.py` |
| A regular attack of 499 to 8,000 events gives the fewest incidents, never one per event | `backend/tests/e2e/test_large_attacks.py` |
| One attack in 1, 5 or 50 files, in any order, is one incident; a decided incident never changes; a failed job changes nothing | `backend/tests/e2e/test_growing_incidents.py` |
| Large uploads stay below PostgreSQL's limit of parameters | `backend/tests/incidents/test_large_uploads.py` |
| Raw log text reaches only roles that may read it, and each view is recorded | `backend/tests/e2e/test_raw_log_access.py` |
| File names, Wazuh descriptions and joined names do not reach the model | `backend/tests/evidence/test_neutral_evidence.py` |
| "message repeated 20 times" counts as 20 | `backend/tests/ingest/test_repeated_messages.py` |
| Every rule fires on its attack and stays silent on normal use | `backend/tests/detection/test_rules.py` |
| A dataset label never raises an alert | the same two files |
| Two people cannot take the same case; a note cannot be changed | `backend/tests/cases/test_cases.py` |
| The model gets what the rules found, under masked names | `backend/tests/e2e/test_detected_evidence.py` |
| Every role is allowed or refused on every route | `backend/tests/auth/test_permissions.py` |
| Login, lockout, expiry, Origin and session rules | `backend/tests/auth/test_login.py` |
| Critical, protected, unknown and uncertain targets are never acted on automatically | `backend/tests/response/test_safety_gate.py` |
| A failed analysis always reaches a person, and an incident is never forgotten | `backend/tests/jobs/test_analysis_exit.py` |
| Changes to the audit trail are found | `backend/tests/audit/test_audit_chain.py` |
| Earlier audit records are taken into the chain | `backend/tests/audit/test_migrations.py` |

## Checked on the running system

All roles in a real browser: first password, menus per role, users, asset import and history, an incident from the list to a decision and closure, the audit check, a refused page, sign-out. Also: HTTPS with TLS 1.2 and 1.3 only; a foreign origin refused; the upload worker cannot reach the internet; a killed worker recovered; backup, damage and restore with an intact audit trail; a change made by the database owner was found.

## Faults that the acceptance and browser runs found

All are fixed, and the first three have a test or an acceptance step.

| Fault | Effect |
|---|---|
| Reloading `/assets` in the browser went to a wrong port | The page could not be reloaded |
| The same log line from two servers counted as a repeat | An attack on the second server was lost |
| The report listed alerts of another upload | 11 instead of 6 |
| The configuration page was refused for administrators | Empty page |
| The first row of a table in the report was hidden | A finding could be overlooked |

## The test job that did not finish

**Cause found: a test name of 2 MB.** pytest makes the name of a parametrized test from its values. One case of `test_unsafe_or_broken_files_are_refused` in `backend/tests/assets/test_assets.py` tests a file above 2 MB, so its name had 2,097,240 characters, and `pytest -v` prints every name. The saved CI log ends after the case before it, with nothing after. The same tests passed on our machines because a file or a terminal takes such a line.

**What was wrong before.** This page and a comment in the tests blamed the threads of scikit-learn. That was a guess, and it was wrong: the job stopped again at the 20-minute limit with one thread.

**The fix.** The case has a short name, and `backend/tests/conftest.py` stops the run when any name is longer than 2,000 characters. The longest line of the whole output is now about 1,000 characters. The limit of 20 minutes per job stays as a safety net; it is not the fix. **Proof:** on GitHub the test job of commit `5d657fe`, 29 December 2026, ran to its end in 3.6 minutes with 1,846 passed, and the Compose smoke test after it passed as well.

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
| Are the detection rules right? | They fire on synthetic attacks and stay silent on synthetic normal lines | How often they are wrong or miss something in a real network. No rate is claimed |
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

# the whole product, on a test installation that is running
python tools/acceptance/run_acceptance.py --out acceptance.md
```
