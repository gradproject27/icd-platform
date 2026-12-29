"""Indicative grouping metrics on one dataset file (C2-D14 to D16; design §14).

    python -m app.evaluation.cli unsw-nb15 <path>/UNSW-NB15_1.csv --out evaluation \
        [--gt-file <path>/NUSW-NB15_GT.csv]

Parses the file with C2's parser (two passes, as `app.correlation.report`), correlates it once
per window, builds the ground truth once per gap, and writes counts only: `evaluation.json` and
`evaluation.md`. Nothing written holds an IP address, host or user name.

Windows: the base window w and the escalated window 2w (the shipped 15/30 minutes keep that
ratio, design §4). "As built" scores the incidents with the size cap; "before the cap" joins
the parts of each split group again, so the cap's effect on recall shows separately.

Also reported (GT-D1 to GT-D4, approved 8 Dec 2026; evaluation only, no pipeline change):
- B-cubed precision, recall and F1 beside the pairwise ones (metrics.py);
- the oracle: a grouping by the GT-A key itself, scored like a prediction. It scores 1 against
  GT-A by construction and shows how much any score can owe to the fields that GT-A shares with
  the correlator (label, attacker IP, victim IP);
- with --gt-file, GT-C from the official ground-truth file (official_gt.py): the join counts,
  including flows the file lists under two or more categories, and every grouping scored
  against GT-C. GT-C still shares the attacker and victim IPs and the category with the
  correlator, so it reduces the coupling but does not remove it.
"""

import argparse
import json
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.api.schemas import DatasetSource
from app.contracts import EventRole
from app.correlation.config import load_config
from app.correlation.engine import correlate
from app.correlation.report import load_events
from app.evaluation.ground_truth import ground_truth_incidents
from app.evaluation.metrics import grouping_metrics
from app.evaluation.official_gt import gt_c_incidents, read_official_gt, resolve
from app.ingest.registry import PARSERS

DEFAULT_WINDOWS = (5, 10, 15, 30, 60)
DEFAULT_GAPS = (15, 60, 240)
SHIPPED_WINDOW, DEFAULT_GAP = 15, 60
FIXED_NOW = datetime(2000, 1, 1, tzinfo=UTC)  # incident IDs and metrics never depend on it
COUPLING_NOTE = (
    "GT-A uses the label, attacker IP and victim IP that the correlator also reads; GT-C adds the "
    "official attack subcategory, which the correlator never sees, but still shares the attacker "
    "IP, victim IP and category. The coupling is reduced, not removed: read precision and "
    "incorrect merges first, and compare every grouping with the oracle row."
)


def predicted_maps(incidents) -> tuple[dict[str, str], dict[str, str]]:
    """Flagged event -> incident ID, as built and with split parts joined again."""
    built: dict[str, str] = {}
    joined: dict[str, str] = {}
    for incident in incidents:
        group = incident.split.group_id if incident.split else incident.incident_id
        for link in incident.events:
            if link.role == EventRole.FLAGGED:
                built[link.event_id] = incident.incident_id
                joined[link.event_id] = group
    return built, joined


def _round(metrics: dict[str, Any]) -> dict[str, Any]:
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items()}


def _only(mapping: dict[str, str], keys) -> dict[str, str]:
    return {k: v for k, v in mapping.items() if k in keys}


def run(
    dataset_id: DatasetSource,
    path: Path,
    windows: tuple[int, ...] = DEFAULT_WINDOWS,
    gaps: tuple[int, ...] = DEFAULT_GAPS,
    gt_file: Path | None = None,
) -> dict[str, Any]:
    base = load_config()
    started = time.perf_counter()
    events, info = load_events(dataset_id, path, base)
    loaded = time.perf_counter()
    truths = {g: ground_truth_incidents(events, timedelta(minutes=g)) for g in gaps}
    official = None
    truths_c: dict[int, dict[str, str]] = {}
    if gt_file is not None:
        kept, join = resolve(events, read_official_gt(gt_file))
        truths_c = {g: gt_c_incidents(events, kept, timedelta(minutes=g)) for g in gaps}
        official = {"file": gt_file.name, **join.as_dict()}
    rows, rows_c = [], []
    for w in windows:
        config = replace(
            base, window=timedelta(minutes=w), escalated_window=timedelta(minutes=2 * w)
        )
        t0 = time.perf_counter()
        result = correlate(events, config, FIXED_NOW)
        seconds = round(time.perf_counter() - t0, 1)
        built, joined = predicted_maps(result.incidents)
        for g, truth in truths.items():
            for variant, predicted in (("as_built", built), ("before_cap", joined)):
                rows.append(
                    {
                        "window_minutes": w,
                        "escalated_window_minutes": 2 * w,
                        "gt_gap_minutes": g,
                        "predicted": variant,
                        "correlate_seconds": seconds,
                        **_round(grouping_metrics(predicted, truth).as_dict()),
                    }
                )
                if g in truths_c:
                    truth_c = truths_c[g]
                    rows_c.append(
                        {
                            "window_minutes": w,
                            "gt_gap_minutes": g,
                            "truth": "GT-C",
                            "predicted": variant,
                            **_round(
                                grouping_metrics(_only(predicted, truth_c), truth_c).as_dict()
                            ),
                        }
                    )
    # The oracle predicts the GT-A grouping itself (same key, same gap); no window applies.
    oracle = []
    for g, truth in truths.items():
        oracle.append(
            {"gt_gap_minutes": g, "truth": "GT-A", "predicted": "oracle_gt_a_key",
             **_round(grouping_metrics(truth, truth).as_dict())}
        )  # fmt: skip
        if g in truths_c:
            truth_c = truths_c[g]
            oracle.append(
                {"gt_gap_minutes": g, "truth": "GT-C", "predicted": "oracle_gt_a_key",
                 **_round(grouping_metrics(_only(truth, truth_c), truth_c).as_dict())}
            )  # fmt: skip
    return {
        "dataset_id": dataset_id.value,
        "file": path.name,
        "bytes": path.stat().st_size,
        "correlation_config_version": base.config_version,
        "size_cap": base.max_incident_events,
        "input": info,
        "ground_truth_rule": "same attack category, attacker IP and victim IP; "
        "consecutive records at most the gap apart (C2-D14)",
        "label": "indicative",
        "coupling": COUPLING_NOTE,
        "rows": rows,
        "oracle": oracle,
        "official_gt": official,
        "gt_c_rule": (
            "official GT file joined on start time, source IP and port, destination IP and port; "
            "row with the label's category, earliest first; same category, subcategory, attacker "
            "IP and victim IP, consecutive records at most the gap apart (GT-D1)"
            if official is not None
            else None
        ),
        "rows_gt_c": rows_c,
        "seconds_read_two_passes": round(loaded - started, 1),
    }


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.3f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def markdown(report: dict[str, Any]) -> str:
    cols = (
        "window_minutes", "gt_gap_minutes", "predicted", "incidents", "truth_incidents",
        "precision", "recall", "f1", "bcubed_precision", "bcubed_recall", "bcubed_f1",
        "incorrect_merges", "missed_groups", "alert_compression",
    )  # fmt: skip
    head = ["Window (min)", "GT gap (min)", "Predicted", "Incidents", "GT incidents",
            "Precision", "Recall", "F1", "B3 precision", "B3 recall", "B3 F1",
            "Incorrect merges", "Missed groups", "Alert compression"]  # fmt: skip
    inp = report["input"]
    lines = [
        f"# Indicative grouping metrics: {report['file']}",
        "",
        f"{inp['events']:,} events, {inp['flagged']:,} flagged, {inp['first_event_at']} to "
        f"{inp['last_event_at']}. {report['correlation_config_version']}, size cap "
        f"{report['size_cap']}. Ground truth: {report['ground_truth_rule']}. "
        "All numbers are **indicative**.",
        "",
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
    ]
    for row in report["rows"]:
        lines.append("| " + " | ".join(_fmt(row[c]) for c in cols) + " |")
    lines += ["", "## Coupling", "", report["coupling"], ""]
    lines += ["## Oracle (grouping by the GT-A key)", ""]
    lines += _table(report["oracle"], ("gt_gap_minutes", "truth", *cols[3:]),
                    ["GT gap (min)", "Truth", *head[3:]])  # fmt: skip
    official = report.get("official_gt")
    if official is not None:
        lines += [
            "",
            "## GT-C (official ground-truth file)",
            "",
            f"{official['file']}: {official['joined']:,} of {official['flagged_events']:,} flagged "
            f"events joined, {official['unmatched']:,} with no GT row, "
            f"{official['no_matching_category']:,} with no GT row of their label's category. "
            f"Ambiguous flows: {official['ambiguous_category']:,} events whose GT rows carry two "
            f"or more categories, {official['ambiguous_subcategory']:,} whose kept rows carry two "
            "or more subcategories. Rule: " + report["gt_c_rule"] + ".",
            "",
        ]
        lines += _table(report["rows_gt_c"], cols, head)
    return "\n".join(lines) + "\n"


def _table(rows: list[dict[str, Any]], cols: tuple[str, ...], head: list[str]) -> list[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for row in rows:
        lines.append("| " + " | ".join(_fmt(row.get(c)) for c in cols) + " |")
    return lines


def _ints(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split(",") if part.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.evaluation.cli", description=__doc__)
    parser.add_argument("dataset_id", choices=sorted(source.value for source in PARSERS))
    parser.add_argument("file", type=Path)
    parser.add_argument("--out", type=Path, default=Path("evaluation"))
    parser.add_argument("--windows", type=_ints, default=DEFAULT_WINDOWS, help="e.g. 5,15,60")
    parser.add_argument("--gaps", type=_ints, default=DEFAULT_GAPS, help="GT gaps, e.g. 60")
    parser.add_argument(
        "--gt-file", type=Path, default=None,
        help="official NUSW-NB15_GT.csv, to add GT-C (UNSW-NB15 only)",
    )  # fmt: skip
    args = parser.parse_args(argv)
    if args.gt_file is not None and args.dataset_id != DatasetSource.UNSW_NB15.value:
        parser.error("--gt-file is the UNSW-NB15 ground-truth file; use it with unsw-nb15")
    report = run(DatasetSource(args.dataset_id), args.file, args.windows, args.gaps, args.gt_file)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    (args.out / "evaluation.md").write_text(markdown(report), "utf-8")
    for row in report["rows"]:
        if row["window_minutes"] == SHIPPED_WINDOW and row["gt_gap_minutes"] == DEFAULT_GAP:
            print(
                f"window {SHIPPED_WINDOW}, GT gap {DEFAULT_GAP}, {row['predicted']}: "
                f"P {_fmt(row['precision'])} R {_fmt(row['recall'])} F1 {_fmt(row['f1'])}, "
                f"{row['incidents']:,} incidents vs {row['truth_incidents']:,} GT incidents"
            )
    print(f"wrote {args.out / 'evaluation.json'} and {args.out / 'evaluation.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
