# Operator runbook, data inventory, tester guide and documentation truth sweep — 17 December 2026

**Plan:** [next-session plan, Task 5](../../../docs/superpowers/plans/2026-12-17-next-session-pilot-readiness.md), build-plan chunk C16
**Base:** `be2e3f17d4441f6a50bbc7e58d7e7cfd10a446b4` (head of draft PR #70 when this task started)
**Branch:** `claude/modest-newton-f2bypr`
**Recorded:** 17 December 2026
**Disposition:** **generated + inspected + executed + passed locally** for the new tests only. The three new documents describe **proposed** procedures that are **unproven** on any host: nothing was deployed, no command in the runbook was run against a container, and no backup, restore, rotation or upgrade was carried out. Not verified, not audited, not merged, not deployed. Public, pilot, commercial and clinical release remain **NO-GO**.

Engineering evidence only. The head SHA and exact-head CI are read from the pull request, not from this file.

## 1. Defect and preconditions

- **Gap:** the operator guide (`deploy/README.md`) covered start-up and invitations but not upgrade, roll back, secret rotation, incident handling, the accidental-patient-details case, a backup drill or the allowlist-copy hazard. No document listed the data classes the pilot holds. Testers had no plain-language guide. The architecture document listed 5 of 11 routes, and several statements had drifted from the code.
- **Preconditions:** Tasks 1 to 4 (live smoke, trace retention and backup, accessibility automation, trace ownership), because the new documents describe them. Owner decisions D1 (keep the whole-answer rule), D2 (owner-scoped traces) and D3 (90-day default retention) were typed on 17 December 2026: "Native, keep the whole-answer rule, yes to D2 and D3". D3 approves a default only; no timer is enabled on any host.

## 2. What was implemented

New documents (all labelled proposed and unproven; none uses the words the evidence cannot support):

- `project_docs/RUNBOOK.md`: start and stop; upgrade; roll back; rotate secrets; invitation lifecycle; incident handling including accidental patient details; backup and restore drill; the allowlist-copy hazard (an old copy revives revoked access and replaced codes). A status table marks every procedure `proposed, unproven`.
- `docs/PILOT_DATA_INVENTORY.md`: twelve data classes (question, trace record, session, allowlist, invitation code, environment file, application log, access log, backup, downloaded result, certificate and account key, rate-limit counters), each with purpose, location, access, retention and deletion; data that leaves the host; gaps.
- `docs/TESTER_GUIDE.md`: research and learning only; never enter patient details; withheld answers are common (D1); how to download a result; report problems to the contact named in the invitation. It names no email address, link or phone number.

Edited documents:

- `project_docs/ARCHITECTURE_AND_CONTRACTS.md`: the API surface is now the complete table of 11 routes with whether each needs a session.
- `docs/PRIVACY_ARCHITECTURE.md`: a "Network egress inventory" section listing only paths that exist: NCBI E-utilities (`pubmed-eutils`), ClinicalTrials.gov (`clinicaltrials-gov-v2`), the certificate authority Caddy contacts, and the Swagger assets loaded in the participant's browser on `/docs`. No Australian authority is listed because none is built.
- `docs/SOURCE_MAP.md`: a banner recording the 17 December 2026 live probe. TGA, PBS and SNOMED CT-AU / AMT remain "Not implemented".
- `docs/KNOWN_LIMITATIONS.md`: item 18, the measured live withholding rate (2 of 6 supported and 4 of 6 withheld on the fixed set; 8 of 10 withheld in the earlier unscripted sample), and item 19, retention and recovery proposed and not running. Items 12 and 14 carry dated updates.
- `deploy/README.md`: one statement corrected (see below).
- `tests/test_docs_truth.py`: 11 tests (below).

Statements found wrong or stale by the sweep, and what was done:

| Statement | Finding | Action |
|---|---|---|
| "No public trace lookup endpoint exists in alpha2" (architecture) | Superseded: the route exists since C12, needs a session and is owner-scoped | Marked superseded beside the new route table |
| API surface listed 5 routes | 6 routes were unlisted: `POST /access/session`, `POST /access/logout`, `GET /openapi.json`, `GET /docs`, `GET /v1/sources`, `GET /v1/answer-states` | Full table; a test now fails if a route is missing |
| "durable session revocation across restarts" not covered (`deploy/README.md`) | Session revocation is stored in SQLite and is durable (`session_store.py`). What is not durable is the revocation of withdrawn evidence, which is in process memory (DES-04) | Reworded to say that |
| Limitation 12: live execution blocked by network restrictions | The build environment now reaches both hosts and a live smoke ran | Dated update added |
| Limitation 14: no authentication or tenancy | Invitation sign-in exists and traces are owner-scoped; tenancy and an accounts service do not | Dated update added |

Calls made while executing the plan:

- The plan said "upgrade by image digest" and "rollback to the previous digest". The compose file builds `medical-ai:local` on the host and no registry is configured, so there is no registry digest. The runbook records the local image id and keeps the old image under the name `medical-ai:previous`, says plainly that this is not a signed or portable digest, and leaves a move to a registry to the owner.
- A rollback to an older release may not be able to read a trace database a newer release changed in place (the `owner_digest` column). That is stated as unproven, with the recovery (restore the pre-upgrade backup with the same key).
- The test that reads command names from the runbook accepts the compose service name after `--entrypoint medical-ai-admin`, because the documented restore command takes that form.
- The tester guide says the record number names a search for reporting. The page has no lookup control; the trace endpoint is reachable only through the API, so the guide does not promise a lookup.

## 3. Behaviour exercised

- **Tests seen failing first:** all 11 new tests failed before the documents existed or were edited (missing files, missing routes, missing sections).
- **Guards checked by breaking them (each restored byte for byte, then 11 passed):**

  | Break | Result |
  |---|---|
  | Remove the `GET /v1/sources` row from the route table | `test_every_api_route_is_documented` failed |
  | Add the word "verified" to the runbook | `test_new_docs_avoid_overclaiming` failed |
  | Name a command `medical-ai-admin` does not have | `test_runbook_names_only_real_commands_files_units_and_settings` failed |
  | A `docker compose` line without `--env-file` | the same test failed |
  | Rename `clinicaltrials-gov-v2` out of the egress section | `test_egress_inventory_matches_configured_connectors` failed |
  | List a PBS host as an egress path | the same test failed |
  | Put an email address in the tester guide | `test_tester_guide_invents_no_contact_details_or_links` failed |
  | Change the TGA row from "Not implemented" | `test_source_map_records_the_live_probe_without_adding_authorities` failed |

- **What the tests prove:** every route in `app.routes` is named in the architecture document; every admin command, `deploy/` path and `MEDICAL_AI_*` setting the runbook names exists; every compose line carries the env-file flag; the egress inventory names the configured connectors and no planned authority; the new documents contain no claim words; the tester guide invents no contact detail. **What they do not prove:** that any procedure works on a host, that the retention figures describe a host, or that a statement is true beyond the names and words checked.

## 4. Local check results

| Check | Result |
|---|---|
| `python -m pytest -p no:warnings` | **762 passed** (744 before this task; 755 when the task's commit was made; +7 from the review fix pass in section 6) |
| Type-safety gate (strict Pyright, influence-boundary guard) | passed, 0 errors |
| `verify_source_checksums.py`, `check_repo_hygiene.py`, `verify_package_policies.py` | passed (after the manifest update) |
| Alpha3 harness | ran; 4/4 required passed, 2 blocked, 3 unproven (unchanged) |
| `evidence_atlas_dom.cjs`, `evidence_atlas_visual.cjs`, `evidence_atlas_e2e.cjs`, `evidence_atlas_a11y.cjs` | passed |

## 5. Not done or still gated

- **No host.** Every runbook command is unproven. A first deployment, the first invitation, enabling the purge timer, creating repository secrets, the backup drill and any penetration test are the owner's, each a separate decision.
- **No contact, notification duty or owner name** is stated anywhere; the runbook and guide leave them to the owner. Whether any privacy or health-records duty applies is not assessed here.
- **Withholding is common** (D1 keeps the rule): the guide tells testers so; the rate comes from six questions on one day.
- **No per-record delete and no allowlist-entry removal command exist.** Backups are outside the 90-day purge. Log retention and off-host backups are undecided.
- HawkScan did not run: the environment has no API key, CLI or Docker daemon (blocked).
- The Australian authority kernel (C9), the high-consequence rule and the influence gate were not touched.

## 6. Final whole-branch review and fix pass

One fresh reviewer read the whole branch (`6035f82..7699a7a`, 21 commits, including the work already merged in PR #70) against the plan, the spec, the plan's Review Focus and the ledger rulings. It found **no Critical issue** and could not read another participant's record by any path it tried. Fable was the first choice for the review but needs usage credits this account does not have, so Opus 5.5 reviewed.

Fixed in one pass, each with a test seen failing first (suite 762 passed afterwards):

| Finding (re-graded by effect) | Fix | Test |
|---|---|---|
| Important: a withheld answer is saved as a second trace with a new id, which never got an owner, so the record number the page shows answered 404 to its own participant | The query route also assigns the owner to the returned answer's trace id | `test_withheld_answer_trace_is_readable_by_its_owner` |
| Important: `test_backup_contains_only_trace_table` could not fail, and a session store pointed at the trace file would have put participant ids into every backup | `backup` and `restore` refuse any file that holds a table other than `execution_traces` | `test_backup_refuses_a_database_that_also_holds_session_data`, `test_restore_refuses_a_backup_that_also_holds_session_data` |
| Important: the deploy guide said people sign in again after a restore; a trace restore never touches sessions | Reworded; rotating `MEDICAL_AI_PILOT_SESSION_SECRET` is named as the way to end every session | `test_deploy_guide_does_not_say_a_restore_signs_people_out` |
| Re-graded Minor to Important: trace ownership follows the participant id, so a hand-edited allowlist that gives an old id to a new person hands them the earlier person's trace records. The Task 4 ruling understated this | Runbook: never reuse a participant id | `test_runbook_warns_never_to_reuse_a_participant_id` |
| Re-graded Minor to Important: the runbook's patient-details step told the operator to read a trace record, which owner-only records do not allow | Step rewritten: ask the participant what the page showed, otherwise assume the wording was sent | `test_runbook_accidental_patient_steps_use_only_tools_the_runbook_documents` |
| Re-graded Minor to Important: the tester guide called records private to the participant while an operator with the file can read them | "Other testers cannot see your records; the people running the test can reach the stored records" | `test_tester_guide_does_not_overstate_record_privacy` |

Deferred as Minor, not fixed: `/docs` allows all of `cdn.jsdelivr.net` for scripts; bearer-token checks on `/v1/*` are not rate-limited and each 401 re-reads the allowlist; `backup` follows a symlinked source and `purge-traces` pointed at a wrong SQLite file adds the trace table and column to it; the keyboard check accepts any non-`none` box-shadow as a focus indicator and can pass without one; the trace directory is made 0700 only when the store creates it; the live-smoke workflow installs with `pip install -e .` rather than the lock file.

