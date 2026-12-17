# User app and API — design for a shareable test build

**Recorded:** 17 December 2026
**Status:** proposed design, approved in conversation by the owner on 17 December 2026 ("I want to share it to test the app so it's functioning as intended. No errors, no faults and update so I can use it").
**Release status:** unchanged. Public, pilot, commercial and clinical release remain NO-GO. Hosting the app, issuing invitations and sharing a link are owner actions outside this work.

## Intent and why

The owner wants to put the Evidence Atlas web app and its API in front of invited testers to check it behaves as intended. A tester should be able to sign in with an invite code, ask a research question, and inspect what the answer is grounded on, why it is (or is not) supported, and what to do next, without hitting errors or dead ends. The owner also wants to run it themselves.

## Goals

- Find and fix faults in the existing app end to end in a real browser with synthetic data.
- Make the build safe to put behind a shared link: security headers (C5) and rate limiting (C6) from the full app build plan.
- Make the app more inspectable for testers using read-only API endpoints the plan already specifies:
  - C10: live Source Directory (`GET /v1/sources`);
  - C11a: plain-language answer-state catalogue (`GET /v1/answer-states`) and an evidence-dimension panel;
  - C11b: mode-aware ordering that never adds or removes claims;
  - C12: trace lookup (`GET /v1/evidence/trace/{trace_id}`) and a researcher JSON export.
- A one-command local launcher for the owner that binds to loopback only, generates throwaway secrets, and prints a one-time invite code (never in a URL).
- Self-hosting assets (C7: Caddy TLS edge, systemd unit, deploy README) so the owner can host it themselves when they decide to.

## Non-goals

- No deployment, no invitations, no release, no public link. These stay owner actions.
- No change to the authority kernel (C9 is owner-gated): `authority.py`, `authority_policy.py`, resolver mapping dicts and `*-v0.2.yaml` stay untouched.
- No new runtime dependencies; no chatbot surface; no patient-specific decision support.

## Anti-goals (would be a failure even if it works)

- A tester sees an answer state or source status that overstates capability, such as "verified" or a source shown as live when it is not mapped.
- Question text, answers, tokens or cookies reach logs, error bodies or exported files beyond what the user asked to export.
- Modes change which claims are shown.

## Constraints

Everything in `AGENTS.md` and the build plan's global constraints applies:
- the checksum manifest is updated by hand;
- policy mirrors stay byte-identical;
- new modules go into pyright strict;
- settings are read lazily;
- the evidence vocabulary is used throughout;
- each chunk gets an evidence README and a STATUS banner.

The session must push to `claude/modest-newton-f2bypr`. Chunks are therefore separate commits on one branch and one draft PR, not one PR per chunk.

Live PubMed and ClinicalTrials.gov are not reachable from this build environment. Live-source behaviour stays unproven until a network check is run.

## Approaches

1. **Extend the existing single-page app and FastAPI routes, following the build plan's chunk contracts** (chosen). It reuses the fail-closed pipeline, the existing DOM and visual checks, and specs already reviewed in the plan. The cost is that the single HTML file grows.
2. **Rebuild the UI as a separate frontend framework app.** Rejected: it adds runtime and toolchain dependencies, breaks the CSP-hash approach and existing DOM tests, and duplicates a working UI.
3. **Ship only deploy assets and fixes.** Rejected: testers would not get the inspectability the North Star asks for (why an answer is or is not supported, and source status).

## Decided parts of the how

- The single FastAPI process, the static `index.html` with inline script and style, and textContent-only rendering are kept.
- New endpoints are protected by the existing pilot gate, are read-only, and use `no-store` where they return participant-linked data.
- Order:
  1. browser QA and fixes;
  2. C5, then C6;
  3. C10, C11a, C11b and C12;
  4. the local launcher;
  5. C7.

## Left to the builder

Exact copy for answer-state explanations, within the no-overclaiming rule; layout details of the new panels; launcher flag names.
