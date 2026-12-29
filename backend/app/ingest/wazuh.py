"""Parser for `wazuh-alerts`: Wazuh's alerts.json, one finding per line.

Wazuh has already judged these events. From the level set in app/detection/rules.toml upwards its
finding raises an ICD alert, shown as found by the source tool and not by an ICD rule; below that
the event is stored as context.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from app.contracts import Detection, Event
from app.detection.rules import RuleSet, active_rules
from app.ingest import normalize as norm
from app.ingest.interface import IntakeContext, Quarantined
from app.ingest.lines import read_lines
from app.ingest.logs import LogBuilder, Rejected, aware_time

DATASET_ID = "wazuh-alerts"
_TYPES = {  # Wazuh rule group -> event type, first match wins
    "authentication_failed": "logon_failure",
    "authentication_failures": "logon_failure",
    "invalid_login": "logon_failure",
    "authentication_success": "logon_success",
    "adduser": "account_created",
    "web": "http_request",
}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any) -> str | None:
    return norm.clean(norm.whole(str(value))) if isinstance(value, str | int) else None


def _first(source: dict[str, Any], *names: str) -> str | None:
    return next((text for n in names if (text := _text(source.get(n))) is not None), None)


def _detection(rule: dict[str, Any], level: int, rules: RuleSet) -> Detection | None:
    findings = rules.source_findings[DATASET_ID]
    severity = findings.severity_of(level)
    if severity is None:
        return None
    ids = _dict(rule.get("mitre")).get("id")
    techniques = [t for t in ids if isinstance(t, str)] if isinstance(ids, list) else []
    known = next((t for t in techniques if rules.attack_type(t)), None)
    return Detection(
        rule_id=f"wazuh:{norm.id_part(str(rule['id']))}",
        rule_version="source",
        source="source_tool",
        title=norm.short(_text(rule.get("description")) or "Wazuh finding", 200),
        severity=severity,
        confidence=findings.confidence,
        attack_type=rules.attack_type(known),
        technique_id=known,
    )


def parse_wazuh(path: Path, context: IntakeContext) -> Iterator[Event | Quarantined]:
    builder = LogBuilder(context, "json")
    rules = active_rules()
    for line in read_lines(path):
        if (problem := builder.unreadable(line)) is not None:
            yield problem
            continue
        try:
            record = json.loads(line.text or "")
        except (ValueError, RecursionError):
            yield builder.rejected(line, "bad_json", "not a JSON line")
            continue
        record = _dict(record)
        rule, agent, data, file = (
            _dict(record.get(name)) for name in ("rule", "agent", "data", "syscheck")
        )
        level = rule.get("level")
        if not isinstance(level, int) or isinstance(level, bool) or _text(rule.get("id")) is None:
            yield builder.rejected(line, "not_a_finding", "no Wazuh rule ID and level")
            continue
        try:
            timestamp = aware_time(_text(record.get("timestamp")) or "")
        except Rejected as exc:
            yield builder.rejected(line, exc.code, exc.reason)
            continue
        listed = rule.get("groups")
        groups = (
            [norm.whole(g) for g in listed if isinstance(g, str)]
            if isinstance(listed, list)
            else []
        )
        event_type = next((_TYPES[g] for g in groups if g in _TYPES), "security_finding")
        action = {"logon_failure": "failed", "logon_success": "success"}.get(event_type)
        detection = _detection(rule, level, rules)
        yield builder.event(
            line,
            timestamp=timestamp,
            event_type=event_type,
            summary=f"Wazuh rule {norm.id_part(str(rule['id']))}, level {level}",
            host=_first(agent, "name"),
            src_ip=norm.ip_address(_first(data, "srcip", "src_ip")),
            dst_ip=norm.ip_address(_first(data, "dstip", "dest_ip") or _first(agent, "ip")),
            src_port=norm.port(_first(data, "srcport", "src_port")),
            dst_port=norm.port(_first(data, "dstport", "dest_port")),
            user=_first(data, "dstuser", "srcuser"),
            detections=[detection] if detection else [],
            extra={
                "wazuh_rule": _text(rule.get("id")),
                "wazuh_level": level,
                "wazuh_description": norm.short(_text(rule.get("description")) or "", 300) or None,
                "wazuh_groups": ", ".join(groups)[:300] or None,
                "location": _text(record.get("location")),
                "full_log": (_text(record.get("full_log")) or "")[:2000] or None,
                "action": action,
                # Integrity monitoring: what Wazuh saw change in a file.
                "file_path": _text(file.get("path")),
                "file_change": _text(file.get("event")),
                "file_user": _first(file, "uname_after", "uid_after"),
                "file_sha256": _text(file.get("sha256_after")),
            },
        )
