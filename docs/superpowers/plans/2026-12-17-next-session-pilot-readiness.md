# Pilot readiness (next session) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take the shareable test build (PR #70) from "runs locally" to "ready for the owner to decide on inviting testers": a repeatable live-source smoke, hardened and retained trace data, automated accessibility checks, and a runbook and tester guide. No owner gate is crossed.

**Architecture:** Builds on branch `claude/modest-newton-f2bypr` (draft PR #70). Four build tasks (C15, C14, C13, C16) are independent of each other. Each ends with its own evidence record and STATUS banner. One task (trace ownership) runs only after written owner approval. Safety logic, the authority kernel and policies are not touched.

**Tech Stack:** Python 3.12, FastAPI, SQLite, httpx; Node 22 with Playwright 1.56.1, jsdom 26.1.0 and axe-core 4.14.1 (latest release, 16 Nov 2026); GitHub Actions; Caddy 2.10.2 (unchanged).

**Spec:**
- `project_docs/plans/2026-11-11-full-app-build-plan.md`: C13–C16 contracts, global constraints and the standard check sequence.
- `docs/superpowers/specs/2026-12-17-user-app-and-api-design.md`.
- Handover state: `project_docs/evidence/user-app-shareable-build-20261217/README.md`.

## State at handover (17 December 2026)

- **PR #70** (draft): CI `container-smoke` failed on `1f28e38`. The fix (`ed1a445`, compose `--env-file` plus regression tests) is pushed; its CI result is pending.
- **Local checks:** 681 pytest passed; strict typing, checksums (168 files), hygiene, policy parity, DOM, visual and e2e checks passed. Alpha3: 4/4 required, 2 blocked, 3 unproven.
- **Live sources executed (small sample):** 10 synthetic questions; both connectors answered in about 1 s with no errors. 2 answers were supported and 8 withheld by the high-consequence rule (`engine.py:282`, `claims.py:14`): one retrieved sentence classed high-consequence withholds the whole answer.
- **Open items not to touch:** PRs #65 and #66 (DES-04, security hold). Issue #53 (A3 revocation) and issue #5 (pre-release gate) are owner work. Issue #54 (DES-03 remainder) is partly addressed by Task 2's retention work; link it, don't close it.
- **Session environment:** "medical-ai", allowing `eutils.ncbi.nlm.nih.gov` and `clinicaltrials.gov`. Its setup script is unproven until a fresh session starts on it.

## Global Constraints

- Evidence vocabulary only: `proposed, generated, inspected, executed, passed, verified, blocked, unproven`. A green run is not verification; a packaged artifact is not deployed.
- `provenance/SOURCE_SHA256SUMS` lists every tracked file under `src/`, `tests/`, `policies/`, `prompts/`, `evals/`, plus `pyproject.toml`, `deploy/*`, `Dockerfile`, bound docs and evidence READMEs.
  - Update it by hand with `sha256sum`, sorted with `LC_ALL=C sort -k2`. Never commit a generator.
- New Python modules go into the `[tool.pyright] include` list (strict). No `Any`, `cast` or `# type: ignore` in guarded files.
- Do not edit `authority.py`, `authority_policy.py`, the `authority_resolver.py` mapping dicts or any `*-v0.2.yaml` (C9 is owner-gated).
- Do not change the high-consequence rule, the verifier or the influence gate (owner decision D1).
- Settings are read lazily per call; `import medical_ai.api` must succeed with no environment.
- No PHI, tokens, secrets or real participant data in code, fixtures, logs, CI artifacts or PR text. Synthetic only.
- Logs, error bodies and artifacts never contain question text, answer text, passages, cookies, tokens or `Authorization` values.
- The page uses `textContent` only (no `innerHTML`). Inline script or style changes must keep the hash-based CSP in step (`security_headers.py`); the e2e run fails on a stale hash.
- Every behaviour change has a regression test seen failing first. Never weaken, skip or quarantine a test.
- Each task ends with:
  - `project_docs/evidence/<topic>-<YYYYMMDD>/README.md`, with headings 1 defect/preconditions, 2 what was implemented, 3 behaviour exercised, 4 local check results, 5 not done / still gated;
  - a dated STATUS.md banner.

  Public, pilot, commercial and clinical release remain **NO-GO** in every record.
- Standard check sequence before every push (all exit 0; record the pytest count before and after):
  ```bash
  python scripts/verify_source_checksums.py && python scripts/check_repo_hygiene.py
  python -m pip install -e '.[dev]'
  python scripts/run_type_safety_gate.py --json-out /tmp/type-safety.json
  python -m pytest -p no:warnings
  python -m medical_ai.evals.alpha3_evidence_fidelity --json-out /tmp/alpha3.json
  python -m compileall -q src && python -c 'import medical_ai.api, medical_ai.engine, medical_ai.schemas'
  python scripts/verify_package_policies.py
  NODE_PATH=<node_modules> node scripts/evidence_atlas_dom.cjs && node scripts/evidence_atlas_visual.cjs && node scripts/evidence_atlas_e2e.cjs
  ```

## Owner decision gates (ask; record the owner's words and date in the task's evidence README)

| Gate | Question for the owner | Recommendation | Blocks |
|---|---|---|---|
| **D1** | On live sources, 8 of 10 answers were withheld. Keep the whole-answer rule, show checked lower-consequence claims while withholding high-consequence ones individually, or fund a dedicated high-consequence verification path? | Keep it for the first testers, and tell them plainly in the tester guide (Task 5). The other two options change a safety invariant and need intended-purpose review, regression tests and validation. | Nothing in this plan; Task 1's engine report measures the rate |
| **D2** | Should a trace record be readable only by the participant whose search made it? | Yes (Task 4) | Task 4 |
| **D3** | Trace retention default? | 90 days, as proposed in C14 | Enabling the purge timer on a host |
| **C9** | Australian authority kernel | Not in this plan | Owner approval |
| **P5** | Hosting, deployment, invitations, pen test, A3/A4, release | Not in this plan | Owner approval |

## Review Focus

1. **A smoke artifact leaks text or a key.** The live-smoke JSON or log contains a query, a passage or the NCBI API key. Expect counts and status classes only. Pinned by Task 1: `test_output_never_contains_query_or_passage_text`, `test_api_key_never_in_output`.
2. **A restore brings back old access state.** Restoring a backup revives a signed-out session or undoes a revocation. Expect backups to cover the trace database only; sessions and the allowlist are never restored by the tool. Pinned by Task 2: `test_backup_contains_only_trace_table`, `test_restore_refuses_existing_target`.
3. **Existing trace files are mishandled.** SQLite created today's trace files 0644, so refusing them would break every existing install, while symlinks must never be followed. Expect our own regular file tightened to 0600; a symlink, a non-regular file or another user's file refused; and readiness reporting `trace_store: false` instead of a crash. Pinned by Task 2: `test_existing_group_readable_db_is_tightened_to_0600`, `test_trace_store_refuses_symlinked_db`, `test_readiness_false_for_unsafe_trace_db`.
4. **Bad purge input.** A naive datetime or a non-positive day count deletes the wrong rows. Expect `ValueError` or exit 2, with nothing deleted. Pinned by Task 2: `test_delete_older_than_requires_aware_cutoff`, `test_cli_purge_rejects_non_positive_days`.
5. **Keyboard focus goes astray.** After a search or tab switch, focus lands on a hidden element or shows no focus ring. Expect every focused element to be visible with a visible indicator. Pinned by Task 3's keyboard walkthrough assertions.

---

### Task 0: PR #70 follow-through (no new product code)

- [ ] **Step 1: Read the PR's CI on its current head**

  Run: `gh api repos/Subzteveo/Medical-AI/pulls/70 --jq .head.sha`, then `gh api "repos/Subzteveo/Medical-AI/commits/<sha>/check-runs" --jq '.check_runs[]|"\(.name) \(.conclusion)"'`.
  Expected: every check reports `success`.
  If `container-smoke` or any other check fails: read the job log (`gh api repos/Subzteveo/Medical-AI/actions/jobs/<id>/logs`), use superpowers:systematic-debugging, fix the root cause with a regression test, run the check sequence and push.
- [ ] **Step 2: Choose the base**

  If PR #70 is merged, start from `main`. If not, build on the PR #70 head and write "Depends on #70" in every PR body. Never merge or mark #70 ready yourself.
- [ ] **Step 3: Collect owner answers**

  Ask for D1–D3 once, in one message. Proceed with Tasks 1–3 and 5 while waiting; Task 4 waits for D2.

### Task 1: C15 live-source smoke (CLI, cases, manual workflow)

**Files:**
- Create: `src/medical_ai/evals/live_source_smoke.py`, `evals/live/smoke-cases-v0.1.json`, `.github/workflows/live-source-smoke.yml`, `tests/test_live_source_smoke.py`
- Modify: `pyproject.toml` (pyright include), `provenance/SOURCE_SHA256SUMS`

**Interfaces:**
- Consumes:
  - `api.build_connectors() -> dict[str, EvidenceConnector]`, keyed `biomedical_literature` and `clinical_trial_registry`;
  - each connector's `name: str` and `async search_and_fetch(query: str, limit: int = 5) -> tuple[list[SourceRecord], list[Passage]]`;
  - `planner.is_patient_specific_or_identifying(text: str) -> bool`;
  - the `EvidenceEngine(...)` construction used by `api.build_engine()`, with a throwaway `SQLiteTraceStore`.
- Produces:
  - `SmokeCase(case_id: str, source_class: Literal["biomedical_literature", "clinical_trial_registry"], query: str)`, frozen;
  - `load_cases(path: Path) -> list[SmokeCase]`: rejects unknown keys, duplicate ids, empty queries and any query the PHI check flags;
  - `ConnectorResult(case_id, connector, status: Literal["ok", "empty", "error"], http_status_class: Literal["2xx", "4xx", "5xx", "network", "none"], record_count: int, elapsed_ms: int)`;
  - `EngineResult(case_id, final_status: str, claim_count: int, source_count: int, connectors_used: list[str], elapsed_ms: int)`;
  - `async probe_connector(case, connector) -> ConnectorResult` and `async probe_engine(case, engine) -> EngineResult`;
  - `main(argv: Sequence[str] | None = None) -> int`, with `--cases PATH`, `--json-out PATH` and `--through-engine`.

  Output: `{"schema": "live-source-smoke/1", "generated_at": iso, "connectors": [...], "engine": [...]}`. Exit 0 when no connector result is `error`, else 1. The engine's trace store lives in a fresh temp directory with a run-time HMAC key; the configured `MEDICAL_AI_TRACE_DB` is never opened.

- [ ] **Step 1: Write the failing tests** (`tests/test_live_source_smoke.py`, fake connectors only, no network)

  ```python
  def test_output_never_contains_query_or_passage_text(tmp_path, capsys): ...
      # fake returns a passage "SYNTH-PASSAGE-7731"; case query "SYNTH-QUERY-4410"
      assert "SYNTH-QUERY-4410" not in out_json and "SYNTH-PASSAGE-7731" not in out_json + captured.out + captured.err
  def test_api_key_never_in_output(tmp_path, monkeypatch, capsys): ...   # NCBI_API_KEY="SYNTH-KEY-9902" absent everywhere
  def test_http_error_maps_to_status_class(): ...  # HTTPStatusError(503) -> ("error","5xx"); ConnectError -> ("error","network"); main() == 1
  def test_empty_result_is_empty_not_error(): ...  # ([], []) -> status "empty", "2xx"; main() == 0
  def test_cases_file_is_synthetic_and_valid(): ...  # real file: >=2 cases per source class, unique ids, PHI check False for all
  def test_load_cases_rejects_duplicates_unknown_keys_and_identifying_text(tmp_path): ...
  def test_through_engine_reports_status_without_text(tmp_path): ...  # final_status in {s.value for s in AnswerStatus}
  def test_engine_never_opens_configured_trace_db(tmp_path, monkeypatch): ...  # MEDICAL_AI_TRACE_DB sentinel path not created
  def test_live_smoke_workflow_is_manual_only(): ...
      # PyYAML parses the `on:` key as True: wf[True] == {"workflow_dispatch": ...}; permissions == {"contents": "read"};
      # uses actions/upload-artifact; the text references secrets.NCBI_EMAIL and secrets.NCBI_API_KEY, never a literal key
  ```
- [ ] **Step 2: Run them and confirm they fail.** `python -m pytest -p no:warnings tests/test_live_source_smoke.py -q` → FAIL (module not found).
- [ ] **Step 3: Implement the module, cases file and workflow.**
  - Cases file `{"schema": "live-smoke-cases/1", "cases": [...]}` holds this session's questions, so its results are comparable:
    - `lit-01` "What is the function of insulin in glucose metabolism?"
    - `lit-02` "What is the global prevalence of type 2 diabetes in adults?"
    - `lit-03` "What is known about sleep duration and academic performance in university students?"
    - `lit-04` "How is iron deficiency anaemia defined in women of reproductive age?"
    - `trial-01` "Find clinical trials of exercise for knee osteoarthritis"
    - `trial-02` "Are there recruiting clinical trials on sleep and memory in older adults?"
  - Probe the cases sequentially, with a 1.5 s pause between them (NCBI's limit without a key is 3 requests per second).
  - Workflow: `workflow_dispatch` only, with input `through_engine` (boolean, default true); Python 3.12; `pip install -e .`; secrets passed as environment `NCBI_EMAIL` and `NCBI_API_KEY` (both optional; creating them is the owner's action); upload the JSON with `retention-days: 30`. Not a required check.
- [ ] **Step 4: Run the tests and confirm they pass,** then run the module live from this environment (both hosts are allowed): `python -m medical_ai.evals.live_source_smoke --cases evals/live/smoke-cases-v0.1.json --json-out /tmp/live.json --through-engine`. Record the counts as `executed` live evidence (never as validation) and compare them with the handover sample (2 supported, 8 withheld).
- [ ] **Step 5: Check sequence, manifest, evidence README (`live-source-smoke-<date>`), STATUS banner, commit.**

### Task 2: C14 trace database hardening, retention, backup and restore

**Files:**
- Modify: `src/medical_ai/trace_store.py`, `src/medical_ai/admin_cli.py`, `deploy/README.md`, `project_docs/RELEASE_AND_OPERATIONS.md`, `docs/PRIVACY_ARCHITECTURE.md`, `tests/test_deploy_assets.py`
- Create: `deploy/medical-ai-purge.service`, `deploy/medical-ai-purge.timer`, `tests/test_trace_retention.py`

**Interfaces:**
- Produces:
  - `class TraceStoreUnavailable(RuntimeError)`.
  - `SQLiteTraceStore.__init__` opens the file with `os.O_CREAT | os.O_RDWR | O_NOFOLLOW`, mode `0o600`, before connecting, with the parent created at `0o700`. It refuses (raises `TraceStoreUnavailable`, file unchanged) a symlink, a non-regular file, or a file whose `st_uid != os.geteuid()`. It tightens our own regular file to `0o600` with `os.fchmod`.

    *My call, against the session store's refuse rule:* SQLite created every existing trace file 0644, and refusing them would break current installs.
  - `SQLiteTraceStore.delete_older_than(self, cutoff: datetime) -> int`: raises `ValueError` for a naive cutoff; compares parsed timestamps in UTC; returns the number of rows deleted.
  - New admin commands, registered without the shared `--allowlist` helper:
    - `backup --trace-db FILE --out FILE`: `sqlite3.Connection.backup` into a new file created `O_EXCL | O_NOFOLLOW`, mode 0600; refuses an existing `--out`.
    - `restore --backup FILE --trace-db FILE`: refuses an existing target; requires `PRAGMA integrity_check` == `ok` and an `execution_traces` table; writes 0600.
    - `purge-traces --trace-db FILE --older-than-days N`: N is an int ≥ 1, otherwise exit 2; prints `{"deleted": n}`.

  **Deliberate narrowing of the C14 contract ("both DBs"):** backups cover the trace database only. Restoring sessions would revive signed-out sessions, and restoring an old allowlist would undo later revocations. The runbook (Task 5) tells operators to copy the allowlist separately, with that warning.
  - Units:
    - `deploy/medical-ai-purge.service`: oneshot, running `docker compose --env-file /etc/medical-ai/medical-ai.env -f /opt/medical-ai/deploy/docker-compose.yml exec -T app medical-ai-admin purge-traces --trace-db /var/lib/medical-ai/medical_ai_traces.sqlite3 --older-than-days 90` (the path is the Dockerfile's `MEDICAL_AI_TRACE_DB`).
    - `deploy/medical-ai-purge.timer`: `OnCalendar=daily`, `Persistent=true`, `RandomizedDelaySec=1h`.
    - Docs mark 90 days as proposed, pending D3, and say the timer is not enabled without owner approval.

- [ ] **Step 1: Write the failing tests** in `tests/test_trace_retention.py`:
  - `test_new_trace_db_is_created_0600`: mode == 0o600.
  - `test_existing_group_readable_db_is_tightened_to_0600`
  - `test_trace_store_refuses_symlinked_db`: raises; target mode and bytes unchanged.
  - `test_trace_store_refuses_db_owned_by_another_user`: monkeypatch `os.geteuid`.
  - `test_readiness_false_for_unsafe_trace_db`: `readiness_checks()["trace_store"] is False` with a symlinked path.
  - `test_delete_older_than_removes_only_older_rows`: rows at now−100 d, now−91 d and now−1 d with a cutoff of now−90 d → returns 2; the newest row is still readable.
  - `test_delete_older_than_requires_aware_cutoff`
  - `test_cli_purge_rejects_non_positive_days`: `0` and `-3` → exit 2; row count unchanged.
  - `test_cli_purge_reports_count`
  - `test_cli_backup_creates_0600_copy_and_refuses_existing_out`
  - `test_backup_contains_only_trace_table`: `sqlite_master` names == {"execution_traces"}.
  - `test_restore_refuses_existing_target`
  - `test_restore_refuses_corrupt_backup`
  - `test_backup_restore_round_trip_keeps_trace_lookup`: `get(trace_id)` equal before and after.

  In `tests/test_deploy_assets.py`:
  - `test_purge_units_run_daily_against_the_container_trace_path`: the unit's path equals the Dockerfile's `MEDICAL_AI_TRACE_DB`; the timer has `OnCalendar=daily` and `Persistent=true`.
  - `test_operator_guide_compose_commands_read_the_environment_file` must still pass (it covers any new compose line).
- [ ] **Step 2: Run them and confirm they fail** for the stated reasons.
- [ ] **Step 3: Implement** the interfaces above; keep the existing `save`/`get` payload unchanged.
- [ ] **Step 4: Run the tests and confirm they pass;** then run the full check sequence (the e2e server and the launcher create trace databases, so they exercise the new file mode).
- [ ] **Step 5: Docs, manifest, evidence README (`trace-retention-<date>`), STATUS banner, commit.** In the PR body, link issue #54 as "partly addressed (retention only)".

### Task 3: C13 accessibility automation

**Files:**
- Create: `scripts/evidence_atlas_a11y.cjs`, and `scripts/evidence_atlas_server.cjs`, exporting `startServer(): Promise<{ url: string, token: string, stop(): Promise<void> }>` and moved out of `scripts/evidence_atlas_e2e.cjs`, which then imports it.
- Modify: `scripts/evidence_atlas_e2e.cjs`, `.github/workflows/evidence-atlas-visual.yml` (`npm install` adds `axe-core@4.14.1`; a new step runs the script; `paths` adds both new scripts; the artifact adds `/tmp/medical-ai-evidence-atlas-a11y/`), `src/medical_ai/static/index.html` and `api.py` `ACCESS_PAGE` (only to fix violations found).

**Interfaces:** a JSON report at `/tmp/medical-ai-evidence-atlas-a11y/report.json`: `{axe_version, pages: [{name, violations: [{id, impact, nodes}]}], keyboard: {...}, reflow: {...}}`.

- [ ] **Step 1: Write the script.** It runs against the real app via `startServer()`. Only the test browser context sets `bypassCSP: true`, so it can inject `axe-core/axe.min.js`; say in the file header that the app's CSP is unchanged.
  - **axe:** run with tags `wcag2a, wcag2aa, wcag21a, wcag21aa, wcag22aa` on six pages: the access page (signed out), Search (empty), a supported result, a withheld result, How it works, and Sources. The run fails on any `serious` or `critical` violation and records all of them.
  - **Keyboard:** from a fresh workbench, Tab visits, in order: the three tabs (Search, How it works, Sources), the question field, the role selector and the submit button. After a search it reaches the evidence passport summary and sign-out. Each focused element must be visible (non-zero box, not `hidden`) and show an indicator: computed `outline-style` not `none` with width > 0, or a non-`none` `box-shadow`.
  - **Reflow:** at 320 CSS px wide (WCAG 1.4.10) and at 640 px (200% of 1280), `scrollWidth <= innerWidth` on every page above.
  - The page has no dark colour scheme, so the contract's "both colour schemes" becomes the reflow checks. Do not add a theme.
- [ ] **Step 2: Run it and confirm it fails or reports.** Record every violation found before any fix (this is the "failing first" evidence).
- [ ] **Step 3: Fix the violations** in `index.html` or `ACCESS_PAGE` with `textContent`-only code. Update the CSP hashes if an inline script or style changes.
- [ ] **Step 4: Run the a11y, DOM, visual and e2e scripts,** then the check sequence; all pass.
- [ ] **Step 5: Evidence README (`accessibility-automation-<date>`)** listing violations found and fixed. State that there is **no WCAG conformance claim** and that real assistive-technology testing remains unproven. Then the STATUS banner and commit.

### Task 4: Trace records readable only by their owner (**only after D2 approval**)

**Files:**
- Modify: `src/medical_ai/trace_store.py`, `src/medical_ai/api.py`, `tests/test_trace_endpoint.py`, `project_docs/ARCHITECTURE_AND_CONTRACTS.md` (close the open question)

**Interfaces:**
- Consumes: Task 2's `SQLiteTraceStore`; `require_pilot_participant` / `rate_limited_participant` (participant has `participant_id`); the key source used by `engine._digest_query` (`engine.py:50`).
- Produces:
  - `trace_owner_digest(participant_id: str) -> str` in `trace_store.py`: `"hmac-sha256:" + HMAC-SHA256(key, "trace-owner:" + participant_id)`.
  - Schema: column `owner_digest TEXT`, added when `PRAGMA table_info` lacks it.
  - `assign_owner(self, trace_id: str, owner_digest: str) -> None`: sets the owner only while it is NULL; never overwrites.
  - `get(self, trace_id: str, *, owner_digest: str) -> dict | None`: `None` unless the stored owner equals the argument; legacy rows with a NULL owner return `None`.
  - `api.py`: the query route calls `assign_owner` right after `engine.answer` (no engine change). The trace route passes the caller's digest; a mismatch returns the identical 404 `{"detail":"Trace not found"}` with `no-store`. `TraceRecordView` stays at exactly 21 keys.

- [ ] **Step 1: Write the failing tests:**
  - `test_owner_can_read_own_trace`
  - `test_trace_lookup_by_another_participant_is_404_identical_body`: same status, body and headers as an unknown id.
  - `test_legacy_trace_without_owner_is_404`
  - `test_trace_view_never_exposes_owner_digest`
  - `test_owner_digest_differs_from_query_digest_of_same_text`
  - `test_assign_owner_never_overwrites`
- [ ] **Step 2: Confirm they fail. Step 3: Implement. Step 4: Confirm they pass, then the full check sequence plus the e2e script** (the researcher download and trace lookup still work for the signed-in owner).
- [ ] **Step 5: Docs, manifest, evidence README (`trace-ownership-<date>`, quoting the D2 approval), STATUS banner, commit.**

### Task 5: C16 runbook, data inventory, tester guide and truth sweep

**Files:**
- Create:
  - `project_docs/RUNBOOK.md`: start and stop; upgrade by image digest; rollback to the previous digest; secret rotation; invitation lifecycle; incident handling and quarantine of accidental PHI; trace backup and restore drill; allowlist copy with the revocation warning.
  - `docs/PILOT_DATA_INVENTORY.md`: per data class, its purpose, location, access, retention and deletion.
  - `docs/TESTER_GUIDE.md`. *My call: the user's goal is sharing with testers.* It covers: research and learning only; never enter patient details; what a withheld answer means and that it will be common (D1); how to download a result; "report problems to the contact named in your invitation". No invented contact details.
- Modify: `docs/SOURCE_MAP.md`, `docs/KNOWN_LIMITATIONS.md` (the live withholding rate), `docs/PRIVACY_ARCHITECTURE.md`, `project_docs/ARCHITECTURE_AND_CONTRACTS.md` (the full API surface), `STATUS.md`, `PROJECT_INDEX.md`, the manifest.
  - The PRIVACY_ARCHITECTURE egress inventory lists only egress that exists: NCBI E-utilities, ClinicalTrials.gov, the ACME certificate authority used by Caddy, and the Swagger UI CDN if `/docs` still loads one (check). PBS and TGA are not listed until C9.
- Test: `tests/test_docs_truth.py`.

- [ ] **Step 1: Write the failing tests:**
  - `test_every_api_route_is_documented`: each `app.routes` path with an `include_in_schema` route appears in `ARCHITECTURE_AND_CONTRACTS.md`.
  - `test_new_docs_avoid_overclaiming`: no match for `verified|validated|approved for clinical|\bsafe\b` in RUNBOOK, PILOT_DATA_INVENTORY and TESTER_GUIDE.
  - `test_tester_guide_warns_against_patient_details_and_explains_withheld_answers`
  - `test_egress_inventory_matches_configured_connectors`: every connector `name` from `build_connectors()` appears in PRIVACY_ARCHITECTURE.
- [ ] **Step 2: Confirm they fail. Step 3: Write the docs and the sweep, classifying every statement with the evidence vocabulary. Step 4: Confirm they pass, then the check sequence.**
- [ ] **Step 5: Evidence README (`runbook-truth-sweep-<date>`), STATUS banner, commit.** Open the PR as a draft, then stop and report.

---

## Handover prompt for the next session (paste as the first message)

> You are the Medical AI coding agent for `Subzteveo/Medical-AI`. Read in order: `AGENTS.md`, `README.md`, `project_docs/NORTH_STAR.md`, `project_docs/STATUS.md` (top banner), `project_docs/evidence/user-app-shareable-build-20261217/README.md`, then this plan, `docs/superpowers/plans/2026-12-17-next-session-pilot-readiness.md`, and the C13–C16 sections of `project_docs/plans/2026-11-11-full-app-build-plan.md`.
>
> Start with Task 0. Check PR #70's CI on its current head and fix any failure at its root, with a regression test. Then ask me the three owner questions D1–D3 in one short message, and continue without waiting: Task 1 (live-source smoke), Task 2 (trace hardening and retention), Task 3 (accessibility), then Task 5 (runbook and tester guide). Do Task 4 only if I approve D2 in writing.
>
> Execute with superpowers:executing-plans. For each task: write the failing tests and show them failing; implement the narrowest change; run the plan's standard check sequence and report real counts; update the checksum manifest by hand; write the evidence README and STATUS banner; commit; push to the branch this session assigns; keep the PR a draft. When every task is done, run a whole-branch code review and fix what it confirms.
>
> Binding rules:
> - Use only the evidence words proposed / generated / inspected / executed / passed / verified / blocked / unproven.
> - Never change the high-consequence rule, verifier, influence gate, authority files or `*-v0.2.yaml` policies.
> - Never weaken or skip a test.
> - No PHI, secrets or question text in code, logs, artifacts or PR text.
> - Deployment, invitations, enabling timers on a host, repository secrets, merging, pen testing and release are mine to decide: list them as gated and stop.
>
> If a precondition is missing or CI is red on `main`, record it as BLOCKED with the evidence and stop at that gate.
>
> Report at the end in this order: Decision → Why → Current files and source of truth → Stop rule → Status (canonical or not) → Next concrete action, plus the PR link and every check with pass/fail counts.
