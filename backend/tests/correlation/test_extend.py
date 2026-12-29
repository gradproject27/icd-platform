"""extend: new events and the incidents that are stored already (P1)."""

import random
from dataclasses import replace

import pytest

from app.contracts import EventRole
from app.correlation.engine import HeldIncident, correlate, extend
from tests.correlation.test_correlation_engine import CONFIG, EVENTS, NOW, ev


def held(name, events, is_open=True):
    return HeldIncident(name, is_open, len(events), tuple(events))


def ids(links, role=EventRole.FLAGGED):
    return [link.event_id for link in links if link.role == role]


def one_by_one(files, config=CONFIG):
    """The flagged events of every incident after these files, one after the other."""
    by_id = {e.event_id: e for file in files for e in file}
    stored: dict[str, list[str]] = {}
    size: dict[str, int] = {}
    for n, file in enumerate(files):
        known = [
            HeldIncident(i, True, size[i], tuple(by_id[e] for e in events))
            for i, events in stored.items()
        ]
        result = extend(file, known, config, NOW, scope=f"file-{n}")
        for name, links in result.joined.items():
            stored[name] += ids(links)
            size[name] += len(links)
        for incident in result.incidents:
            stored[incident.incident_id] = ids(incident.events)
            size[incident.incident_id] = len(incident.events)
    assert all(count <= config.max_incident_events for count in size.values())
    return sorted(sorted(events) for events in stored.values())


@pytest.mark.parametrize("seed", range(20))
def test_files_in_order_give_the_groups_of_one_file(seed):
    """Every way to cut the shared fixture into files gives the incidents of the whole."""
    whole = sorted(sorted(ids(i.events)) for i in correlate(EVENTS, CONFIG, NOW).incidents)
    events = sorted(EVENTS, key=lambda e: (e.timestamp, e.event_id))
    cuts = sorted(random.Random(seed).sample(range(1, len(events)), k=min(6, len(events) - 1)))
    files = [events[a:b] for a, b in zip([0, *cuts], [*cuts, len(events)], strict=True)]
    assert one_by_one(files) == whole


def test_no_stored_incident_gives_what_correlate_gives():
    whole = correlate(EVENTS, CONFIG, NOW, scope="u")
    result = extend(EVENTS, [], CONFIG, NOW, scope="u")
    key = lambda i: i.incident_id  # noqa: E731
    assert sorted(result.incidents, key=key) == sorted(whole.incidents, key=key)
    assert result.joined == {} and result.continues == {}


def test_events_from_before_the_incident_join_it():
    old = held("A", [ev(5, 10, host="h")])
    result = extend([ev(1, 0, host="h")], [old], CONFIG, NOW)
    assert ids(result.joined["A"]) == ["t-001"] and result.incidents == ()
    assert result.joined["A"][0].link_keys, "only the event that started it may have none"


def test_a_file_between_two_incidents_joins_the_nearest_and_merges_nothing():
    first, last = held("A", [ev(1, 0, host="h")]), held("B", [ev(9, 24, host="h")])
    result = extend([ev(4, 10, host="h"), ev(5, 14, host="h")], [first, last], CONFIG, NOW)
    assert {k: ids(v) for k, v in result.joined.items()} == {"A": ["t-004"], "B": ["t-005"]}


def test_the_incident_that_shares_a_value_comes_before_a_nearer_one():
    """web-1 and web-2 are one group, because the account links them."""
    first = held("A", [ev(1, 0, host="web-1", user="root")])
    second = held("B", [ev(2, 5, host="web-2", user="root")])
    result = extend([ev(3, 6, host="web-1")], [first, second], CONFIG, NOW)
    assert list(result.joined) == ["A"]


def test_too_far_away_in_time_starts_a_new_incident_without_a_link():
    result = extend([ev(2, 16, host="h")], [held("A", [ev(1, 0, host="h")])], CONFIG, NOW)
    assert result.joined == {} and len(result.incidents) == 1 and result.continues == {}


def test_a_decided_incident_is_continued_and_an_open_one_is_joined():
    decided = held("A", [ev(1, 0, host="h")], is_open=False)
    result = extend([ev(2, 5, host="h")], [decided], CONFIG, NOW, scope="u")
    assert result.joined == {}
    (new,) = result.incidents
    assert result.continues == {new.incident_id: ("A", "decided")}

    after = held("B", [ev(2, 5, host="h")])
    result = extend([ev(3, 6, host="h")], [decided, after], CONFIG, NOW, scope="u")
    assert list(result.joined) == ["B"] and result.incidents == ()


def test_context_never_goes_to_a_decided_incident_and_never_comes_alone():
    decided = held("A", [ev(1, 0, host="h")], is_open=False)
    result = extend(
        [ev(2, 1, status="unflagged", host="h"), ev(3, 5, host="h")], [decided], CONFIG, NOW
    )
    (new,) = result.incidents
    assert ids(new.events, EventRole.CONTEXT) == ["t-002"]
    alone = extend([ev(2, 1, status="unflagged", host="h")], [held("A", [ev(1, 0, host="h")])],
                   CONFIG, NOW)  # fmt: skip
    assert alone.joined == {} and alone.incidents == ()


def test_the_size_cap_starts_a_new_incident_that_names_the_full_one():
    config = replace(CONFIG, max_incident_events=5)
    full = held("A", [ev(n, n, host="h") for n in range(4)])
    result = extend([ev(8, 5, host="h")], [full], config, NOW)
    assert list(result.joined) == ["A"] and result.incidents == ()
    result = extend([ev(8, 5, host="h"), ev(9, 6, host="h")], [full], config, NOW, scope="u")
    assert result.joined == {}
    (new,) = result.incidents
    assert ids(new.events) == ["t-008", "t-009"]
    assert result.continues == {new.incident_id: ("A", "size_cap")}


def test_context_never_pushes_an_incident_over_the_cap():
    config = replace(CONFIG, max_incident_events=5)
    old = held("A", [ev(1, 0, host="h"), ev(2, 1, host="h")])
    noise = [ev(n, 0.5, status="unflagged", host="h") for n in range(10, 30)]
    result = extend([ev(3, 3, host="h"), *noise], [old], config, NOW)
    assert ids(result.joined["A"]) == ["t-003"] and len(result.joined["A"]) == 3
