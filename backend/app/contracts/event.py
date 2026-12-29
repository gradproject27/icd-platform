"""Event: one normalized security event, built by C2 (FR-02, FR-04, FR-05, FR-40, FR-41)."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, IPvAnyAddress, StringConstraints, model_validator

from app.contracts.common import (
    Id,
    JsonScalar,
    LabelStatus,
    NonEmptyStr,
    UtcDatetime,
    _Contract,
)

Port = Annotated[int, Field(ge=0, le=65535)]
Summary = Annotated[str, StringConstraints(min_length=1, max_length=500)]


class EventLabel(_Contract):
    """The dataset label of an event (OD-21, FR-41). The system never generates labels."""

    status: LabelStatus = Field(
        description="flagged, unflagged or unlabelled. unlabelled exactly when raw_value is null."
    )
    raw_value: NonEmptyStr | None = Field(
        default=None,
        description="The label exactly as in the dataset; null only when the record had none.",
    )
    attack_type: NonEmptyStr | None = Field(
        default=None, description="The dataset's attack-type column, kept as an attribute."
    )
    origin: Literal["dataset"] = Field(
        default="dataset", description="Always dataset: labels come only from the data (FR-41)."
    )

    @model_validator(mode="after")
    def _unlabelled_iff_no_raw_value(self) -> Self:
        if (self.status == LabelStatus.UNLABELLED) != (self.raw_value is None):
            raise ValueError("status must be unlabelled exactly when raw_value is null")
        return self


class Severity(StrEnum):
    """How serious a detection is by itself, before the asset is known (contracts 1.6)."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


SEVERITY_ORDER = tuple(Severity)  # most serious first


class Detection(_Contract):
    """Why an event is suspicious: an ICD rule, or the source tool's own finding (contracts 1.6).

    It is never made from a dataset label, and a dataset label is never made from it."""

    rule_id: Id = Field(description="The ICD rule, or the source tool's rule number.")
    rule_version: NonEmptyStr = Field(description="Version of the rule or its rule set.")
    source: Literal["icd_rule", "source_tool"] = Field(description="Who decided.")
    title: NonEmptyStr = Field(description="What was detected, in plain words.")
    severity: Severity
    confidence: float = Field(
        ge=0, le=1, description="How far the rule is trusted, from its definition."
    )
    attack_type: NonEmptyStr | None = Field(
        default=None, description="MITRE ATT&CK technique name; null when none is certain."
    )
    technique_id: NonEmptyStr | None = Field(default=None, description="For example T1110.")


class Provenance(_Contract):
    """Where the event came from (FR-05)."""

    dataset_id: Id = Field(description="ID of the uploaded dataset.")
    source_file: NonEmptyStr = Field(description="Name of the source file.")
    record_ref: NonEmptyStr = Field(
        description="Row number, line number or original record ID in the source file."
    )
    source_format: NonEmptyStr = Field(description="Format of the source, for example csv.")


class Event(_Contract):
    """One normalized security event (FR-02, FR-04, FR-05, FR-40, FR-41, OD-21, TD-12)."""

    schema_version: Literal["1.0"] = Field(default="1.0", description="Contract version.")
    event_id: Id = Field(
        description="Unique and stable across re-ingestion of the same record. "
        "A record without one is rejected by C2 (FR-03)."
    )
    timestamp: UtcDatetime = Field(
        description="When the activity happened (event time), UTC. "
        "A record without one is rejected by C2 (FR-03)."
    )
    ingested_at: UtcDatetime = Field(description="When the record was parsed (TD-12), UTC.")
    event_type: NonEmptyStr = Field(
        description="Normalized type from C2's vocabulary; unknown when it cannot be mapped."
    )
    label: EventLabel = Field(description="Dataset label (OD-21).")
    host: NonEmptyStr | None = Field(
        default=None, description="Host the event was observed on or is about; null if absent."
    )
    src_ip: IPvAnyAddress | None = Field(default=None, description="Source IP; null if absent.")
    dst_ip: IPvAnyAddress | None = Field(
        default=None, description="Destination IP; null if absent."
    )
    src_port: Port | None = Field(default=None, description="Source port; null if absent.")
    dst_port: Port | None = Field(default=None, description="Destination port; null if absent.")
    protocol: NonEmptyStr | None = Field(default=None, description="Protocol; null if absent.")
    user: NonEmptyStr | None = Field(
        default=None, description="Account name as in the source; null if absent."
    )
    privileged_user: bool | None = Field(
        default=None,
        description="Whether the account is privileged; null when the data does not say (OD-04).",
    )
    summary: Summary = Field(description="Short human-readable description built by C2.")
    provenance: Provenance = Field(description="Source of the record (FR-05).")
    extra_fields: dict[str, JsonScalar] = Field(
        default_factory=dict,
        description="Source fields that were not mapped (FR-02). Never columns listed in CON-20.",
    )
    detections: list[Detection] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description="Rule and source-tool findings about this event (contracts 1.6); left out of "
        "the JSON when there are none.",
    )

    def without_raw_text(self) -> "Event":
        """For a reader who did not ask for, or may not see, log lines. extra_fields are the
        source's own values: the message, the command, the address of a request."""
        return self.model_copy(update={"extra_fields": {}})

    @property
    def suspicious(self) -> bool:
        """A detection found it, or its dataset labels it as an attack."""
        return bool(self.detections) or self.label.status == LabelStatus.FLAGGED

    @property
    def detection(self) -> Detection | None:
        """The most serious detection; ties go to the first rule ID."""
        return min(
            self.detections,
            key=lambda d: (SEVERITY_ORDER.index(d.severity), d.rule_id),
            default=None,
        )

    @property
    def attack_type(self) -> str | None:
        """The dataset's attack type, else that of the most serious detection that names one."""
        if self.label.attack_type is not None:
            return self.label.attack_type
        named = [d for d in self.detections if d.attack_type is not None]
        best = min(named, key=lambda d: (SEVERITY_ORDER.index(d.severity), d.rule_id), default=None)
        return best.attack_type if best else None
