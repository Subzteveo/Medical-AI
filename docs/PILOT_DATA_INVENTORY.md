# Pilot data inventory (proposed)

**Status: proposed and unproven.** This lists what data the pilot build holds or sends, as
read from the code and the deployment files on 17 December 2026. It is an inspection of
the repository, not a record of any host: nothing has been deployed, so no row describes
data that exists anywhere. Running it for invited people is not authorised until the
owner records a deployment decision. It makes no privacy-compliance claim.

The tool is for research and learning only. Testers are told never to enter patient
details. The detector that tries to stop this is heuristic, so a row below can hold
more than intended if someone ignores that instruction; the runbook's "Accidental patient
details" section covers that case.

Columns: **purpose** (why it exists), **location** (where it sits), **access** (who or
what can read it), **retention** (how long it stays) and **deletion** (how it is removed).

| Data class | Purpose | Location | Access | Retention | Deletion |
|---|---|---|---|---|---|
| Question (the participant's search wording) | Find sources for one search | The participant's browser; HTTPS to the server; server memory for the length of the request; sent as search terms to NCBI E-utilities or ClinicalTrials.gov when it passes the patient-detail check | The participant; the app process; the two external services | The app does not store it after the request. The external services' own retention is not known to this project: unproven | Nothing to delete in the app. The app cannot recall a search sent to an external service |
| Trace record | Let the participant look up how a search was checked | SQLite file `/var/lib/medical-ai/medical_ai_traces.sqlite3` (file mode 0600, directory 0700, uid 10001). Holds keyed digests (query, participant), identifiers and statuses; no question, answer or source passage | The owning participant through `GET /v1/evidence/trace/{trace_id}`; an operator with the file and the key | The owner approved 90 days as a default. No timer is enabled on any host, so nothing is being deleted yet: unproven | `medical-ai-admin purge-traces` deletes by age only; no command deletes one record |
| Session (browser sign-in) | Keep a participant signed in | SQLite file `/var/lib/medical-ai/pilot_sessions.sqlite3` (session id digest, participant id, credential id, expiry, revoked flag) and an HTTP-only, SameSite=Strict cookie in the browser | The app process; an operator with the file | Until the session expires (default 28800 seconds, `MEDICAL_AI_PILOT_SESSION_TTL_SECONDS`); expired rows are deleted when a new session is issued | Sign out (`POST /access/logout`) revokes the session; no command purges the file |
| Allowlist | Say who may sign in | JSON file `/var/lib/medical-ai/pilot_access.json` (participant id, credential id, SHA-256 digest of the code, expiry, revoked flag) | Operators with host access; the app process, which re-reads it on every request | Until the owner stops the pilot; revoked entries stay in the file | `medical-ai-admin revoke` marks an entry; no command removes one. Copies of the file keep old flags (see the runbook's "Allowlist copy") |
| Invitation code | Prove an invitation to the app | Printed once on the operator's terminal by `medical-ai-admin invite` or `rotate`; held by the participant. Only its SHA-256 digest is stored | The participant; whoever sees the terminal output or the participant's copy | Until it expires, is rotated or is revoked. Terminal history and the participant's copy are outside the app's control | `rotate` or `revoke` makes it useless; the copies themselves are not reachable from here |
| Environment file | Hold configuration and secrets | `/etc/medical-ai/medical-ai.env` (`root:root`, mode 0600). Compose also passes it into the app container's environment | root on the host; anyone who can inspect the running container | Until the owner changes it | Edit or delete the file; rotate secrets after any exposure (runbook, "Rotate secrets") |
| Application log | Operational record of requests | Standard error of the app container, read with `docker compose ... logs app`. One JSON line per request with fixed fields: time, level, logger, event, request id, method, matched route template, status, duration, error class name | Operators with Docker access | Set by the Docker logging driver, which this project has not configured: undecided, unproven | Container removal or the driver's rotation; there is no project command |
| Access log (Caddy) | Edge request record | Standard output of the `caddy` container. Request line, client address, status and sizes, with `Cookie`, `Authorization`, `Proxy-Authorization`, `X-Request-Id` and `Set-Cookie` removed. Request bodies (which hold questions) are not logged | Operators with Docker access | Same as the application log: undecided, unproven | Same as the application log |
| Backup | Recover the trace database | A file such as `/var/lib/medical-ai/traces-backup-YYYYMMDD.sqlite3`, written by `medical-ai-admin backup` (mode 0600). Same content as the trace database | Operators with the file | Until someone deletes it: the 90-day purge does not reach backups. No schedule exists | Delete the file as root. Off-host copies and encryption are not decided |
| Downloaded result | Let a researcher keep a result | A JSON file in the participant's browser downloads folder. Holds the result exactly as returned, including the search wording | The participant, and anyone who can read their computer or whom they share it with | Until the participant deletes it | The participant deletes it. The page warns them to keep it private if their question mentioned anyone |
| Certificate and account key | Serve HTTPS | Docker volume `caddy_data` on the host. Caddy contacts the certificate authority with the domain name and the contact address in `MEDICAL_AI_ACME_EMAIL` | root on the host; the `caddy` container | Until the volume is removed; certificates are renewed by Caddy | Remove the volume. This disables HTTPS until a certificate is obtained again |
| Rate-limit counters | Slow repeated sign-in and search attempts | App process memory only: sign-in attempts per client address, searches per participant, per minute | The app process | Lost on every restart | Restart the app |

## Data that leaves the host

- **NCBI E-utilities** (`eutils.ncbi.nlm.nih.gov`) and **ClinicalTrials.gov**
  (`clinicaltrials.gov`) receive search terms taken from permitted questions. Neither is
  approved to receive patient-identifying text (`phi_approved = false`); the app tries to
  stop such text before the request and cannot promise it always does.
- The **certificate authority** receives the domain name and contact address (Caddy).
- A participant's browser contacts only this server on the workbench and sign-in pages. The
  authenticated `/docs` page also contacts `cdn.jsdelivr.net` and `fastapi.tiangolo.com`.
- Nothing else leaves: the app has no language-model client and no analytics.

## Gaps

- No record of how long the external search services keep search terms.
- Log retention, log access and off-host backups are undecided.
- No command removes a single trace record or a single allowlist entry.
- No host has run any of this, so every retention figure above describes what the code and
  the proposed units would do, not what a host does.
