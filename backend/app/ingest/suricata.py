"""Parser for `suricata`: Suricata's EVE JSON log (eve.json), one record per line.

| EVE event_type | event type                                                   |
|----------------|--------------------------------------------------------------|
| alert          | security_finding, a finding of the source tool               |
| drop           | network_connection_blocked                                   |
| dns            | dns_query                                                    |
| http           | http_request (path and status as the web rules read them)    |
| tls / ssh      | tls_session / ssh_session                                    |
| flow, netflow and any other record with addresses | network_connection        |

Records without addresses (`stats`) are not network events and are refused. Suricata has already
judged its alerts: from the level set in app/detection/rules.toml upwards an alert raises an ICD
alert, shown as found by the source tool. Suricata's severity 1 is the most serious, so the level
is 4 - severity (1 -> 3, 3 -> 1). The ATT&CK technique comes only from the rule's own metadata
(`mitre_technique_id`). The sensor's name (`host`) is the host, else the one named at upload.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import unquote_plus

from app.contracts import Detection, Event
from app.detection.rules import RuleSet, active_rules
from app.ingest import normalize as norm
from app.ingest.interface import IntakeContext, Quarantined
from app.ingest.lines import read_lines
from app.ingest.logs import LogBuilder, Rejected, aware_time

DATASET_ID = "suricata"
_TYPES = {
    "alert": "security_finding",
    "drop": "network_connection_blocked",
    "dns": "dns_query",
    "http": "http_request",
    "tls": "tls_session",
    "ssh": "ssh_session",
}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any) -> str | None:
    if isinstance(value, bool) or not isinstance(value, str | int):
        return None
    return norm.clean(norm.whole(str(value)))


def _detection(alert: dict[str, Any], rules: RuleSet) -> Detection | None:
    severity_value = alert.get("severity")
    if not isinstance(severity_value, int) or isinstance(severity_value, bool):
        return None
    findings = rules.source_findings[DATASET_ID]
    severity = findings.severity_of(4 - severity_value)
    if severity is None:
        return None
    listed = _dict(alert.get("metadata")).get("mitre_technique_id")
    techniques = [t for t in listed if isinstance(t, str)] if isinstance(listed, list) else []
    known = next((t for t in techniques if rules.attack_type(t)), None)
    return Detection(
        rule_id=f"suricata:{norm.id_part(_text(alert.get('signature_id')) or 'alert')}",
        rule_version="source",
        source="source_tool",
        title=norm.short(_text(alert.get("signature")) or "Suricata alert", 200),
        severity=severity,
        confidence=findings.confidence,
        attack_type=rules.attack_type(known),
        technique_id=known,
    )


def _extra(kind: str, record: dict[str, Any]) -> dict[str, Any]:
    alert, dns, http = (_dict(record.get(n)) for n in ("alert", "dns", "http"))
    tls, flow = _dict(record.get("tls")), _dict(record.get("flow"))
    extra: dict[str, Any] = {
        "suricata_event": kind,
        "app_proto": _text(record.get("app_proto")),
        "interface": _text(record.get("in_iface")),
        "flow_id": _text(record.get("flow_id")),
    }
    if kind == "alert":
        extra |= {
            "signature": norm.short(_text(alert.get("signature")) or "", 300) or None,
            "signature_id": _text(alert.get("signature_id")),
            "category": _text(alert.get("category")),
            "severity": alert.get("severity") if isinstance(alert.get("severity"), int) else None,
            "alert_action": _text(alert.get("action")),
            "action": "blocked" if alert.get("action") == "blocked" else None,
        }
    elif kind == "dns":
        extra |= {
            "query": norm.short(_text(dns.get("rrname")) or "", 300) or None,
            "record_type": _text(dns.get("rrtype")),
            "dns_type": _text(dns.get("type")),
            "rcode": _text(dns.get("rcode")),
        }
    elif kind == "http":
        url = _text(http.get("url")) or ""
        decoded = unquote_plus(unquote_plus(url)).replace("\x00", "")
        status = http.get("status")
        extra |= {
            "vhost": _text(http.get("hostname")),
            "method": _text(http.get("http_method")),
            "url": url[:2000] or None,
            "url_decoded": decoded or None,
            "path": decoded.split("?", 1)[0] or None,
            "status": status if isinstance(status, int) and not isinstance(status, bool) else None,
            "user_agent": norm.short(_text(http.get("http_user_agent")) or "", 500) or None,
        }
    elif kind == "tls":
        extra |= {"sni": _text(tls.get("sni")), "tls_version": _text(tls.get("version"))}
    elif kind == "drop":
        extra |= {"action": "blocked"}
    if flow:
        extra |= {
            "flow_state": _text(flow.get("state")),
            "bytes_to_server": flow.get("bytes_toserver")
            if isinstance(flow.get("bytes_toserver"), int)
            else None,
            "bytes_to_client": flow.get("bytes_toclient")
            if isinstance(flow.get("bytes_toclient"), int)
            else None,
        }
    return extra


def parse_suricata(path: Path, context: IntakeContext) -> Iterator[Event | Quarantined]:
    builder = LogBuilder(context, "suricata-eve")
    rules = active_rules()
    for line in read_lines(path):
        if (problem := builder.unreadable(line)) is not None:
            yield problem
            continue
        try:
            record = _dict(json.loads(line.text or ""))
        except (ValueError, RecursionError):
            yield builder.rejected(line, "bad_json", "not a JSON line")
            continue
        kind = _text(record.get("event_type"))
        src, dst = (
            norm.ip_address(_text(record.get("src_ip"))),
            norm.ip_address(_text(record.get("dest_ip"))),
        )
        if kind is None or (src is None and dst is None):
            yield builder.rejected(
                line, "not_a_network_event", "no EVE event_type, or no source or destination"
            )
            continue
        try:
            timestamp = aware_time(_text(record.get("timestamp")) or "")
        except Rejected as exc:
            yield builder.rejected(line, exc.code, exc.reason)
            continue
        event_type = _TYPES.get(kind, "network_connection")
        alert = _dict(record.get("alert"))
        detection = _detection(alert, rules) if kind == "alert" else None
        graded = kind == "alert" and "severity" in alert
        yield builder.event(
            line,
            timestamp=timestamp,
            event_type=event_type,
            summary=f"Suricata {kind} record"
            + (f", severity {alert['severity']}" if graded else ""),
            host=_text(record.get("host")) or context.source_host,
            src_ip=src,
            dst_ip=dst,
            src_port=norm.port(_text(record.get("src_port"))),
            dst_port=norm.port(_text(record.get("dest_port"))),
            protocol=norm.protocol(_text(record.get("proto"))),
            detections=[detection] if detection else [],
            extra=_extra(kind, record),
        )
