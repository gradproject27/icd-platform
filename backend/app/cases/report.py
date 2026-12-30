"""The incident report: everything ICD knows about one incident, in one JSON file.

The file is made from the stored records only; no model writes any of it, except the part that is
the stored AI report and says so. What is missing is null with a reason, never left out silently.
"""

import hashlib
import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.analysis.store import latest_report, load_confidence_basis
from app.audit.models import AuditChainRow
from app.auth.service import Identity
from app.cases.models import IncidentCaseRow
from app.cases.store import notes_of
from app.contracts import EventRole
from app.evidence.store import load_incident_events, load_masking_map, unmask_report
from app.incidents.models import IncidentEventRow, IncidentRow
from app.incidents.store import load_assessments
from app.models import UploadRow
from app.response.engine import ResponseEngine, record_of
from app.response.models import AuditRow

FORMAT = "icd-incident-report-1"
MAX_EVENTS = 500
LIMITS = [
    "Every response action in this report is simulated. No real system was changed.",
    "The confidence of a detection is the judgement of the rule's author, not a measured rate.",
    "The AI analysis is a draft for a person. It does not set the risk score or decide a response.",
]


def digest_of(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    return str(value)


def _source(upload: UploadRow) -> dict:
    return {
        "upload_id": upload.upload_id,
        "dataset_id": upload.dataset_id,
        "file": upload.filename,
        "sha256": upload.sha256,
        "received_at": upload.received_at,
    }


def build_report(
    engine: Engine, incident_id: str, response: ResponseEngine, now: datetime, who: Identity
) -> str:
    """The text of the file: sorted keys, so the same content always gives the same bytes."""
    from app.api.alerts import alerts_of_incident
    from app.soc.aftermath import grc_record, review_of

    incident, events = load_incident_events(engine, incident_id)
    roles = {link.event_id: link.role for link in incident.events}
    flagged = sorted(
        (e for e in events if roles[e.event_id] == EventRole.FLAGGED),
        key=lambda e: (e.timestamp, e.event_id),
    )
    status = response.status_of(incident_id) or incident.status
    report = latest_report(engine, incident_id)
    if report is not None:
        report = unmask_report(
            report, load_masking_map(engine, report.evidence_package_id, incident_id)
        )
    with Session(engine) as session:
        incident_row = session.get_one(IncidentRow, incident_id)
        behind = select(IncidentEventRow.upload_id).where(
            IncidentEventRow.incident_id == incident_id
        )
        uploads = session.scalars(
            select(UploadRow)
            .where(UploadRow.upload_id.in_(behind))
            .order_by(UploadRow.received_at, UploadRow.upload_id)
        ).all()
        first = session.get_one(UploadRow, incident_row.upload_id)
        alerts = alerts_of_incident(session, incident_id)
        case = session.get(IncidentCaseRow, incident_id)
        grc = grc_record(session, incident_id, now).model_dump(mode="json")
        review = review_of(session, incident_id, now).model_dump(mode="json")
        audit = session.execute(
            select(AuditRow, AuditChainRow.position, AuditChainRow.record_hash)
            .outerjoin(AuditChainRow, AuditChainRow.seq == AuditRow.seq)
            .where(AuditRow.incident_id == incident_id)
            .order_by(AuditRow.seq)
        ).all()
    document = {
        "format": FORMAT,
        "generated_at": now,
        "generated_by": who.user,
        "limits": LIMITS,
        "incident": {
            **incident.model_dump(mode="json", exclude={"events"}),
            "status": status.value,
            "flagged_events": len(flagged),
            "context_events": len(events) - len(flagged),
        },
        # `source` is the upload that started the incident; `sources` are all that gave it events.
        "source": _source(first),
        "sources": [_source(upload) for upload in uploads],
        "continues": {
            "incident_id": incident_row.continues_incident_id,
            "reason": incident_row.continues_reason,
        }
        if incident_row.continues_incident_id
        else None,
        "alerts": [a.model_dump(mode="json") for a in alerts],
        # The fields that a GRC tool reads, with mttd_sec, mttc_sec and mttr_sec (M01-05, M07-04).
        "grc": grc,
        "review": review,
        "alerts_missing_reason": None
        if alerts
        else "The incident comes from the labels of a test dataset, not from detection.",
        "events": [e.model_dump(mode="json") for e in flagged[:MAX_EVENTS]],
        "risk_history": load_assessments(engine, incident_id),
        "analysis": report.model_dump(mode="json") if report else None,
        "analysis_missing_reason": None
        if report
        else f"No valid AI report is stored (analysis status: {incident.analysis_status.value}).",
        "analysis_confidence_basis": load_confidence_basis(engine, incident_id),
        "response_actions": [a.model_dump(mode="json") for a in response.actions_of(incident_id)],
        "simulated_blocks": [asdict(c) for c in response.containments_of(incident_id)],
        "case": {
            "assignee": case.assignee if case else None,
            "verdict": case.verdict if case else None,
            "verdict_reason": case.verdict_reason if case else None,
            "verdict_by": case.verdict_by if case else None,
            "verdict_at": case.verdict_at if case else None,
            "notes": [
                {
                    "author": n.author,
                    "author_role": n.author_role,
                    "created_at": n.created_at,
                    "body": n.body,
                }
                for n in notes_of(engine, incident_id)
            ],
        },
        "audit": [
            {**record_of(row), "chain_position": position, "record_hash": chained}
            for row, position, chained in audit
        ],
    }
    return json.dumps(document, sort_keys=True, ensure_ascii=False, indent=1, default=_plain) + "\n"
