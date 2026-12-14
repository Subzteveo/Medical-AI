from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import uuid
from collections.abc import Mapping
from typing import Protocol

from .schemas import (
    AnswerStatus,
    AuthorizedClaimView,
    CitationMapping,
    ConsequenceLevel,
    DataPlane,
    DataPlaneTransition,
    EvidenceAnswer,
    ExecutionTrace,
    InfluenceDecision,
    InfluenceObjectType,
    InfluenceRequest,
    InfluenceSubject,
    InformationClass,
    Passage,
    PHIClassification,
    QueryPlan,
    SourceRecord,
    VerificationStatus,
)
from .planner import plan_query
from .source_policy import qualify_source
from .extractor import extract_evidence
from .claims import build_claims
from .verifier import verify_claims
from .renderer import render_answer
from .connectors.base import EvidenceConnector, require_evidence_approved
from .policy_loader import phi_routing_policy, evidence_influence_policy
from .influence import InfluenceController
from .authority_resolver import AuthorityResolver, UNRESOLVED
from .provenance import validate_retrieved_records
from .assessment_holds import explicit_evidence_hold

_TRACE_HMAC_KEY = (
    os.getenv("MEDICAL_AI_TRACE_HMAC_KEY", "").encode("utf-8")
    or secrets.token_bytes(32)
)


def _digest_query(text: str) -> str:
    return "hmac-sha256:" + hmac.new(_TRACE_HMAC_KEY, text.encode("utf-8"), hashlib.sha256).hexdigest()


def _merge_retrieved(
    retrieved: list[tuple[list[SourceRecord], list[Passage]]]
) -> tuple[list[SourceRecord], list[Passage]]:
    """Interleave per-request results, reject ambiguous provenance, and keep each record once."""
    snapshots: dict[str, tuple[dict[str, object], dict[str, Passage]]] = {}
    passage_index: dict[str, Passage] = {}
    for part_sources, part_passages in retrieved:
        for passage in part_passages:
            previous_passage = passage_index.get(passage.passage_id)
            if previous_passage is not None and previous_passage != passage:
                raise ValueError("Conflicting passage snapshots")
            passage_index[passage.passage_id] = passage
        for source in part_sources:
            snapshot = source.model_dump(exclude={
                "retrieved_at": True,
                "version_record": {"retrieved_at"},
                "freshness": {"assessed_at"},
            })
            source_passages = {p.passage_id: p for p in part_passages if p.source_id == source.source_id}
            previous = snapshots.get(source.source_id)
            if previous is not None and previous != (snapshot, source_passages):
                raise ValueError("Conflicting source snapshots")
            snapshots[source.source_id] = (snapshot, source_passages)
    sources: list[SourceRecord] = []
    seen: set[str] = set()
    for rank in range(max((len(part_sources) for part_sources, _ in retrieved), default=0)):
        for part_sources, _ in retrieved:
            if rank < len(part_sources) and part_sources[rank].source_id not in seen:
                seen.add(part_sources[rank].source_id)
                sources.append(part_sources[rank])
    return sources, list(passage_index.values())


class TraceStore(Protocol):
    def save(self, trace: ExecutionTrace) -> None:
        raise NotImplementedError


class EvidenceEngine:
    version = "0.2.0-influence-control-core"

    def __init__(
        self,
        connectors: Mapping[str, EvidenceConnector] | EvidenceConnector,
        trace_store: TraceStore | None = None,
        influence_controller: InfluenceController | None = None,
        authority_resolver: AuthorityResolver | None = None,
    ) -> None:
        # Load and enforce packaged runtime policies rather than treating YAML as documentation only.
        phi_policy = phi_routing_policy()
        evidence_policy = evidence_influence_policy()
        if evidence_policy.get("alpha2", {}).get("generative_medical_claims") is not False:
            raise RuntimeError("This extractive runtime requires generative_medical_claims=false")
        if phi_policy.get("rule") is None:
            raise RuntimeError("PHI routing policy is missing its governing rule")
        if isinstance(connectors, Mapping):
            self.connectors: dict[str, EvidenceConnector] = {
                source_class: require_evidence_approved(connector, source_class)
                for source_class, connector in connectors.items()
            }
        else:
            source_class = connectors.source_class
            self.connectors = {
                source_class: require_evidence_approved(connectors, source_class)
            }
        self.trace_store: TraceStore | None = trace_store
        self.influence_controller: InfluenceController = (
            influence_controller or InfluenceController()
        )
        # Trusted, independent authority resolver. When absent the engine resolves
        # no authority and every claim fails closed at the influence gate: a verifier
        # PASS and connector admission are never, by themselves, medical influence.
        self.authority_resolver: AuthorityResolver | None = authority_resolver

    async def answer(self, question: str, *, user_mode: str = "clinician", jurisdiction: str = "AU", limit: int = 5) -> EvidenceAnswer:
        plan = plan_query(question, user_mode=user_mode, jurisdiction=jurisdiction)
        digest = _digest_query(question)

        if plan.patient_specific:
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.OUTSIDE_VALIDATED_CAPABILITY,
                message=(
                    "### Evidence-bound answer\n\n"
                    "This request appears to contain patient-specific or identifying health information. "
                    "This build does not send that text to public evidence connectors. Reframe it as a de-identified general evidence question."
                ),
                safety_flags=[*plan.safety_flags, "PHI_ROUTE_BLOCKED"],
            )

        if "regulator" in plan.required_source_classes:
            jurisdiction_label = {
                "AU": "Australian",
                "US": "United States",
                "UK": "United Kingdom",
                "EU": "European Union",
            }.get(plan.jurisdiction.upper(), plan.jurisdiction)
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.NO_AUTHORITATIVE_SOURCE,
                message=(
                    "### Evidence-bound answer\n\n"
                    f"This question requires an authoritative {jurisdiction_label} regulatory source. "
                    "This build will not substitute PubMed or ClinicalTrials.gov for the required regulator."
                ),
            )

        source_class = plan.required_source_classes[0]
        connector = self.connectors.get(source_class)
        if connector is None:
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.NO_AUTHORITATIVE_SOURCE,
                message=f"### Evidence-bound answer\n\nNo approved {source_class} connector is configured for this workflow.",
            )
        try:
            connector = require_evidence_approved(connector, source_class)
        except ValueError as exc:
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.NO_AUTHORITATIVE_SOURCE,
                message=(
                    "### Evidence-bound answer\n\n"
                    f"No evidence-approved {source_class} connector is configured for this workflow."
                ),
                safety_flags=[*plan.safety_flags, f"EVIDENCE_APPROVAL_BLOCKED:{type(exc).__name__}"],
            )
        if not getattr(connector, "phi_approved", False) and plan.patient_specific:
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.OUTSIDE_VALIDATED_CAPABILITY,
                message="### Evidence-bound answer\n\nThe selected connector is not approved for patient-specific information.",
                safety_flags=[*plan.safety_flags, "PHI_ROUTE_BLOCKED"],
            )

        # One bounded, sequential request per planned retrieval question. The
        # planner has already applied the privacy and consequence gates to each.
        retrieval_questions = plan.retrieval_questions or [question]
        digests = [digest]
        retrieved: list[tuple[list[SourceRecord], list[Passage]]] = []
        try:
            for part in retrieval_questions:
                if retrieval_questions != [question]:
                    digests.append(_digest_query(part))
                retrieved.append(await connector.search_and_fetch(part, limit=limit))
        except Exception as exc:
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.SOURCE_UNAVAILABLE,
                message=(
                    "### Evidence-bound answer\n\nThe required authoritative source is currently unavailable, so the system is not producing a medical evidence answer from memory or fallback generation."
                ),
                connectors_used=[connector.name],
                safety_flags=[*plan.safety_flags, f"CONNECTOR_ERROR:{type(exc).__name__}"],
                retrieval_query_digests=digests,
            )

        try:
            # Each response is checked on its own so merging cannot hide a
            # duplicate or orphaned record returned by a single request.
            for part_sources, part_passages in retrieved:
                validate_retrieved_records(part_sources, part_passages)
            sources, passages = _merge_retrieved(retrieved)
            validate_retrieved_records(sources, passages)
        except ValueError:
            return self._terminal(
                plan=plan, digest=digest, status=AnswerStatus.PROVENANCE_INCOMPLETE,
                message="Source and passage provenance could not be resolved unambiguously. No claim is shown.",
                connectors_used=[connector.name],
                safety_flags=[*plan.safety_flags, "RETRIEVAL_PROVENANCE_REJECTED"],
                retrieval_query_digests=digests,
            )

        if not sources:
            return self._terminal(
                plan=plan,
                digest=digest,
                status=AnswerStatus.EVIDENCE_INSUFFICIENT,
                message=(
                    "### Evidence-bound answer\n\nThe configured authoritative source returned no matching records for the retrieval query. "
                    "That does not mean that no authoritative evidence exists."
                ),
                connectors_used=[connector.name],
                safety_flags=[*plan.safety_flags, "RETRIEVAL_NO_RESULTS"],
                retrieval_query_digests=digests,
            )

        admitted = [s for s in sources if qualify_source(s, plan).admitted]
        admitted_ids = {s.source_id for s in admitted}
        admitted_passages = [p for p in passages if p.source_id in admitted_ids]

        # An explicit hazard may DENY output, never confer evidentiary authority.
        # These bounded textual checks do not establish that other evidence is
        # conflict-free or that a population is clinically applicable.
        hazard = explicit_evidence_hold(question, admitted, admitted_passages)
        if hazard is not None:
            reason = (
                "The retrieved literature contains directly conflicting outcome statements."
                if hazard == AnswerStatus.EVIDENCE_CONFLICTING
                else "The retrieved literature explicitly excludes the requested age population."
            )
            return self._terminal(
                plan=plan, digest=digest, status=hazard,
                message=(
                    "### Evidence-bound answer\n\n" + reason +
                    " No medical claim is displayed because applicability or conflict handling has not passed review."
                ),
                connectors_used=[connector.name],
                safety_flags=[*plan.safety_flags, hazard.value],
                retrieval_query_digests=digests,
            )

        # The caller's display limit must not hide a whole-answer hold.
        # Check the bounded union of returned evidence before limiting output.
        if len(sources) > limit:
            # At most one unit per non-empty text character: this bound leaves
            # the frozen extractor unchanged and prevents its usual top-10
            # candidate limit from hiding a whole-answer hold.
            safety_units = extract_evidence(
                question, admitted, admitted_passages,
                max_units=1 + sum(len(p.text) for p in admitted_passages),
            )
            if any(c.consequence_level == ConsequenceLevel.HIGH for c in build_claims(safety_units, plan)):
                return self._terminal(
                    plan=plan,
                    digest=digest,
                    status=AnswerStatus.HIGH_CONSEQUENCE_VERIFICATION_FAILED,
                    message="The retrieved evidence requires high-consequence verification. No medical claim is displayed.",
                    connectors_used=[connector.name],
                    safety_flags=plan.safety_flags,
                    retrieval_query_digests=digests,
                )
            sources = sources[:limit]
            retained_ids = {s.source_id for s in sources}
            admitted = [s for s in admitted if s.source_id in retained_ids]
            admitted_passages = [p for p in admitted_passages if p.source_id in retained_ids]

        units = extract_evidence(question, admitted, admitted_passages)
        claims = build_claims(units, plan)
        verified = verify_claims(claims, units, admitted_passages, high_consequence_supported=False)

        influence_decisions: list[InfluenceDecision] = []
        authorized_views: list[AuthorizedClaimView] = []
        for claim in verified:
            if claim.verification_status != VerificationStatus.PASS:
                continue
            claim_sources = [source for source in admitted if source.source_id in claim.source_ids]
            public_non_phi = bool(claim_sources) and all(
                isinstance(source.phi_classification, PHIClassification)
                and source.phi_classification.object_id == source.source_id
                and source.phi_classification.information_class == InformationClass.PUBLIC
                and source.phi_classification.contains_phi is False
                for source in claim_sources
            )
            # A2: authority is resolved independently by the trusted resolver over the
            # versioned, digest-verified A1 policies, from the claim's actual scope. The
            # engine no longer self-declares APPROVED/validation_passed. Without a
            # resolver, nothing is authorised and the gate fails closed.
            resolution = (
                self.authority_resolver.resolve_claim_authority(
                    claim,
                    source_class=source_class,
                    public_non_phi=public_non_phi,
                    source_records=claim_sources,
                    trace_ref=digest,
                )
                if self.authority_resolver is not None
                else UNRESOLVED
            )
            # Record the resolver's computed freshness on the claim (from the sources'
            # explicit assessments); CURRENT only when every source was assessed CURRENT.
            claim.freshness_status = resolution.freshness_status
            subject = InfluenceSubject(
                object_id=claim.claim_id,
                object_type=InfluenceObjectType.CLAIM_RECORD,
                data_plane=DataPlane.EVIDENCE,
                evidence_authority=resolution.evidence_authority,
                information_handling_authority=resolution.information_handling_authority,
                provenance_complete=bool(claim_sources) and all(
                    source.provenance_complete for source in claim_sources
                ),
                validation_passed=resolution.validation_passed,
                safety_passed=claim.consequence_level != ConsequenceLevel.HIGH,
                # Every answer creates an ExecutionTrace with component versions and gate outcomes.
                monitoring_enabled=True,
                version=self.version,
            )
            decision = self.influence_controller.authorize(InfluenceRequest(
                subject=subject,
                proposition_id=f"user-output:{claim.claim_id}",
                transition=DataPlaneTransition(
                    source_plane=DataPlane.EVIDENCE,
                    target_plane=DataPlane.EVIDENCE,
                    information_class=resolution.information_class,
                ),
            ), claim=claim)
            influence_decisions.append(decision)
            if decision.allowed:
                authorized_views.append(
                    self.influence_controller.build_authorized_claim_view(claim, decision)
                )

        authorized_claims = [view.claim for view in authorized_views]

        if any(c.consequence_level == ConsequenceLevel.HIGH for c in verified):
            status = AnswerStatus.HIGH_CONSEQUENCE_VERIFICATION_FAILED
        elif authorized_claims:
            status = AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS
        elif influence_decisions and any(not decision.allowed for decision in influence_decisions):
            status = AnswerStatus.INFLUENCE_DENIED
        elif not admitted:
            if any(s.superseded for s in sources):
                status = AnswerStatus.SOURCE_OUTDATED
            elif any(not s.provenance_complete for s in sources):
                status = AnswerStatus.PROVENANCE_INCOMPLETE
            else:
                status = AnswerStatus.NO_AUTHORITATIVE_SOURCE
        else:
            status = AnswerStatus.EVIDENCE_INSUFFICIENT

        if status not in {AnswerStatus.ANSWER_SUPPORTED, AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS}:
            authorized_views = []
            authorized_claims = []

        authorized_evidence_ids = {
            evidence_id
            for claim in authorized_claims
            for evidence_id in claim.evidence_ids
        }
        visible_units = [unit for unit in units if unit.evidence_id in authorized_evidence_ids]
        visible_passage_ids = {
            passage_id
            for unit in visible_units
            for passage_id in unit.passage_ids
        }
        visible_passages = [
            passage for passage in admitted_passages
            if passage.passage_id in visible_passage_ids
        ]
        authorized_source_ids = {
            source_id for claim in authorized_claims for source_id in claim.source_ids
        }
        visible_sources = [
            source for source in admitted if source.source_id in authorized_source_ids
        ]
        unit_by_id = {unit.evidence_id: unit for unit in visible_units}
        citation_mappings: list[CitationMapping] = []
        for claim in authorized_claims:
            for evidence_id in claim.evidence_ids:
                unit = unit_by_id.get(evidence_id)
                if unit is None:
                    continue
                citation_mappings.append(CitationMapping(
                    mapping_id=f"{claim.claim_id}:{evidence_id}",
                    claim_id=claim.claim_id,
                    evidence_id=evidence_id,
                    source_id=unit.source_id,
                    passage_ids=list(unit.passage_ids),
                    entailment_status=claim.entailment_status,
                    verified=claim.verification_status == VerificationStatus.PASS,
                ))

        trace = ExecutionTrace(
            trace_id=str(uuid.uuid4()),
            query_plan=plan,
            retrieval_query_digests=digests,
            connectors_used=[connector.name],
            source_ids=[s.source_id for s in admitted],
            evidence_ids=[e.evidence_id for e in units],
            candidate_claim_ids=[c.claim_id for c in verified],
            verification_results={c.claim_id: c.verification_status.value for c in verified},
            safety_flags=plan.safety_flags,
            component_versions=self._versions(connector),
            final_status=status,
            authorization_decision_ids=[decision.decision_id for decision in influence_decisions],
        )
        try:
            answer = EvidenceAnswer(
                status=status,
                answer_markdown=render_answer(
                    authorized_views, visible_sources,
                    trial_discovery="TRIAL_QUERY" in plan.intent,
                    influence_controller=self.influence_controller,
                    evidence_objects=visible_units, passages=visible_passages,
                    citation_mappings=citation_mappings,
                ),
                claims=authorized_claims, sources=visible_sources,
                evidence_objects=visible_units, citation_mappings=citation_mappings,
                passages=visible_passages, trace=trace,
                influence_decisions=[decision.model_copy(deep=True) for decision in influence_decisions],
            )
        except ValueError:
            return self._withhold_output(trace, AnswerStatus.PROVENANCE_INCOMPLETE, "OUTPUT_PROVENANCE_REJECTED")
        self._persist(trace)
        return answer

    def inspect_output_for_handoff(self, answer: EvidenceAnswer) -> EvidenceAnswer | None:
        """Read-only, point-of-use snapshot inspection for external evaluation.

        Only the issuing influence controller may validate its live decisions.
        Unlike revalidate_output's fail-closed API path, an invalid snapshot does
        not create a replacement trace, persist audit records or render output.
        """
        try:
            checked = EvidenceAnswer.model_validate(answer.model_dump(mode="python"))
            stored = {decision.decision_id: decision for decision in self.influence_controller.decisions}
            views: list[AuthorizedClaimView] = []
            for claim in checked.claims:
                decision = next(
                    d for d in checked.influence_decisions
                    if d.object_id == claim.claim_id and d.allowed
                )
                current = stored.get(decision.decision_id)
                if current is None or current.model_dump() != decision.model_dump():
                    return None
                views.append(self.influence_controller.build_authorized_claim_view(claim, decision))
            if checked.status in {AnswerStatus.ANSWER_SUPPORTED, AnswerStatus.ANSWER_SUPPORTED_WITH_QUALIFICATIONS}:
                rendered = render_answer(
                    views, checked.sources,
                    trial_discovery="TRIAL_QUERY" in checked.trace.query_plan.intent,
                    influence_controller=self.influence_controller,
                    evidence_objects=checked.evidence_objects, passages=checked.passages,
                    citation_mappings=checked.citation_mappings,
                )
                if rendered != checked.answer_markdown:
                    return None
        except (ValueError, StopIteration, KeyError, TypeError):
            return None
        return checked

    def revalidate_output(self, answer: EvidenceAnswer) -> EvidenceAnswer:
        """Recheck a detached response snapshot and current capabilities at the API boundary.

        A serialized ALLOW field cannot grant authority. Only the issuing controller
        can reconstruct a current view, and Markdown is regenerated from that view.
        """
        try:
            checked = EvidenceAnswer.model_validate(answer.model_dump(mode="python"))
        except ValueError:
            return self._withhold_output(answer.trace, AnswerStatus.PROVENANCE_INCOMPLETE, "OUTPUT_PROVENANCE_REJECTED")
        views: list[AuthorizedClaimView] = []
        stored = {decision.decision_id: decision for decision in self.influence_controller.decisions}
        try:
            for claim in checked.claims:
                decision = next(d for d in checked.influence_decisions if d.object_id == claim.claim_id and d.allowed)
                current = stored.get(decision.decision_id)
                if current is None or current.model_dump() != decision.model_dump():
                    raise ValueError("Response decision is not the registered controller decision")
                views.append(self.influence_controller.build_authorized_claim_view(claim, decision))
            checked.answer_markdown = render_answer(
                views, checked.sources,
                trial_discovery="TRIAL_QUERY" in checked.trace.query_plan.intent,
                influence_controller=self.influence_controller,
                evidence_objects=checked.evidence_objects, passages=checked.passages,
                citation_mappings=checked.citation_mappings,
            )
        except ValueError:
            return self._withhold_output(checked.trace, AnswerStatus.INFLUENCE_DENIED, "OUTPUT_AUTHORIZATION_REJECTED")
        return checked

    def _withhold_output(self, trace: ExecutionTrace, status: AnswerStatus, flag: str) -> EvidenceAnswer:
        # Record an integrity hold, not a fabricated source revocation or medical verdict.
        return self._terminal(
            plan=trace.query_plan,
            digest=trace.retrieval_query_digests[0] if trace.retrieval_query_digests else "unavailable",
            status=status,
            message="Output withheld because its provenance or current authorization could not be verified.",
            connectors_used=trace.connectors_used,
            safety_flags=[*trace.safety_flags, flag],
            retrieval_query_digests=trace.retrieval_query_digests,
        )

    def _terminal(
        self,
        *,
        plan: QueryPlan,
        digest: str,
        status: AnswerStatus,
        message: str,
        connectors_used: list[str] | None = None,
        safety_flags: list[str] | None = None,
        retrieval_query_digests: list[str] | None = None,
    ) -> EvidenceAnswer:
        trace = ExecutionTrace(
            trace_id=str(uuid.uuid4()),
            query_plan=plan,
            retrieval_query_digests=retrieval_query_digests if retrieval_query_digests is not None else [digest],
            connectors_used=connectors_used or [],
            source_ids=[], evidence_ids=[], candidate_claim_ids=[], verification_results={},
            safety_flags=safety_flags if safety_flags is not None else plan.safety_flags,
            component_versions=self._versions(None), final_status=status,
        )
        self._persist(trace)
        return EvidenceAnswer(status=status, answer_markdown=message, claims=[], sources=[], passages=[], trace=trace)

    def _persist(self, trace: ExecutionTrace) -> None:
        if self.trace_store is not None:
            self.trace_store.save(trace)

    def _versions(self, connector: EvidenceConnector | None) -> dict[str, str]:
        return {
            "engine": self.version,
            "connector": connector.version if connector is not None else "none",
            "planner": "alpha2.2-bounded-multi-part-retrieval",
            "extractor": "alpha2.1-extractive-safety-filtered",
            "claim_builder": "alpha2.1-claim-consequence",
            "verifier": "alpha2.1-exact-passage-high-consequence",
            "assessment_holds": "alpha3-explicit-text-negative-gates-v0.1",
            "influence_controller": self.influence_controller.policy_version,
            "renderer": "alpha2.1",
        }
