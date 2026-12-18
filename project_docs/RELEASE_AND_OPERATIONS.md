# Release and Operations — remediation candidate

## Current release boundary

This directory is a **remediation source candidate derived from the canonical alpha2 baseline**. Packaging, publication, installation, deployment and observed operation remain separate events.

## D6 readiness status

| Gate | State |
|---|---|
| Ultrareview-derived regression suite | Satisfied in current container: 63/63 total tests pass after remediation |
| Original alpha2 safety evidence | Superseded/contradicted where documented; retained in remediation history |
| Static/package syntax | Must be rerun on exact final candidate |
| Live PubMed contract | Must be rerun on exact remediation artifact |
| Live ClinicalTrials.gov contract | Must be rerun on exact remediation artifact |
| Clinically reviewed retrieval benchmark | Unsatisfied / not yet built |
| High-consequence independent verification | Unsatisfied; deterministic blocking is not an independent clinical verifier |
| TGA/PBS authority path | Unsatisfied |
| TGA intended-purpose/classification determination | Unverified; required before public/commercial launch |
| PHI/privacy production route | Unsatisfied |
| Browser accessibility runtime checks | Unverified |
| GitHub/revision provenance | Conditional and fail-closed: treat as verified only when both pull-request and push CI runs succeed for the exact PR head SHA. Last verified SHA: `e17f8b2656204f76e0a353f833e9494fbfa70311` (PR run `36159636815`, push run `36159603463`). Any newer SHA is unverified until matching CI evidence is recorded. |
| Public deployment rollback/monitoring | Not applicable yet / not designed for deployment |

**Public/external medical release: NO-GO.**

## Distribution and pricing

No public price, subscription tier or "anyone can buy" access model is approved in this foundation. Distribution remains internal/development-only until regulatory, privacy, safety and release gates are explicitly resolved.

## Deployment

No D7 deployment is authorized by remediation packaging. A future deployment must identify its target, users, intended purpose, data path, authentication/exposure, secrets, monitoring, recovery/rollback and actual post-deployment observation before `Installed/Deployed` or `Observed operational` can be claimed.

### HTTPS edge and host unit — 17 December 2026 candidate (C7)

Proposed assets only; no host has been set up and nothing is deployed. `deploy/docker-compose.yml` now adds a pinned Caddy edge (`caddy:2.10.2-alpine`), the only service with host ports (80, 443, 443/udp); the app still publishes none. `deploy/Caddyfile` obtains the certificate for `MEDICAL_AI_DOMAIN`, caps request bodies at 64 KB, sends HSTS, removes `Server` and `Via`, overwrites `X-Forwarded-For` with the connecting address, sets a fresh `X-Request-ID`, and drops `Cookie`, `Authorization`, `Proxy-Authorization`, the client request id and the issued `Set-Cookie` from its access log. The app runs with `MEDICAL_AI_TRUSTED_PROXY_COUNT=1` behind it. `deploy/medical-ai.service` starts and stops both through `docker compose` with the root-only environment file. `deploy/README.md` is the operator guide and states that public exposure and invitations are not authorised.

Executed locally on 17 December 2026: the Caddy 2.10.2 release binary (checksum-verified) formatted, adapted and validated the Caddyfile; `docker compose config` accepted the compose file and refused to interpolate without the two edge settings. With the edge in front of the app on plain HTTP (site address supplied through `MEDICAL_AI_DOMAIN`, file unchanged), a 70 KB body returned 413, sign-in and an authenticated API call returned 200, sign-in attempts with forged `X-Forwarded-For` values were still limited per real client (9 failures then 429), and probe cookie, bearer and request-id values did not appear in the access log. Certificate issuance, the container images, systemd and a real host were not exercised.

## Invitation lifecycle tooling — 12 November 2026 candidate

Engineering tooling only. It does not authorize issuing invitations, a pilot or deployment.

`medical-ai-admin` edits the allowlist file the server reads through `MEDICAL_AI_PILOT_ACCESS_FILE`. The server re-reads that file on every request, so changes apply without a restart.

| Step | Command | Effect |
| --- | --- | --- |
| Issue | `medical-ai-admin invite --allowlist PATH --participant-id ID --credential-id ID --ttl-days N` | Prints the token once on standard output. Deliver it out of band; it cannot be recovered later. |
| Revoke | `medical-ai-admin revoke --allowlist PATH --participant-id ID` | The token and any existing browser session stop working on the next request. |
| Rotate | `medical-ai-admin rotate --allowlist PATH --participant-id ID --credential-id NEWID` | Old token and old sessions stop working; a new token is printed once. |
| Review | `medical-ai-admin list --allowlist PATH` / `check` | Shows state without tokens or full digests; validates the file. |

The file must be a regular, non-symlinked file readable only by its owner. One operator edits it at a time: concurrent runs are not locked. Enrolment records, consent, identity checks, token delivery and retention are not handled by this tool and remain unresolved operating decisions.

## Trace database retention, backup and restore — 17 December 2026 candidate

Engineering tooling only. It does not authorize a pilot, deployment or enabling any timer.

The owner approved 90 days as the default trace retention. The tooling exists and is tested against synthetic rows; it has not been run on any host, and the purge timer is not enabled anywhere.

| Step | Command | Effect |
| --- | --- | --- |
| Purge | `medical-ai-admin purge-traces [--trace-db PATH] --older-than-days N` | Deletes trace records older than N days (1 to 36500), prints the count, never creates a database. Without `--trace-db` it uses the path the app uses (`MEDICAL_AI_TRACE_DB`), so the purge unit follows an overridden path. |
| Back up | `medical-ai-admin backup [--trace-db PATH] --out PATH` | Consistent owner-only copy of the trace database only, refused unless the file holds just the trace table with the columns the store needs. Refuses an existing destination. Without `--trace-db` it uses the path the app uses. |
| Restore | `medical-ai-admin restore --backup PATH --trace-db PATH` | Verifies the backup, writes a new owner-only file. Refuses an existing target. |

Trace records are readable only by the participant whose search made them (owner decision D2, 17 December 2026). The owner is stored as a keyed digest, so a restore needs the same `MEDICAL_AI_TRACE_HMAC_KEY`; with another key, or from a backup made before owners were recorded, restored records answer 404 to everyone.

Scope limits: backups hold the trace database only. Pilot sessions and the invitation allowlist are never copied or restored by this tool. Off-host copies, backup encryption, a backup schedule, who may restore and how long backups are kept are unresolved owner decisions. The app tightens the trace database file to owner-only when it opens it and refuses a symlink, a non-regular file or a file owned by another user. See `deploy/README.md` for the commands and the optional daily purge units.
