"""Response models for the read-only API endpoints that describe the app itself.

These are descriptions for people inspecting the tool. None of them carries or
creates evidence authority.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .schemas import AnswerStatus, ConsequenceLevel

SourceStatus = Literal["live", "configured_fail_closed", "not_connected"]


class SourceDirectoryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_class: str
    display_name: str
    connector_name: str | None
    connector_version: str | None
    authority: str
    plane: Literal["EVIDENCE"]
    jurisdiction: str
    evidence_approved: bool
    phi_approved: bool
    configured: bool
    authority_mapped: bool
    # Computed, never asserted: "live" only when configured, approved and mapped.
    status: SourceStatus
    licence_class: str
    limitation: str


class PlannedSourceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    plane: Literal["EVIDENCE", "TERMINOLOGY"]
    note: str


class SourceDirectory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: datetime
    engine_version: str
    influence_policy_version: str
    authority_policy_digests: dict[str, str]
    entries: list[SourceDirectoryEntry]
    planned: list[PlannedSourceEntry]


class AnswerStateExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AnswerStatus
    headline: str
    explanation: str
    next_action: str
    supported: bool


class AnswerStateCatalogue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    entries: list[AnswerStateExplanation]


class TraceRecordView(BaseModel):
    """The non-content audit record that SQLiteTraceStore.save persists, field for field.

    It holds no question text, user facts, retrieval questions or source passages; a
    parity test keeps its keys equal to the stored payload's keys."""

    model_config = ConfigDict(extra="forbid")

    trace_id: str
    timestamp: str
    intent: list[str]
    user_mode: str
    patient_specific: bool
    jurisdiction: str
    jurisdiction_material: bool
    temporal_sensitivity: str
    consequence_level: ConsequenceLevel
    required_source_classes: list[str]
    required_second_pass: bool
    retrieval_query_digests: list[str]
    connectors_used: list[str]
    source_ids: list[str]
    evidence_ids: list[str]
    candidate_claim_ids: list[str]
    verification_results: dict[str, str]
    safety_flags: list[str]
    component_versions: dict[str, str]
    final_status: AnswerStatus
    authorization_decision_ids: list[str]
