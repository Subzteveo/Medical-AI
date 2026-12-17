# Trace database hardening, 90-day retention, backup and restore — 17 December 2026

**Plan:** [next-session plan, Task 2](../../../docs/superpowers/plans/2026-12-17-next-session-pilot-readiness.md), build-plan chunk C14
**Base:** `75327a3c1d1ae3af67e1ec7c9af9937957a4a234` (head of draft PR #70 when this task started)
**Branch:** `claude/modest-newton-f2bypr`
**Recorded:** 17 December 2026
**Disposition:** **generated + executed + passed locally** against synthetic trace rows. Not run on any host, not run against a container, not verified, not audited, not merged, not deployed. The purge timer is **not enabled anywhere**. Public, pilot, commercial and clinical release remain **NO-GO**.

Engineering evidence only. The head SHA and exact-head CI are read from the pull request, not from this file.

## 1. Defect and preconditions

- The trace database was opened with a plain `sqlite3.connect`. A symlink at that path was followed, a file owned by someone else was used, and the file mode followed the process umask (a default umask leaves it group- and world-readable).
- Nothing deleted old trace records, and nothing could copy the database or restore a copy. Issue #54 asked for retention and backup.
- **Owner decision D3, 17 December 2026 (typed in the session): "yes to D2 and D3".** D3 is a 90-day trace retention **default**. It approves a number, not enabling anything: no timer is enabled on any host without a separate owner action.

## 2. What was implemented

- `src/medical_ai/trace_store.py`
  - The database file is created owner-only (0600) in an owner-only directory (0700). Opening uses `O_NOFOLLOW`, then checks the open file descriptor.
  - An existing regular file the process owns is tightened to 0600. A symlink, a directory or other non-regular file, or a file owned by another user is refused with `TraceStoreUnavailable` and left unchanged (no `chmod` on a file the process does not own). A database that SQLite cannot open also raises `TraceStoreUnavailable`.
  - `delete_older_than(cutoff)` deletes rows recorded before an aware cutoff and returns the count. Timestamps are compared as instants, not text, so a stored UTC offset cannot move a row across the cutoff. A row whose timestamp cannot be read is kept. A naive cutoff raises `ValueError`.
- `src/medical_ai/admin_cli.py` (strict typing), three new commands that take no allowlist:
  - `purge-traces --trace-db FILE --older-than-days N` — N is a whole number from 1 to 36500, otherwise exit 2. Prints `{"deleted": n}`. Refuses a missing database and never creates one.
  - `backup --trace-db FILE --out FILE` — uses SQLite's online backup, so a running app is safe. Checks the source first (integrity and trace table). Creates `--out` exclusively at 0600 and refuses an existing file.
  - `restore --backup FILE --trace-db FILE` — checks the backup read-only before creating anything, refuses an existing target, creates it exclusively at 0600, copies, then re-checks the result and removes it if the check fails.
  - Backups cover the trace database only. Pilot sessions and the allowlist are never copied or restored.
- `deploy/medical-ai-purge.service` and `deploy/medical-ai-purge.timer`: a oneshot that runs `purge-traces --older-than-days 90` through `docker compose exec` against the Dockerfile's trace path, on a daily, persistent, randomly delayed timer. Proposed assets only.
- Docs: `deploy/README.md` (new section with commands), `project_docs/RELEASE_AND_OPERATIONS.md`, `docs/PRIVACY_ARCHITECTURE.md`.

Calls made while executing the plan:

- Existing group-readable files are tightened rather than refused, as the plan said: a database created by an earlier build must keep working after an upgrade.
- The routes were not changed. A trace store that cannot be opened safely makes `/v1/evidence/query` and the trace lookup answer 500 (a search that cannot be recorded is not answered), and `/health/ready` reports `trace_store: false`.
- `restore --trace-db` creates a missing parent directory (0700); `backup --out` does not.
- A restore re-checks its output, which the plan did not ask for: a copy that fails its own integrity check is removed rather than left looking usable.

## 3. Behaviour exercised

- **Tests seen failing first:** the new file failed at collection (`cannot import name 'TraceStoreUnavailable'`). With only that class added as a stub, 21 of the 25 tests then written failed for the missing behaviour (mode, symlink, ownership, purge, backup, restore), and the new deploy-unit test failed for the missing files. The other 4 were the days-validation cases, which exit 2 even before the command exists, so they were checked by breaking the validator instead (below). The route-level test and a fifth days case were added afterwards. Then all passed.
- **Guards checked by breaking them:**
  - accepting zero or negative days made `test_cli_purge_rejects_non_positive_days[0]` and `[-3]` fail;
  - dropping `O_EXCL` from the private-file helper made `test_cli_backup_creates_0600_copy_and_refuses_existing_out` fail;
  - comparing timestamps as text made `test_delete_older_than_compares_instants_not_text` fail;
  - allowing symlinks (dropping `O_NOFOLLOW`) made `test_trace_store_refuses_symlinked_db` and `test_routes_fail_closed_when_the_trace_db_is_a_symlink` fail (the route then answered 200 through the link).
  The code was restored byte for byte after each.
- **Not exercised:** a purge, backup or restore on a real host or inside a container; the systemd units (their text is checked by a test against the Dockerfile's trace path); a file system that ignores permission changes; ownership by another user other than by simulating the process identity (the suite runs as root).

## 4. Local check results

| Check | Result |
|---|---|
| `python -m pytest -p no:warnings` | **731 passed** (703 before this task; +28) |
| Type-safety gate (strict Pyright incl. `admin_cli.py`, influence-boundary guard) | passed, 0 errors |
| `verify_source_checksums.py`, `check_repo_hygiene.py`, `verify_package_policies.py` | passed (after the manifest update) |
| Alpha3 harness | ran; 4/4 required passed, 2 blocked, 3 unproven (unchanged) |
| `evidence_atlas_dom.cjs`, `evidence_atlas_visual.cjs`, `evidence_atlas_e2e.cjs` | passed |

`trace_store.py` is not in the strict Pyright include list; it was not added in this task.

## 5. Not done or still gated

- **Enabling the purge timer on a host is the owner's action.** Until then no retention is enforced anywhere. The units have not been installed or run.
- Backup schedule, off-host copy, backup encryption, who may restore and how long backups are kept are undecided.
- Issue #54 is **partly addressed** (retention and backup tooling only). Tying a trace to the participant who ran it is Task 4; encryption at rest is not addressed.
- A restore into a running app is not supported: the documented steps stop the app and move the old file aside first. Those steps were not run.
- No privacy-compliance or records-retention claim is made.
