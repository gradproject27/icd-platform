"""Play lab log files into ICD as they would be written now: the live demonstration's log sender.

Each line is stamped with the current time (the gaps between lines are kept, or shortened with
--speed) and pushed to ICD's connector for its source when its time comes, a few lines at a
time, as a log shipper does. Standard library only.

    # once: one push connector per source, saved in .live-connectors.json (secret, git-ignored)
    ICD_USER=admin ICD_PASSWORD=... python tools/live/send_logs.py setup
    # then, during the demonstration
    python tools/live/send_logs.py play fixtures/logs/linux-auth.log fixtures/logs/web-access.log

Only invented lab data: the files in fixtures/logs, or lines written the same way. Never send
logs from a real computer to a demonstration.
"""

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

SOURCES = ("linux-auth", "web-access", "windows-events", "wazuh-alerts", "fortigate", "suricata")
# Which source a file is, from its name; --source overrides it.
BY_NAME = {
    "linux-auth": "linux-auth",
    "auth": "linux-auth",
    "secure": "linux-auth",
    "web-access": "web-access",
    "access": "web-access",
    "windows-events": "windows-events",
    "windows-kerberos": "windows-events",
    "wazuh-alerts": "wazuh-alerts",
    "alerts": "wazuh-alerts",
    "fortigate": "fortigate",
    "suricata-eve": "suricata",
    "suricata": "suricata",
    "eve": "suricata",
}
# The connectors `setup` creates: name, source, and the server whose log it is (web logs do not
# name their server in the line).
DEFAULT_CONNECTORS = (
    ("Lab Linux sign-ins", "linux-auth", None),
    ("Lab web server", "web-access", "web-01"),
    ("Lab Windows and AD", "windows-events", None),
    ("Lab Wazuh", "wazuh-alerts", None),
    ("Lab FortiGate firewall", "fortigate", None),
    ("Lab Suricata IDS", "suricata", None),
)
CONNECTORS_FILE = Path(".live-connectors.json")

ISO = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2}))")
CLF = re.compile(r"\[(\d{2}/[A-Z][a-z]{2}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4})\]")
CLF_FORMAT = "%d/%b/%Y:%H:%M:%S %z"
JSON_TIME_FIELDS = ("@timestamp", "timestamp", "EventTime", "TimeCreated", "UtcTime")
# FortiGate: date=YYYY-MM-DD time=HH:MM:SS tz="+0000", and eventtime (epoch, 10 to 19 digits).
FG_DATE = re.compile(r'\bdate=("?)(\d{4}-\d{2}-\d{2})\1')
FG_TIME = re.compile(r'\btime=("?)(\d{2}:\d{2}:\d{2})\1')
FG_ZONE = re.compile(r'\btz="?(?:UTC|GMT)?([+-]\d{2}:?\d{2})"?')
FG_EPOCH = re.compile(r"\beventtime=(\d{10}|\d{13}|\d{16}|\d{19})\b")


# --- time stamps ---------------------------------------------------------------------------


def _parse_iso(text: str) -> datetime:
    value = text.replace("Z", "+00:00")
    if re.search(r"[+-]\d{4}$", value):  # +0000 -> +00:00
        value = f"{value[:-2]}:{value[-2:]}"
    return datetime.fromisoformat(value)


def _iso_like(original: str, when: datetime) -> str:
    """`when` written the way `original` was: same fraction digits and zone form."""
    when = when.astimezone(_parse_iso(original).tzinfo)
    fraction = re.search(r"\.(\d+)", original)
    text = when.strftime("%Y-%m-%dT%H:%M:%S")
    if fraction:
        text += f".{when.microsecond:06d}"[: len(fraction.group(1)) + 1]
    if original.endswith("Z"):
        return text + "Z"
    zone = when.strftime("%z")
    return text + (zone if re.search(r"[+-]\d{4}$", original) else f"{zone[:3]}:{zone[3:]}")


@dataclass
class Line:
    text: str
    at: datetime | None  # None: no time found; sent in its place, with the line before it


def _fortigate_time(text: str) -> datetime | None:
    epoch = FG_EPOCH.search(text)
    if epoch:
        digits = epoch.group(1)
        return datetime.fromtimestamp(int(digits) / 10 ** (len(digits) - 10), tz=UTC)
    date, clock, zone = FG_DATE.search(text), FG_TIME.search(text), FG_ZONE.search(text)
    if not (date and clock and zone):
        return None
    return _parse_iso(f"{date.group(2)}T{clock.group(2)}{zone.group(1)}")


def _fortigate_restamp(text: str, when: datetime) -> str:
    zone = FG_ZONE.search(text)
    offset = _parse_iso(f"2000-01-01T00:00:00{zone.group(1)}").tzinfo if zone else UTC
    local = when.astimezone(offset)
    text = FG_DATE.sub(lambda m: f"date={m.group(1)}{local:%Y-%m-%d}{m.group(1)}", text, count=1)
    text = FG_TIME.sub(lambda m: f"time={m.group(1)}{local:%H:%M:%S}{m.group(1)}", text, count=1)

    def epoch(match: re.Match) -> str:
        scale = 10 ** (len(match.group(1)) - 10)
        return f"eventtime={round(when.timestamp() * scale)}"

    return FG_EPOCH.sub(epoch, text, count=1)


def read_time(source: str, text: str) -> datetime | None:
    if source == "fortigate":
        return _fortigate_time(text)
    if source == "linux-auth":
        found = ISO.match(text)
        return _parse_iso(found.group(1)) if found else None
    if source == "web-access":
        found = CLF.search(text)
        return datetime.strptime(found.group(1), CLF_FORMAT) if found else None
    try:
        record = json.loads(text)
    except ValueError:
        return None
    for field in JSON_TIME_FIELDS:
        if isinstance(record.get(field), str):
            try:
                return _parse_iso(record[field])
            except ValueError:
                return None
    return None


def restamp(source: str, text: str, when: datetime) -> str:
    """The line with its time replaced by `when`; everything else as it was."""
    if source == "fortigate":
        return _fortigate_restamp(text, when)
    if source == "linux-auth":
        found = ISO.match(text)
        return _iso_like(found.group(1), when) + text[found.end() :] if found else text
    if source == "web-access":
        found = CLF.search(text)
        if not found:
            return text
        zone = datetime.strptime(found.group(1), CLF_FORMAT).tzinfo
        new = when.astimezone(zone).strftime(CLF_FORMAT)
        return text[: found.start(1)] + new + text[found.end(1) :]
    record = json.loads(text)
    for field in JSON_TIME_FIELDS:
        if isinstance(record.get(field), str):
            record[field] = _iso_like(record[field], when)
            return json.dumps(record, separators=(",", ":") if '":"' in text else None)
    return text


def schedule(lines: list[Line], start: datetime, speed: float, max_gap: float) -> list[Line]:
    """New times: the first timed line at `start`, the gaps divided by `speed` and cut to
    `max_gap` seconds, so a quiet night in the log does not stop the demonstration."""
    out, previous, clock = [], None, start.replace(microsecond=0)
    for line in lines:
        if line.at is None:
            out.append(Line(line.text, None))
            continue
        if previous is not None:
            gap = max((line.at - previous).total_seconds(), 0.0) / speed
            clock += timedelta(seconds=min(gap, max_gap))
        previous = line.at
        out.append(Line(line.text, clock.replace(microsecond=0)))  # whole seconds: every format
    return out


def load(path: Path, source: str) -> list[Line]:
    texts = [t for t in path.read_text(encoding="utf-8").splitlines() if t.strip()]
    return [Line(t, read_time(source, t)) for t in texts]


def source_of(path: Path) -> str:
    stem = path.name.split(".")[0].lower()
    if stem in BY_NAME:
        return BY_NAME[stem]
    raise SystemExit(f"{path.name}: say which source it is with --source ({', '.join(SOURCES)})")


# --- ICD -----------------------------------------------------------------------------------


def _request(url, data=None, headers=None, method="GET"):
    request = urllib.request.Request(url, data, headers or {}, method=method)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.status, response.read(), response.headers


def push(base: str, connector: dict, body: bytes, tries: int = 6) -> dict:
    """One delivery. A full queue (429), a server error or a lost answer is tried again with
    growing waits. ICD refuses a body it already holds (409 duplicate_upload): that happens when
    an earlier try was stored but its answer was lost, so the lines are in ICD and the sender
    goes on, with the earlier upload's id."""
    url = f"{base}/api/ingest/{connector['connector_id']}"
    headers = {"Authorization": f"Bearer {connector['token']}", "Content-Type": "text/plain"}
    for attempt in range(tries):
        try:
            _, answer, _ = _request(url, body, headers, "POST")
            return json.loads(answer)
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:300]
            if error.code == 409 and "duplicate_upload" in detail:
                earlier = (error.headers.get("Location") or "").rsplit("/", 1)[-1]
                return {"upload_id": earlier or None, "duplicate": True}
            if error.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise SystemExit(f"HTTP {error.code} from {url}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == tries - 1:
                reason = getattr(error, "reason", error)
                raise SystemExit(f"cannot reach {url}: {reason}") from None
        time.sleep(min(2**attempt, 30))
    raise AssertionError("unreachable")


def sign_in(base: str) -> str:
    """The session cookie of ICD_USER (an administrator). Password from the environment only."""
    name, password = os.environ.get("ICD_USER"), os.environ.get("ICD_PASSWORD")
    if not name or not password:
        raise SystemExit("set ICD_USER and ICD_PASSWORD (an administrator) in the environment")
    body = json.dumps({"username": name, "password": password}).encode()
    try:
        _, answer, headers = _request(
            f"{base}/api/auth/login", body, {"Content-Type": "application/json"}, "POST"
        )
    except urllib.error.HTTPError as error:
        raise SystemExit(f"sign-in refused: HTTP {error.code}") from None
    cookie = headers.get("Set-Cookie", "").split(";")[0]
    if json.loads(answer).get("must_change_password"):
        raise SystemExit("sign in once in the browser and choose a password, then run this again")
    return cookie


def setup(base: str, out: Path) -> None:
    cookie = sign_in(base)
    saved = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    headers = {"Content-Type": "application/json", "Cookie": cookie}
    for name, source, host in DEFAULT_CONNECTORS:
        if source in saved:
            print(f"{source}: already set up ({saved[source]['connector_id']})")
            continue
        body = {"kind": "push", "name": name, "dataset_id": source, "source_host": host}
        try:
            _, answer, _ = _request(
                f"{base}/api/connectors", json.dumps(body).encode(), headers, "POST"
            )
        except urllib.error.HTTPError as error:
            raise SystemExit(
                f"{source}: HTTP {error.code}: {error.read().decode()[:300]}"
            ) from None
        created = json.loads(answer)
        saved[source] = {
            "connector_id": created["connector"]["connector_id"],
            "token": created["token"],
        }
        print(f"{source}: connector {saved[source]['connector_id']} created")
    out.write_text(json.dumps(saved, indent=2), encoding="utf-8")
    try:
        out.chmod(0o600)
    except OSError:
        pass
    print(f"saved in {out} (it holds the tokens: keep it out of git and of screenshots)")


# --- playing ---------------------------------------------------------------------------------


def play_one(base, connector, source, lines, every, dry_run, lock):
    position, waiting = 0, []
    while position < len(lines) or waiting:
        now = datetime.now(UTC)
        while position < len(lines) and (lines[position].at is None or lines[position].at <= now):
            line = lines[position]
            waiting.append(restamp(source, line.text, line.at) if line.at else line.text)
            position += 1
        if waiting:
            body = ("\n".join(waiting) + "\n").encode()
            if dry_run:
                with lock:
                    print("\n".join(waiting))
            else:
                accepted = push(base, connector, body)
                with lock:
                    upload = accepted.get("upload_id")
                    note = " (already in ICD)" if accepted.get("duplicate") else ""
                    print(f"{now:%H:%M:%S} {source}: {len(waiting)} lines -> {upload}{note}")
            waiting = []
        if position < len(lines):
            time.sleep(
                max(min((lines[position].at - datetime.now(UTC)).total_seconds(), every), 0.2)
            )


def play(args) -> None:
    saved = {}
    if not args.dry_run:
        if not args.connectors.exists():
            raise SystemExit(f"{args.connectors} not found: run `setup` first")
        saved = json.loads(args.connectors.read_text(encoding="utf-8"))
    start = datetime.now(UTC) + timedelta(seconds=args.delay)
    threads, lock = [], threading.Lock()
    for path in args.files:
        source = args.source or source_of(path)
        if not args.dry_run and source not in saved:
            raise SystemExit(f"no connector for {source} in {args.connectors}: run `setup`")
        lines = schedule(load(path, source), start, args.speed, args.max_gap)
        timed = [line.at for line in lines if line.at]
        last = max(timed) if timed else start
        span = max((last - start.replace(microsecond=0)).total_seconds(), 0.0)
        print(f"{path.name} as {source}: {len(lines)} lines over {span:.0f} s")
        threads.append(
            threading.Thread(
                target=play_one,
                args=(
                    args.url.rstrip("/"),
                    saved.get(source),
                    source,
                    lines,
                    args.every,
                    args.dry_run,
                    lock,
                ),
            )
        )
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    print("done")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8080", help="the dashboard's address")
    parser.add_argument("--connectors", type=Path, default=CONNECTORS_FILE)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="create one push connector per source (administrator)")
    p = commands.add_parser("play", help="send log files as if they were written now")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--source", choices=SOURCES, help="the source of every file (default: by name)")
    p.add_argument("--speed", type=float, default=60.0, help="time runs this many times faster")
    p.add_argument("--max-gap", type=float, default=20.0, help="longest wait between two lines, s")
    p.add_argument("--every", type=float, default=3.0, help="send what is due every N seconds")
    p.add_argument("--delay", type=float, default=2.0, help="seconds before the first line")
    p.add_argument("--dry-run", action="store_true", help="print the stamped lines, send nothing")
    args = parser.parse_args(argv)
    if args.command == "setup":
        setup(args.url.rstrip("/"), args.connectors)
    else:
        if args.speed <= 0 or args.max_gap < 0 or args.every <= 0:
            raise SystemExit("--speed and --every must be above 0, --max-gap not below 0")
        play(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
