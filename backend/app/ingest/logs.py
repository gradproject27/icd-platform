"""What the parsers of live log files share: linux-auth, web-access, wazuh-alerts, fortigate,
suricata.

These logs have no attack label, so every event is unlabelled; the detection rules judge them.

Event IDs come from the content of the line, not from its place in a file. A log that is sent
again after it has grown therefore gives the lines that were already stored the same IDs, and the
ingest job refuses them as `already_ingested` (replay protection). Two equal lines in one file are
two events: the second one gets the next number.
"""

import hashlib
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from app.contracts import Detection, Event, EventLabel, LabelStatus, Provenance
from app.ingest import normalize as norm
from app.ingest.interface import IntakeContext, Quarantined
from app.ingest.lines import Line, excerpt

UNLABELLED = EventLabel(status=LabelStatus.UNLABELLED)
MAX_FUTURE = timedelta(days=1)


class Rejected(ValueError):
    """The line cannot become an event. code is the quarantine reason code."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code, self.reason = code, reason


def aware_time(text: str) -> datetime:
    """An ISO time with a zone, as UTC. A time without a zone is refused, never guessed."""
    try:
        moment = datetime.fromisoformat(text.strip())
    except ValueError:
        raise Rejected("bad_timestamp", f"{text[:40]!r} is not a date and time") from None
    if moment.tzinfo is None:
        raise Rejected("unknown_time_zone", f"{text[:40]!r} has no time zone")
    return in_range(moment.astimezone(UTC))


def in_range(moment: datetime) -> datetime:
    if not norm.EARLIEST <= moment < norm.LATEST:
        raise Rejected("bad_timestamp", f"{moment.isoformat()} is outside 1990 to 2100")
    return moment


class LogBuilder:
    """Turns one line of a log into an Event or a Quarantined record."""

    def __init__(self, context: IntakeContext, source_format: str) -> None:
        self.context, self.source_format = context, source_format
        self.seen: Counter[str] = Counter()

    def ref(self, line: Line) -> str:
        return f"{self.context.source_file}:{line.number}"

    def rejected(self, line: Line, code: str, reason: str) -> Quarantined:
        raw = excerpt(line.text) if line.text is not None else line.excerpt
        return Quarantined(self.ref(line), code, reason, raw)

    def unreadable(self, line: Line) -> Quarantined | None:
        """The record for a line that is empty, too long or not text; None for a normal line."""
        if line.text is None:
            return self.rejected(line, line.code or "bad_line", line.reason or "unreadable line")
        return None if line.text.strip() else self.rejected(line, "empty_record", "empty line")

    def event_id(self, text: str, timestamp: datetime) -> str:
        # Two servers can write the same line (a health check), so a host named at upload counts.
        host = f"{self.context.source_host}|" if self.context.source_host else ""
        digest = hashlib.sha256(f"{host}{timestamp.isoformat()}|{text}".encode()).hexdigest()[:24]
        self.seen[digest] += 1
        return f"{self.context.dataset_id}:{digest}:{self.seen[digest]}"

    def event(
        self,
        line: Line,
        *,
        timestamp: datetime,
        event_type: str,
        summary: str,
        extra: dict[str, Any],
        detections: list[Detection] | None = None,
        **fields: Any,
    ) -> Event | Quarantined:
        if timestamp > self.context.ingested_at + MAX_FUTURE:
            return self.rejected(line, "future_timestamp", "the event time is in the future")
        try:
            return Event(
                event_id=self.event_id(line.text or "", timestamp),
                timestamp=timestamp,
                ingested_at=self.context.ingested_at,
                event_type=event_type,
                label=UNLABELLED,
                summary=norm.short(summary, 300),
                provenance=Provenance(
                    dataset_id=self.context.dataset_id,
                    source_file=self.context.source_file,
                    record_ref=self.ref(line),
                    source_format=self.source_format,
                ),
                extra_fields={k: v for k, v in extra.items() if v is not None},
                detections=detections or [],
                **fields,
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(part) for part in first["loc"]) or "record"
            return self.rejected(line, "invalid_event", f"{where}: {first['msg']}")
