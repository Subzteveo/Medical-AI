# Shareable test build: user app and API readiness — 17 December 2026

**Plans:** [design](../../../docs/superpowers/specs/2026-12-17-user-app-and-api-design.md), [implementation plan](../../../docs/superpowers/plans/2026-12-17-user-app-and-api.md), build-plan chunks C5, C6, C7, C10, C11a, C11b and C12 of the [full application build plan](../../plans/2026-11-11-full-app-build-plan.md)
**Base `main`:** `6035f82dc21362e51f7b16624fe54cce602f9f1d` (PR #69)
**Branch:** `claude/modest-newton-f2bypr`
**Recorded:** 17 December 2026
**Disposition:** **generated + executed + passed locally.** Not verified, not audited, not merged, not deployed. A small live-source run was **executed** (10 synthetic questions, §3); live behaviour beyond that sample is **unproven**. Clinical, privacy and release posture unchanged (**NO-GO**).

Engineering evidence only. The head SHA and exact-head CI are read from the pull request, not from this file.

## 1. Defect and preconditions

The owner asked for the user app and API to be developed into something that can be shared with testers and works as intended. On the base revision:

- the page's footer touched the left and right edges of the screen, because a `padding` shorthand overrode the page's side padding (found by a real-browser run of the app with synthetic sources);
- the server sent no Content-Security-Policy or other browser security headers (C5);
- sign-in attempts and searches had no rate limit (C6);
- there was no HTTPS edge, host unit or operator guide (C7);
- the Sources tab was fixed text, with no live view of which sources were configured (C10);
- result states had a headline but no next step, and a finding showed no summary of its recorded checks (C11a);
- the "I am a" choice changed nothing on the page (C11b);
- stored search traces could not be looked up and a result could not be saved (C12);
- trying the app needed several secrets, an allowlist file and environment variables set by hand.

## 2. What was implemented

One commit per concern on the branch:

- `fix(ui)` — footer padding; `api.build_connectors()` extracted so a real-app browser check can run with synthetic connectors (`tests/e2e_app_server.py`, `scripts/evidence_atlas_e2e.cjs`, wired into the existing visual workflow).
- **C5** `security_headers.py` — hash-based CSP computed at import from the page's own inline script and style, a separate policy for `/docs`, `nosniff`, `no-referrer`, `DENY` framing, a Permissions-Policy, and HSTS only behind a trusted proxy.
- **C6** `ratelimit.py` — bounded token buckets: sign-in per client address (validated `X-Forwarded-For` hop only behind a trusted proxy), searches per participant; 429 with `Retry-After` and `no-store`; plain wording on the page.
- **C10** `GET /v1/sources` and `source_directory.py` — a source is `live` only when configured, evidence-approved for its class and mapped by the trusted resolver; the Sources tab shows it and keeps its built-in text on any error.
- **C11a** `GET /v1/answer-states` and `answer_states.py` — one headline, explanation and next step per answer state; each shown finding gets a six-row panel of recorded checks, with "Not recorded" for anything missing.
- **C11b** — the role choice reorders a finding's panels only; findings are identical in every mode.
- **C12** `GET /v1/evidence/trace/{trace_id}` — the 21 non-content keys the trace store saves; a "Download this result (JSON)" button offered only for results that pass the page's integrity checks.
- `medical-ai-try` (`local_trial.py`) — one command that starts the app on this computer for one person and prints a one-time invitation code.
- **C7** `deploy/Caddyfile`, `deploy/medical-ai.service`, `deploy/README.md`, Caddy service in `deploy/docker-compose.yml`.

Not changed: engine, renderer, influence controller, verifiers, connectors' retrieval behaviour, `authority.py`, `authority_policy.py`, the resolver's mappings and every policy file (C9 stays owner-gated).

## 3. Behaviour exercised

Each feature's tests were written first and seen failing. Highlights:

- **Browser, real app (Chromium, desktop 1280×900 and mobile 390×844, synthetic connectors):** wrong code refused, right code accepted; 3 roles × 3 questions each reach the expected state; every state shows a next step from the server catalogue; findings identical across roles; evidence panel present; no horizontal overflow; footer inset at least 12 px; tabs and live Sources; researcher download saved as `medical-ai-answer-<id>.json` and parsed; trace lookup returns 200 `no-store` without the question; sign-out then 401. Any page error, console error or CSP violation fails the run.
- **DOM (jsdom):** 43 malformed responses withheld; 15 unsafe links refused; dimensions, "Not recorded", next step and catalogue-failure fallback; per-role order with identical claims; the download equals the response plus `exported_at` and `ui_version` and keeps the use notice; no download for unchecked results; Sources failure and success; 429 wording.
- **Guards checked by breaking them:** a stale CSP hash made the real-app run fail; the old page made the DOM 429 case fail; an eviction test distinguishes idle-first from oldest-first.
- **Launcher, run for real:** `--check`, then a live start where `/health`, sign-in with the printed code, the page and `/v1/answer-states` returned 200, a wrong code returned 401, and the code did not appear in the server log. Non-loopback hosts and a shared existing state folder are refused.
- **HTTPS edge:** the Caddy 2.10.2 release binary (checksum-verified) formatted, adapted and validated the Caddyfile; `docker compose config` accepted the compose file and refused without the edge settings. With Caddy in front of the real app on plain HTTP: 70 KB body → 413; forged `X-Forwarded-For` did not bypass the sign-in limit (9 failures, then 429); probe cookie, bearer and request-id values stayed out of the access log. This run found that Caddy added `Via: 1.1 Caddy` and logged the issued `Set-Cookie` (masked by Caddy's default); both now removed explicitly, with tests.
- **Self-review fix:** `/v1/answer-states` did not send `no-store` although the docs said so; fixed with a test.
- **Live sources, executed (17 December 2026, after the session's network allowed `eutils.ncbi.nlm.nih.gov` and `clinicaltrials.gov`):** 10 synthetic, non-identifying questions through the real engine, real connectors and a throwaway trace store. Both connectors answered (about 1 s each) with no errors. Literature (8 questions): 1 supported answer (insulin function: 5 claims, 5 PubMed records), 7 withheld as `HIGH_CONSEQUENCE_VERIFICATION_FAILED`. Trial registry (2 questions): 1 supported answer (exercise trials in knee osteoarthritis: 10 claims, 5 registry records), 1 withheld. Every withheld answer showed no claim and no source, as designed: one retrieved sentence classed high-consequence withholds the whole answer while the dedicated verification path does not exist. The planner sends a question to the trial registry only when it names clinical trials, studies or a registry.
- **CI `container-smoke` failure, fixed:** on `1f28e38` the job stopped at `docker compose config` because the new edge makes `MEDICAL_AI_DOMAIN` and `MEDICAL_AI_ACME_EMAIL` required and compose interpolates every service for every command. The operator guide's manual `config`, `build`, `exec` and `logs` commands failed the same way (reproduced locally). Both now pass `--env-file /etc/medical-ai/medical-ai.env`; three regression tests were seen failing first.

## 4. Local check results (head of branch)

| Check | Result |
|---|---|
| `python -m pytest -p no:warnings` | **681 passed** (base 624; +57) |
| Type-safety gate (strict Pyright incl. new modules, influence-boundary guard) | passed, 0 errors |
| `verify_source_checksums.py`, `check_repo_hygiene.py`, `verify_package_policies.py` | passed |
| Alpha3 harness | ran; 4/4 required passed, 2 blocked, 3 unproven (unchanged) |
| `evidence_atlas_dom.cjs`, `evidence_atlas_visual.cjs`, `evidence_atlas_e2e.cjs` | passed |
| HawkScan | **blocked**: no `hawk` CLI, no Docker daemon and no `HAWK_API_KEY` in this environment |
| CI `container-smoke` | failed on `1f28e38` (compose interpolation); fix pushed, result recorded on the pull request |

## 5. Not done or still gated

- **Most live answers are withheld.** In the live sample 8 of 10 answers were withheld by the high-consequence rule. That is the intended fail-closed behaviour, not a fault, but testers will mostly see "No medical claim is displayed". Changing it (per-claim withholding, a narrower classifier, or a real verification path) changes a safety invariant and needs an owner decision, regression tests and validation.
- **Live sources beyond the sample are unproven.** The browser and e2e checks above used synthetic records; no repeatable live smoke workflow (C15) exists yet.
- **No deployment.** No host, image build, certificate issuance or systemd run was exercised; exposing the service and issuing invitations remain owner decisions.
- **Trace records are not tied to a participant.** Any signed-in participant with a record id can read that non-content record; limiting it needs a trace-store schema change and an owner decision.
- C9 (Australian authority kernel), C13 (accessibility automation), C14 (backup and retention), C15 (live-source smoke), independent security testing, screen-reader testing and clinical, privacy or regulatory review are not covered.
- The app is for research and learning only; nothing here supports diagnosis, prescribing, treatment selection or triage.
