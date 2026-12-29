"""Event to EvidenceEvent, the citable view AI1 receives (plan section 5; OD-03).

The entity fields are copied as they are. Never send the result as it is: the evidence
package builder (app/evidence/builder.py) masks host, IPs and user with tokens before the
package is built, and C1's handoff refuses a package with masked=false. The summary never
holds an entity (docs/ingestion.md section 6), so only those four fields need masking. The source is
the uploaded file's name; masking replaces it with a neutral one.

The description of a source tool's finding is free text of another product. It can name hosts,
people or addresses that no field holds, so it stays on the app host. The AI gets the rule's
number, the technique and the severity, which ICD's own tables decide.
"""

import re

from app.contracts import Detection, Event, EventRole, EvidenceEvent

_RULE_NUMBER = re.compile(r"wazuh:\d{1,10}")


def detection_name(detection: Detection) -> str:
    """What found the event, in words that ICD wrote."""
    if detection.source == "icd_rule":
        return f"ICD rule {detection.rule_id}: {detection.title}"
    number = detection.rule_id if _RULE_NUMBER.fullmatch(detection.rule_id) else "without a number"
    technique = (
        f"{detection.attack_type} ({detection.technique_id})"
        if detection.attack_type and detection.technique_id
        else "no known technique"
    )
    return f"source tool rule {number}: {technique}, severity {detection.severity.value}"


def evidence_event(event: Event, role: EventRole) -> EvidenceEvent:
    return EvidenceEvent(
        event_id=event.event_id,
        timestamp=event.timestamp,
        event_type=event.event_type,
        role=role,
        label_status=event.label.status,
        attack_type=event.attack_type,
        host=event.host,
        src_ip=str(event.src_ip) if event.src_ip is not None else None,
        dst_ip=str(event.dst_ip) if event.dst_ip is not None else None,
        user=event.user,
        summary=event.summary,
        source=event.provenance.record_ref,
        detected_by=[detection_name(d) for d in event.detections],
    )
