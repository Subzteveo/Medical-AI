# Release Readiness — remediation candidate

## Decision

- Internal engineering development: **GO**
- Public/external medical release: **NO-GO**
- Commercial/public sale: **not authorised; pricing and public-access plan deferred**
- Deployment/distribution: **not authorised / not performed**

## Why the canonical alpha2 evidence was reopened

The 25 September 2026 ultrareview reproduced critical failures in high-consequence gating, claim-level gating, retraction handling, registry-efficacy handling and patient/identifier detection. The original alpha2 `22/22` suite therefore did not establish the safety claims it was being used to support.

A remediation regression suite has since been added and passes in the current working environment, but this does not itself establish release safety.

## Still blocking later release

- live network validation of the exact remediation candidate;
- clinically reviewed retrieval benchmark and ≥98% authoritative-source recall@k target;
- release-scale citation-entailment benchmark;
- broad medical safety suite and zero observed critical-failure evidence;
- high-consequence authoritative source path + genuinely independent second verifier;
- TGA/PBS and Australian terminology integrations where applicable;
- product-specific TGA/intended-purpose assessment before public/commercial distribution;
- robust PHI intake/routing + privacy operational validation;
- deployment-bound verification of the invitation access configuration, secret custody, TLS/origin exposure and account lifecycle; application-level access control is implemented in engineering candidate `523ab64fd180ab7550c8565dae1cb366c506f159` but is not deployed or release-approved;
- real browser/accessibility verification;
- production monitoring/rollback exercises;
- verified GitHub/revision provenance and fresh-environment install evidence.

## Issue #5: release assessment and decision record

**Record date:** 6 October 2026, Australia/Darwin
**Status:** assessment and approval incomplete; public/commercial release **NO-GO**
**Related issue:** [Issue #5](https://github.com/Subzteveo/Medical-AI/issues/5)

This section records decisions, unresolved conditions and the evidence needed to resolve them.
It does not perform a legal assessment, appoint an adviser, grant release approval or
change the intended purpose. Merging this documentation does not authorize release.
The decision above remains in force until the assessment and approval are complete.

### Existing evidence and document owners

| Record | What it owns | Limit |
| --- | --- | --- |
| [Intended use](INTENDED_USE.md) | Developer-stated purpose, users and excluded uses | Not an approved assessment of a specific release |
| [Product north star](../project_docs/NORTH_STAR.md) | Long-term direction and user modes | Future ambition does not expand current scope |
| [README](../README.md) | Project identity and engineering/release boundary | Passing engineering checks is not release approval |
| [Project status](../project_docs/STATUS.md) | Development checkpoint and remaining evidence gaps | Checkpoint is not a release assessment |
| [Known limitations](KNOWN_LIMITATIONS.md) | Bounded capability and verification limitations | Historical candidate statements need release-revision reconciliation |
| [Privacy architecture](PRIVACY_ARCHITECTURE.md) | Engineering privacy design | Not a user-facing privacy notice or proof of operational compliance |
| [UI source](../src/medical_ai/static/index.html) | Current user-facing wording and available controls | Static inspection does not verify deployed behavior |
| [Release notes](../RELEASE_NOTES.md) | Historical remediation candidate changes | Not current release authorization |
| [Validation plan](VALIDATION_PLAN.md) | Planned validation | Planned checks are not executed evidence |

`INTENDED_USE.md` retains ownership of the purpose statement. This release-readiness
record owns the assessment references, unresolved conditions and final disposition.
Do not create a second competing intended-purpose statement here.

### Operating boundary decisions — 6 October 2026

Steven Lees has supplied: individual operator **Steven Lees**, proposed **Australian
hosting**, and **invited adults in Australia**, for general education/research with
no patient-identifying data or patient-specific care. The five audience groups,
invitation-only access and 1 November target remain as recorded. These decisions
are planning scope, not release approval or evidence of configured hosting.

The [operating boundary and professional review brief](PILOT_OPERATING_BOUNDARY_AND_REVIEW_BRIEF.md)
records those answers, binds the updated source candidate to `a12567dedb5fa70c11ff757f7ff7bd0a74aa059b`,
identifies operational gaps and prepares a quote enquiry for qualified Australian
review. Provider selection, overseas data-flow review, appointment, fees, professional
findings and release disposition remain unresolved. No outreach or paid engagement
has been performed by this documentation change.

### Missing decisions

The audience, access model and target date supplied by Steven Lees on 6 October
2026 are recorded in the [frozen candidate assessment](PILOT_CANDIDATE_ASSESSMENT.md).
That assessment binds source revision, capability mapping and preliminary regulatory
findings; it is not final professional sign-off. Every remaining unresolved field
below remains **UNRESOLVED**. Proposed action owners are
coordination suggestions, not evidence that someone has accepted the task.

| Decision | Current evidence/state | Evidence required before disposition | Proposed action owner |
| --- | --- | --- | --- |
| Assessed release identity | Historical assessment at `197134ba22510f902c033f55d39ed33c5af22857`; updated review brief binds `a12567dedb5fa70c11ff757f7ff7bd0a74aa059b`; final artifact/configuration and approval absent | Exact commit, package identity/hash where applicable, assessed feature list and evidence links | Maintainer prepares; Steven Lees confirms scope |
| Purpose versus actual capabilities | Developer statement mapped to frozen source candidate in linked assessment; operational/clinical validation incomplete | Link each intended function and excluded use to actual UI/API behavior and limitations at the assessed revision | Maintainer prepares; Steven Lees reviews |
| Audience and distribution | Five audience groups; invitation-only adults in Australia, general education/research, no patient-identifying data or patient-specific care; operator Steven Lees; terms/duration/cap and implementation evidence unresolved | Explicit users, patient/public-access inclusion or exclusion, access controls, geography, distribution channel and pricing/public-access decision | Steven Lees |
| Assessment date boundary | Target pilot date 1 November 2026; preliminary assessment 6 October 2026; pre-supply refresh and approval required | Planned release date/window, assessment date and rules effective on that date; refresh trigger if date or scope changes | Steven Lees supplies dates; assessor reviews |
| Australian regulatory position | Fresh primary-source preliminary assessment linked above; final qualified product-specific determination unresolved | Dated product-specific assessment, primary-source links/access dates, reasoning, reviewer identity/role and unresolved conditions | Steven Lees arranges appropriately qualified review |
| November amendment applicability | Authorised instrument commencement, amended criteria and earlier-build application inspected in linked assessment; product exemption not established | Verify the cited instrument/current guidance and explain applicability to the assessed purpose and release date; record pre/post-commencement treatment if relevant | Assessor, once appointed |
| Advice required | Product-specific advice recommended; engagement and questions unresolved | Advice questions, appointed adviser/reviewer, evidence location, outcomes and conditions; keep confidential advice out of public repository text | Steven Lees |
| Claims and notice alignment | Core documents broadly agree; UI contains historical “Alpha2” wording; no completed surface comparison established | Compare UI, README, intended use, release notes, privacy notice and proposed marketing against the determined boundary; link fixes or explicitly mark absent surfaces | Maintainer prepares; Steven Lees approves wording |
| Final disposition | Public/commercial release NO-GO; no release approval recorded | Dated Steven Lees approval or continued NO-GO, exact assessed revision, permitted audience/distribution, evidence references and all remaining conditions | Steven Lees |

The legal statements in the existing intended-use document remain historical
repository material. Fresh primary-source findings and their limits are recorded
in the linked candidate assessment; neither record establishes an exemption or
final regulatory classification.


### Engineering delta: application-level invitation gate

Engineering candidate `523ab64fd180ab7550c8565dae1cb366c506f159` implements the server-side access boundary that
was absent from the frozen Issue #5 candidate. The implementation is revision-bound
to that code candidate and is not retroactive evidence for the earlier assessed SHA.

Implemented/inspected in that candidate:

- deny-by-default protected evidence API when pilot access configuration is missing;
- explicit participant allowlist with stable participant ID, credential ID, token
  digest, expiry and revocation state;
- HMAC-signed HTTP-only browser sessions with bounded lifetime and secure-cookie
  default;
- per-request expiry/revocation re-evaluation, so an existing session is invalidated
  when its participant becomes inactive;
- direct evidence API and API-documentation protection independent of the browser UI;
- request models reject extra fields so a client cannot inject or override participant
  identity through the evidence-query body;
- `student`, `clinician` and `researcher` remain presentation modes, not verified
  professional identities; and
- raw invite tokens are not passed into the evidence engine or SQLite execution trace.

Still unresolved before any external pilot: deploy the exact candidate behind TLS;
supply runtime secrets/allowlist through an approved secret-management path; verify
direct-origin exposure and all configured routes in the deployed environment; define
invite issuance/offboarding ownership and retention; review infrastructure/proxy logs
for credential or query leakage; decide whether tenancy/rate limiting are required;
and complete all separate regulatory, privacy, claims, live-source, clinical and
release-approval gates.

A passing engineering suite may support this access-control delta only. It cannot
change the current **NO-GO** disposition by itself.

### Repository-wide pre-mortem — 15 December 2026 (Australia/Darwin)

**Failure scenario:** an external pilot opens after green engineering checks and
participants mistake a clean-looking answer for a complete or clinically
applicable evidence review. Treat the following as engineering risks and acceptance
evidence requirements, not as findings of harm, fault-injection results, or release approval.

**Revision boundary:** main `bacf2746a5c116231134cb65f72395a3d343b103`;
retrieval candidate [PR #68](https://github.com/Subzteveo/Medical-AI/pull/68) at
[`28281db`](https://github.com/Subzteveo/Medical-AI/commit/28281db6639db32fa991cb68215dc196f5c1c7a9),
not merged at review. [Deterministic checks](https://github.com/Subzteveo/Medical-AI/actions/runs/49342270456)
and [visual QA](https://github.com/Subzteveo/Medical-AI/actions/runs/49342270637)
passed at that candidate head. They are not live-source, hosted-pilot or clinical evidence.
Use the existing [pre-flight checklist](engineering-excellence/01-preflight.md)
and [validation evidence register](../project_docs/VALIDATION_AND_EVIDENCE.md) for execution and readback.

| Failure mode | Early warning | Required evidence and stop condition |
| --- | --- | --- |
| Retrieval misses a material paper or answers the wrong question | A supported-looking result omits a reviewer-selected source; a trial registration looks like efficacy evidence | Compare baseline and candidate against a pre-scored set of public, general-education questions. Save query translation, returned IDs and ranks, cited passages and withhold reasons. Missing must-find evidence, unsupported claims and source-type mistakes are findings, not successes. |
| Prohibited information leaves the product or enters operational logs | The data-flow inventory ends at the Australian host rather than covering upstream providers and logging | Review the exact candidate's browser, server, provider, storage and logging flows. In an authorised environment, use synthetic-only inputs to check controls, retention and deletion. Do not admit participants while unexplained outbound or retained data remains. Use the [OAIC cross-border guidance](https://www.oaic.gov.au/privacy/australian-privacy-principles/australian-privacy-principles-guidelines/chapter-8-app-8-cross-border-disclosure-of-personal-information) as a review input, not a compliance finding. |
| Withdrawn evidence still influences a response after restart or across workers | A local revocation test passes, but durable cross-worker enforcement is unverified | Keep [DES-04](https://github.com/Subzteveo/Medical-AI/issues/53) separate. Require revision-bound persistence, restart, cross-worker and unavailable-state evidence before relying on revocation in a shared environment. The held [PR #66](https://github.com/Subzteveo/Medical-AI/pull/66) is not an accepted control. |
| The interface or product claims turn education into clinical advice | Users read an extractive result as individual treatment guidance, or marketing promises more than the build allows | Reconcile UI, API, README and proposed notices against [intended use](INTENDED_USE.md). Keep high-consequence output withheld and obtain qualified review of the exact intended purpose before supply. [TGA guidance](https://www.tga.gov.au/resources/guidance/understanding-clinical-decision-support-system-software-regulation) is a review input, not a determination for this product. |
| A green dashboard masks a different or untested hosted build | Passing checks cannot be tied to the packaged image, effective settings or observed evidence path | Record exact source and artifact identity, verify against the running build where authorised, and demonstrate access, recovery and rollback separately. A green readiness endpoint is not proof that upstream sources work or that a pilot is cleared. |

**Next internal engineering step (not yet run):** review PR #68 at the exact green head,
then run a small, fixed live PubMed/ClinicalTrials.gov comparison in an authorised
network-capable environment. Start with eight public questions: two multi-part, two
single-part, one question with a shared qualifier, one expected empty result, one
trial-discovery case and one question that requires unavailable authority. Set the
expected IDs or withhold outcome before execution. Record raw public IDs, evidence
passages, exact revision and run date; use [PubMed's search guidance](https://pubmed.ncbi.nlm.nih.gov/help/)
to record the query translation rather than assuming literal matching. This is a
small diagnostic only, not a substitute for the clinically reviewed release benchmark.
Do not weaken a gate to improve the answer rate.

**Disposition unchanged:** internal engineering may continue. No external pilot,
public/commercial release, clinical use or deployment is authorised.

### Closure rule

Issue #5 remains open. A documentation PR or a green test run cannot close it.
Before proposing closure, record:

1. The exact assessed revision and capability/purpose mapping.
2. The approved audience and distribution boundary, including patient/public access.
3. A dated assessment with primary-source references, reviewer identity/role, applicable
   release-date rules and treatment of the November amendment where relevant.
4. Any required professional advice, its outcome and outstanding conditions.
5. A completed claims/notice comparison, with corrections linked to the assessed revision.
6. Steven Lees's dated disposition and the evidence supporting it.

Keep engineering results separate from clinical, privacy and regulatory findings.
If any required assessment or approval remains incomplete, public/commercial release
stays **NO-GO**. Do not treat an empty field, unavailable advice, or an unexecuted
check as a pass. Scope, revision, audience or release-date changes require review
of the affected assessment and claims before any release decision.

Issue #5 resolution is only one release gate. Other blockers above still require
separate evidence and authorization; closing this issue alone cannot authorize launch.

### Smallest next action

Select a reviewer and request a scoped quote using the
[professional review brief](PILOT_OPERATING_BOUNDARY_AND_REVIEW_BRIEF.md).
Supply the selected hosting/data-flow configuration for review before any external
pilot; the source candidate has an access gate but no observed deployment.

No external pilot, public/commercial release or deployment is authorised.
