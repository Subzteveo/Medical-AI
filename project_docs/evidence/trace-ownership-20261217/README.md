# Trace records readable only by their owner — 17 December 2026

**Plan:** [next-session plan, Task 4](../../../docs/superpowers/plans/2026-12-17-next-session-pilot-readiness.md), build-plan chunk C12 follow-up
**Base:** `2ff382db1c5e15ca70e58a72d593d0514dfdd51d` (head of draft PR #70 when this task started)
**Branch:** `claude/modest-newton-f2bypr`
**Recorded:** 17 December 2026
**Disposition:** **generated + executed + passed locally** with synthetic participants and connectors. Not run against a host, not verified, not audited, not merged, not deployed. Public, pilot, commercial and clinical release remain **NO-GO**.

Engineering evidence only. The head SHA and exact-head CI are read from the pull request, not from this file.

## 1. Defect and preconditions

- **Defect:** `GET /v1/evidence/trace/{trace_id}` let any signed-in participant read any trace record they could name. The previous record (C12) said so and left the decision to the owner: stored traces carried no participant, ids are random uuid4 values, and "whether records must be limited to the participant who created them is an open owner decision before wider sharing".
- **Owner decision D2, 17 December 2026, typed in the session: "Native, keep the whole-answer rule, yes to D2 and D3".** D2 asked: should a trace record be readable only by the participant whose search made it? The answer was yes.
- Preconditions: Task 2's hardened `SQLiteTraceStore`. The server already refuses to start without `MEDICAL_AI_TRACE_HMAC_KEY` of at least 32 bytes (`medical-ai-serve`), and `medical-ai-try` generates one.

## 2. What was implemented

- `src/medical_ai/trace_store.py`
  - `trace_owner_digest(participant_id)` returns `"hmac-sha256:" + HMAC-SHA256(key, "trace-owner:" + participant_id)`. The key is `MEDICAL_AI_TRACE_HMAC_KEY`, read per call (settings are never cached at import); with none set, a random per-process key is used, as for the query digests. The prefix keeps it different from a query digest of the same text.
  - A new column `owner_digest TEXT` is added when `PRAGMA table_info` lacks it (an earlier build's database is migrated in place; rows keep their data and get no owner). Two workers adding it at once are tolerated.
  - `assign_owner(trace_id, owner_digest)` sets the owner only while it is NULL and never replaces one. Assigning to an unknown trace does nothing.
  - `get_for_owner(trace_id, *, owner_digest)` returns the record only when the stored owner matches (constant-time compare). A trace with no owner is nobody's.
  - `get(trace_id)` stays as the internal read with no owner check; its docstring says request handlers must not use it.
- `src/medical_ai/api.py`: `POST /v1/evidence/query` records the owner right after `engine.answer` (no engine change). `GET /v1/evidence/trace/{trace_id}` reads only through `get_for_owner`. Another participant's record, a record with no owner and an unknown id all give the identical `404 {"detail":"Trace not found"}` with `no-store`. `TraceRecordView` is unchanged at exactly 21 keys and never shows the owner.
- Docs: `project_docs/ARCHITECTURE_AND_CONTRACTS.md` (the open question is closed), `docs/PRIVACY_ARCHITECTURE.md`, `deploy/README.md`, `project_docs/RELEASE_AND_OPERATIONS.md`.

Calls made while executing the plan:

- The plan changed `get` to take an owner. Five existing tests and the old route call `get(trace_id)` for unrelated purposes, so `get` stays as the unscoped internal read and the rule lives in the new, named `get_for_owner`. A test makes the unscoped `get` raise and shows the route still works for the owner and still refuses others, so the route cannot quietly fall back to it.
- Ownership follows the participant id, not the credential: after `medical-ai-admin rotate` the same participant keeps their records.
- A failure to record the owner is not swallowed (the request fails, like any trace-store failure); an owner-less trace would only be unreadable, never exposed.

## 3. Behaviour exercised

- **Tests seen failing first (10 new, all red):** another participant read the record (the defect itself), the legacy-record and identical-404 cases, the unscoped-read pin, the owner digest and its key dependence, `assign_owner`, and the migration, each failing for the missing behaviour.
- **Guards checked by breaking them (each restored byte for byte):**

  | Break | Result |
  |---|---|
  | `get_for_owner` ignores the digest | 5 tests failed, including another participant reading the record |
  | `assign_owner` drops its "only while NULL" condition | `test_assign_owner_never_overwrites` failed |
  | A record with no owner is returned | 3 tests failed, including the legacy-record route test |
  | The query route never records an owner | 6 tests failed |

- **Executed (synthetic):** two invited participants; the owner reads the record with 21 keys; the other participant and an unknown id get byte-identical bodies and the same headers (compared without the request id and date); a legacy database without the column is migrated, its row is kept, and the row answers 404 to both participants while the unscoped read still finds it. Neither the owner digest, the word "owner" nor the participant id appears in the search or lookup response.
- The end-to-end script (real app, researcher download and trace lookup for the signed-in owner) and the accessibility script passed again.

## 4. Local check results

| Check | Result |
|---|---|
| `python -m pytest -p no:warnings` | **744 passed** (734 before this task; +10) |
| Type-safety gate (strict Pyright, influence-boundary guard) | passed, 0 errors (`api.py` and `trace_store.py` are outside the strict list) |
| `verify_source_checksums.py`, `check_repo_hygiene.py`, `verify_package_policies.py` | passed (after the manifest update) |
| Alpha3 harness | ran; 4/4 required passed, 2 blocked, 3 unproven (unchanged) |
| `evidence_atlas_dom.cjs`, `evidence_atlas_visual.cjs`, `evidence_atlas_e2e.cjs`, `evidence_atlas_a11y.cjs` | passed |

## 5. Not done or still gated

- **Records made before this change have no owner and answer 404 to everyone.** The same holds for records restored from a backup made before owners were recorded. The restored records exist in the file; nothing assigns them an owner, and nothing was added to do so.
- **The owner is a keyed digest.** Changing or losing `MEDICAL_AI_TRACE_HMAC_KEY` (or running without it, where each process has its own key) makes existing records answer 404 to everyone. A restore needs the same key.
- The digest links a participant to their searches for as long as records are kept. That adds to what the audit data says about a participant; the retention purge timer is not enabled anywhere (Task 2), so nothing expires yet. The privacy note records this.
- An operator with the database file and the key can still read or recompute everything; this limits participants from each other, not operators. No privacy-compliance claim is made.
- Not exercised: concurrent first starts of several workers against a legacy database (the migration tolerates the race, and no test starts two processes at once).
