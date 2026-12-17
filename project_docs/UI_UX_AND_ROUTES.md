# UI/UX and Routes — alpha2

## Primary browser path

**Actor:** medical student, clinician or researcher.

**Task:** ask a general/de-identified evidence question, understand the system state, inspect admitted sources and see why a claim was or was not allowed.

### Route `/`

The workbench provides:
- clearly labelled question textarea;
- user-mode selector;
- jurisdiction selector;
- source-limit selector;
- explicit search action;
- persistent intended-use and privacy warning;
- live status text;
- answer panel;
- source inspection panel;
- expandable execution-trace explanation.

### Reachable result states

The API retains its exact canonical status codes. The user interface translates those codes into short, plain-language descriptions without changing their meaning or turning a blocked or uncertain result into apparent success. Important states include:

- `ANSWER_SUPPORTED_WITH_QUALIFICATIONS`
- `EVIDENCE_INSUFFICIENT`
- `NO_AUTHORITATIVE_SOURCE`
- `HIGH_CONSEQUENCE_VERIFICATION_FAILED`
- `OUTSIDE_VALIDATED_CAPABILITY`
- `SOURCE_UNAVAILABLE`

## Accessibility design target

The alpha2 shell uses native form controls, explicit labels, keyboard-visible focus, a status `aria-live` region, textual state names, responsive single-column fallback and no required mouse-only interaction. External source content is inserted with `textContent`, not HTML interpretation.

### Evidence still required

- real browser keyboard walkthrough;
- focus order and result focus/recovery observation;
- zoom/reflow at target browser sizes;
- automated accessibility scan as a limited check;
- screen-reader smoke test for the target platform/browser;
- contrast review in both supported color-scheme states.

No WCAG conformance claim is made by this design/automated shell inspection.

## Plain-language Evidence Atlas update (7 November 2026)

The authenticated workbench prioritises the search question, source-backed result, original source and exact supporting passage. Public-facing labels avoid internal authority and trace terminology; technical status codes and decision records remain in the existing protected API and safety checks. The interface still withholds all claims on an inconsistent response or an authorisation failure, and it labels missing clinical certainty and Australian medicines coverage explicitly. The invitation screen uses plain language without changing its access enforcement.

This is an interface presentation change only. It does not establish real-world clinical correctness, source freshness, Australian medical-device approval, public release, or native mobile availability. Review the exact pull-request head and browser QA before acceptance.

## Shareable test build (17 December 2026, engineering candidate)

Additions on branch `claude/modest-newton-f2bypr`; release remains NO-GO.

### Route `GET /v1/sources` (C10)

Protected by the pilot gate, `Cache-Control: no-store`. Returns a `SourceDirectory` (`src/medical_ai/api_models.py`): one entry per known or configured evidence source plus planned sources (TGA ARTG, PBS, SNOMED CT-AU/AMT). Each entry's `status` is computed in `src/medical_ai/source_directory.py`: `live` only when a connector is configured for the class, declares evidence approval for that class, and the trusted resolver maps the class (`authority_resolver.mapped_source_classes()`); otherwise `configured_fail_closed` when configured, else `not_connected`. The response also carries the engine and influence-policy versions and the digests of the four v0.2 authority policies. `live` describes configuration and authority mapping only; it does not show that the upstream site is reachable.

The Sources tab fetches this once per page load on first open and shows "Searchable now", "Connected, results withheld" or "Not available yet". On any error or malformed response it keeps the built-in description of sources.

### Route `GET /v1/answer-states` and evidence dimensions (C11a)

Protected by the pilot gate, `Cache-Control: no-store`. Returns an `AnswerStateCatalogue` (`src/medical_ai/answer_states.py`, version `answer-states-v0.1`) with one entry per `AnswerStatus`: the headline the page already shows, a plain explanation, one next action and whether findings are shown. The catalogue is fixed text; it reads no request, trace or source, and a test checks that its wording claims no verification, validation or approval.

The page fetches the catalogue once at load. When it arrives, the result banner adds "Next step: …" under the headline; if the fetch fails or the body is malformed, the banner keeps its built-in headline and shows no next step.

Each shown finding now carries a six-row panel built only from the returned response: source authority, region of the evidence (with the region the person asked about), type of evidence, source date status, whether the quoted words matched the source passage, and whether the recorded checks allowed it to be shown. A value the response does not carry reads "Not recorded"; nothing is inferred to fill it.

### Mode-aware ordering (C11b)

The "I am a" choice changes only the order of each finding's panels: a medical student sees the supporting passage first (opened), a health professional sees the evidence dimensions first, and a researcher sees the record identifiers (PubMed ID, trial registration and similar, taken from the source record) first. The findings, sources, limits and state are the same in every mode; a browser check compares the shown findings across all three modes for the same search.

### Route `GET /v1/evidence/trace/{trace_id}` and result download (C12)

Pilot-gated, `Cache-Control: no-store`. Returns the stored non-content audit record for one search (`TraceRecordView`); malformed and unknown ids both return 404 `{"detail": "Trace not found"}`. See `ARCHITECTURE_AND_CONTRACTS.md` for the access rule and its open question.

After a result passes the page's integrity checks, a "Search record" panel shows the search's record id and a "Download this result (JSON)" button. The file (`medical-ai-answer-<trace id>.json`) is the response as returned plus `exported_at` and `ui_version`, and it includes the search wording, so the panel asks people to keep it private. Results that fail the checks offer no download. The panel is the same in every mode.
