# Demo company

`assets.csv` is an invented, medium-sized online shop: 5 services and 12 assets. No real company, person or address is in it. The addresses are private (10.20.0.0/16).

Import it on the Assets page, or with `POST /assets/import`. Then a Risk Owner confirms each impact. The columns and the rules are in [asset-register.md](../../docs/asset-register.md).

`weaknesses.csv` holds three example weaknesses of these assets, one of them verified. Import it on the Vulnerabilities page. The CVSS and EPSS values are examples, not today's values.

`logs/` holds 32 invented incidents of December 2026 on these assets, for a round of [blind ratings](../../docs/blind-rating.md). Upload each file once, after the import and the confirmations:

| File | Upload as | Source host |
|---|---|---|
| `linux-auth.log` | `linux-auth` | leave empty |
| `windows-events.jsonl` | `windows-events` | leave empty |
| `web-access-<asset>.log` (7 files) | `web-access` | the asset in the file name |

Some are attacks and some are daily work that only looks like one. No answer is written here, so that raters can judge for themselves. `backend/tests/e2e/test_company_incidents.py` checks that ICD finds all 32.

The ratings and recovery times are examples for the demonstration, not measured values. `backend/tests/assets/test_business_profile.py` checks them against the rules.
