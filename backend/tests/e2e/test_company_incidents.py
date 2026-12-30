"""The invented incidents of the demo company for a round of blind ratings (docs/blind-rating.md):
every one is found, lies on the asset it was written for, and can go on the raters' sheet."""

from collections import Counter
from pathlib import Path

import pytest

from tests.e2e.test_company_risk import company, confirm, risks

__all__ = ["company", "confirm"]  # fixtures

FILES = Path(__file__).resolve().parents[3] / "fixtures" / "company" / "logs"
# How many incidents were written for each asset. No level is written down here or in the
# README: a rater could read it.
WRITTEN = {
    "web-01": 6, "pay-gw-01": 2, "pay-proc-01": 1, "pay-db-01": 2, "shop-db-01": 2, "login-01": 3,
    "ship-01": 2, "inv-01": 3, "hr-01": 3, "mail-01": 3, "bkp-01": 2, "dev-01": 3,
}  # fmt: skip


@pytest.fixture
def written(send, company, confirm):
    company()
    for asset_id in WRITTEN:
        confirm(asset_id)
    for file in sorted(FILES.iterdir()):
        if file.name.startswith("web-access-"):
            send("web-access", file.name, file.read_bytes(), host=file.stem[len("web-access-") :])
        else:
            send(file.stem, file.name, file.read_bytes())


def test_every_written_incident_can_be_rated_by_people(people, written):
    found = risks(people, limit=100)
    assets = Counter(r["nist"]["assets"][0]["asset_id"] for r in found.values())
    assert assets == WRITTEN
    assert all(len(r["nist"]["assets"]) == 1 for r in found.values())

    body = {"title": "Demo company", "count": len(found)}
    answer = people["soc_manager"].post("/rating-rounds", json=body)
    assert answer.status_code == 201, answer.text
    [one] = answer.json()["items"]
    assert one["items"] == len(found) >= 30
