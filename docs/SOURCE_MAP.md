# Source Map — alpha2

| Source | Role | Authority | Production influence in alpha2 |
|---|---|---|---|
| PubMed via NCBI E-utilities | Literature discovery and abstract retrieval | NLM/NCBI index + source publications | Yes, only for extractive literature claims with exact passage support |
| ClinicalTrials.gov | Trial discovery and registered-study facts | U.S. National Library of Medicine registry; study information is sponsor/investigator submitted | Yes, only for registry/discovery facts with exact passage support; not efficacy/safety authority |
| Model latent knowledge | None | Not evidence | No |
| TGA | Planned AU regulator adapter | Australian regulator | Not implemented |
| PBS | Planned AU subsidy adapter | Australian Government | Not implemented |
| SNOMED CT-AU / AMT | Planned terminology plane | Australian terminology ecosystem | Not implemented |

Alpha2 never substitutes PubMed or ClinicalTrials.gov for an Australian regulatory authority.

> **17 December 2026 live probe (engineering only).** The live-source smoke (`python -m medical_ai.evals.live_source_smoke`, six synthetic, non-identifying questions) reached PubMed through NCBI E-utilities and ClinicalTrials.gov: 6 of 6 probes returned records. This shows that the two sources above answered on that day; it adds no source, changes no authority and says nothing about whether an answer is correct. TGA, PBS and SNOMED CT-AU / AMT remain **Not implemented**, and the Australian-authority kernel is still an owner-gated decision. See `project_docs/evidence/live-source-smoke-20261217/README.md`.
