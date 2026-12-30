"""Parser for `fortigate`: FortiGate firewall logs in FortiOS key=value form, one log per line.

A line may start with a syslog header (`<189>...`); only the key=value pairs are read. The time is
`eventtime` (epoch seconds, milliseconds, microseconds or nanoseconds, by its length) or else
`date` + `time` + `tz`. A line with a date and time but no zone is refused, never guessed.

| type / subtype                         | event type                                         |
|----------------------------------------|----------------------------------------------------|
| traffic, action deny/block/drop...     | network_connection_blocked                         |
| traffic, any other action              | network_connection                                 |
| utm ips, anomaly, virus                | security_finding, a finding of the source tool     |
| utm, any other subtype                 | network_connection(_blocked), by its action        |
| event, admin sign-in failed/succeeded  | logon_failure / logon_success                      |
| event, anything else                   | system_message                                     |

The firewall's IPS has already judged its `utm` logs: from the level set in
app/detection/rules.toml upwards its finding raises an ICD alert, shown as found by the source
tool, like Wazuh's. The firewall's name (`devname`) is the host.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from app.contracts import Detection, Event
from app.detection.rules import RuleSet, active_rules
from app.ingest import normalize as norm
from app.ingest.interface import IntakeContext, Quarantined
from app.ingest.lines import read_lines
from app.ingest.logs import LogBuilder, Rejected, in_range

DATASET_ID = "fortigate"
_PAIR = re.compile(r'([A-Za-z_][\w-]*)=("(?:[^"\\]|\\.)*"|[^\s"]*)')
_ZONE = re.compile(r"^(?:UTC|GMT)?([+-])(\d{2}):?(\d{2})$")
BLOCKED = frozenset({"deny", "block", "blocked", "drop", "dropped", "reset", "server-rst"})
FINDING_SUBTYPES = frozenset({"ips", "anomaly", "virus"})
# FortiOS severity words -> the levels of [source_findings.fortigate] in rules.toml.
LEVELS = {"information": 0, "info": 0, "notice": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
EPOCH_DIVISORS = {10: 1, 13: 1_000, 16: 1_000_000, 19: 1_000_000_000}


def pairs(text: str) -> dict[str, str]:
    """The key=value pairs of a line; quotes taken off. The first of a repeated key is kept."""
    found: dict[str, str] = {}
    for key, value in _PAIR.findall(text):
        if value.startswith('"'):
            value = value[1:-1].replace('\\"', '"')
        found.setdefault(key.lower(), value)
    return found


def log_time(fields: dict[str, str]) -> datetime:
    epoch = fields.get("eventtime", "")
    if epoch.isdigit() and len(epoch) in EPOCH_DIVISORS:
        try:
            moment = datetime.fromtimestamp(int(epoch) / EPOCH_DIVISORS[len(epoch)], tz=UTC)
        except (OverflowError, OSError, ValueError):
            raise Rejected("bad_timestamp", "eventtime is out of range") from None
        return in_range(moment)
    if "date" not in fields or "time" not in fields:
        raise Rejected("bad_timestamp", "no eventtime and no date and time")
    zone = _ZONE.match(fields.get("tz", "").strip())
    if zone is None:
        raise Rejected("unknown_time_zone", "date and time without a time zone (tz)")
    sign, hours, minutes = zone.groups()
    offset = timedelta(hours=int(hours), minutes=int(minutes)) * (1 if sign == "+" else -1)
    try:
        moment = datetime.strptime(f"{fields['date']} {fields['time']}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise Rejected("bad_timestamp", "date or time is not a date and time") from None
    return in_range(moment.replace(tzinfo=timezone(offset)).astimezone(UTC))


def _detection(fields: dict[str, str], rules: RuleSet) -> Detection | None:
    level = LEVELS.get((fields.get("severity") or fields.get("crlevel") or "").lower())
    findings = rules.source_findings[DATASET_ID]
    severity = findings.severity_of(level) if level is not None else None
    if severity is None:
        return None
    name = norm.clean(fields.get("attack") or fields.get("virus") or fields.get("msg"))
    signature = norm.id_part(fields.get("attackid") or fields.get("logid") or "finding")
    return Detection(
        rule_id=f"fortigate:{signature}",
        rule_version="source",
        source="source_tool",
        title=norm.short(name or "FortiGate finding", 200),
        severity=severity,
        confidence=findings.confidence,
        attack_type=None,
        technique_id=None,
    )


def _kind(fields: dict[str, str]) -> tuple[str, str | None]:
    """The event type and the action word (success, failed, blocked) of a log."""
    kind, subtype = fields.get("type", "").lower(), fields.get("subtype", "").lower()
    action = fields.get("action", "").lower()
    blocked = action in BLOCKED
    if kind == "traffic" or (kind == "utm" and subtype not in FINDING_SUBTYPES):
        if blocked:
            return "network_connection_blocked", "blocked"
        return "network_connection", "allowed"
    if kind == "utm":
        return "security_finding", "blocked" if blocked else None
    description = f"{fields.get('logdesc', '')} {fields.get('msg', '')}".lower()
    if "login" in description and ("fail" in description or "disallow" in description):
        return "logon_failure", "failed"
    if "login" in description and "success" in description:
        return "logon_success", "success"
    return "system_message", None


def parse_fortigate(path: Path, context: IntakeContext) -> Iterator[Event | Quarantined]:
    builder = LogBuilder(context, "fortigate-kv")
    rules = active_rules()
    for line in read_lines(path):
        if (problem := builder.unreadable(line)) is not None:
            yield problem
            continue
        fields = pairs(norm.whole(line.text or ""))
        if "type" not in fields or not ({"devname", "devid", "logid"} & fields.keys()):
            yield builder.rejected(line, "unrecognised_line", "not a FortiGate key=value log")
            continue
        try:
            timestamp = log_time(fields)
        except Rejected as exc:
            yield builder.rejected(line, exc.code, exc.reason)
            continue
        event_type, action = _kind(fields)
        detection = _detection(fields, rules) if event_type == "security_finding" else None
        subtype = norm.clean(fields.get("subtype"))
        yield builder.event(
            line,
            timestamp=timestamp,
            event_type=event_type,
            summary=f"FortiGate {fields['type']} log"
            + (f" ({subtype})" if subtype else "")
            + (f", {fields['action']}" if fields.get("action") else ""),
            host=norm.clean(fields.get("devname")) or context.source_host,
            src_ip=norm.ip_address(fields.get("srcip")),
            dst_ip=norm.ip_address(fields.get("dstip")),
            src_port=norm.port(fields.get("srcport")),
            dst_port=norm.port(fields.get("dstport")),
            protocol=norm.iana_protocol(fields.get("proto")),
            user=norm.clean(fields.get("user")),
            detections=[detection] if detection else [],
            extra={
                "log_type": norm.clean(fields.get("type")),
                "subtype": subtype,
                "logid": norm.clean(fields.get("logid")),
                "fortigate_action": norm.clean(fields.get("action")),
                "action": action,
                "policy_id": norm.scalar(fields.get("policyid")),
                "service": norm.clean(fields.get("service")),
                "src_interface": norm.clean(fields.get("srcintf")),
                "dst_interface": norm.clean(fields.get("dstintf")),
                "sent_bytes": norm.scalar(fields.get("sentbyte")),
                "received_bytes": norm.scalar(fields.get("rcvdbyte")),
                "severity": norm.clean(fields.get("severity") or fields.get("level")),
                "attack": norm.short(fields["attack"], 300) if fields.get("attack") else None,
                "attack_id": norm.clean(fields.get("attackid")),
                "url": norm.short(fields["url"], 2000) if fields.get("url") else None,
                "message": norm.short(fields["msg"], 300) if fields.get("msg") else None,
                "log_description": norm.clean(fields.get("logdesc")),
            },
        )
