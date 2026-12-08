"""GT-C: ground truth read from the official UNSW-NB15 file NUSW-NB15_GT.csv (GT-D1, GT-D4).

Evaluation only. Nothing here is imported by ingestion, correlation, incidents, jobs, response or
risk, and nothing is written to the database.

Why a second ground truth. GT-A (`ground_truth.py`, C2-D14) is built from the record's own label
(`attack_cat`) and its attacker and victim IPs. The correlator reads the same fields: the IP pair
is a correlation key and `attack_cat` sets the kill-chain stage and incident type. GT-C adds what
the official file knows and the platform never sees: the **attack subcategory**, which is not a
column of the flow records, so it never reaches an Event.

What GT-C does NOT fix (keep this in every report). GT-C still groups by attacker IP and victim
IP, and its category comes from the same official labelling as `attack_cat`, so it stays coupled
to the predictor through those fields. It is a finer, partly independent yardstick, not an
independent one. See docs/evaluation.md section 7.

Rule. Each flagged event is joined to the GT rows with the same start time (epoch seconds),
source IP and port, and destination IP and port. Among those rows, only rows whose category
matches the event's label (case ignored; Backdoor = Backdoors, the one spelling variant) are
kept; the earliest (start, last time, file order) is used. A GT-C incident is a maximal run of
events with the same (category, subcategory, attacker IP, victim IP), consecutive events at most
the gap apart, as in GT-A.

Counts reported (GT-D4): events joined, events with no GT row, events whose GT rows carry two or
more categories (the official file lists several attacks for the same flow), and events whose
kept rows still carry two or more subcategories.
"""

import csv
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from app.contracts import Event, LabelStatus
from app.evaluation.ground_truth import DEFAULT_GAP

FlowKey = tuple[int, str, int, str, int]


@dataclass(frozen=True)
class GtRow:
    order: int
    start: int
    last: int
    category: str
    subcategory: str


@dataclass(frozen=True)
class OfficialJoin:
    flagged_events: int
    joined: int
    unmatched: int
    ambiguous_category: int  # joined events whose GT rows carry 2+ categories
    ambiguous_subcategory: int  # after keeping the label's category, still 2+ subcategories
    no_matching_category: int  # joined, but no GT row has the label's category

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# The one spelling variant in UNSW-NB15 (C2 decision D5): "Backdoor" and "Backdoors".
CATEGORY_ALIASES = {"backdoors": "backdoor"}


def norm_category(value: str | None) -> str:
    text = (value or "").strip().lower()
    return CATEGORY_ALIASES.get(text, text)


def _int(value: str) -> int | None:
    try:
        return int(value.strip(), 0) if value.strip().lower().startswith("0x") else int(value)
    except (ValueError, AttributeError):
        return None


def read_official_gt(path: Path) -> dict[FlowKey, list[GtRow]]:
    """Index the GT file by flow. Rows without a usable time, address or port are skipped."""
    index: dict[FlowKey, list[GtRow]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        for order, row in enumerate(csv.DictReader(handle)):
            start, last = _int(row.get("Start time", "")), _int(row.get("Last time", ""))
            sport, dport = _int(row.get("Source Port", "")), _int(row.get("Destination Port", ""))
            src = (row.get("Source IP") or "").strip()
            dst = (row.get("Destination IP") or "").strip()
            if None in (start, sport, dport) or not src or not dst:
                continue
            index[(start, src, sport, dst, dport)].append(
                GtRow(
                    order=order,
                    start=start,
                    last=last if last is not None else start,
                    category=(row.get("Attack category") or "").strip(),
                    subcategory=(row.get("Attack subcategory") or "").strip(),
                )
            )
    return dict(index)


def flow_key(event: Event) -> FlowKey | None:
    if None in (event.src_ip, event.dst_ip, event.src_port, event.dst_port):
        return None
    return (
        int(event.timestamp.timestamp()),
        str(event.src_ip),
        int(event.src_port),
        str(event.dst_ip),
        int(event.dst_port),
    )


def resolve(
    events: Iterable[Event], index: dict[FlowKey, list[GtRow]]
) -> tuple[dict[str, GtRow], OfficialJoin]:
    """The GT row kept for each flagged event, and the join counts."""
    kept: dict[str, GtRow] = {}
    flagged = unmatched = amb_cat = amb_sub = no_cat = 0
    for event in events:
        if event.label.status != LabelStatus.FLAGGED:
            continue
        flagged += 1
        key = flow_key(event)
        rows = index.get(key, []) if key is not None else []
        if not rows:
            unmatched += 1
            continue
        if len({norm_category(r.category) for r in rows}) > 1:
            amb_cat += 1
        label = norm_category(event.label.attack_type)
        same = [r for r in rows if norm_category(r.category) == label]
        if not same:
            no_cat += 1
            continue
        if len({r.subcategory for r in same}) > 1:
            amb_sub += 1
        kept[event.event_id] = min(same, key=lambda r: (r.start, r.last, r.order))
    counts = OfficialJoin(
        flagged_events=flagged,
        joined=len(kept),
        unmatched=unmatched,
        ambiguous_category=amb_cat,
        ambiguous_subcategory=amb_sub,
        no_matching_category=no_cat,
    )
    return kept, counts


def gt_c_incidents(
    events: Iterable[Event], kept: dict[str, GtRow], gap: timedelta = DEFAULT_GAP
) -> dict[str, str]:
    """Map each joined flagged event to a GT-C incident ID (`gtc-<n>`, numbered by start)."""
    if gap < timedelta(0):
        raise ValueError("gap must not be negative")
    runs: dict[tuple[str, str, str, str], list[Event]] = defaultdict(list)
    for event in events:
        row = kept.get(event.event_id)
        if row is not None:
            key = (row.category, row.subcategory, str(event.src_ip), str(event.dst_ip))
            runs[key].append(event)
    groups: list[list[Event]] = []
    for members in runs.values():
        members.sort(key=lambda e: (e.timestamp, e.event_id))
        current = [members[0]]
        for previous, event in zip(members, members[1:], strict=False):
            if event.timestamp - previous.timestamp > gap:
                groups.append(current)
                current = []
            current.append(event)
        groups.append(current)
    groups.sort(key=lambda g: (g[0].timestamp, g[0].event_id))
    return {e.event_id: f"gtc-{n}" for n, group in enumerate(groups, start=1) for e in group}
