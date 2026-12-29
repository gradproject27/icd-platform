# Demo company

`assets.csv` is an invented, medium-sized online shop: 5 services and 12 assets. No real company, person or address is in it. The addresses are private (10.20.0.0/16).

Import it on the Assets page, or with `POST /assets/import`. Then a Risk Owner confirms each impact. The columns and the rules are in [asset-register.md](../../docs/asset-register.md).

`weaknesses.csv` holds three example weaknesses of these assets, one of them verified. Import it on the Vulnerabilities page. The CVSS and EPSS values are examples, not today's values.

The ratings and recovery times are examples for the demonstration, not measured values. `backend/tests/assets/test_business_profile.py` checks them against the rules.
