# CureMenu external clinical and nutrition data audit

**Scope:** read-only research and gap analysis. No production rule, source asset, dependency or clinical behaviour was changed.
**Research date:** 12 August 2026. **Jurisdiction priority:** Türkiye.
**Safety position:** external records are not CureMenu rules. A source is usable only through the governance path in [clinical_knowledge_governance.md](clinical_knowledge_governance.md).

## Executive summary

### Ten external sources worth retaining on the evaluation list

1. Turkish Food Codex / Ministry of Agriculture and Forestry — local allergen and labelling baseline.
2. TİTCK product information (KÜB/KT) — Turkey-specific medicine labels; access/reuse must be established before use.
3. WHO ICD-11 — disease terminology and stable identifiers.
4. LOINC — laboratory observation identifiers.
5. USDA FoodData Central — generic nutrient composition and portions.
6. NLM RxNorm — medicine-name normalization, explicitly U.S.-centric.
7. DailyMed / openFDA labels — source documents and label discovery, not direct treatment advice.
8. EMA product information / PMS — European label cross-check where a Turkish equivalent is unavailable.
9. ChEBI — chemical-component terminology.
10. FoodOn — food taxonomy and ingredient/processing vocabulary.

### Five first integrations to evaluate

| Priority | Candidate | First use only | Why |
|---|---|---|---|
| 1 | Turkish Food Codex 14 allergens | reviewed Turkish aliases and menu/label disclosure vocabulary | directly relevant to local restaurant and packaged-food flows |
| 2 | WHO ICD-11 | terminology lookup and stored canonical IDs | removes LLM-only disease coding ambiguity |
| 3 | LOINC | lab-test alias/unit mapping, never interpretation by itself | makes longitudinal laboratory records comparable |
| 4 | USDA FoodData Central | generic-food nutrient facts with source/version | public-domain, documented nutrient basis; not a Turkish product catalog |
| 5 | RxNorm + reviewed TİTCK mapping | medicine-name normalization only | separates user-entered brand/generic names from safety-rule authoring |

These are **not** approval to implement. Turkish drug-product coverage needs a pharmacist and legal review; LOINC and ICD-11 need their licence notices preserved.

### Highest current clinical-coverage gaps

**Top 10 general gaps:** (1) no canonical IDs across domains, (2) no versioned external terminology snapshot, (3) only six high-risk medication rules, (4) no dose/route/form representation, (5) incomplete evidence registry, (6) LLM-assisted disease coding for unknown terms, (7) no unit conversion/reference-range model for laboratories, (8) no local packaged-food/GTIN source, (9) no structured supplement model, (10) no country-aware drug-brand normalization.

**Top 10 allergy gaps:** Turkish 14-allergen coverage is not demonstrated for celery, mustard, sesame, sulphites, lupin and molluscs; crustaceans and molluscs need independent taxonomy; gluten cereal subtypes need aliases; tree nuts need species-level aliases; hidden/derived ingredient aliases are limited; intolerance and IgE allergy are only text values; cross-contact is not represented; declared versus inferred ingredients are not distinguished; Turkish dish decomposition is not canonical; restaurant uncertainty is not encoded as evidence.

**Top 10 food–drug gaps:** administration-with-food instructions; timing/spacing rules; calcium/iron/mineral binding interactions; grapefruit scope; tyramine/MAOI scope; potassium/sodium restrictions; vitamin K consistency handling; supplement/herb interactions; CYP/transporter evidence; Turkish brand-to-active-ingredient resolution. The current six rules must not be treated as exhaustive.

**Five lab opportunities:** LOINC mapping; analyte aliases (e.g. HbA1c variants); unit normalization/conversion with provenance; specimen/method/reference-range fields; report collection date separate from upload date.

### Explicit exclusions and required reviews

* **Never production truth:** FooDrugs, FARFOOD, OnSIDES and all Hugging Face / text-mined / synthetic datasets. They may generate a review queue or benchmark an extractor only.
* **Legal review:** TİTCK access/reuse, DailyMed/openFDA downstream redistribution, EMA PMS/ePI terms, Open Food Facts database rights, DrugCentral exact CC variant, FooDrugs data release, FARFOOD repository data, all Hugging Face datasets, and any third-party content embedded in LOINC/RxNorm/PubChem.
* **Pharmacist review:** every medicine-food, medicine-supplement, timing, route, dose or Turkish-brand mapping.
* **Dietitian review:** disease-nutrition constraints, portions, food substitutions, Turkish food decomposition and allergen-safe alternatives.

## Current-state inventory

| Module/file | Purpose and data structure | Current terminology/evidence | Coverage and evident gap |
|---|---|---|---|
| `src/models.py` | Pydantic `AileUyesi` / `KullaniciProfili`; free-text `hastaliklar`, `alerjiler`, `ilaclar`, `notlar` | user-entered Turkish text; no external IDs | no allergy type, medication dose/route, lab or supplement entity model |
| `src/profile_context.py` | target resolution, profile snapshot, SHA-256 profile fingerprint and memory namespace | free-text values deduplicated; profile metadata carries target scope | strong target isolation; no canonical disease/drug/food IDs |
| `src/profil_utils.py` | small `_ICD11_COMMON_MAP`, cache and LLM fallback for disease wording | selected ICD-11 labels; unknown mapping can use model output | WHO terminology is not queried/validated at source; mapping provenance absent |
| `src/quality/ingredient_catalog.py`, `src/rules/ingredient_catalog.json` | alias matcher over a versioned local catalog | `ingredient_catalog:v1`, 76 ingredients | Turkish aliases only as curated locally; no FoodOn/chemical link or derived-ingredient graph |
| `src/quality/rule_engine.py`, `src/rules/food_constraints.json` | deterministic profile-vs-food rule engine | `food_constraints:v1`, 9 profile rules, positive/absence wording guard | no comprehensive official 14-allergen representation or confidence by ingredient evidence |
| `src/medical_knowledge/medication_rules.py`, `data/high_risk_medications.json` | high-risk medication matching and severity | `high_risk_medications:v2`, 6 rules, local aliases | no normalization service, dose/route/timing model, country-specific brands or rule completeness claim |
| `src/medical_knowledge/provenance.py`, `data/clinical_evidence_registry.json` | rule provenance loader/validator | registry schema v1; source hash, authority and review fields | valuable structure, but narrow source/rule coverage; requires reviewed source lifecycle |
| `src/medical_knowledge/safety_checker.py`, `src/quality/policy_engine.py`, `src/chat_response.py` | deterministic medication safety plus review policies and user wording | safe/caution/avoid/unknown-like semantics, policy review for minors/pregnancy/kidney context | SAFE–CAUTION–BLOCK–REFER is distributed, not a single formally enumerated clinical decision model |
| `src/menu_agent.py`, `src/routers/tools.py` | menu link/photo analysis and post-checking; logs context | LLM extracts menu text; deterministic checks are available in broader flows | menu ingredients are often uncertain; no structured evidence of declared vs inferred ingredients |
| `src/routers/tools.py`, `frontend/modules/lab-upload.js` | PDF report extraction and graph UI; biomarkers in interaction metadata | name/value/unit plus report date prompt | no LOINC/unit/reference-range normalization; graph requires comparable numeric observations |
| `src/memory.py` | Chroma user memory and official-scoped clinical retrieval | source metadata/citations, redaction, retrieval filter | source assets are local; no external refresh or licence ledger |
| `src/database.py`, `src/governance/*`, `src/routers/governance.py` | interaction logs, clinical decisions and decision events | target metadata, citations, component versions | audit trail exists; no canonical entity/evidence-document identifiers |

The existing project already has important safety primitives: target-scoped snapshots, redaction, versioned local registries, deterministic checks, provenance fields and decision-event logging. This audit does **not** assess clinical correctness of any current rule.

## Turkey-first findings

The Ministry’s current Codex information describes 14 allergen/intolerance categories and says allergen information must be available in collective-consumption settings. The list includes gluten cereals, crustaceans, egg, fish, peanut, soy, milk including lactose, named tree nuts, celery, mustard, sesame, sulphites above the stated threshold, lupin and molluscs. This should be the local baseline, not the U.S. FALCPA list. Source: [Ministry Codex page](https://www.tarimorman.gov.tr/Konular/Gida-Ve-Yem-Hizmetleri/Gida-Hizmetleri/Kodeks?Ziyaretci=Tuketici) and [label guidance](https://www.tarimorman.gov.tr/GKGM/Belgeler/DB_Gida_Isletmeleri/temp/TGK_Gida_Etiketleme_Tuketici_Bilgilendirme_Yonetmelik_Kilavuzu.pdf).

International data does not safely transfer unchanged: RxNorm and DSLD are U.S.-centric; USDA branded products are not a Turkish barcode catalogue; FDA/EMA labels can differ from Turkish KÜB/KT; serving descriptions and Turkish recipes require local alias/decomposition review. A rule may be clinically supported but still need a Turkish label/product check.

## Evidence and conflict policy

Facts must retain the following distinct evidence class, never a collapsed score: **A OFFICIAL_REGULATORY, B CURATED_CLINICAL, C PEER_REVIEWED_HUMAN, D TEXT_MINED, E COMPUTATIONAL_PREDICTION, F CROWDSOURCED, G SYNTHETIC**. A–C can enter expert review; D–G cannot become an automatic user-facing safety rule.

When sources conflict, create a record containing both source URLs/versions/dates, jurisdiction, exact conflict, evidence class, decision owner and resolution. Prefer the applicable Turkish official label/regulation for a Turkish product; otherwise preserve uncertainty and route to clinician review. Never silently choose a result from an extractor or model.

## Phased roadmap

1. **Phase 1 — terminology and official data:** build a design-only identifier map for ICD-11, LOINC, drug-normalization candidates and Turkish 14-allergen aliases; prepare licence notices and source-version recording.
2. **Phase 2 — evidence enrichment:** ingest no rule automatically; establish source refresh jobs, change detection, document hashes and candidate-review queue.
3. **Phase 3 — expert-reviewed rule expansion:** pharmacist-reviewed food/drug and supplement candidates; dietitian-reviewed Turkish allergy/nutrition constraints; each accepted rule gets provenance and regression tests.
4. **Phase 4 — research layer:** use text-mined/predicted datasets only for candidate discovery or offline benchmark evaluation, visibly separated from production evidence.

Full source details: [external_health_source_matrix.csv](external_health_source_matrix.csv), [data_license_matrix.md](data_license_matrix.md), [clinical_gap_candidates.csv](clinical_gap_candidates.csv), [canonical_identifier_strategy.md](canonical_identifier_strategy.md).
