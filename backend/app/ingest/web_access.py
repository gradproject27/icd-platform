"""Parser for `web-access`: access logs of nginx and Apache in the common or combined format.

An access log does not say which server wrote it, so the upload names it (`source_host`). A line
that starts with a virtual host (Apache's vhost_combined) keeps that name as `vhost`.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote_plus

from app.contracts import Event
from app.ingest import normalize as norm
from app.ingest.interface import IntakeContext, ParseError, Quarantined
from app.ingest.lines import read_lines
from app.ingest.logs import LogBuilder, Rejected, in_range

_QUOTED = r'"((?:[^"\\]|\\.)*)"'
_LINE = re.compile(
    r"^(?:(?P<vhost>[A-Za-z0-9.-]+(?::\d+)?) )?(?P<ip>[0-9A-Fa-f.:]+) \S+ (?P<user>\S+) "
    r"\[(?P<time>[^\]]+)\] " + _QUOTED + r" (?P<status>\d{3}) (?P<size>\d+|-)"
    rf"(?: {_QUOTED} {_QUOTED})?"
)
_REQUEST = re.compile(r"^(?P<method>[A-Z]{3,10}) (?P<url>\S+)(?: HTTP/[\d.]+)?$")
MAX_URL = 2000  # what is kept of the address as it was sent


def _decoded(url: str) -> str:
    """The address as the server would read it. Decoded twice, because attackers encode twice."""
    return unquote_plus(unquote_plus(url)).replace("\x00", "")


def parse_web_access(path: Path, context: IntakeContext) -> Iterator[Event | Quarantined]:
    if not context.source_host:
        raise ParseError("An access log needs the name of the server that wrote it.")
    builder = LogBuilder(context, "access-log")
    for line in read_lines(path):
        if (problem := builder.unreadable(line)) is not None:
            yield problem
            continue
        found = _LINE.match(line.text or "")
        address = norm.ip_address(found["ip"]) if found else None
        if found is None or address is None:
            reason = "not a line of an access log in the common or combined format"
            yield builder.rejected(line, "unrecognised_line", reason)
            continue
        try:
            moment = datetime.strptime(found["time"], "%d/%b/%Y:%H:%M:%S %z").astimezone(UTC)
            timestamp = in_range(moment)
        except Rejected as exc:
            yield builder.rejected(line, exc.code, exc.reason)
            continue
        except (ValueError, OverflowError):
            yield builder.rejected(line, "bad_timestamp", "the time is not a date and time")
            continue
        _, _, _, _, request, status, size, referrer, agent = found.groups()
        asked = _REQUEST.match(request)
        url = asked["url"] if asked else request
        decoded = _decoded(url)
        method = asked["method"] if asked else "unreadable"
        yield builder.event(
            line,
            timestamp=timestamp,
            event_type="http_request",
            # The path is untrusted text of a stranger, so the summary does not repeat it.
            summary=f"HTTP {method} request, status {status}",
            host=context.source_host,
            src_ip=address,
            user=norm.clean(found["user"]),
            extra={
                "vhost": found["vhost"],
                "method": method,
                "url": url[:MAX_URL],
                # Never cut: the rules read these two, and filler must not push an attack out of
                # sight. A line has at most 64 KiB (lines.py).
                "url_decoded": decoded,
                "path": decoded.split("?", 1)[0],
                "status": int(status),
                "bytes": None if size == "-" else int(size),
                "referrer": norm.clean(referrer),
                "user_agent": norm.clean(agent[:500]) if agent else None,
                "action": "success" if int(status) < 400 else "failed",
            },
        )
