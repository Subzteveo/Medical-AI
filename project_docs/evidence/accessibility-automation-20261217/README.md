# Automated accessibility checks: axe-core, keyboard walkthrough, reflow — 17 December 2026

**Plan:** [next-session plan, Task 3](../../../docs/superpowers/plans/2026-12-17-next-session-pilot-readiness.md), build-plan chunk C13
**Base:** `4cd6144edee0e2dd9e9e8417f9930578cd326bf2` (head of draft PR #70 when this task started)
**Branch:** `claude/modest-newton-f2bypr`
**Recorded:** 17 December 2026
**Disposition:** **generated + executed + passed locally.** The checks ran against the real app with synthetic connectors and found no violation. **There is no WCAG conformance claim.** Automated checks catch only part of what an accessibility review covers, and **testing with real assistive technology is unproven.** The CI step is **generated and parsed by a test, not run on GitHub (unproven)**. Not verified, not audited, not merged, not deployed. Public, pilot, commercial and clinical release remain **NO-GO**.

Engineering evidence only. The head SHA and exact-head CI are read from the pull request, not from this file.

## 1. Defect and preconditions

- Nothing in the repository checked accessibility. The DOM, visual and end-to-end scripts check layout, security rendering and behaviour, not WCAG rules, keyboard order or reflow.
- Preconditions: Node 22, Playwright 1.56.1 with Chromium, and `axe-core@4.14.1` (the version the plan pinned; the registry confirmed it exists). The page has no dark colour scheme, so the contract's "both colour schemes" became the reflow checks. No theme was added.

## 2. What was implemented

- `scripts/evidence_atlas_server.cjs`: the server start-up moved out of the e2e script. Exports `startServer(): Promise<{url, token, stop()}>`. `scripts/evidence_atlas_e2e.cjs` now imports it and passed again after the move.
- `scripts/evidence_atlas_a11y.cjs`, run against the real app (`tests/e2e_app_server.py`). Only the test browser context sets `bypassCSP: true`, so axe-core can be injected; the app's Content-Security-Policy is unchanged and is still exercised by the e2e script.
  - **axe:** tags `wcag2a, wcag2aa, wcag21a, wcag21aa, wcag22aa` on six pages: access page (signed out), Search (empty), a supported result, a withheld result, How it works, Sources. Fails on any `serious` or `critical` violation and records all of them.
  - **Positive control:** before the six pages, axe runs on a small page that is deliberately faulty (no `lang`, an image without alt text, an unnamed button, an unlabelled input) and the script fails if axe misses any of those. A zero count only means something if the tool can see a fault.
  - **Keyboard:** Tab order from a fresh workbench; the arrow-key tab pattern; focus after a search; Tab onward to the evidence passport summary and sign-out. Every focused element must be visible (non-zero box, not hidden, inside the viewport) and show an indicator (outline style not `none` with width above 0, or a box shadow).
  - **Reflow:** at 320 CSS px (WCAG 1.4.10) and 640 px (200% of 1280), `scrollWidth <= innerWidth` on all six pages.
  - Writes `/tmp/medical-ai-evidence-atlas-a11y/report.json` (`axe_version, pages[{name, violations[{id, impact, nodes}]}], keyboard, reflow`, plus `tags`, `failures`, `control_violation_groups` and, per violation, up to five CSS selectors). It holds no question, answer or passage text.
- `.github/workflows/evidence-atlas-visual.yml`: `axe-core@4.14.1` added to the pinned install, a new step runs the script, both new scripts added to `paths`, and the report directory added to the uploaded artifact.
- `tests/test_evidence_atlas_ui.py`: three tests pin the workflow wiring, the shared server helper and the "no conformance claim" header.
- **The app was not changed.** The checks found nothing to fix, so `index.html`, `ACCESS_PAGE` and the CSP are untouched.

Calls made while executing the plan:

- **Tab does not visit all three tabs, by design.** The plan said Tab visits the three tabs in order. The page implements the ARIA tabs pattern (the selected tab has `tabindex=0`, the others `-1`, and the arrow keys, Home and End move between them), so Tab reaches only the selected tab. Asserting the plan's wording would fail a correct design and invite a worse one. The script asserts the pattern instead: Tab reaches `tab-search`, then ArrowRight, ArrowRight, ArrowRight, End and Home focus `tab-map`, `tab-directory`, `tab-search`, `tab-directory`, `tab-search`.
- The fresh-workbench Tab order is asserted as an ordered subsequence (`sign-out, tab-search, question, user-mode, submit`) within the first stops, so adding a control between them does not break the check. The whole order seen is in the report: skip link, home link, sign-out, selected tab, question, role, region, number of sources, submit.
- The keyboard walkthrough emulates `prefers-reduced-motion: reduce`. The page sets smooth scrolling and switches it off for that preference, so a control is otherwise measured while it is still scrolling into view.
- The positive control and the extra report fields were not in the plan.

## 3. Behaviour exercised

- **First run, before any change (the plan's "record every violation first"):** axe reported **0 violations on all six pages**. The run still failed with 10 problems, and every one was a fault in the new script, not in the app: (a) six keyboard stops were measured while smooth scrolling was still moving them into view (cured by the reduced-motion emulation, which the page itself honours); (b) pressing Tab past the last control leaves the document, and the script counted that as lost focus. After both were corrected, the run passed.
- **Guards checked by breaking the page** (each time restored with `git checkout`, the file never committed in a changed state):

  | Break | Result |
  |---|---|
  | Removed the label of the role selector | axe `select-name` (critical) failed on three pages |
  | Added low-contrast text colours | axe `color-contrast` (serious) failed on five pages |
  | Removed every focus ring (`outline:none`, no shadow) | 23 keyboard problems, one per focused control |
  | Gave the page a 700 px minimum width | reflow failed at 320 px (and 640 px) on the pages measured |

  One attempt did **not** fail and is recorded because it shows a limit: removing the visible label of the question field left axe silent, because axe accepts the field's placeholder text as its name. A placeholder is not a good label, and this check would not catch its loss.
- **Final run on the unmodified page (executed, 17 December 2026):** control page reported its faults; six pages with 0 violations; Tab order `skip link, home-link, sign-out, tab-search, question, user-mode, jurisdiction, limit, submit`; arrow keys moved focus as listed above; after a search focus landed on the result heading, and Tab then reached source links, the passport summary, the download button and, after wrapping, sign-out, each visible with an indicator; 12 of 12 reflow measurements within the viewport.
- **Contract tests:** the workflow test failed first (the paths and step did not exist yet). The other two passed on their first run because the scripts already existed, so they pin the contract rather than prove a fix.

## 4. Local check results

| Check | Result |
|---|---|
| `python -m pytest -p no:warnings` | **734 passed** (731 before this task; +3) |
| Type-safety gate (strict Pyright, influence-boundary guard) | passed, 0 errors (no Python module changed) |
| `verify_source_checksums.py`, `check_repo_hygiene.py`, `verify_package_policies.py` | passed (after the manifest update) |
| Alpha3 harness | ran; 4/4 required passed, 2 blocked, 3 unproven (unchanged) |
| `evidence_atlas_dom.cjs`, `evidence_atlas_visual.cjs`, `evidence_atlas_e2e.cjs` | passed |
| `evidence_atlas_a11y.cjs` | passed: axe on 6 pages (0 violations), keyboard walkthrough, reflow at 320 and 640 px |

## 5. Not done or still gated

- **No conformance claim.** Zero axe violations on six states is not a WCAG pass. Success criteria that need a person (meaningful sequence, link purpose in context, error identification, reading level, motion and timing) are untested. Contrast is checked by axe on the rendered page only.
- **No real assistive technology was used.** Screen readers (NVDA, JAWS, VoiceOver, TalkBack), switch and voice control, and browser zoom or text-size settings are unproven.
- **Only Chromium was exercised.** Firefox and Safari are not.
- Reflow was checked at two widths with synthetic answers; a long real abstract or a very long unbroken URL could still overflow.
- The workflow step has **not run on GitHub**; its first run there is unproven.
- A placeholder-only label on the question field passes axe. Whether to add a visible label back is a design choice for a later task.
