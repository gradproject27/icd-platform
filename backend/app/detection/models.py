"""Alerts (migration 0015): what a rule or a source tool found, and the events behind it."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

Timestamp = DateTime(timezone=True)


class AlertRow(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('critical', 'high', 'medium', 'low', 'info')", name="alerts_severity"
        ),
        CheckConstraint("source IN ('icd_rule', 'source_tool')", name="alerts_source"),
        Index("alerts_newest", text("last_event_at DESC"), "alert_id"),
    )

    alert_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    upload_id: Mapped[str] = mapped_column(ForeignKey("uploads.upload_id"), index=True)
    # The incident that holds most of the alert's events; set once the upload is correlated.
    incident_id: Mapped[str | None] = mapped_column(
        ForeignKey("incidents.incident_id", ondelete="SET NULL"), index=True
    )
    rule_id: Mapped[str] = mapped_column(String(128))
    rule_version: Mapped[str] = mapped_column(String(64))
    rules_config_version: Mapped[str] = mapped_column(String(64))
    rules_sha256: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float)
    attack_type: Mapped[str | None] = mapped_column(Text)
    technique_id: Mapped[str | None] = mapped_column(String(16))
    entities: Mapped[dict[str, Any]] = mapped_column(JSONB)
    event_count: Mapped[int] = mapped_column(Integer)
    first_event_at: Mapped[datetime] = mapped_column(Timestamp)
    last_event_at: Mapped[datetime] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp)


class AlertEventRow(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        CheckConstraint("role IN ('match', 'before')", name="alert_events_role"),
        ForeignKeyConstraint(
            ["upload_id", "event_id"],
            ["events.upload_id", "events.event_id"],
            ondelete="CASCADE",
        ),
        Index("alert_events_by_event", "upload_id", "event_id"),
    )

    alert_id: Mapped[str] = mapped_column(
        ForeignKey("alerts.alert_id", ondelete="CASCADE"), primary_key=True
    )
    upload_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
