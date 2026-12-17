# User app and API — shareable test build: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Evidence Atlas app and API fault-free in a real browser, safe to put behind a shared link (C5 and C6), more inspectable (C10 to C12), runnable locally with one command, and self-hostable (C7).

**Architecture:** One FastAPI process with a static single-page `index.html`. New read-only endpoints sit behind the existing pilot gate. A new committed browser check runs the real app with synthetic connectors in Chromium, so CSP or API wiring faults that jsdom cannot see fail a test. Chunks are separate commits on `claude/modest-newton-f2bypr` and land in one draft PR.

**Tech stack:** Python 3.12, FastAPI 0.128.2, uvicorn 0.48.0, pydantic 2.13.4, pytest 9.0.2, pyright 1.1.414 strict, Node 22 with Playwright and jsdom 26 (installed outside the repository), Caddy 2, systemd. No new runtime dependencies.

**Spec:** `docs/superpowers/specs/2026-12-17-user-app-and-api-design.md`. The chunk contracts are in `project_docs/plans/2026-11-11-full-app-build-plan.md` (C5, C6, C7, C10, C11a, C11b, C12). Read both.

## Global Constraints

- Global constraints of the full build plan apply verbatim. The key ones:
  - **Manifest:** update `provenance/SOURCE_SHA256SUMS` by hand with `sha256sum`, kept in `LC_ALL=C` sort.
  - **Policy mirrors:** stay byte-identical.
  - **Pyright:** new modules go into the pyright strict `include`.
  - **Settings:** read lazily, and `import medical_ai.api` works with no env.
  - **Logs:** never contain question text, answer text, cookies, tokens or `Authorization` values.
  - **Owner-gated files:** never edit `authority.py`, `authority_policy.py`, the resolver mapping dicts or any `*-v0.2.yaml`.
- Evidence vocabulary only: proposed, generated, inspected, executed, passed, verified, blocked, unproven.
- User-facing copy for answer states and sources never contains "verified", "validated", "approved for clinical" or the word "safe" (word-boundary match).
- Every UI change keeps textContent-only rendering, `appendSourceLink`/`safeSourceUrl` for links, and the provenance hold when `validateResponse` fails.
- Synthetic fixtures only; no PHI, tokens or secrets in the repository, logs, PR text or CI artifacts.
- Standard check sequence (build plan) runs before each commit. pytest count must be ≥ 624, the baseline at `6035f82`.
- UI checks run with `NODE_PATH` pointing at an out-of-repo `node_modules` that has `jsdom@26` and `playwright`:
  - `node scripts/evidence_atlas_dom.cjs`;
  - `node scripts/evidence_atlas_visual.cjs`;
  - from Task 1, `node scripts/evidence_atlas_e2e.cjs`.

## Review Focus

1. **CSP breaks the real page** (the inline script hash goes stale after an edit), so the page renders but nothing works. Pinned by Task 1's e2e check plus Task 2's `test_csp_hashes_match_current_inline_blocks`. The e2e fails on any console CSP violation.
2. **A rate limiter keyed on spoofable or shared input** locks every tester out, or lets one tester exhaust another. Pinned by Task 3's `test_spoofed_forwarded_for_ignored_without_trusted_proxy` and `test_participant_a_exhausted_while_b_allowed`.
3. **A tester sees a 429 or expired session as a generic failure** and retries in a loop. Pinned by Task 3's DOM case: a 429 shows "Too many searches. Wait a minute, then try again." and the submit button re-enables.
4. **The Sources tab shows "Searchable now" for a connector the resolver would deny.** Pinned by Task 4's `test_status_derives_from_resolver_mapping`.
5. **The local launcher exposes the app off-machine, or leaks the invite in a URL or log.** Pinned by Task 8's `test_refuses_non_loopback_host` and `test_invite_printed_once_and_never_in_url`.

---

### Task 1: Browser QA fixes and a committed end-to-end check of the real app

QA found one fault on 17 Dec. `.footer{padding:28px 0 40px}` overrides `.shell`'s horizontal padding, so the footer text touches the viewport edge on desktop and mobile.

**Files:**
- Create:
  - `tests/e2e_app_server.py`: runs the real `medical_ai.api:app` with `FakePubMedConnector`/`FakeTrialConnector` and temp state. It prints `READY <port>` and reads the invite code from env `MEDICAL_AI_E2E_TOKEN`.
  - `scripts/evidence_atlas_e2e.cjs`.
- Modify:
  - `src/medical_ai/static/index.html` (footer padding);
  - `src/medical_ai/api.py`: extract `build_connectors() -> dict[str, EvidenceConnector]` from `build_engine()`. `build_engine` calls it, so tests that patch `build_engine` keep working.
  - `.github/workflows/evidence-atlas-visual.yml`: run the e2e script after the visual script.

**Interfaces:**
- Produces:
  - `api.build_connectors()`, used by Task 4.
  - `scripts/evidence_atlas_e2e.cjs`. It spawns `python tests/e2e_app_server.py`, signs in through the access page, and runs the three fixture questions (supported, dose, TGA) in each mode. It checks tabs, sign-out and post-sign-out 401, at 1280×900 and 390×844.
  - Failure rules: the script fails on any `pageerror`, any console error other than the expected 401 resources, or a CSP violation message. It also fails on horizontal overflow, or footer text closer than 12px to the viewport edge.

- [ ] Step 1: write `scripts/evidence_atlas_e2e.cjs` and `tests/e2e_app_server.py`, including the footer-inset assertion `footer.getBoundingClientRect` of the first span `left >= 12`.
- [ ] Step 2: run `node scripts/evidence_atlas_e2e.cjs`. Expected: FAIL on the footer inset.
- [ ] Step 3: change `.footer` to `padding-top:28px;padding-bottom:40px`, and add `build_connectors()`.
- [ ] Step 4: run the e2e, DOM and visual scripts, then `python -m pytest`. Expected: all pass.
- [ ] Step 5: update the manifest for changed `src/` and `tests/` files, then commit `fix(ui): keep footer inside page padding; add real-app browser check`.

### Task 2: C5 security headers

**Files:**
- Create:
  - `src/medical_ai/security_headers.py` (pyright strict);
  - `tests/test_security_headers.py`.
- Modify:
  - `src/medical_ai/api.py` (header middleware);
  - `pyproject.toml`;
  - `project_docs/SECURITY_PRIVACY.md`;
  - `docs/PRIVACY_ARCHITECTURE.md` (Swagger CDN egress for `/docs`).

**Interfaces:**
- Produces:
  - `inline_block_hashes(document: str, tag: Literal["script","style"]) -> tuple[str, ...]`: base64 sha256 of each inline block's exact text content.
  - `app_content_security_policy(*documents: str) -> str`: the build plan's C5 policy string, with `script-src` and `style-src` listing the `'sha256-…'` of every inline block across the documents. Built once at import from `index.html` and `ACCESS_PAGE`.
  - `DOCS_CONTENT_SECURITY_POLICY: str`: relaxed for Swagger's assets at `https://cdn.jsdelivr.net` and its inline bootstrap script. It keeps `frame-ancestors 'none'`, `base-uri 'none'` and `connect-src 'self'`.
  - `baseline_headers(*, hsts: bool) -> dict[str, str]`. It sets nosniff, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY` and `Permissions-Policy: camera=(), microphone=(), geolocation=()`. When `hsts` is true it also sets `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
- Middleware: every response gets the baseline headers, plus CSP (`DOCS_CONTENT_SECURITY_POLICY` for `/docs`, otherwise the app policy). `hsts` is `trusted_proxy_count > 0`, read per request.

- [ ] Step 1: write tests.
  - `test_headers_on_every_route`: for `/`, `/access/session`, `/v1/evidence/query` and `/health`, each baseline header is present, and the CSP starts `default-src 'none'`.
  - `test_csp_hashes_match_current_inline_blocks`: recompute hashes from `STATIC_DIR/index.html` and `api.ACCESS_PAGE`; each `'sha256-…'` is in the header.
  - `test_hsts_absent_without_proxy_and_present_with_proxy`, using monkeypatch `MEDICAL_AI_TRUSTED_PROXY_COUNT=1`.
  - `test_docs_policy_is_separate`: the `/docs` CSP contains `cdn.jsdelivr.net`, and the `/` CSP does not.
  - `test_no_unsafe_inline_in_app_policy`.
- [ ] Step 2: run `pytest tests/test_security_headers.py`. Expected: FAIL with an import error.
- [ ] Step 3: implement the module and middleware.
- [ ] Step 4: run the tests plus the e2e, which proves the real page works under the CSP. Expected: PASS, with no CSP console violations.
- [ ] Step 5: update the manifest and pyright include, then commit `feat(api): security headers with hashed inline CSP (C5)`.

### Task 3: C6 rate limiting

**Files:**
- Create:
  - `src/medical_ai/ratelimit.py` (pyright strict);
  - `tests/test_ratelimit.py`.
- Modify:
  - `src/medical_ai/api.py`;
  - `tests/conftest.py` (autouse `api.reset_rate_limiters()`);
  - `src/medical_ai/static/index.html` (429 copy);
  - `scripts/provenance_test_cases.cjs` or `scripts/evidence_atlas_dom.cjs` (a 429 case);
  - `project_docs/SECURITY_PRIVACY.md`.

**Interfaces:**
- Produces: exactly the build plan's C6 block: `RateLimitPolicy`, `RateLimitDecision`, `TokenBucketLimiter(policy, *, clock=time.monotonic, max_keys=10_000).acquire(key)`, `client_ip_key(request, trusted_proxy_count)` and `participant_key(request)`.
- `api.reset_rate_limiters() -> None` clears the cache.
- Limiters are cached per `(name, capacity, refill)`, so settings changes in tests take effect.
- Policies:
  - access: capacity = `access_per_minute`, refill = `access_per_minute/60`, keyed by IP;
  - query: capacity = `min(10, query_per_minute)`, refill = `query_per_minute/60`, keyed by participant after `require_pilot_participant`.
- The `MEDICAL_AI_RATE_LIMIT_ENABLED=false` setting bypasses both limiters.
- Denial: status 429, body exactly `{"detail": "Too many requests"}`, with headers `Retry-After: <int>` and `Cache-Control: no-store`.
- UI: a 429 on `/v1/evidence/query` shows `Too many searches. Wait a minute, then try again.`. On the access page it shows `Too many attempts. Wait a minute, then try again.`.

- [ ] Step 1: write the build plan's C6 tests.
  - Limiter tests (fake clock): capacity 3, so the 4th call is denied, and refill restores; `test_spoofed_forwarded_for_ignored_without_trusted_proxy`; proxy count 1 and 2 select `XFF[-count]`; invalid IP falls back; the eviction bound holds.
  - API tests: `test_11th_access_session_is_429_constant_body` (the body has no token and no host); `test_participant_a_exhausted_while_b_allowed`; `test_unauthenticated_query_is_401_not_429` (12 unauthenticated calls, all 401); `test_disabled_flag_bypasses`.
- [ ] Step 2: run them. Expected: FAIL.
- [ ] Step 3: implement and wire. Add the DOM case: a mocked fetch returning `{ok:false,status:429}` shows the 429 copy, and `#submit` is not disabled.
- [ ] Step 4: run the full pytest suite (the autouse reset keeps existing tests green), DOM and e2e. Expected: PASS.
- [ ] Step 5: update the manifest and pyright include, then commit `feat(api): per-IP and per-participant rate limits (C6)`.

### Task 4: C10 source directory endpoint and live Sources tab

**Files:**
- Create:
  - `src/medical_ai/api_models.py` (pyright strict);
  - `src/medical_ai/source_directory.py` (pyright strict);
  - `tests/test_source_directory.py`.
- Modify:
  - `src/medical_ai/authority_resolver.py`: add the accessor only, `def mapped_source_classes() -> frozenset[str]: return frozenset(_SOURCE_CLASS)`.
  - `src/medical_ai/api.py` (protected `GET /v1/sources`, `no-store`);
  - `index.html`;
  - the DOM script;
  - `project_docs/UI_UX_AND_ROUTES.md`.

**Interfaces:**
- Consumes: `api.build_connectors()` (Task 1).
- Produces: the build plan's C10 schema (`SourceDirectoryEntry`, `PlannedSourceEntry`, `SourceDirectory`) as pydantic models, with `extra="forbid"`.
- `build_source_directory(connectors: Mapping[str, EvidenceConnector], mapped: frozenset[str]) -> SourceDirectory`:
  - `status` is `"live"` iff the connector is configured, its class is in `mapped`, and `evidence_approved is True`; otherwise `"configured_fail_closed"` when configured, else `"not_connected"`.
  - Static per-class facts: `authority`, `jurisdiction`, `licence_class`, `limitation`.
  - `planned`: three entries, for TGA ARTG, PBS, and SNOMED CT-AU/AMT.
  - Digests come from `compile_authority_policy(...)` and `compile_aggregation_policy(...)` for the four v0.2 policy files.
- UI: the Sources tab fetches `/v1/sources` on first open, requires `Array.isArray(data.entries)`, and renders one card per entry and planned item.
  - Status labels: live → "Searchable now", configured_fail_closed → "Connected, results withheld", not_connected → "Not available yet".
  - Each card notes: "Searchable now means the connection is set up and allowed. It does not check that the source website is reachable right now."
  - Any failure keeps the existing static cards.

- [ ] Step 1: write the tests.
  - `test_pubmed_and_trials_live`, using the fake registry and the resolver accessor.
  - `test_status_derives_from_resolver_mapping`: a fake connector with `source_class="regulator_register"` gives `configured_fail_closed`.
  - `test_unapproved_connector_not_live`.
  - `test_sources_requires_auth` (401).
  - `test_digests_equal_compiled_policies`.
  - `test_no_overclaiming_words_in_directory_text`.
  - DOM: valid payload cards; fallback on a 500 or malformed payload.
- [ ] Step 2: run. Expected: FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run pytest, DOM and e2e (the e2e opens the Sources tab and expects "Searchable now" twice). Expected: PASS.
- [ ] Step 5: update the manifest and pyright include, then commit `feat: live source directory endpoint and Sources tab (C10)`.

### Task 5: C11a answer-state catalogue and evidence-dimension panel

**Files:**
- Create:
  - `src/medical_ai/answer_states.py` (pyright strict);
  - `tests/test_answer_states.py`.
- Modify:
  - `api_models.py`;
  - `api.py` (protected `GET /v1/answer-states`);
  - `index.html`;
  - the DOM script;
  - `project_docs/EVIDENCE_ATLAS_UI.md`.

**Interfaces:**
- Produces:
  - `AnswerStateExplanation{status: AnswerStatus, headline: str, explanation: str, next_action: str, supported: bool}` and `AnswerStateCatalogue{version: str, entries: list[AnswerStateExplanation]}` in `api_models.py`.
  - `answer_state_catalogue() -> AnswerStateCatalogue` in `answer_states.py`.
  - The headline for each status equals the UI's existing `statusTitles` string.
  - The explanation for each status equals the UI's `descriptions` string; for supported states it reads "Findings below are quoted from sources that passed this tool's checks."
- UI:
  - The banner shows the headline. Under it go `#state-explanation` and `#state-next` (next action), taken from the catalogue fetched once and cached. When the catalogue is unavailable, the banner shows the existing headline only.
  - Each rendered claim gets a `<dl class="dimensions">` with rows:
    - "Source authority" (source.authority);
    - "Region of the evidence" (claim.jurisdiction vs requested `trace.query_plan.jurisdiction`, shown as "International · you asked about Australia");
    - "Type of evidence" (evidence_object.evidence_type);
    - "Source date status" (claim.freshness_status);
    - "Quoted words" ("Matched the source passage" when `verification_status==='PASS'` and `entailment_status==='SUPPORTED_EXACT_PASSAGE'`);
    - "Display check" ("Allowed by the recorded checks" for the single ALLOW decision).
  - Any missing value renders "Not recorded".

- [ ] Step 1: write the tests.
  - `test_every_status_has_entry_and_no_overclaiming_words`.
  - `test_headlines_match_ui_status_titles`: parse `statusTitles` from `index.html` with a regex over `KEY: 'text'` pairs.
  - `test_supported_flag_matches_supported_states`.
  - `test_answer_states_requires_auth`.
  - DOM: positive fixture shows six `.dimensions dt` per claim; a deleted `source.authority` shows "Not recorded"; the catalogue next action appears in `#state-next`; catalogue fetch failure falls back to the headline only.
- [ ] Step 2: run. Expected: FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run pytest, DOM, visual and e2e. Expected: PASS.
- [ ] Step 5: update the manifest and pyright include, then commit `feat: answer-state catalogue and evidence dimensions (C11a)`.

### Task 6: C11b mode-aware presentation

**Files:**
- Modify:
  - `index.html`;
  - the DOM script;
  - `project_docs/EVIDENCE_ATLAS_UI.md`;
  - `project_docs/UI_UX_AND_ROUTES.md`.

**Interfaces:**
- Consumes: Task 5's dimensions and passport.
- Each claim `<li>` carries `data-claim-id`, and its claim text sits in a `<span class="claim-text">`.
- The order of the per-claim blocks comes from `sectionOrder(mode)` on the submitted `user_mode`:
  - student: `['passport','dimensions','record']`, with the passport `<details>` open;
  - clinician: `['dimensions','passport','record']`;
  - researcher: `['record','dimensions','passport']`.
- `record` holds the source identifiers (PMID/NCT from `source.identifiers`) and, from Task 7, the trace id and export.

- [ ] Step 1: write the DOM test `claims identical across modes`. It renders the positive fixture in each mode and asserts equal sorted `.claim-text` arrays and equal `.passport`/`.dimensions` counts. It also checks first-block order per mode.
- [ ] Step 2: run. Expected: FAIL.
- [ ] Step 3: implement `sectionOrder` and the record block.
- [ ] Step 4: run DOM, visual and e2e. Expected: PASS.
- [ ] Step 5: update the manifest, then commit `feat(ui): mode-aware ordering with identical claims (C11b)`.

### Task 7: C12 trace endpoint and researcher export

**Files:**
- Modify:
  - `api.py` (protected `GET /v1/evidence/trace/{trace_id}`);
  - `api_models.py` (`TraceRecordView`, with exactly the 21 keys `SQLiteTraceStore.save` writes);
  - `index.html`;
  - the DOM script;
  - `project_docs/ARCHITECTURE_AND_CONTRACTS.md`.
- Create: `tests/test_trace_endpoint.py`.

**Interfaces:**
- Endpoint behaviour:
  - A trace id that does not fullmatch the lowercase uuid4 pattern, or an unknown id, returns 404 with the exact body `{"detail": "Trace not found"}`.
  - Every response carries `Cache-Control: no-store`.
  - An unauthenticated request gets 401.
  - The response is `TraceRecordView.model_validate(store.get(id))`.
- UI record block:
  - the trace id;
  - a button `Download this result (JSON)`, which creates a Blob of `{...validatedResponse, exported_at, ui_version}` and downloads it as `medical-ai-answer-<trace_id>.json`.
  - The button appears only when `validateResponse` passed.

- [ ] Step 1: write the tests.
  - `test_trace_view_keys_match_store_payload` (parity against a saved synthetic trace).
  - `test_unknown_and_malformed_ids_404_constant`.
  - `test_no_store_and_auth_required`.
  - `test_payload_contains_no_question_text`: run a query with a sentinel question through the fake engine, fetch its trace, and assert the sentinel is absent.
  - DOM: the export payload deep-equals the response plus the two keys, and keeps `use_notice`; there is no button on the integrity-failure mutation.
  - e2e: click the download in researcher mode, and check the filename and JSON parse.
- [ ] Step 2: run. Expected: FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run pytest, DOM and e2e. Expected: PASS.
- [ ] Step 5: update the manifest, then commit `feat: trace lookup endpoint and researcher export (C12)`.

### Task 8: one-command local launcher `medical-ai-try`

**Files:**
- Create:
  - `src/medical_ai/local_trial.py` (pyright strict);
  - `tests/test_local_trial.py`.
- Modify:
  - `pyproject.toml` (`medical-ai-try = "medical_ai.local_trial:main"`);
  - `README.md`.

**Interfaces:**
- `main(argv: Sequence[str] | None = None) -> int`, with flags `--port INT` (default 8000), `--host STR` (default `127.0.0.1`), `--state-dir PATH` (default: a new temp dir, mode 0700) and `--check` (prepare and exit without serving).
- `prepare_local_trial(state_dir: Path, host: str, port: int) -> LocalTrial`. `LocalTrial` holds `invite_code`, `url`, and the `environ: dict[str, str]` to apply. It:
  - refuses any host other than `127.0.0.1`, `::1` or `localhost` with `SystemExit(2)` and the message `medical-ai-try serves this computer only; use medical-ai-serve behind TLS for anyone else`;
  - writes a one-participant allowlist file (mode 0600, 7-day expiry) through the admin CLI's existing writer;
  - generates a fresh session secret and trace HMAC key (`secrets.token_urlsafe(48)`);
  - sets `MEDICAL_AI_PILOT_COOKIE_SECURE=false`, the state-dir DB paths, and host and port.
- `main` applies the environ to `os.environ` before importing `medical_ai.server`. It prints the URL on one line and `Invitation code (shown once): <code>` on another, then calls `server.main([])`.

- [ ] Step 1: write the tests.
  - `test_refuses_non_loopback_host` (`0.0.0.0` and `192.168.1.5`).
  - `test_invite_printed_once_and_never_in_url`, via capsys with `--check`.
  - `test_allowlist_file_mode_0600_and_authenticates`: `load_access_config` under the prepared environ accepts the code.
  - `test_check_config_ready`: `server.check_config()` under the prepared environ is ready.
  - `test_secrets_not_printed`.
- [ ] Step 2: run. Expected: FAIL.
- [ ] Step 3: implement, then run `medical-ai-try --check`.
- [ ] Step 4: run the tests. Expected: PASS. Then reinstall `pip install -e .`, run `medical-ai-try --port 8770 &`, and curl `/health`.
- [ ] Step 5: update the manifest and pyright include, then commit `feat: one-command local trial launcher`.

### Task 9: C7 Caddy TLS edge, systemd unit, deploy README

**Files:**
- Create:
  - `deploy/Caddyfile`;
  - `deploy/medical-ai.service`;
  - `deploy/README.md`.
- Modify:
  - `deploy/docker-compose.yml` (caddy service per the build plan; the app keeps no published port);
  - `deploy/medical-ai.env.example` (`MEDICAL_AI_TRUSTED_PROXY_COUNT=1` note, `MEDICAL_AI_DOMAIN`, `MEDICAL_AI_ACME_EMAIL` documented as compose-only);
  - `tests/test_deploy_assets.py`;
  - `project_docs/RELEASE_AND_OPERATIONS.md`.

**Interfaces:**
- Use the build plan's C7 Caddyfile and systemd invariants exactly. Pin `caddy:2.10.2-alpine` or a digest.
- If `test_env_example_names_are_all_known_settings` rejects the two compose-only names, list them in that test as compose variables, not app settings.

- [ ] Step 1: write the asset tests.
  - `test_caddyfile_overwrites_forwarded_for_and_sets_request_id`.
  - `test_caddyfile_deletes_cookie_and_authorization_headers`.
  - `test_caddyfile_limits_body_and_sets_hsts_and_hides_server`.
  - `test_compose_caddy_pinned_and_only_service_with_ports`.
  - `test_systemd_unit_invariants`.
  - `test_deploy_readme_states_not_authorised`.
- [ ] Step 2: run. Expected: FAIL.
- [ ] Step 3: create the files.
- [ ] Step 4: run the tests, and `docker compose -f deploy/docker-compose.yml config` with a dummy env file in the scratchpad. Expected: PASS and valid config.
- [ ] Step 5: commit `feat(deploy): Caddy TLS edge, systemd unit and deploy guide (C7)`.

### Task 10: records, full checks, scan, push and draft PR

- [ ] Write `project_docs/evidence/user-app-shareable-build-20261217/README.md`.
  - Use the five required headings, with per-chunk content.
  - Record pytest counts before (624) and after.
  - State that live sources are unproven, and that deployment, invitations and release are NO-GO and owner-gated.
- [ ] Add a dated STATUS.md banner line, and update `PROJECT_INDEX.md` links.
- [ ] Run the full standard check sequence, plus DOM, visual and e2e. Record exact results.
- [ ] Run HawkScan if its prerequisites exist; otherwise record it as blocked with the reason.
- [ ] Push with `git push -u origin claude/modest-newton-f2bypr`. Open a draft PR via `gh api` that mirrors `.github/PULL_REQUEST_TEMPLATE.md`, then subscribe to PR activity.
