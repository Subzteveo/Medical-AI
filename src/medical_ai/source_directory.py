"""Build the source directory shown on the Sources tab (chunk C10).

A source's status is derived from three facts and nothing else: whether a connector
is configured for its class, whether that connector declares evidence approval for
the class, and whether the trusted authority resolver maps the class. A configured
source the resolver does not map is reported as connected but withheld, because the
influence gate denies everything it returns.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

from .api_models import PlannedSourceEntry, SourceDirectory, SourceDirectoryEntry, SourceStatus
from .authority_policy import compile_aggregation_policy, compile_authority_policy
from .connectors.base import EvidenceConnector
from .engine import EvidenceEngine
from .influence import InfluenceController

AUTHORITY_POLICY_FILES: tuple[str, ...] = (
    "evidence-authority-v0.2.yaml",
    "information-handling-v0.2.yaml",
    "data-plane-transitions-v0.2.yaml",
)
AGGREGATION_POLICY_FILE = "influence-aggregation-v0.2.yaml"


@dataclass(frozen=True)
class _SourceFacts:
    display_name: str
    authority: str
    jurisdiction: str
    licence_class: str
    limitation: str


_KNOWN_SOURCES: dict[str, _SourceFacts] = {
    "biomedical_literature": _SourceFacts(
        display_name="PubMed",
        authority="NLM/NCBI PubMed",
        jurisdiction="INTERNATIONAL",
        licence_class="public_metadata",
        limitation=(
            "Published research abstracts and citation records. Being listed in PubMed "
            "says nothing about a study's quality or whether it applies in Australia."
        ),
    ),
    "clinical_trial_registry": _SourceFacts(
        display_name="ClinicalTrials.gov",
        authority="ClinicalTrials.gov / U.S. National Library of Medicine",
        jurisdiction="INTERNATIONAL",
        licence_class="public_metadata",
        limitation=(
            "Registered study records. Registration does not show that a treatment works "
            "or that it is free of harm."
        ),
    ),
}

_PLANNED: tuple[PlannedSourceEntry, ...] = (
    PlannedSourceEntry(
        name="TGA Australian Register of Therapeutic Goods (ARTG)",
        plane="EVIDENCE",
        note="Not connected. This version cannot confirm whether a medicine is approved in Australia.",
    ),
    PlannedSourceEntry(
        name="PBS Schedule",
        plane="EVIDENCE",
        note="Not connected. This version cannot confirm whether a medicine is subsidised in Australia.",
    ),
    PlannedSourceEntry(
        name="SNOMED CT-AU and the Australian Medicines Terminology",
        plane="TERMINOLOGY",
        note="Not connected. Australian clinical and medicine terms are not used by this search.",
    ),
)


def _status(*, configured: bool, approved: bool, mapped: bool) -> SourceStatus:
    if configured and approved and mapped:
        return "live"
    return "configured_fail_closed" if configured else "not_connected"


def _entry(source_class: str, connector: EvidenceConnector | None, configured_key: str | None,
           mapped: frozenset[str]) -> SourceDirectoryEntry:
    facts = _KNOWN_SOURCES.get(source_class)
    configured = connector is not None
    # The engine rejects a connector registered under another class's key.
    approved = (
        connector is not None
        and connector.evidence_approved is True
        and configured_key == connector.source_class
    )
    authority_mapped = source_class in mapped
    return SourceDirectoryEntry(
        source_class=source_class,
        display_name=facts.display_name if facts else (connector.name if connector else source_class),
        connector_name=connector.name if connector else None,
        connector_version=connector.version if connector else None,
        authority=facts.authority if facts else "Not recorded",
        plane="EVIDENCE",
        jurisdiction=facts.jurisdiction if facts else "UNKNOWN",
        evidence_approved=bool(connector is not None and connector.evidence_approved is True),
        phi_approved=bool(connector is not None and connector.phi_approved is True),
        configured=configured,
        authority_mapped=authority_mapped,
        status=_status(configured=configured, approved=approved, mapped=authority_mapped),
        licence_class=facts.licence_class if facts else "unknown",
        limitation=facts.limitation if facts else "No description is recorded for this source.",
    )


def policy_digests() -> dict[str, str]:
    digests = {name: compile_authority_policy(name).policy_digest for name in AUTHORITY_POLICY_FILES}
    digests[AGGREGATION_POLICY_FILE] = compile_aggregation_policy(AGGREGATION_POLICY_FILE).policy_digest
    return digests


def build_source_directory(
    connectors: Mapping[str, EvidenceConnector],
    mapped: frozenset[str],
) -> SourceDirectory:
    by_class: dict[str, tuple[str, EvidenceConnector]] = {}
    for key, connector in connectors.items():
        by_class.setdefault(connector.source_class, (key, connector))
    classes = list(dict.fromkeys([*_KNOWN_SOURCES, *by_class]))
    entries: list[SourceDirectoryEntry] = []
    for source_class in classes:
        configured = by_class.get(source_class)
        entries.append(
            _entry(
                source_class,
                configured[1] if configured else None,
                configured[0] if configured else None,
                mapped,
            )
        )
    return SourceDirectory(
        generated_at=datetime.now(timezone.utc),
        engine_version=EvidenceEngine.version,
        influence_policy_version=InfluenceController.policy_version,
        authority_policy_digests=policy_digests(),
        entries=entries,
        planned=list(_PLANNED),
    )
