"""Measure the dashboard's reads and the audit check on a large, synthetic database (P0-11).

    DATABASE_URL=postgresql+psycopg://... python tools/perf/measure_reads.py --incidents 10000

It EMPTIES that database: use one of its own. Results: docs/product/TESTING_AND_EVALUATION.md.
"""

import argparse
import json
import os
import statistics
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
os.environ |= {"ICD_AUTH_MODE": "dev", "ICD_DEV_USER": "perf", "ICD_DEV_ROLE": "soc_analyst"}

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import insert, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.audit.log import append_audit  # noqa: E402
from app.audit.verify import verify  # noqa: E402
from app.contracts import AuditEventType, Event  # noqa: E402
from app.correlation import correlate, load_config, score_incidents  # noqa: E402
from app.db import get_engine  # noqa: E402
from app.demo.reset import reset  # noqa: E402
from app.incidents.models import IncidentEventRow, IncidentRow  # noqa: E402
from app.incidents.store import _row  # noqa: E402
from app.jobs.ingest import _event_row  # noqa: E402
from app.main import app  # noqa: E402
from app.models import EventRow, UploadRow  # noqa: E402

NOW = datetime(2026, 12, 1, tzinfo=UTC)


def fill(engine, incidents: int, events_each: int) -> str:
    """Copies of the largest fixture incident, with their own IDs, times and hosts."""
    source = json.loads((REPO / "fixtures/correlation/events.json").read_text("utf-8"))
    events = [Event.model_validate(e) for e in source]
    scored = score_incidents(correlate(events, load_config(), NOW).incidents, events, NOW)
    model = max(scored, key=lambda i: len(i.events))
    flagged = next(e for e in events if e.event_id == model.events[0].event_id)
    base_row, base_event = _row("upl-perf", model, "perf"), _event_row("upl-perf", flagged)
    with Session(engine) as session, session.begin():
        session.add(
            UploadRow(
                upload_id="upl-perf",
                dataset_id="fixture",
                filename="perf",
                size_bytes=1,
                sha256="0" * 64,
                received_at=NOW,
            )
        )
        session.flush()
        for start in range(0, incidents, 500):
            rows, event_rows, links = [], [], []
            for i in range(start, min(start + 500, incidents)):
                name, when = f"inc-perf-{i:07d}", NOW - timedelta(minutes=i)
                members = []
                for k in range(events_each):
                    event_id = f"ev-{i}-{k}"
                    host = f"host-{i % 200}"
                    data = base_event["data"] | {"event_id": event_id, "host": host}
                    event_rows.append(
                        base_event
                        | {"event_id": event_id, "host": host, "timestamp": when, "data": data}
                    )
                    links.append(
                        {
                            "incident_id": name,
                            "event_id": event_id,
                            "upload_id": "upl-perf",
                            "role": "flagged",
                            "link_keys": [],
                            "linked_at": NOW,
                        }
                    )
                    keys = {
                        "event_id": event_id,
                        "role": "flagged",
                        "link_keys": ["host"] * (k > 0),
                    }
                    members.append(base_row["data"]["events"][0] | keys)
                data = base_row["data"] | {"incident_id": name, "events": members}
                rows.append(
                    base_row
                    | {
                        "incident_id": name,
                        "first_event_at": when,
                        "last_event_at": when,
                        "risk_score": i % 101,
                        "data": data,
                    }
                )
            session.execute(insert(EventRow), event_rows)
            session.execute(insert(IncidentRow), rows)
            session.execute(insert(IncidentEventRow), links)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("ANALYZE"))
    return "inc-perf-0000000"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--incidents", type=int, default=10_000)
    parser.add_argument("--events-each", type=int, default=20)
    parser.add_argument("--audit", type=int, default=3_000)
    parser.add_argument("--repeat", type=int, default=10)
    args = parser.parse_args()
    engine = get_engine()
    reset(engine, Path("/nonexistent"))
    one = fill(engine, args.incidents, args.events_each)
    print(f"{args.incidents} incidents, {args.incidents * args.events_each} linked events")
    client = TestClient(app)
    for path in (
        "/incidents?limit=50",
        "/incidents?limit=50&sort=-risk_score",
        "/incidents?limit=50&risk_level=high&status=new",
        f"/incidents?limit=50&offset={args.incidents - 50}",
        "/incidents?limit=1000",
        f"/incidents/{one}/events?limit=100",
        "/entity-risk",
    ):
        times, size = [], 0
        for _ in range(args.repeat if "1000" not in path and "entity" not in path else 3):
            start = time.perf_counter()
            answer = client.get(path)
            times.append((time.perf_counter() - start) * 1000)
            assert answer.status_code == 200, answer.text
            size = len(answer.content)
        print(
            f"  {path:52} median {statistics.median(times):7.0f} ms  max {max(times):7.0f} ms"
            f"  {size / 1024:8.0f} KB"
        )
    start = time.perf_counter()
    for i in range(args.audit):
        with Session(engine) as session, session.begin():
            append_audit(session, NOW, AuditEventType.AUTH_LOGOUT, {"n": i})
    took = time.perf_counter() - start
    print(f"  audit: {args.audit} records written one by one, {args.audit / took:.0f} per second")
    start = time.perf_counter()
    result = verify(engine)
    took = time.perf_counter() - start
    assert result.ok
    print(f"  audit: {result.checked} records verified, {result.checked / took:.0f} per second")


if __name__ == "__main__":
    main()
