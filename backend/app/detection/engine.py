"""Run the rules over one upload's events (pure: no database, no clock).

Time is the time in the log, never the time of the upload, and events are sorted by it first, so
the order of the lines in a file changes nothing and the same events always give the same alerts.

A rule's matching events are divided by its `group_by` values. Within one group an event counts
when it lies in some window of `window_minutes` that holds at least `min_events` matching events
(with `distinct`: that many different values). Counted events that are no further apart than the
window form one alert, so an attack that goes on for an hour is one alert, not hundreds. An event
that lacks a `group_by` field is not judged by that rule.
"""

import hashlib
from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.contracts import Detection, Event
from app.detection.rules import Condition, Rule, RuleSet, field_value


@dataclass(frozen=True)
class Hit:
    """One event as a rule sees it."""

    timestamp: datetime
    event_id: str
    distinct: str | None = None
    times: int = 1  # how often the log says that it happened

    @property
    def order(self) -> tuple[datetime, str]:
        return (self.timestamp, self.event_id)


@dataclass(frozen=True)
class Finding:
    """One alert: a detection, the events that raised it and the values that they share."""

    detection: Detection
    group: tuple[tuple[str, str], ...]
    hits: tuple[Hit, ...]
    before: tuple[Hit, ...] = ()  # the earlier events that an `after` rule needed

    @property
    def event_count(self) -> int:
        """How often it happened: a line "message repeated 20 times" counts as 20."""
        return min(sum(h.times for h in self.hits), MAX_COUNT)

    def alert_id(self, upload_id: str) -> str:
        """Stable, so a repeated job gives the same alerts."""
        key = "|".join([upload_id, self.detection.rule_id, repr(self.group), self.hits[0].event_id])
        return "alr-" + hashlib.sha256(key.encode()).hexdigest()[:16]


Key = tuple[str, ...]
MAX_COUNT = 2**31 - 1  # what the alerts table can hold


def _times(event: Event) -> int:
    """Only our own Linux parser writes `repeated`; the same field of another log is just text."""
    times = event.extra_fields.get("repeated")
    if event.provenance.dataset_id != "linux-auth" or type(times) is not int:
        return 1
    return max(times, 1)


def _holds(conditions: Iterable[Condition], event: Event) -> bool:
    return all(c.holds(event) for c in conditions)


def _counted(hits: list[Hit], window: timedelta, least: int, distinct: bool) -> list[Hit]:
    """The hits that lie in a window with enough of them (two pointers over sorted hits)."""
    counted = [False] * len(hits)
    inside: Counter[str | None] = Counter()
    start = marked = total = 0
    for end, hit in enumerate(hits):
        inside[hit.distinct] += 1
        total += hit.times
        while hit.timestamp - hits[start].timestamp > window:
            inside[hits[start].distinct] -= 1
            if not inside[hits[start].distinct]:
                del inside[hits[start].distinct]
            total -= hits[start].times
            start += 1
        if (len(inside) if distinct else total) >= least:
            for i in range(max(start, marked), end + 1):
                counted[i] = True
            marked = end + 1
    return [h for h, yes in zip(hits, counted, strict=True) if yes]


def _preceded(
    hits: list[Hit], earlier: list[Hit], window: timedelta, least: int
) -> tuple[list[Hit], list[Hit]]:
    """The hits that had enough earlier events in the window before them, and those events."""
    kept: list[Hit] = []
    used: dict[str, Hit] = {}
    recent: deque[Hit] = deque()
    position = total = 0
    for hit in hits:
        while position < len(earlier) and earlier[position].timestamp <= hit.timestamp:
            recent.append(earlier[position])
            total += earlier[position].times
            position += 1
        while recent and hit.timestamp - recent[0].timestamp > window:
            total -= recent.popleft().times
        if total >= least:
            kept.append(hit)
            used.update((h.event_id, h) for h in recent)
    return kept, sorted(used.values(), key=lambda h: h.order)


def _alerts(hits: list[Hit], window: timedelta) -> list[list[Hit]]:
    runs: list[list[Hit]] = []
    for hit in hits:
        if runs and hit.timestamp - runs[-1][-1].timestamp <= window:
            runs[-1].append(hit)
        else:
            runs.append([hit])
    return runs


class Detector:
    """Feed it every event once, in any order; then ask for the findings."""

    def __init__(self, rules: RuleSet, dataset_id: str) -> None:
        self.rule_set = rules
        self.rules = rules.for_source(dataset_id)
        self._hits: dict[tuple[str, Key], list[Hit]] = defaultdict(list)
        self._before: dict[tuple[str, Key], list[Hit]] = defaultdict(list)
        self._source: dict[tuple[str, Key], list[tuple[Hit, Detection]]] = defaultdict(list)

    def add(self, event: Event) -> None:
        for rule in self.rules:
            matches = _holds(rule.match, event)
            earlier = rule.after is not None and _holds(rule.after.match, event)
            if not matches and not earlier:
                continue
            values = [field_value(event, name) for name in rule.group_by]
            distinct = field_value(event, rule.distinct) if rule.distinct else None
            if None in values or (rule.distinct and distinct is None):
                continue
            key = (rule.id, tuple(str(v) for v in values))
            hit = Hit(
                event.timestamp,
                event.event_id,
                None if distinct is None else str(distinct),
                _times(event),
            )
            if matches:
                self._hits[key].append(hit)
            if earlier:
                self._before[key].append(hit)
        for detection in event.detections:
            if detection.source == "source_tool":
                key = (detection.rule_id, (event.host or "", str(event.src_ip or "")))
                self._source[key].append((Hit(event.timestamp, event.event_id), detection))

    def findings(self) -> list[Finding]:
        found = [f for rule in self.rules for f in self._of_rule(rule)]
        for (_, values), items in self._source.items():
            items.sort(key=lambda item: item[0].order)
            detections = {hit.event_id: detection for hit, detection in items}
            group = tuple((n, v) for n, v in zip(("host", "src_ip"), values, strict=True) if v)
            for run in _alerts([hit for hit, _ in items], SOURCE_WINDOW):
                found.append(Finding(detections[run[0].event_id], group, tuple(run)))
        return sorted(found, key=lambda f: (*f.hits[0].order, f.detection.rule_id, f.group))

    def _of_rule(self, rule: Rule) -> Iterable[Finding]:
        window = timedelta(minutes=rule.window_minutes)
        for (rule_id, values), hits in self._hits.items():
            if rule_id != rule.id:
                continue
            hits = sorted(hits, key=lambda h: h.order)
            before: list[Hit] = []
            if rule.after is not None:
                earlier = sorted(self._before.get((rule_id, values), []), key=lambda h: h.order)
                hits, before = _preceded(hits, earlier, window, rule.after.min_events)
            elif rule.min_events > 1:
                hits = _counted(hits, window, rule.min_events, rule.distinct is not None)
            group = tuple(zip(rule.group_by, values, strict=True))
            for run in _alerts(hits, window):
                needed = tuple(
                    h
                    for h in before
                    if run[0].timestamp - window <= h.timestamp <= run[-1].timestamp
                )
                yield Finding(self.rule_set.detection(rule), group, tuple(run), needed)


SOURCE_WINDOW = timedelta(minutes=15)  # repeats of one finding of a source tool


def detections_by_event(findings: Iterable[Finding]) -> dict[str, list[Detection]]:
    """What each event gets. Only the events that matched: an earlier event that an `after` rule
    looked back at is evidence of the alert, not suspicious by itself."""
    result: dict[str, list[Detection]] = defaultdict(list)
    for finding in findings:
        if finding.detection.source == "icd_rule":  # a source tool's is on the event already
            for hit in finding.hits:
                if finding.detection not in result[hit.event_id]:
                    result[hit.event_id].append(finding.detection)
    return dict(result)
