# Implementation plan

29 December 2026. The plan for turning the capability map into a working product, and where it stands. "Done when" was written so that a person or a test can check it.

## Rules

One application, one PostgreSQL database, Docker Compose, 16 GB of memory. No code from AiSOC. No change of a threshold to get better numbers. The AI never sets the risk, never approves and never acts. Actions stay simulated. A page shows only what the API returns.

## Order

Each step needs the one before it.

| # | Step | Done when | State |
|---|---|---|---|
| 1 | Read real logs | Four formats become events; bad lines are kept with a reason; the same line is not counted twice | done |
| 2 | Detect | Every rule has a test that fires and one that stays silent; a dataset label never raises an alert | done |
| 3 | Join and score | Alerts of one attack are one incident; every link names its reason; the rule's severity reaches the risk | done |
| 4 | Investigate | The analysis gets the alerts and assets; every citation is checked; a failure reaches a person | done with the stand-in model; **a real model is not evaluated with prompt v3** |
| 5 | Decide | A dry run shows what would happen and who must approve; refusals are recorded | done, simulated |
| 6 | Work the case | Owner, notes, verdict, close, reopen | done; tasks not built |
| 7 | Prove it | An auditor can check that a report file is genuine | done |
| 8 | One dashboard | All areas in one navigation, no dead button, usable by keyboard and at 390 pixels | done; no screen reader test |
| 9 | Acceptance | 17 steps on a new installation through the public address | done, 17 of 17 |

## Decisions made on the way

| Decision | Why |
|---|---|
| Rules in one TOML file, not in the database | Reviewed in Git, tested in CI, and the version is stored with every alert |
| The whole upload is judged at once, with the window in event time | A late line cannot change the result, and no broker is needed |
| Rules never read dataset labels | Otherwise the evaluation would test itself |
| One analysis, not several agents | Fewer model calls, one place to check citations, runs on a small computer |
| A closed incident can be opened again (T18) | A wrong verdict must be correctable, with a trace |
| Tables, not a graph database | Links are few per incident, and PostgreSQL is already there |

## Next

1. The supervisor's answer on fixed detection rules, because they were outside the first scope ([decision log](../decision-log.md)).
2. Review and merge this work (pull request #78).
3. Run a real model on the acceptance logs, and let a person count wrong and missing statements.
4. Measure the rules on logs of a normal week, to learn how often they are wrong.
5. Collection without uploads, starting with a watched folder.

The longer list is in [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md).
