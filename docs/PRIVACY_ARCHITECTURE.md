# Privacy Architecture — alpha2.1 remediation candidate

- This candidate does not claim PHI approval.
- PubMed and ClinicalTrials.gov connectors are explicitly `phi_approved = false`.
- Deterministic patient/identifier detection runs before public connector invocation.
- The detector now covers the five realistic bypass examples reproduced by the 25 September 2026 ultrareview, but it remains heuristic and is **not** a guarantee that all PHI/identifiers are detected. Users must not enter identifying patient information.
- Persisted SQLite ExecutionTrace metadata stores keyed HMAC query digests and non-content identifiers/statuses, not raw user questions or retrieved source passages.
- Default trace storage is anchored to an absolute user-home path rather than the launch working directory; it can be overridden with `MEDICAL_AI_TRACE_DB`.
- Future production design requires separate `evidence_approved` and `phi_approved` states, operational access controls, retention/deletion, encryption, vendor/processor review, incident response and jurisdiction-specific privacy assessment.
- No HIPAA, Australian Privacy Act/APP, state health-record, or other compliance claim is made by this artifact.

## Invitation-only pilot access engineering candidate — 6 October 2026

Application-level identity/access control is implemented in engineering candidate
`523ab64fd180ab7550c8565dae1cb366c506f159` without changing the current no-PHI and no-release posture.

- Participant configuration is external to the repository and uses a stable
  `participant_id`, rotatable `credential_id`, SHA-256 invite-token digest,
  timezone-aware expiry and revocation flag.
- Raw invite tokens are accepted only in the JSON credential exchange body or
  `Authorization: Bearer` header. They are not placed in URLs and are not passed to
  the evidence engine or SQLite execution trace.
- Browser sessions are HMAC-signed and stored in an HTTP-only,
  `SameSite=Strict` cookie. `Secure` defaults to true. The signed payload contains
  participant ID, credential ID and session expiry; it does not contain the raw invite
  token.
- Expiry, revocation and credential ID are rechecked against the current allowlist on
  every protected request. Changing those values therefore invalidates an existing
  session rather than waiting only for cookie expiry.
- The active participant ID exists in request state for authorization. The raw
  participant ID is not persisted in the medical execution-trace database. Since
  17 December 2026 (owner decision D2) a trace stores a keyed digest of the ID of the
  participant whose search made it, so that only that participant can read the
  record; see "Trace ownership" below.
- `/v1/evidence/query`, `/docs` and `/openapi.json` are protected. The root route
  serves only a login shell before authentication. `/health` is intentionally public
  and returns bounded liveness/version metadata. `/health/ready` is also public and returns
  one boolean per dependency (access configuration, session store, trace store, policy
  digests); it returns no path, secret, participant identifier or exception text.
- Presentation mode remains separate from identity. Selecting a clinician view does
  not establish that the participant is a GP or other health professional.

Remaining privacy/security work includes deployment secret custody, HTTPS and
direct-origin verification, infrastructure/proxy log review, operator identity,
participant notice/terms, retention/deletion, incident response, hosting/processor
assessment, account lifecycle operations and any required tenancy/rate-limit controls.

No Australian Privacy Act/APP, health-record, HIPAA, clinical-safety or regulatory
compliance claim is made by this engineering candidate.


## ToxSec DES-01 candidate — 7 November 2026

ToxSec's source-based review at `fad2ca97207a30d3c5c9f07d341b9e853b118df2` found that permitted research text could carry identifiers through query normalization into third-party provider requests. The synthetic helper check did not exercise live egress.

This branch adds conservative input rejection for common email, Australian mobile, address, numeric and name-shaped patterns before invoking a public provider. It also restricts HTTP jurisdiction metadata to values supported by the current UI (`AU`, `US`, `INTERNATIONAL`). The added regression tests inspect mocked connector calls and local trace storage for synthetic input. There is no claim that the detector reliably de-identifies arbitrary text: false negatives, indirect identifiers, uncommon formats and legitimate queries rejected as names remain possible.

**Pilot boundary remains blocked.** No real patient data may be entered. An independently reviewed permitted-input contract, a provider egress inventory, synthetic end-to-end privacy tests, operational log checks and an Australian privacy assessment remain required before considering invited use. This patch does not authorize PHI handling, deployment or release.

## Application log field inventory — 14 November 2026 candidate

`medical-ai-serve` writes one JSON object per line to standard error. A record may contain only these fields:

| Field | Content |
| --- | --- |
| `ts` | UTC time, millisecond precision |
| `level` | `debug`, `info`, `warning` or `error` |
| `logger` | Python logger name |
| `event` | Fixed event name (`request.completed`) or the message of a framework logger |
| `request_id` | uuid4, or a validated token from a trusted proxy |
| `method` | HTTP method |
| `path` | Matched route template, or the literal `unmatched`; never the client-supplied path |
| `status` | HTTP status code |
| `duration_ms` | Server-side handling time |
| `error_type` | Exception class name only, on unhandled errors |

Never logged by application code: query strings, request bodies, questions, answers, cookies, authorization values, invitation tokens, participant identifiers, exception messages or tracebacks. uvicorn's access log stays off. The `httpx` and `httpcore` loggers are held at WARNING because connector requests carry search terms in their URLs.

**Limits (unproven or out of scope):** framework and third-party loggers other than the two above write their own message text, which this change does not audit; reverse-proxy and host logs are not covered until C7; log retention, shipping and access are undecided; no PHI-bearing log has been tested against a real deployment. This is an engineering control, not a privacy-compliance claim.

## Browser egress — 17 December 2026 candidate

The workbench and access page load no third-party assets: their content security policy is `default-src 'none'` with same-origin `fetch` only, so a browser on those pages contacts this server alone (source links open the publisher's site only when the user follows them). The authenticated Swagger page at `/docs` loads its script and styles from `https://cdn.jsdelivr.net` and a favicon from `https://fastapi.tiangolo.com`; opening it discloses the visitor's IP address and user agent to those hosts. This is engineering tooling for invited reviewers, not part of the evidence workflow. Server-side egress (NCBI E-utilities, ClinicalTrials.gov) is unchanged.

## Network egress inventory — 17 December 2026 candidate

Every outbound network path that exists in this build, read from the code and the deployment files. A path that is planned but not built is not listed. The test `tests/test_docs_truth.py` compares this section with the connectors the application is configured with. This is an inspection, not a record of traffic on any host.

| Path | Who contacts it | Destination | What is sent | PHI route |
|---|---|---|---|---|
| Literature search, connector `pubmed-eutils` | The server, for each permitted question | `eutils.ncbi.nlm.nih.gov` (NCBI E-utilities) | Search terms taken from the question; the optional `NCBI_EMAIL` contact address and `NCBI_API_KEY`, both read from the environment | Not approved (`phi_approved = false`) |
| Trial registry search, connector `clinicaltrials-gov-v2` | The server, for each permitted trial question | `clinicaltrials.gov` (API v2) | Search terms taken from the question | Not approved (`phi_approved = false`) |
| Certificate issuance and renewal | The Caddy edge container | The certificate authority Caddy selects for the domain | The domain name and the contact address in `MEDICAL_AI_ACME_EMAIL`; no question or participant data | Not applicable |
| Swagger page assets | The participant's browser, only on the authenticated `/docs` page | `cdn.jsdelivr.net`, and a favicon from `fastapi.tiangolo.com` | The visitor's IP address and user agent | Not applicable; engineering tooling, not part of the evidence workflow |

Notes:

- The patient and identifier check runs before either connector is called. It is heuristic: a question it misses is sent to the connector as search terms.
- The application has no language-model client and no analytics or telemetry client, so no other server-side destination exists.
- Source links on a result (for example a PubMed record page) open only when the participant follows them; the server does not fetch them.
- No Australian regulator or subsidy authority is contacted: those adapters are not built (see `docs/SOURCE_MAP.md`).
- Not covered: egress from the host itself (operating system updates, Docker image pulls, the Docker logging driver) and what the external services keep. `docs/PILOT_DATA_INVENTORY.md` lists the data classes behind these paths.

## Trace store file safety and retention — 17 December 2026 candidate

- The trace database file is created owner-only (0600) in an owner-only directory (0700). An existing file the process owns is tightened to 0600. A symlink, a non-regular file or a file owned by another user is refused and left unchanged, and `/health/ready` then reports `trace_store: false`.
- Trace records can be deleted by age with `medical-ai-admin purge-traces`. The owner approved 90 days as the default retention. No timer is enabled on any host, so no retention is being enforced anywhere yet.
- `medical-ai-admin backup` and `restore` copy the trace database only. Pilot sessions and the allowlist are not part of a backup.
- Limits (unproven): no host has run the purge or a restore; backup storage, encryption and access are undecided; a file system that ignores permission changes would leave the file as it was; this is an engineering control, not a privacy-compliance or records-retention claim.

## Trace ownership — 17 December 2026 candidate

- Owner decision D2 (17 December 2026): a trace record is readable only by the participant whose search made it.
- The trace store keeps `owner_digest`, a keyed HMAC-SHA256 of the participant id (key `MEDICAL_AI_TRACE_HMAC_KEY`, domain-separated from the query digests). It is a non-content identifier in the same class as the existing query digests. It is never returned by any endpoint. The raw participant id is not stored.
- Another participant's record, a record with no owner and an unknown id answer the same 404.
- Limits (unproven): the digest links a participant to their searches for as long as the trace is retained (90 days if the owner enables the purge timer; none is enabled), so it expands the audit data kept per participant; anyone with the database file and the key can recompute it; changing or losing the key orphans old records, which then answer 404; this is an engineering control, not a privacy-compliance claim.
