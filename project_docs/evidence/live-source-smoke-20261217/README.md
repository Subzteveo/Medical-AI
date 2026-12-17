# Live-source smoke: a repeatable check that the evidence sources answer — 17 December 2026

**Plan:** [next-session plan, Task 1](../../../docs/superpowers/plans/2026-12-17-next-session-pilot-readiness.md), build-plan chunk C15
**Base:** `223af24a916e372ac34e27cd30a41bf89057054b` (head of draft PR #70 when this task started)
**Branch:** `claude/modest-newton-f2bypr`
**Recorded:** 17 December 2026
**Disposition:** **generated + executed + passed locally.** The live run is **executed** evidence that PubMed and ClinicalTrials.gov answered six synthetic questions; it validates nothing about the answers. The manual-dispatch workflow is **generated and parsed by a test, not run on GitHub (unproven)**. Not verified, not audited, not merged, not deployed. Public, pilot, commercial and clinical release remain **NO-GO**.

Engineering evidence only. The head SHA and exact-head CI are read from the pull request, not from this file.

## 1. Defect and preconditions

- The first live-source check (earlier on 17 December 2026) used throwaway scripts in a scratch folder. Nobody else could repeat it, and nothing stopped a careless variant from printing a question, a passage, an error message or an NCBI key. httpx error text carries the request URL, so it carries the search terms and any API key.
- Preconditions: the build session's network allows `eutils.ncbi.nlm.nih.gov` and `clinicaltrials.gov` (added earlier on 17 December 2026). The hosts answered 200 to a direct request before the run.
- **Owner decision D1, 17 December 2026 (typed in the session): "keep the whole-answer rule".** This task changes no safety rule. It measures the rate at which the rule withholds live answers.

## 2. What was implemented

- `src/medical_ai/evals/live_source_smoke.py` (strict typing): `python -m medical_ai.evals.live_source_smoke --cases PATH [--json-out PATH] [--through-engine]`.
  - Probes each case against its connector and reports `{case_id, connector, status ok|empty|error, http_status_class 2xx|4xx|5xx|network|none, record_count, elapsed_ms}`.
  - With `--through-engine`, sends each case through the real engine (student mode) and reports `{case_id, final_status, claim_count, source_count, connectors_used, elapsed_ms}`.
  - Exit 0 when no probe errored; 1 on a connector error or an engine exception; 2 on an invalid cases file.
  - Discards records, passages, answers and exception text. The engine's trace store is a temporary directory; the configured `MEDICAL_AI_TRACE_DB` is never opened.
  - Pauses 1.5 s between requests (NCBI's limit without a key is 3 a second).
- `evals/live/smoke-cases-v0.1.json`: six synthetic, non-identifying questions (4 literature, 2 trial registry). `load_cases` refuses unknown keys, duplicate ids, empty queries, an unknown source class, and any query the repository's patient-specific/identifying check flags. Its refusals name the case, never the query.
- `.github/workflows/live-source-smoke.yml`: `workflow_dispatch` only, `contents: read`, optional `NCBI_EMAIL` and `NCBI_API_KEY` secrets passed by reference, uploads one JSON file with `retention-days: 30`. Not a required check.
- `tests/test_live_source_smoke.py`: 22 tests; `pyproject.toml` pyright include extended.

Calls made while executing the plan (the plan's wording is kept where it still holds):

- The plan said the engine run uses "a run-time HMAC key". The engine already falls back to a random per-process key when `MEDICAL_AI_TRACE_HMAC_KEY` is unset, and the temporary trace store is discarded, so the module sets no key and touches no environment.
- The plan said exit 0 "when no connector result is `error`". An exception inside the engine would otherwise end in exit 0, so it also fails the run.
- Tests replace `build_connectors` on the module rather than adding a parameter to `main`, which keeps `main`'s planned signature.

## 3. Behaviour exercised

- **Tests seen failing first:** the new file failed at collection (`cannot import name 'live_source_smoke'`) before the module existed; then 22 passed.
- **Guards checked by breaking them:** printing the transport error text made `test_api_key_never_in_output` fail; opening the configured trace database made `test_engine_never_opens_configured_trace_db` fail. The module was restored byte for byte.
- **Live run, executed (17 December 2026, about 33 s):**

  | Case | Connector | Probe | Records | Engine outcome | Claims |
  |---|---|---|---|---|---|
  | lit-01 | `pubmed-eutils` | ok, 2xx | 5 | `ANSWER_SUPPORTED_WITH_QUALIFICATIONS` | 5 |
  | lit-02 | `pubmed-eutils` | ok, 2xx | 5 | `HIGH_CONSEQUENCE_VERIFICATION_FAILED` | 0 |
  | lit-03 | `pubmed-eutils` | ok, 2xx | 5 | `HIGH_CONSEQUENCE_VERIFICATION_FAILED` | 0 |
  | lit-04 | `pubmed-eutils` | ok, 2xx | 5 | `HIGH_CONSEQUENCE_VERIFICATION_FAILED` | 0 |
  | trial-01 | `clinicaltrials-gov-v2` | ok, 2xx | 5 | `ANSWER_SUPPORTED_WITH_QUALIFICATIONS` | 10 |
  | trial-02 | `clinicaltrials-gov-v2` | ok, 2xx | 3 | `HIGH_CONSEQUENCE_VERIFICATION_FAILED` | 0 |

  Probe times were 384 ms to 1.5 s. The engine took 0.4 s to 1.8 s per question except `lit-04` at 6.8 s. The report file contains none of the question words (checked by search).
- **Comparison with the earlier ad hoc sample (10 questions: 2 supported, 8 withheld):** the same two cases are supported. Across this fixed set, 2 of 6 answers are supported and 4 of 6 are withheld.
- **Why answers are withheld:** one retrieved sentence classed high-consequence withholds the whole answer, because the dedicated verification path does not exist. This is the engine failing closed, not a smoke failure.

## 4. Local check results

| Check | Result |
|---|---|
| `python -m pytest -p no:warnings` | **703 passed** (681 before this task; +22) |
| Type-safety gate (strict Pyright incl. the new module, influence-boundary guard) | passed, 0 errors |
| `verify_source_checksums.py`, `check_repo_hygiene.py`, `verify_package_policies.py` | passed (after the manifest update) |
| Alpha3 harness | ran; 4/4 required passed, 2 blocked, 3 unproven (unchanged) |
| `evidence_atlas_dom.cjs`, `evidence_atlas_visual.cjs`, `evidence_atlas_e2e.cjs` | passed |

## 5. Not done or still gated

- **The workflow has not run on GitHub.** `workflow_dispatch` runs only from a workflow file on the default branch, so it can be dispatched only after this change is merged. Creating `NCBI_EMAIL` and `NCBI_API_KEY` repository secrets, if wanted, is the owner's action.
- Six questions on one day is a sample. Source availability and the withholding rate can change; no schedule exists and none was added.
- The answers were not checked for correctness. Nothing here supports a clinical, safety or release claim.
- Trial questions reach the trial registry only when they name clinical trials, studies or a registry (`TRIAL_DISCOVERY_CUES`); other wording goes to PubMed.
- The high-consequence rule is unchanged (owner decision D1). Testers will mostly see withheld answers; the tester guide (Task 5) says so.
