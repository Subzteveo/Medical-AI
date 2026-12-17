"""Response models for the read-only API endpoints that describe the app itself.

These are descriptions for people inspecting the tool. None of them carries or
creates evidence authority.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .schemas import AnswerStatus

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
