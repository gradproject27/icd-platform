"""GT-D1 to GT-D4 (approved 8 Dec 2026): B-cubed metrics, the oracle, GT-C from the official
ground-truth file and its ambiguous-flow counts. Evaluation only: no database, no pipeline."""

import ast
import csv
import itertools
import json
import random
import re
from datetime import timedelta
from pathlib import Path

import pytest

from app.evaluation.cli import main, run
from app.evaluation.ground_truth import ground_truth_incidents
from app.evaluation.metrics import grouping_metrics
from app.evaluation.official_gt import (
    gt_c_incidents,
    norm_category,
    read_official_gt,
    resolve,
)
from tests.evaluation.test_evaluation import SAMPLE, ev

BACKEND = Path(__file__).resolve().parents[2]
IP = re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
HEADER = [
    "Start time", "Last time", "Attack category", "Attack subcategory", "Protocol",
    "Source IP", "Source Port", "Destination IP", "Destination Port", "Attack Name",
    "Attack Reference", ".",
]  # fmt: skip


def gt_file(path: Path, rows: list[tuple]) -> Path:
    """rows: (start, src, sport, dst, dport, category, subcategory[, last])."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        for start, src, sport, dst, dport, category, sub, *last in rows:
            end = last[0] if last else start
            row = [start, end, category, sub, "tcp", src, sport, dst, dport, "n", "-", "."]
            writer.writerow(row)
    return path


def ts(event) -> int:
    return int(event.timestamp.timestamp())


def ports(event, sport=1000, dport=80):
    return event.model_copy(update={"src_port": sport, "dst_port": dport})


# --- B-cubed (GT-D2) ------------------------------------------------------------------------


def test_bcubed_worked_example():
    truth = {"e1": "G1", "e2": "G1", "e3": "G1", "e4": "G2", "e5": "G2"}
    predicted = {"e1": "I1", "e2": "I1", "e3": "I2", "e4": "I2", "e5": "I2"}
    m = grouping_metrics(predicted, truth)
    # precision: (1 + 1 + 1/3 + 2/3 + 2/3) / 5; recall: (2/3 + 2/3 + 1/3 + 1 + 1) / 5
    assert m.bcubed_precision == pytest.approx(11 / 15)
    assert m.bcubed_recall == pytest.approx(11 / 15)
    assert m.bcubed_f1 == pytest.approx(11 / 15)


def test_bcubed_perfect_and_all_singletons():
    truth = {"a": "G", "b": "G", "c": "H"}
    perfect = grouping_metrics({"a": "x", "b": "x", "c": "y"}, truth)
    assert (perfect.bcubed_precision, perfect.bcubed_recall, perfect.bcubed_f1) == (1.0, 1.0, 1.0)
    single = grouping_metrics({"a": "1", "b": "2", "c": "3"}, truth)
    assert single.bcubed_precision == 1.0
    assert single.bcubed_recall == pytest.approx((1 / 2 + 1 / 2 + 1) / 3)


def test_bcubed_matches_a_per_event_brute_force():
    rng = random.Random(11)
    ids = [f"e{i}" for i in range(80)]
    predicted = {e: f"I{rng.randrange(9)}" for e in ids}
    truth = {e: f"G{rng.randrange(7)}" for e in ids}
    p = sum(
        sum(1 for o in ids if predicted[o] == predicted[e] and truth[o] == truth[e])
        / sum(1 for o in ids if predicted[o] == predicted[e])
        for e in ids
    ) / len(ids)
    r = sum(
        sum(1 for o in ids if predicted[o] == predicted[e] and truth[o] == truth[e])
        / sum(1 for o in ids if truth[o] == truth[e])
        for e in ids
    ) / len(ids)
    m = grouping_metrics(predicted, truth)
    assert (m.bcubed_precision, m.bcubed_recall) == (pytest.approx(p), pytest.approx(r))


def test_pairwise_numbers_are_unchanged_by_the_new_fields():
    truth = {"e1": "G1", "e2": "G1", "e3": "G1", "e4": "G2", "e5": "G2"}
    predicted = {"e1": "I1", "e2": "I1", "e3": "I2", "e4": "I2", "e5": "I2"}
    m = grouping_metrics(predicted, truth)
    assert (m.tp, m.fp, m.fn, m.precision, m.recall, m.f1) == (2, 2, 2, 0.5, 0.5, 0.5)


# --- the oracle (GT-D3) ---------------------------------------------------------------------


def test_the_oracle_scores_one_against_gt_a():
    events = [ev(1, 0), ev(2, 10), ev(3, 20, attack="DoS"), ev(4, 200)]
    truth = ground_truth_incidents(events)
    m = grouping_metrics(truth, truth)
    assert (m.precision, m.recall, m.bcubed_f1, m.incorrect_merges) == (1.0, 1.0, 1.0, 0)


# --- GT-C and the ambiguous flows (GT-D1, GT-D4) -------------------------------------------


def test_norm_category_ignores_case_and_the_backdoor_spelling():
    assert norm_category("Backdoors") == norm_category("backdoor") == "backdoor"
    assert norm_category(" DoS ") == "dos"
    assert norm_category("Exploits") == "exploits"
    assert norm_category(None) == ""


def test_join_keeps_the_label_category_then_the_earliest_row(tmp_path):
    a = ports(ev(1, 0), 1000)
    b = ports(ev(2, 1, attack="Backdoor"), 1001)
    c = ports(ev(3, 2), 1002)  # no GT row
    d = ports(ev(4, 3, attack="DoS"), 1003)  # GT row of another category only
    path = gt_file(tmp_path / "gt.csv", [
        (ts(a), "192.0.2.1", 1000, "198.51.100.1", 80, "Reconnaissance", "HTTP"),
        (ts(a), "192.0.2.1", 1000, "198.51.100.1", 80, "Exploits", "Browser", ts(a) + 9),
        (ts(a), "192.0.2.1", 1000, "198.51.100.1", 80, "Exploits", "Miscellaneous", ts(a) + 1),
        (ts(b), "192.0.2.1", 1001, "198.51.100.1", 80, "Backdoors", "Backdoors"),
        (ts(d), "192.0.2.1", 1003, "198.51.100.1", 80, "Fuzzers", "OSPF"),
    ])  # fmt: skip
    kept, join = resolve([a, b, c, d], read_official_gt(path))
    assert kept["t-001"].subcategory == "Miscellaneous"  # label's category, earliest last time
    assert kept["t-002"].category == "Backdoors"  # plural spelling still joins
    assert set(kept) == {"t-001", "t-002"}
    assert join.as_dict() == {
        "flagged_events": 4,
        "joined": 2,
        "unmatched": 1,
        "ambiguous_category": 1,
        "ambiguous_subcategory": 1,
        "no_matching_category": 1,
    }


def test_unflagged_events_are_never_joined(tmp_path):
    e = ports(ev(1, 0, status="unflagged"))
    row = (ts(e), "192.0.2.1", 1000, "198.51.100.1", 80, "DoS", "x")
    path = gt_file(tmp_path / "gt.csv", [row])
    kept, join = resolve([e], read_official_gt(path))
    assert kept == {} and join.flagged_events == 0


def test_hex_ports_and_bad_rows_in_the_gt_file(tmp_path):
    e = ports(ev(1, 0), 11, 49320)
    path = gt_file(tmp_path / "gt.csv", [
        (ts(e), "192.0.2.1", "0x000b", "198.51.100.1", "0xc0a8", "Exploits", "SMB"),
        ("not-a-time", "192.0.2.1", 1, "198.51.100.1", 2, "Exploits", "SMB"),
    ])  # fmt: skip
    index = read_official_gt(path)
    assert len(index) == 1
    assert resolve([e], index)[0]["t-001"].subcategory == "SMB"


def test_gt_c_splits_what_gt_a_keeps_together_by_subcategory(tmp_path):
    events = [ports(ev(n, n), 1000 + n) for n in (1, 2, 3)]
    subs = ["Browser", "Browser", "SMB"]
    path = gt_file(tmp_path / "gt.csv", [
        (ts(e), "192.0.2.1", 1000 + n, "198.51.100.1", 80, "Exploits", s)
        for n, (e, s) in enumerate(zip(events, subs, strict=True), start=1)
    ])  # fmt: skip
    kept, _ = resolve(events, read_official_gt(path))
    assert len(set(ground_truth_incidents(events).values())) == 1
    gt_c = gt_c_incidents(events, kept)
    assert gt_c == {"t-001": "gtc-1", "t-002": "gtc-1", "t-003": "gtc-2"}
    assert len(set(gt_c_incidents(events, kept, timedelta(0)).values())) == 3


def test_gt_c_is_reproducible_whatever_the_event_order(tmp_path):
    events = [ports(ev(n, 70 * n), 1000 + n) for n in (1, 2, 3)]
    path = gt_file(tmp_path / "gt.csv", [
        (ts(e), "192.0.2.1", 1000 + n, "198.51.100.1", 80, "Exploits", "Browser")
        for n, e in enumerate(events, start=1)
    ])  # fmt: skip
    kept, _ = resolve(events, read_official_gt(path))
    assert gt_c_incidents(events, kept) == gt_c_incidents(list(reversed(events)), kept)


# --- the command, with and without --gt-file ------------------------------------------------


def sample_gt(tmp_path: Path) -> Path:
    """A GT file for the 13 flagged sample events (invented values, documentation IP ranges):
    event 6 and 7 get different subcategories, event 18 gets no row, event 15 two categories."""
    from app.api.schemas import DatasetSource
    from app.correlation.config import load_config
    from app.correlation.report import load_events

    events, _ = load_events(DatasetSource.UNSW_NB15, SAMPLE, load_config())
    rows = []
    for e in events:
        if e.label.status.value != "flagged" or e.event_id.endswith(":18"):
            continue
        sub = "SMB" if e.event_id.endswith(":7") else "Misc"
        key = (ts(e), str(e.src_ip), e.src_port, str(e.dst_ip), e.dst_port)
        rows.append((*key, e.label.attack_type, sub))
        if e.event_id.endswith(":15"):
            rows.append((*key, "Fuzzers", "OSPF"))
    return gt_file(tmp_path / "NUSW-NB15_GT.csv", rows)


def test_cli_with_the_gt_file_reports_gt_c_oracle_and_counts_only(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)  # evaluation never needs the database
    out = tmp_path / "evaluation"
    gt = sample_gt(tmp_path)
    assert main(["unsw-nb15", str(SAMPLE), "--out", str(out), "--windows", "5,15",
                 "--gt-file", str(gt)]) == 0  # fmt: skip
    report = json.loads((out / "evaluation.json").read_text(encoding="utf-8"))
    assert len(report["rows"]) == 12  # unchanged: 2 windows x 3 gaps x (as built, before cap)
    assert len(report["rows_gt_c"]) == 12
    assert report["official_gt"] == {
        "file": "NUSW-NB15_GT.csv",
        "flagged_events": 13,
        "joined": 12,
        "unmatched": 1,
        "ambiguous_category": 1,
        "ambiguous_subcategory": 0,
        "no_matching_category": 0,
    }
    for row in report["rows"] + report["rows_gt_c"] + report["oracle"]:
        assert row["bcubed_f1"] is None or 0 <= row["bcubed_f1"] <= 1
    a_rows = [r for r in report["oracle"] if r["truth"] == "GT-A"]
    assert len(a_rows) == 3 and all(r["bcubed_f1"] == 1.0 for r in a_rows)
    c_rows = [r for r in report["oracle"] if r["truth"] == "GT-C"]
    assert len(c_rows) == 3 and all(r["flagged_events"] == 12 for r in c_rows)
    assert all(r["bcubed_precision"] < 1 for r in c_rows)  # GT-C splits event 6 from 7
    assert "not removed" in report["coupling"]
    text = (out / "evaluation.md").read_text(encoding="utf-8")
    assert "## Coupling" in text and "## GT-C (official ground-truth file)" in text
    for name in ("evaluation.json", "evaluation.md"):
        assert not IP.search((out / name).read_text(encoding="utf-8")), name


def test_without_the_gt_file_there_is_no_gt_c_but_the_oracle_is_there():
    report = run(__import__("app.api.schemas", fromlist=["x"]).DatasetSource.UNSW_NB15, SAMPLE,
                 windows=(15,), gaps=(60,))  # fmt: skip
    assert report["official_gt"] is None and report["rows_gt_c"] == []
    assert [r["truth"] for r in report["oracle"]] == ["GT-A"]


def test_the_gt_file_is_refused_for_another_dataset(tmp_path):
    with pytest.raises(SystemExit):
        main(["fixture", str(SAMPLE), "--out", str(tmp_path), "--gt-file", str(SAMPLE)])


# --- isolation: evaluation and the pipeline never import each other -------------------------


def imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


STATEFUL = ("app.incidents", "app.jobs", "app.response", "app.models", "app.db", "app.worker",
            "app.analysis", "app.confidence", "sqlalchemy")  # fmt: skip


@pytest.mark.parametrize("module", sorted((BACKEND / "app" / "evaluation").glob("*.py")))
def test_evaluation_reads_no_database_incident_or_risk_state(module):
    bad = {n for n in imports(module) if n.startswith(STATEFUL)}
    assert not bad, f"{module.name} imports {sorted(bad)}"


def test_no_pipeline_module_imports_the_evaluation():
    users = [
        path.relative_to(BACKEND)
        for path in (BACKEND / "app").rglob("*.py")
        if "evaluation" not in path.parts
        and any(n.startswith("app.evaluation") for n in imports(path))
    ]
    assert users == []


def test_brute_force_pair_counts_still_hold_with_bcubed():
    ids = [f"e{i}" for i in range(30)]
    rng = random.Random(3)
    predicted = {e: f"I{rng.randrange(5)}" for e in ids}
    truth = {e: f"G{rng.randrange(4)}" for e in ids}
    tp = sum(
        predicted[a] == predicted[b] and truth[a] == truth[b]
        for a, b in itertools.combinations(ids, 2)
    )
    assert grouping_metrics(predicted, truth).tp == tp
