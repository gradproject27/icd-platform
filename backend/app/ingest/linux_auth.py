"""Parser for `linux-auth`: the Linux authentication log (/var/log/auth.log, /var/log/secure).

It reads syslog lines with an ISO 8601 time (rsyslog's default since Debian 12) and the older form
"Dec 29 04:11:02". The older form has no year and no zone: the year is the latest one that does
not put the event after the upload, the zone is taken as UTC, and `timestamp_assumption` records
both on the event. Messages of sshd, sudo, su, useradd, usermod, gpasswd and passwd get their own
event type; any other message is kept as system_message. rsyslog writes a run of equal messages once
and then "message repeated 20 times: [ ... ]": that line becomes one event of the message inside,
with `repeated` = 20, which the detection rules count as 20.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.contracts import Event
from app.ingest import normalize as norm
from app.ingest.interface import IntakeContext, Quarantined
from app.ingest.lines import read_lines
from app.ingest.logs import MAX_FUTURE, LogBuilder, Rejected, aware_time, in_range

_LINE = re.compile(
    r"^(?:<\d{1,3}>)?(?:(?P<iso>\d{4}-\d\d-\d\d[T ]\S+)"
    r"|(?P<old>[A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d))"
    r" (?P<host>\S+) (?P<program>[^\s:\[]+)(?:\[\d+\])?: ?(?P<message>.*)$"
)
_REPEATED = re.compile(r"^message repeated (?P<times>\d{1,6}) times: \[ ?(?P<message>.*)\]\s*$")
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_FROM = r" from (?P<ip>\S+)(?: port (?P<port>\d+))?"
_SSH = [
    (
        re.compile(r"^Failed (?P<method>\S+) for (?P<invalid>invalid user )?(?P<user>.*)" + _FROM),
        "logon_failure",
        "SSH sign-in failed",
    ),
    (
        re.compile(r"^Accepted (?P<method>\S+) for (?P<user>\S+)" + _FROM),
        "logon_success",
        "SSH sign-in succeeded",
    ),
    (
        re.compile(r"^Invalid user (?P<user>.*)" + _FROM),
        "ssh_session",
        "SSH connection for an account that does not exist",
    ),
]
_SUDO = re.compile(
    r"^\s*(?P<user>\S+) : (?:(?P<problem>[^;=]+) ; )?(?:TTY=[^;]* ; )?(?:PWD=[^;]* ; )?"
    r"USER=(?P<target>\S+) ;(?: ENV=[^;]* ;)? COMMAND=(?P<command>.*)$"
)
_SU = re.compile(r"^(?P<failed>FAILED SU )?\(to (?P<target>\S+)\) (?P<user>\S+) on ")
_USERADD = re.compile(r"^new user: name=(?P<user>[^,]+),")
_GROUP = re.compile(r"^add(?:ed)? '?(?P<user>[^\s']+)'? to (?:shadow )?group '?(?P<group>[^\s']+)")
_GPASSWD = re.compile(r"^user (?P<user>\S+) added by \S+ to group (?P<group>\S+)")
_PASSWD = re.compile(r"password changed for (?P<user>\S+)")
_SESSION = re.compile(r"session (?P<what>opened|closed) for user (?P<user>[^\s(]+)")


def _old_time(text: str, ingested_at: datetime) -> datetime:
    month, day, clock = text.split()
    hour, minute, second = (int(part) for part in clock.split(":"))
    if month not in _MONTHS:
        raise Rejected("bad_timestamp", f"{text!r} is not a date and time")
    for year in range(ingested_at.year + 1, ingested_at.year - 9, -1):  # 29 February needs years
        try:
            moment = datetime(year, _MONTHS.index(month) + 1, int(day), hour, minute, second,
                              tzinfo=UTC)  # fmt: skip
        except ValueError:
            continue
        if moment <= ingested_at + MAX_FUTURE:
            return in_range(moment)
    raise Rejected("bad_timestamp", f"{text!r} is not a date and time")


def _read(program: str, message: str) -> tuple[str, str, dict[str, Any], dict[str, Any]]:
    """(event type, summary, Event fields, extra fields) of one message."""
    program = program.rsplit("/", 1)[-1].lower()
    if program.startswith("sshd"):
        for pattern, event_type, summary in _SSH:
            if (m := pattern.match(message)) is None:
                continue
            found = m.groupdict()
            extra: dict[str, Any] = {"auth_method": found.get("method")}
            if event_type != "ssh_session":
                extra["action"] = "failed" if event_type == "logon_failure" else "success"
            if found.get("invalid") or event_type == "ssh_session":
                extra["account_exists"] = False
            address = norm.ip_address(found["ip"])
            if address is None:
                extra["src_host"] = found["ip"]
            fields = {
                "user": norm.clean(found["user"]),
                "src_ip": address,
                "src_port": norm.port(found["port"]),
            }
            return event_type, summary, fields, extra
    if program == "sudo" and (m := _SUDO.match(message)) is not None:
        problem = m["problem"]
        summary = "sudo refused a command" if problem else "Command run with sudo"
        extra = {
            "command": m["command"],
            "target_user": m["target"],
            "action": "failed" if problem else "success",
            "problem": problem,
        }
        fields = {"user": m["user"], "privileged_user": None if problem else True}
        return "privileged_command", summary, fields, extra
    if program == "su" and (m := _SU.match(message)) is not None:
        action = "failed" if m["failed"] else "success"
        extra = {"command": "su", "target_user": m["target"], "action": action}
        summary = f"Change to another account with su: {action}"
        return "privileged_command", summary, {"user": m["user"]}, extra
    if program == "useradd" and (m := _USERADD.match(message)) is not None:
        return "account_created", "New local account created", {"user": m["user"]}, {}
    for pattern in (_GROUP, _GPASSWD):
        if program in {"usermod", "useradd", "gpasswd"} and (m := pattern.match(message)):
            summary = f"Account added to the group {norm.short(m['group'], 40)}"
            return "account_change", summary, {"user": m["user"]}, {"group": m["group"]}
    if (m := _PASSWD.search(message)) is not None:
        return "account_change", "Password changed", {"user": m["user"]}, {}
    if (m := _SESSION.search(message)) is not None:
        return "session_change", f"Session {m['what']}", {"user": m["user"]}, {}
    return "system_message", f"Message from {norm.short(program, 40)}", {}, {}


def parse_linux_auth(path: Path, context: IntakeContext) -> Iterator[Event | Quarantined]:
    builder = LogBuilder(context, "syslog")
    for line in read_lines(path):
        if (problem := builder.unreadable(line)) is not None:
            yield problem
            continue
        found = _LINE.match(line.text or "")
        if found is None:
            yield builder.rejected(line, "unrecognised_line", "not a syslog line")
            continue
        assumption = None
        try:
            if found["iso"]:
                timestamp = aware_time(found["iso"])
            else:
                timestamp = _old_time(found["old"], context.ingested_at)
                assumption = "no year or zone in the log: latest possible year, UTC"
        except Rejected as exc:
            yield builder.rejected(line, exc.code, exc.reason)
            continue
        message, repeated = found["message"], None
        if (again := _REPEATED.match(message)) is not None and int(again["times"]) > 0:
            message, repeated = again["message"], int(again["times"])
        event_type, summary, fields, extra = _read(found["program"], message)
        if repeated is not None:
            summary = f"{summary}, repeated {repeated} times"
            extra = {**extra, "repeated": repeated}
        yield builder.event(
            line,
            timestamp=timestamp,
            event_type=event_type,
            summary=summary,
            host=found["host"],
            extra={
                "program": found["program"],
                "message": found["message"][:1000],
                "timestamp_assumption": assumption,
                **extra,
            },
            **fields,
        )
