"""Regular attack traffic through the upload API: how many incidents come out of one attack."""

from datetime import UTC, datetime, timedelta

import pytest

T0 = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


def failures(count, gap=1):
    """One failed sign-in every `gap` seconds, as a password-guessing tool makes them."""
    return "".join(
        f"{(T0 + timedelta(seconds=n * gap)).isoformat()} web-01 sshd[{n}]: "
        f"Failed password for root from 203.0.113.50 port {1024 + n % 60000} ssh2\n"
        for n in range(count)
    ).encode()


@pytest.mark.parametrize(
    ("count", "parts"), [(499, 1), (500, 1), (501, 2), (700, 2), (2000, 4), (8000, 16)]
)
def test_one_attack_gives_the_fewest_incidents(people, send, count, parts):
    _, counts = send("linux-auth", "auth.log", failures(count))
    assert (counts["events_stored"], counts["quarantined"], counts["alerts"]) == (count, 0, 1)
    analyst = people["soc_analyst"]
    items = analyst.get("/incidents", params={"limit": 200}).json()["items"]
    sizes = sorted(len(i["incident"]["events"]) for i in items)
    assert len(sizes) == parts and sum(sizes) == count
    assert sizes[-1] <= 500 and sizes[-1] - sizes[0] <= 1, sizes
    splits = [i["incident"]["split"] for i in items]
    if parts == 1:
        assert splits == [None]
    else:
        # The parts say that they belong together.
        assert len({s["group_id"] for s in splits}) == 1
        assert sorted(s["part"] for s in splits) == list(range(1, parts + 1))
    (alert,) = analyst.get("/alerts").json()["items"]
    assert alert["event_count"] == count and alert["incident_id"]


def test_repeated_lines_reach_the_alert_through_the_whole_product(people, send):
    line = "Failed password for root from 203.0.113.50 port 22 ssh2"
    log = (
        f"2026-12-28T09:00:00+00:00 web-01 sshd[1]: {line}\n"
        f"2026-12-28T09:00:30+00:00 web-01 sshd[1]: message repeated 20 times: [ {line}]\n"
    )
    _, counts = send("linux-auth", "auth.log", log.encode())
    assert (counts["records_read"], counts["alerts"]) == (2, 1)
    (alert,) = people["soc_analyst"].get("/alerts").json()["items"]
    assert (alert["rule_id"], alert["event_count"]) == ("auth-brute-force", 21)
