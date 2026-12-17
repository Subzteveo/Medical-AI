# Security and Privacy — remediation candidate

## Relevant data flow

User question → FastAPI validation → deterministic policy-bound planner → privacy/consequence gate → approved public evidence connector → normalized source data → evidence/claim verification → answer response.

A minimal audit record is written locally after processing. It contains a **keyed HMAC query digest**, classification/status, connector/source/evidence/claim identifiers and component versions. It deliberately excludes raw question text and source passages.

## Trust boundaries

1. **Browser input is untrusted.** Backend validation and policy gates are authoritative.
2. **Retrieved source text is untrusted content.** It can supply evidence, but instruction-like source text is not permitted to control the system.
3. **Public connectors are non-PHI routes.** `phi_approved=false` is explicit connector metadata.
4. **Local trace storage is not designed as a PHI repository.** This does not establish legal/compliance status.
5. **No authentication exists in this candidate.** It remains an internal/local engineering artifact, not an approved public multi-user service.

## Current controls

- deterministic patient/identifier patterns run before connector invocation;
- five reproduced realistic patient/identifier inputs are regression-tested;
- the UI explicitly says the detector is heuristic and tells users not to enter identifiers;
- raw questions and retrieved passages are excluded from persisted trace payloads;
- query digests use keyed HMAC rather than unsalted SHA-256;
- connector failure has no model-memory fallback;
- external text is rendered with DOM text nodes/structured links rather than trusted source HTML;
- regulatory and high-consequence paths fail closed;
- claim-level consequence classification prevents a moderate question from laundering a high-consequence extracted claim;
- retracted PubMed records are marked superseded and rejected;
- ClinicalTrials.gov narrative descriptions are retained for provenance but are not promoted to efficacy/safety claims;
- packaged policy files are loaded by the runtime rather than existing only as documentation.
- every response carries browser hardening headers (C5, 17 December 2026, engineering candidate): `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, and a `Content-Security-Policy` of `default-src 'none'` that allows only the workbench's and access page's own inline script and style blocks by SHA-256 hash (computed from the served files at start-up), same-origin `fetch`, and no framing. `Strict-Transport-Security` is sent only when `MEDICAL_AI_TRUSTED_PROXY_COUNT` is above 0, i.e. behind a TLS edge. The authenticated `/docs` page has a separate, relaxed policy for its CDN assets. `tests/test_security_headers.py` and the real-browser check `scripts/evidence_atlas_e2e.cjs` exercise this; no penetration test has been run.
- in-process token-bucket rate limits (C6, 17 December 2026, engineering candidate): `/access/session` allows a burst of `MEDICAL_AI_RATE_LIMIT_ACCESS_PER_MINUTE` (default 10) attempts per client address, refilling at that rate per minute; `/v1/evidence/query` allows a burst of up to 10 and `MEDICAL_AI_RATE_LIMIT_QUERY_PER_MINUTE` (default 30) per minute per authenticated participant, checked only after authentication so anonymous calls always get 401. A denial is `429` with the constant body `{"detail": "Too many requests"}`, `Retry-After` and `Cache-Control: no-store`. The client address comes from `X-Forwarded-For` only when `MEDICAL_AI_TRUSTED_PROXY_COUNT` is above 0, and then from the hop the proxy wrote. Limits are per process and reset on restart; they are not a defence against distributed attacks. `tests/test_ratelimit.py` covers this.

## Limits

The patient/identifier detector remains heuristic. It cannot prove absence of PHI or guarantee de-identification. A future PHI-capable workflow requires separate intake, data minimisation, processor/vendor approval, access control, retention/deletion, logging, encryption, incident response, applicable Australian privacy/legal review and runtime verification.

No HIPAA, Privacy Act, APP, medical-device, ISO, SOC, WCAG or other compliance/certification claim is made.
