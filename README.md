# Medical AI

> **Google-simple on the surface. Medical-evidence infrastructure underneath.**

An evidence-bound medical **learning and research** workbench. The product direction is Australian-first and globally extensible; today's engineering build connects PubMed and ClinicalTrials.gov under claim-level provenance and the governing rule **a model is never evidence.**

Developed by Oli and Stevie.

![Status](https://img.shields.io/badge/status-engineering_alpha-orange)
![Clinical use](https://img.shields.io/badge/clinical_use-NOT_APPROVED-red)
![Direction](https://img.shields.io/badge/direction-Australian_first-blue)
![Live sources](https://img.shields.io/badge/live_sources-PubMed_%2B_ClinicalTrials.gov-green)
![Access](https://img.shields.io/badge/access-invitation_only-lightgrey)

---

## In one picture

```mermaid
flowchart LR
    A["Authoritative data<br/><b>live:</b> PubMed, ClinicalTrials.gov<br/><i>direction:</i> TGA, PBS,<br/>SNOMED CT-AU, …"]
      --> B["Admissible evidence<br/>(gated, classified)"]
      --> C["Provenance<br/>(claim ↔ exact source)"]
      --> D["Verification<br/>(claim-level checks)"]
      --> E["Safety<br/>(fail-closed on<br/>high-consequence claims)"]
      --> F["Understandable output<br/>with inspectable state"]

    style A fill:#e8f0ff,stroke:#5176c7
    style F fill:#e8ffe8,stroke:#4aa14a
    style E fill:#fff2e8,stroke:#c77e51
```

The single controlling rule is: **a model is never evidence.** Models may retrieve, classify, extract, compare, translate, explain or communicate evidence — only inside machine-enforced evidence and information-handling boundaries.

Read the canonical direction in [`project_docs/NORTH_STAR.md`](project_docs/NORTH_STAR.md).

---

## Current status

> **Engineering alpha / pre-release development.**
> **Not approved for clinical use, diagnosis, prescribing, patient-specific treatment decisions, or public/commercial medical release.**

The exact alpha2.1 remediation source has been imported and merged. Medical AI v0.2 now includes a machine-enforced evidence-influence control core with independent evidence-authority and information-handling/PHI authority dimensions, typed data planes, authorization artefacts, dependency tracking, selective revocation, and fail-closed rendering integration. PR #10 merged this control core; deterministic CI at its final PR head passed with **85 tests**.

Those engineering results establish only the tested implementation behavior. They do **not** establish any of the following:

| Not established by current engineering results |
| --- |
| Clinical safety |
| Production readiness |
| Australian privacy or medical-device compliance |
| Validated real-world retrieval accuracy |
| Release-scale citation correctness |
| Complete PHI protection |
| Independent high-consequence verification |
| Live external-source validation |

### What is live today vs. the direction

The product direction is Australian-first (see [`project_docs/NORTH_STAR.md`](project_docs/NORTH_STAR.md)). The current build is more modest — this table is what is actually connected now.

| Layer | Live today | Direction (not yet implemented) |
| :--- | :--- | :--- |
| Evidence connectors | PubMed, ClinicalTrials.gov | TGA, PBS, WHO, EMA, FDA, Cochrane, etc. |
| Terminology | — | SNOMED CT-AU, AMT, NCTS, ICD, LOINC |
| Clinical data plane | not implemented | FHIR / SMART (if and when approved) |
| Australian regulatory authority claims | **policy denies** (fail-closed) | TGA integration when licensing permits |
| Australian subsidy / PBS status claims | **policy denies** (fail-closed) | PBS integration when licensing permits |
| Jurisdiction cues in UI | yes (Sources tab flags that PubMed listing says nothing about Australian applicability) | Full jurisdiction-tagged routing |
| User modes | student / clinician-research / researcher (presentation only; not credential checks) | — |

The fail-closed outcome above is produced by the runtime refusing to admit any plan that requires a regulator source class (`REGULATORY_SOURCE_REQUIRED` in `src/medical_ai/source_policy.py`'s `qualify_source()`) in combination with there being no approved regulator connector today. The AU-specific entries in [`policies/source-policy-v0.1.yaml`](policies/source-policy-v0.1.yaml) and the `AU_REGULATORY_APPROVAL` deny rules in [`policies/evidence-authority-v0.2.yaml`](policies/evidence-authority-v0.2.yaml) are declared policy — load-bearing when a regulator connector is added, not themselves driving today's runtime refusal.

See these documents for the current authoritative position:

- [`project_docs/NORTH_STAR.md`](project_docs/NORTH_STAR.md) — canonical long-term product direction
- [`project_docs/PROJECT_INDEX.md`](project_docs/PROJECT_INDEX.md) — source-of-truth map
- [`project_docs/STATUS.md`](project_docs/STATUS.md) — current development checkpoint
- [`docs/INTENDED_USE.md`](docs/INTENDED_USE.md) — current intended-use boundary

> **11 October 2026 governance addendum:** At observed `main` revision `13fadd41e628ff60de2cdfff933b3e2be19f1327`, PR #21's typed influence-control hardening is merged and exact-revision deterministic CI completed successfully. Those outcomes are revision-bound engineering evidence only. The approved Alpha3 Tranche A **engineering contract** has not yet been implemented. Required PR and required CI merge enforcement are not demonstrated in the active branch ruleset; see [G0 governance checkpoint](project_docs/ALPHA3_TRANCHE_A_G0_CHECKPOINT.md). No status of clinical validation, release authorization or production readiness is implied.

---

## Who it's for

```mermaid
flowchart TB
    Core["Shared evidence-control foundation<br/>(authority, provenance, verification, safety, data-plane separation)"]

    Core --> Student["Medical student mode<br/>— learning, concept review, source literacy"]
    Core --> Clinician["GP / clinician research mode<br/>— fast evidence retrieval, Australian jurisdiction,<br/>recency, applicability, conflict inspection"]
    Core --> Researcher["Research mode<br/>— literature/trial discovery,<br/>structured extraction, exportable workflows"]

    style Core fill:#f5f5f5,stroke:#555
```

`student`, `clinician` and `researcher` are **presentation modes**. They are not identity proof, professional credential verification or authorization roles.

**Not in current scope:** autonomous diagnosis, prescribing, patient-specific decision support, emergency triage, or substitute for clinician judgement. Movement across those boundaries would require explicit intended-purpose change control plus the matching clinical, safety, privacy, regulatory and operational evidence.

---

## Open the app in your browser

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Subzteveo/Medical-AI?quickstart=1)

The button starts a **private copy of the latest `main`** in your own GitHub Codespace and opens the app in a new tab. Nothing is hosted for anyone else.

1. Click the button, then **Create codespace** (or **Resume** one you already have). The first start takes a few minutes.
2. Wait for the terminal to print `Invitation code (shown once): …`. That terminal is running `medical-ai-try`.
3. The app opens in a new tab. If it does not, open the **Ports** tab and click the globe next to port 8000. Leave the port private.
4. Paste the invitation code into the sign-in page.

For a new code, press `Ctrl+C` in that terminal and run `medical-ai-try` again. If you reopen the codespace while the app is still running, the new terminal says port 8000 is already in use and makes no new code: use the first code, or run `pkill -f medical-ai-try` and then `medical-ai-try`.

The codespace uses your own GitHub Codespaces allowance; stop it from <https://github.com/codespaces> when you finish.

> Research and learning only. Do not enter personal or patient details. This is an engineering trial and authorises no pilot, clinical use or release.

## Try it on your own computer

```bash
python -m pip install -e .
medical-ai-try
```

`medical-ai-try` creates a private temporary folder, a one-person invitation that lasts seven days, and fresh secrets, then starts the app on this computer only (`127.0.0.1`, port 8000; change with `--port`). It prints the address to open and the invitation code **once, on its own line**. Paste the code into the sign-in page. Press `Ctrl+C` to stop.

Useful flags:

- `--check` prepares and checks everything without starting the server.
- `--state-dir PATH` keeps the folder (it must be new or private to you).

Any address other than `127.0.0.1`, `::1` or `localhost` is refused, and so is a port already in use, before any invitation is made.

Live searches need this computer to reach PubMed and ClinicalTrials.gov.

## Share with a link

An invitation-only Render setup is described in [`docs/SHARE_WITH_A_LINK.md`](docs/SHARE_WITH_A_LINK.md). **A Singapore-hosted Render service already exists:** the connected Render workspace reported a live deployment from 19 December 2026, commit `61a7185484e06434c71ea12f2d2e9fb6f85ce58a` (checked 21 December 2026). That is a hosting control-plane observation, **not** a verified tester login, an approved Australian-hosting exception, or a pilot/public/clinical release. The existing hosting/privacy approval gate and **NO-GO** release decision remain in force. Do not invite users, expand access or redeploy without the applicable approvals.

---

## Engineering principles

The rules the system is built around:

| # | Principle |
| :--- | :--- |
| 1 | A model is never evidence. |
| 2 | No user-visible medical factual claim without recoverable provenance. |
| 3 | Source authority is claim-specific and jurisdiction-aware. |
| 4 | Australian sources, terminology and jurisdiction are first-class where relevant. |
| 5 | Known, unknown, inferred and source-supported information remain distinct. |
| 6 | High-consequence medical claims fail closed. |
| 7 | Conflict and abstention are legitimate outputs. |
| 8 | PHI approval and evidence approval are separate. |
| 9 | Evidence, terminology, clinical-data and research-data planes remain explicitly separated. |
| 10 | Generated prose is a view over verified state; generation must not create medical truth. |
| 11 | Passing engineering tests does not by itself establish clinical safety or release readiness. |

### Why data planes are kept separate

```mermaid
flowchart LR
    subgraph EP["Evidence plane"]
      E1["Literature, guidelines,<br/>regulators, trials"]
    end
    subgraph TP["Terminology plane"]
      T1["SNOMED CT-AU, AMT,<br/>ICD, LOINC, UMLS"]
    end
    subgraph CP["Clinical data plane"]
      C1["Patient / EHR info,<br/>FHIR, SMART<br/>(when and if approved)"]
    end
    subgraph RP["Research data plane"]
      R1["Cohorts, observational<br/>datasets, OMOP<br/>(when and if approved)"]
    end

    EP -. "no cross-influence<br/>without authorization" .-> CP
    EP -. .-> RP
    CP -. .-> RP

    style EP fill:#e8f0ff,stroke:#5176c7
    style TP fill:#f0e8ff,stroke:#8b51c7
    style CP fill:#ffe8e8,stroke:#c75151
    style RP fill:#e8ffe8,stroke:#4aa14a
```

Information from a patient record, research dataset, model, connector or retrieved document must **not** become medical evidence merely because it is available. Permission to process information and permission to influence a medical proposition remain distinct.

---

## How the pilot access gate works

Branch candidate revision `523ab64fd180ab7550c8565dae1cb366c506f159` adds an application-level, **deny-by-default** access boundary for the proposed invitation-only pilot. This is engineering work only; it does not authorise deployment, pilot invitations, clinical use, public release or commercial release.

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant App as Medical&nbsp;AI app
    participant AL as Allowlist<br/>(file or JSON)

    User->>App: Open "/" (public access shell)
    App-->>User: Sign-in page
    User->>App: POST invitation code to /access/session
    App->>AL: Look up credential_id + token digest
    AL-->>App: participant, expiry, revoked?
    alt valid, not expired, not revoked
        App-->>User: HMAC-signed session cookie
        User->>App: Workbench, /v1/evidence/query, /docs
        App-->>User: Protected responses
    else invalid / expired / revoked
        App-->>User: 401 (no echo of submitted value)
    end
```

Runtime configuration is **external to the repository**:

- `MEDICAL_AI_PILOT_ACCESS_JSON` — explicit participant allowlist. Each entry has stable `participant_id`, rotatable `credential_id`, SHA-256 digest of a high-entropy invite token, timezone-aware expiry and revocation flag.
- `MEDICAL_AI_PILOT_SESSION_SECRET` — out-of-repository secret used to HMAC-sign browser sessions. Must contain at least 32 bytes.
- `MEDICAL_AI_PILOT_SESSION_TTL_SECONDS` — optional. Default 28,800 seconds (8 hours). Bounded 300 to 43,200.
- `MEDICAL_AI_PILOT_COOKIE_SECURE` — default `true`. Set to `false` only for controlled local/test HTTP, not for external pilots.

### Starting the server — engineering candidate

```bash
medical-ai-serve
# or dry-run config check:
medical-ai-serve --check-config
```

This is a **start command only**; it does not authorise deployment, pilot invitations or release. `--check-config` prints a redacted readiness report and exits non-zero if any check fails.

- `MEDICAL_AI_TRACE_HMAC_KEY` is required and must contain at least 32 bytes.
- `MEDICAL_AI_PILOT_ACCESS_FILE` may be used **instead of** `MEDICAL_AI_PILOT_ACCESS_JSON` (set exactly one). The file must be a regular, non-symlinked file readable only by its owner. It is re-read on every request, so edits apply without a restart.
- `MEDICAL_AI_HOST` (default `127.0.0.1`), `MEDICAL_AI_PORT` (default `8000`), `MEDICAL_AI_LOG_LEVEL` and `MEDICAL_AI_HTTP_TIMEOUT_SECONDS` are optional. `MEDICAL_AI_WORKERS` must be `1`.

### Managing invitations — engineering candidate

`medical-ai-admin` maintains the allowlist file, with `--allowlist PATH`:

```bash
medical-ai-admin invite  --allowlist ./allow.json --participant-id alice
medical-ai-admin revoke  --allowlist ./allow.json --credential-id xxxx
medical-ai-admin rotate  --allowlist ./allow.json --credential-id xxxx
medical-ai-admin list    --allowlist ./allow.json
medical-ai-admin check   --allowlist ./allow.json
```

A new token is **printed once on standard output and never stored**; only its digest is written. The tool is engineering tooling and does not authorise issuing invitations.

Allowlist JSON rules:

- One top-level field: `participants`.
- Every entry must contain exactly `participant_id`, `credential_id`, `token_sha256`, `expires_at` and an explicit boolean `revoked`.
- Missing, unexpected or duplicate fields fail closed.
- Invite credentials must be 20–512 characters on both Bearer and browser paths. Operators must generate high-entropy values; length alone does not prove entropy.
- Rotate both the token digest and `credential_id` to invalidate previous invitations and their existing sessions.
- Credential-validation errors never echo submitted input.

**Never commit** invite tokens, session secrets or environment files. Generate and deliver invite tokens out of band; only token digests belong in the runtime allowlist. Expiry and revocation are checked on every protected request, including already-issued browser sessions.

### Route boundary in this candidate

| Route | Access |
| :--- | :--- |
| `/` | Public access shell until a valid session exists; the workbench itself is served only after authentication. |
| `/access/session` | Credential exchange endpoint; never places credentials in the URL. |
| `/v1/evidence/query`, `/docs`, `/openapi.json` | Require an active participant. |
| Direct API clients | May use the invite token as a Bearer credential; the same allowlist, expiry and revocation checks apply. |
| `/health` | Intentionally public for liveness/version checks. Exposes no participant or medical query data. |

The authenticated participant ID is attached to request state for the active request; it is **not** currently written into the medical execution trace.

Regression tests are included for fail-closed configuration, unauthenticated and invalid access, valid direct API access, expiry, revocation, existing-session invalidation, browser entry, protected API documentation, request-body identity override attempts and raw credential echo/logging. PR/CI evidence remains the authority for whether those tests actually pass at the final head.

---

## Where this sits in the Australian evidence stack

Medical AI does not try to replace the references Australian clinicians already trust. It is deliberately **positioned alongside** them for the question those references do not directly answer — a presentation that does not fit a pathway, three interacting conditions, or a very recent paper whose status is unclear.

| Reference | Role in Australian practice | Medical AI complements it by |
| :--- | :--- | :--- |
| **Therapeutic Guidelines (eTG)** | Independent treatment advice for ~2,500 conditions | Showing the exact source behind a claim and the raw published evidence |
| **Australian Medicines Handbook (AMH)** | Independent, peer-reviewed medicines reference | Same |
| **HealthPathways** | Locally agreed assessment, management and referral | Same; HealthPathways answers *what to do*, this answers *what the evidence says* |
| **RACGP Red Book** | Preventive care since 1989 | Same |

### 1 November 2026 CDSS exemption alignment

The 1 November 2026 amendment to the TGA's clinical-decision-support exemption (Therapeutic Goods Legislation Amendment (2026 Measures No. 1) Regulations 2026, F2026L01167) clarified the existing CDSS exemption criteria — the TGA's own announcement states the amendments "do not change the scope of the CDSS exemption or introduce new regulatory requirements." The clarified criteria include that decision-support software is exempt only if it "displays the clinical practice guidelines, calculations or logic used so a health professional can readily interpret and verify" each recommendation.

Medical AI's governing rule **a model is never evidence** and its design discipline of claim-level provenance, inspectable authority dimensions, inspectable PHI/data-plane state and fail-closed on high-consequence claims are a deliberate architectural match for that condition. This is a design posture, not a TGA determination.

See [`docs/INTENDED_USE.md`](docs/INTENDED_USE.md) for the full engineering position on current intended purpose and the regulatory posture.

---

## Development workflow

```mermaid
flowchart LR
    F["feat/*<br/>fix/*<br/>test/*<br/>docs/*<br/>chore/*<br/>(short-lived)"]
      -- "pull request + review" --> M["main<br/>(stable integration branch)"]
```

- `main` is the stable integration branch. Do not push feature work directly to `main`.
- Development happens on **short-lived branches** and enters `main` through **reviewed pull requests**.
- Keep one primary concern per PR where practical.
- Every safety or behaviour change needs a regression test that can fail for the defect being addressed.
- Do not weaken tests to make a safety regression green.
- Do not merge with required checks failing, skipped, stale or absent.

See [`AGENTS.md`](AGENTS.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md) for the full workflow, evidence vocabulary and safety invariants.

### Alpha3 deterministic harness (engineering fixtures)

Run the bounded Alpha3 evidence-fidelity engineering harness:

```bash
python -m medical_ai.evals.alpha3_evidence_fidelity --json-out /tmp/alpha3-evidence-fidelity.json
```

The default evaluation requires all six cases to execute and four fixed cases to pass. **Conflict and population mismatch remain BLOCKED and are never counted as passes.** `--required-case-id` only adds execution requirements. Case-set policy cannot remove baseline cases or downgrade required tiers. Invalid policy exits non-zero.

Recall and first-authoritative rank describe **synthetic fixture source order** after pipeline admission (`trace.source_ids`), not measured live retrieval or ranking. Normalization is observed in the fixture connector. Current-pipeline live recall, clinical entailment and live-source ranking remain **unproven**.

See [the coverage map](docs/ALPHA3_ENGINEERING_HARNESS.md) for remaining Issue #4 gaps.

Run focused harness tests:

```bash
python -m pytest tests/test_alpha3_evidence_fidelity_eval.py -q
```

---

## Privacy

Do **not** place real patient identifiers, Medicare numbers, medical-record data, secrets, access tokens or other sensitive information in issues, pull requests, commits, fixtures, screenshots, logs or CI artifacts.

Evidence authority and information-handling/PHI authority are **separate controls**. Availability to the system never grants an object authority to influence medical truth.

---

## Licensing

Do not copy proprietary medical content into the repository unless the project has explicit rights to store and redistribute it. Source adapters must preserve licensing and access constraints.

See [`SECURITY.md`](SECURITY.md) for security policy and [`CONTRIBUTING.md`](CONTRIBUTING.md) for the contributor workflow.
