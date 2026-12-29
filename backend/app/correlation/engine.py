"""Correlation engine v0 (C3, T2-08): flagged events -> incidents, deterministic.

Follows docs/correlation-and-risk-design.md, sections 3 to 8, with the team answers of
28 Oct 2026 (Q1 to Q9):

1. Flagged events are sorted by (timestamp, event_id) and grouped with union-find. A flagged
   event is linked to the previous flagged event with the same key value when the gap is within
   the window in force for that value: `window` (15 min, inclusive), or `escalated_window`
   (30 min) while the value's current chain has reached kill-chain stage
   `escalation_min_stage` or later (adaptive memory). The memory ends when the chain breaks.
2. Unflagged and unlabelled events are attached as context to the group of the nearest flagged
   event that shares a key value within the base window; ties go to the earliest group. Context
   events never merge groups and never use the escalated window.
3. Each group becomes one Incident in state new. Its type is the attack type of the most
   advanced kill-chain stage reached by its flagged events.
4. Size cap (W3-D13, decisions of 16 Nov 2026): a group that links more than
   `max_incident_events` events (flagged and context together) is cut at its largest time gap
   between two consecutive flagged events, again until every part fits. Each side keeps at least
   a quarter of the links, and equal gaps are cut into equal parts (since correlation-v4), so
   regular traffic never falls apart into single events. A context event stays with the flagged
   event it was attached to. Each part becomes its own incident and records the split
   (`Incident.split`). A part with one flagged event cannot be cut further and is kept as it is.

The function never reads the clock: `now` is passed in, so the same events, configuration and
`now` always give the same incidents (AS-04). The risk score is left null (T2-09).
"""

import hashlib
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from app.contracts import (
    Event,
    EventRole,
    Incident,
    IncidentEventLink,
    IncidentSplit,
    LinkKey,
    SplitReason,
)
from app.correlation.config import CorrelationConfig
from app.correlation.keys import KeyValue, key_values, ordered


@dataclass(frozen=True)
class CorrelationResult:
    incidents: tuple[Incident, ...]
    unassigned_event_ids: tuple[str, ...]
    config_version: str


class _UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, i: int) -> int:
        root = i
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[i] != root:
            self.parent[i], i = root, self.parent[i]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1


def _order(event: Event) -> tuple[datetime, str]:
    return (event.timestamp, event.event_id)


def incident_id_for(start_event_id: str, scope: str | None = None) -> str:
    """Stable ID from the flagged event that started the incident (decision D3).

    With a scope (C1's upload ID, incident storage D4), the same events in two uploads give two
    different IDs, still the same every time for one upload.
    """
    key = start_event_id if scope is None else f"{scope}/{start_event_id}"
    return "inc-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def incident_type_for(flagged: list[Event], config: CorrelationConfig) -> str | None:
    """Attack type of the most advanced kill-chain stage (Q9); ties by frequency, then name."""
    types = [e.attack_type for e in flagged if e.attack_type is not None]
    if not types:
        return None
    top = max(config.stage(t) for t in types)
    counts = Counter(t for t in types if config.stage(t) == top)
    return min(counts, key=lambda t: (-counts[t], t))


def _group_flagged(
    flagged: list[Event], config: CorrelationConfig
) -> tuple[_UnionFind, list[set[LinkKey]]]:
    uf = _UnionFind(len(flagged))
    link_keys: list[set[LinkKey]] = [set() for _ in flagged]
    earlier_keys: list[set[LinkKey]] = [set() for _ in flagged]
    last: dict[KeyValue, int] = {}
    escalated: dict[KeyValue, bool] = {}
    for i, event in enumerate(flagged):
        stage = config.stage(event.attack_type)
        for value in key_values(event, config):
            prev = last.get(value)
            if prev is not None:
                window = config.escalated_window if escalated.get(value) else config.window
                if event.timestamp - flagged[prev].timestamp <= window:
                    uf.union(i, prev)
                    link_keys[i].add(value[0])
                    earlier_keys[prev].add(value[0])
                else:
                    escalated[value] = False  # the chain broke: the memory ends
            last[value] = i
            if stage >= config.escalation_min_stage:
                escalated[value] = True
    # An event that started a chain which a later event merged into an older group has no keys
    # as the later event; it takes the keys that later events linked to it by (contract: only
    # the starting event may have no link_keys).
    return uf, [later or earlier for later, earlier in zip(link_keys, earlier_keys, strict=True)]


def _cut(times: list[datetime], prefix: list[int], lo: int, hi: int, cap: int) -> int:
    """Where to cut the part [lo, hi): the start of its second half."""
    first, total = prefix[lo], prefix[hi] - prefix[lo]
    parts = -(-total // cap)  # the fewest parts that can hold it
    # The links on the left when all parts are equal, times `parts` to stay in whole numbers.
    wanted = total * ((parts + 1) // 2)

    def off(k: int) -> tuple[int, int]:
        return (abs((prefix[k] - first) * parts - wanted), k)

    # A quarter on each side at least, so a cut never takes single events off a long attack.
    fair = [k for k in range(lo + 1, hi) if total <= 4 * (prefix[k] - first) <= 3 * total]
    if not fair:  # one flagged event holds most of the links
        return min(range(lo + 1, hi), key=off)
    return min(fair, key=lambda k: (times[k - 1] - times[k], *off(k)))


def split_points(times: list[datetime], sizes: list[int], cap: int) -> list[int]:
    """Where to cut one group: the start positions of every part after the first, in order.

    times are the group's flagged events in order; sizes[k] is how many links flagged event k
    brings (itself and its context events). A part is cut at its largest gap that leaves at least
    a quarter of its links on both sides, until every part fits. Equal gaps say nothing about
    where an attack pauses, so among them the cut that gives the fewest, equal parts wins.
    """
    prefix = [0]
    for size in sizes:
        prefix.append(prefix[-1] + size)
    cuts: list[int] = []
    pending = [(0, len(times))]
    while pending:
        lo, hi = pending.pop()
        if prefix[hi] - prefix[lo] <= cap or hi - lo < 2:
            continue
        k = _cut(times, prefix, lo, hi, cap)
        cuts.append(k)
        pending += [(lo, k), (k, hi)]
    return sorted(cuts)


type Attached = dict[int, list[tuple[Event, set[LinkKey]]]]


def _nearest(
    event: Event,
    by_value: dict[KeyValue, list[int]],
    flagged: list[Event],
    group_of: dict[int, int],
    config: CorrelationConfig,
) -> Iterator[tuple[timedelta, int, int]]:
    """(gap, group, flagged event) of the flagged events just before and after an event, for each
    of its key values."""
    for value in key_values(event, config):
        candidates = by_value.get(value, [])
        pos = bisect_left(candidates, event.timestamp, key=lambda i: flagged[i].timestamp)
        for i in candidates[max(pos - 1, 0) : pos + 1]:
            yield abs(event.timestamp - flagged[i].timestamp), group_of[i], i


def _by_value(
    flagged: list[Event], positions: Iterable[int], config: CorrelationConfig
) -> dict[KeyValue, list[int]]:
    found: dict[KeyValue, list[int]] = defaultdict(list)
    for i in positions:
        for value in key_values(flagged[i], config):
            found[value].append(i)
    return found


def _attach(
    context: list[Event], flagged: list[Event], group_of: dict[int, int], config: CorrelationConfig
) -> tuple[Attached, list[str]]:
    """Give each context event to the nearest flagged event of group_of that shares a key value
    within the base window. Also returns the IDs of the events that found none."""
    by_value = _by_value(flagged, sorted(group_of), config)
    attached: Attached = defaultdict(list)
    unassigned: list[str] = []
    for c in context:
        best = min(_nearest(c, by_value, flagged, group_of, config), default=None)
        if best is None or best[0] > config.window:
            unassigned.append(c.event_id)
            continue
        f_values = set(key_values(flagged[best[2]], config))
        shared = {k for k, v in key_values(c, config) if (k, v) in f_values}
        attached[best[2]].append((c, shared))
    return attached, unassigned


def _parts(
    flagged: list[Event],
    group: list[int],
    attached: Attached,
    flagged_keys: list[set[LinkKey]],
    config: CorrelationConfig,
    now: datetime,
    scope: str | None,
) -> list[Incident]:
    """The incidents of one group: one, or several when it is over the size cap."""
    cap = config.max_incident_events
    parts = [group]
    if cap is not None:
        sizes = [1 + len(attached.get(i, ())) for i in group]
        cuts = split_points([flagged[i].timestamp for i in group], sizes, cap)
        bounds = [0, *cuts, len(group)]
        parts = [group[a:b] for a, b in zip(bounds, bounds[1:], strict=False)]
    group_id = incident_id_for(flagged[group[0]].event_id, scope)
    incidents = []
    for number, part in enumerate(parts, start=1):
        split = None
        if cap is not None and len(parts) > 1:
            gap = None
            if number > 1:
                before = parts[number - 2][-1]
                gap = (flagged[part[0]].timestamp - flagged[before].timestamp).total_seconds()
            split = IncidentSplit(
                reason=SplitReason.SIZE_CAP,
                cap=cap,
                group_id=group_id,
                part=number,
                parts=len(parts),
                gap_seconds=gap,
            )
        incidents.append(
            _incident(flagged, part, attached, flagged_keys, config, now, scope, split)
        )
    return incidents


def correlate(
    events: list[Event], config: CorrelationConfig, now: datetime, scope: str | None = None
) -> CorrelationResult:
    """Group one batch of events into incidents. `extend` adds a batch to stored incidents.

    scope, when given, goes into every incident ID (see incident_id_for).
    """
    ids = [e.event_id for e in events]
    if len(ids) != len(set(ids)):
        raise ValueError("event IDs must be unique")

    flagged = sorted((e for e in events if e.suspicious), key=_order)
    context = sorted((e for e in events if not e.suspicious), key=_order)
    uf, flagged_keys = _group_flagged(flagged, config)

    members: dict[int, list[int]] = defaultdict(list)
    for i in range(len(flagged)):
        members[uf.find(i)].append(i)
    groups = sorted(members.values(), key=lambda g: g[0])  # by first flagged event in order
    group_of = {i: gi for gi, g in enumerate(groups) for i in g}

    attached, unassigned = _attach(context, flagged, group_of, config)

    incidents = [
        incident
        for group in groups
        for incident in _parts(flagged, group, attached, flagged_keys, config, now, scope)
    ]
    return CorrelationResult(
        incidents=tuple(incidents),
        unassigned_event_ids=tuple(sorted(unassigned)),
        config_version=config.config_version,
    )


def _incident(
    flagged: list[Event],
    part: list[int],
    attached: Attached,
    flagged_keys: list[set[LinkKey]],
    config: CorrelationConfig,
    now: datetime,
    scope: str | None,
    split: IncidentSplit | None,
) -> Incident:
    """One incident from flagged events (in order) and the context attached to them."""
    part_flagged = [flagged[i] for i in part]
    context = sorted(
        (c for i in part for c in attached.get(i, ())), key=lambda item: _order(item[0])
    )
    links = [
        IncidentEventLink(
            event_id=flagged[i].event_id,
            role=EventRole.FLAGGED,
            # The first flagged event starts the incident, also when an earlier part has the
            # event it was linked to.
            link_keys=[] if n == 0 else ordered(flagged_keys[i]),
            linked_at=now,
        )
        for n, i in enumerate(part)
    ]
    links += [
        IncidentEventLink(
            event_id=c.event_id, role=EventRole.CONTEXT, link_keys=ordered(keys), linked_at=now
        )
        for c, keys in context
    ]
    times = [e.timestamp for e in part_flagged] + [c.timestamp for c, _ in context]
    return Incident(
        incident_id=incident_id_for(part_flagged[0].event_id, scope),
        incident_type=incident_type_for(part_flagged, config),
        created_at=now,
        updated_at=now,
        first_event_at=min(times),
        last_event_at=max(times),
        events=links,
        correlation_config_version=config.config_version,
        split=split,
    )


# ---- incidents that grow (P1) ------------------------------------------------------------------


@dataclass(frozen=True)
class HeldIncident:
    """A stored incident as correlation needs it: is anybody done with it, and what it links."""

    incident_id: str
    open: bool
    size: int
    flagged: tuple[Event, ...]


class ContinuesReason(StrEnum):
    """Why related events started a new incident and did not join the stored one."""

    DECIDED = "decided"
    SIZE_CAP = "size_cap"


@dataclass(frozen=True)
class Extension:
    joined: dict[str, tuple[IncidentEventLink, ...]]  # stored incident -> its new links
    incidents: tuple[Incident, ...]
    continues: dict[str, tuple[str, ContinuesReason]]  # new incident -> the stored one


def extend(
    events: list[Event],
    held: Sequence[HeldIncident],
    config: CorrelationConfig,
    now: datetime,
    scope: str | None = None,
) -> Extension:
    """Correlate new events together with the stored incidents around them.

    The groups are the ones `correlate` would make of all events at once. In each group:

    1. a new flagged event joins the open incident with the nearest flagged event that shares a
       key value with it, or else the nearest one in the group;
    2. when the new events and their context do not fit under the size cap of that incident, they
       start a new one that continues it;
    3. a group whose stored incidents are all decided starts a new incident that continues the
       nearest of them. A decided incident never changes.

    Context events alone change nothing: an incident grows only with a new flagged event. Two
    stored incidents are never merged, so no history disappears.
    """
    owner = {e.event_id: n for n, h in enumerate(held) for e in h.flagged}
    flagged = sorted(
        [e for h in held for e in h.flagged]
        + [e for e in events if e.suspicious and e.event_id not in owner],
        key=_order,
    )
    uf, keys = _group_flagged(flagged, config)
    group_of = {i: uf.find(i) for i in range(len(flagged))}
    holder = {i: owner.get(e.event_id) for i, e in enumerate(flagged)}
    old = [i for i, n in holder.items() if n is not None]
    fresh = [i for i, n in holder.items() if n is None]
    is_open = {i for i in old if held[holder[i]].open}

    context = sorted((e for e in events if not e.suspicious), key=_order)
    attached, _ = _attach(context, flagged, {i: group_of[i] for i in (*fresh, *is_open)}, config)

    stored: dict[int, dict[bool, list[int]]] = defaultdict(lambda: {True: [], False: []})
    for i in old:
        stored[group_of[i]][i in is_open].append(i)
    near = {state: _by_value(flagged, [i for i in old if (i in is_open) is state], config)
            for state in (True, False)}  # fmt: skip

    def incident_near(i: int, state: bool) -> int | None:
        """The open (or decided) stored incident of this group nearest to a new event."""
        group, event = group_of[i], flagged[i]
        same = [c for c in _nearest(event, near[state], flagged, group_of, config) if c[1] == group]
        if same:
            return holder[min(same)[2]]
        others = stored[group][state] if group in stored else []
        pos = bisect_left(others, i)
        options = others[max(pos - 1, 0) : pos + 1]
        if not options:
            return None
        return holder[min(options, key=lambda j: (abs(event.timestamp - flagged[j].timestamp), j))]

    joining: dict[int, list[int]] = defaultdict(list)
    starting: dict[int, list[int]] = defaultdict(list)
    for i in fresh:
        home = incident_near(i, True)
        if home is None:
            starting[group_of[i]].append(i)
        else:
            joining[home].append(i)

    cap = config.max_incident_events
    joined: dict[str, tuple[IncidentEventLink, ...]] = {}
    incidents: list[Incident] = []
    continues: dict[str, tuple[str, ContinuesReason]] = {}

    def start(group: list[int], before: int | None, reason: ContinuesReason) -> None:
        parts = _parts(flagged, group, attached, keys, config, now, scope)
        if before is not None:
            continues[parts[0].incident_id] = (held[before].incident_id, reason)
        incidents.extend(parts)

    for home, group in joining.items():
        room = None if cap is None else cap - held[home].size
        if room is not None and sum(1 + len(attached.get(i, ())) for i in group) > room:
            start(group, home, ContinuesReason.SIZE_CAP)
            continue
        links = [
            IncidentEventLink(
                event_id=flagged[i].event_id,
                role=EventRole.FLAGGED,
                link_keys=ordered(keys[i]),
                linked_at=now,
            )
            for i in group
        ]
        # The context of the new events first; that of the events it had, as far as it fits.
        mine = [i for i in is_open if holder[i] == home]
        around = [c for part in (group, sorted(mine)) for i in part for c in attached.get(i, ())]
        links += [
            IncidentEventLink(
                event_id=c.event_id,
                role=EventRole.CONTEXT,
                link_keys=ordered(shared),
                linked_at=now,
            )
            for c, shared in around
        ]
        joined[held[home].incident_id] = tuple(links[:room])
    for group in starting.values():
        start(group, incident_near(group[0], False), ContinuesReason.DECIDED)
    return Extension(
        joined=joined,
        incidents=tuple(sorted(incidents, key=lambda i: (i.first_event_at, i.incident_id))),
        continues=continues,
    )
