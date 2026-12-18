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

## Australian medical websites for manual reference

These are bookmarks for education and research, not new connectors, approved runtime evidence sources, or patient-specific advice. The capability table above still governs what the application can retrieve and use. Check publisher access and reuse terms before importing anything.

| Use | Website | What to look up |
|---|---|---|
| Conditions | [Healthdirect Health Topics A–Z](https://www.healthdirect.gov.au/health-topics) | Plain-language information on conditions. |
| Consumer medicines | [Healthdirect Medicines](https://www.healthdirect.gov.au/medicines) | Search by brand or active ingredient. |
| Australian regulatory information | [TGA Australian Register of Therapeutic Goods](https://www.tga.gov.au/products/regulations-all-products/about-australian-register-therapeutic-goods-artg) and [Consumer Medicine Information](https://www.tga.gov.au/products/regulations-all-products/about-australian-register-therapeutic-goods-artg/consumer-medicine-information-cmi) | Australian register entries and official medicine leaflets where available. |
| Subsidy | [Pharmaceutical Benefits Scheme](https://www.pbs.gov.au/home) | Subsidy listings and restrictions, not regulatory approval. |
| Standards and guidelines | [Australian Clinical Care Standards](https://www.safetyandquality.gov.au/clinical-care-standards) and [NHMRC Guidelines](https://www.nhmrc.gov.au/guidelines) | Australian standards and guidance; check scope and version. |
| Professional references | [Therapeutic Guidelines](https://www.tg.org.au/) and [Australian Medicines Handbook](https://shop.amh.net.au/products/digital/online) | Clinical and medicines references; subscription or institutional access may be required. |
| Remote primary care | [CARPA Standard Treatment Manual, 8th edition (PDF)](https://remotephcmanuals.org.au/download/resources/manuals/CARPA_Standard_Treatment_Manual_8th_Edition.pdf) | Clinician reference for remote primary care, including the NT. |
| Australian publications | [Medical Journal of Australia](https://www.mja.com.au/) and [Australian Prescriber](https://australianprescriber.tg.org.au/) | Australian research and peer-reviewed medicines commentary; neither replaces current clinical guidance. |
| Trial discovery | [Australian Clinical Trials](https://www.australianclinicaltrials.gov.au/about/find) | Find registered trials; registration is not evidence that a treatment works. |

For wider literature discovery, [PubMed](https://pubmed.ncbi.nlm.nih.gov/) is international rather than Australian. A recent paper is not the same thing as current Australian guidance.
