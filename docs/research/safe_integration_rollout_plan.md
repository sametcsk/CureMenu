# Safe external-data integration rollout plan

**Design only — no runtime, data, configuration or deployment change is proposed by this document.** Existing beta behaviour and all stored data are the compatibility baseline.

## Executive decision

1. **Implement first:** isolated feature-flag infrastructure and offline regression baseline; do not call an external API yet.
2. **Do not implement now:** external clinical RAG ingestion, Turkish drug-brand mapping, automated laboratory interpretation, unit conversion, allergy cross-reactivity rules, product/barcode lookup, or any source with unresolved reuse terms.
3. **Future RAG only after review:** versioned official documents such as applicable Turkish official material, FDA/DailyMed, EMA and NIH ODS; never terminology or prediction datasets alone.
4. **Structured lookup:** USDA FDC generic foods only.
5. **Terminology normalization:** ICD-11, LOINC, RxNorm; they enrich metadata and never replace raw user text.
6. **Offline research only:** FooDrugs, FARFOOD, OnSIDES, Hugging Face datasets and all text-mined/predicted/crowdsourced sources.
7. **Highest-risk files to avoid:** `src/database.py`, `src/models.py`, `src/memory.py`, `src/profile_context.py`, `src/routers/auth.py`, `src/routers/profile.py`, `src/routers/chat.py`, `src/quality/rule_engine.py`, `src/rules/*`, `data/clinical_evidence_registry.json`.
8. **Highest-risk operations:** profile JSON rewrite, SQLite schema rewrite, changing `CUREMENU_DB_PATH`/`CHROMA_PERSIST_DIR`, deleting/rebuilding a Chroma collection, changing memory namespaces, altering current rule sources.
9. **Required flags:** `ENABLE_ALLERGEN_V2`, `ENABLE_ICD11_NORMALIZATION`, `ENABLE_LOINC_NORMALIZATION`, `ENABLE_USDA_LOOKUP`, `ENABLE_RXNORM_NORMALIZATION`, `ENABLE_CLINICAL_EVIDENCE_V2` — each defaults to `false`.
10. **First production-safe change:** add flags and inert adapter interfaces with complete tests, all disabled; deploy and prove existing responses are unchanged.

## Current runtime path to preserve

| Concern | Current path and contract |
|---|---|
| App/router entry | `api.py` creates FastAPI and registers `auth`, `profile`, `chat`, `tools`, `governance`, `grocery`, `privacy` routers. |
| Registration/login | `src/routers/auth.py` → `profil_getir_db` / `profil_kaydet_db` in `src/database.py`; auth cookies/tokens are frozen. |
| Profile persistence/loading | `src/routers/profile.py` saves Pydantic `KullaniciProfili` JSON in `profiles.profil_data`; `GET /api/profile/me` exposes backend fingerprints. |
| Target/fingerprint | `src/profile_context.py`: `resolve_profile_snapshot`, `profile_fingerprint_map`, target-scoped snapshot and memory namespace. |
| Disease text | `src/profil_utils.py`: small local ICD map, cache and LLM fallback; raw strings remain in profile JSON. |
| Allergy/ingredient/rules | `src/quality/ingredient_catalog.py` + `src/rules/ingredient_catalog.json`; `src/quality/rule_engine.py` + `src/rules/food_constraints.json`. |
| Medicine safety | `src/medical_knowledge/medication_rules.py`, `src/medical_knowledge/safety_checker.py`, provenance from `src/medical_knowledge/provenance.py`; existing local rules remain authoritative. |
| Chat/RAG | `src/routers/chat.py` resolves snapshot, applies fast/safety paths, calls graph where applicable; `src/memory.py` owns Chroma and official retrieval. |
| Chroma collections | `kullanici_hafizasi` user memory; `settings.CLINICAL_RAG_COLLECTION` default `klinik_kutuphane_v2`; `settings.CLINICAL_OFFICIAL_RAG_COLLECTION` default `clinical_official_evidence_v1`. |
| Menu/labs | `src/routers/tools.py` calls `src/menu_agent.py` for menu flows; `/api/upload-health-record` records extracted biomarkers; `frontend/modules/lab-upload.js` renders historical graph. |
| Governance | `src/governance/*` plus SQLite `clinical_decisions`/`decision_events`; citations and component versions are persisted. |
| Railway assumption | `src/config.py` uses explicit `CUREMENU_DB_PATH` in production and `CHROMA_PERSIST_DIR`; current live volume/path is frozen and must be inspected, not changed, before a rollout. |

## Additive adapter contract

Every adapter accepts a small normalized input and returns one of:

* `available=true, result=<validated metadata>, source=<versioned provenance>`;
* `available=false, reason=<safe operational code>`.

It must not raise into login, profile load, chat, menu, lab or plan flows. The caller may invoke it only if its flag is true. Any timeout, malformed response, ambiguous mapping, missing licence approval or incomplete review returns `available=false`; the existing path executes unchanged. Adapter output must be treated as candidate metadata until the relevant expert gate is satisfied.

## Workstream designs

### A. Turkish 14-allergen taxonomy (`ENABLE_ALLERGEN_V2=false`)

**Phase-1 artifact:** a dietitian/legal-reviewed specification, not a rule-file replacement. It defines canonical categories, Turkish aliases and separate `declared`, `inferred`, `unknown`, and `cross_contact_unknown` ingredient-evidence states. It keeps crustaceans separate from molluscs; tree nuts species-specific; gluten cereals subtype-specific; and records a source/version for every alias.

**Future placement:** an isolated `src/medical_knowledge/allergen_taxonomy_v2.py` loader plus a versioned non-production asset. Existing `ingredient_catalog` and `food_constraints` stay read/write untouched. A flag-on adapter may emit candidate matches alongside the existing `RuleEngine` result; it cannot block/allow or rewrite current results in its first rollout.

**Fallback:** flag false, missing review, unmatched alias or unknown composition returns no V2 effect; `RuleEngine` alone continues. Required tests: all 14 categories, species aliases, negative “free-from” claims, declared vs inferred, unknown/cross-contact wording, current v1 regression snapshot, Turkish menu examples. Dietitian and legal approval are mandatory before activation.

### B. ICD-11 candidate normalization (`ENABLE_ICD11_NORMALIZATION=false`)

**Envelope:** `raw_text`, `normalized_text`, `system`, `code`, `version`, `mapping_method`, `mapping_confidence`, `review_status`, `source_url`, `retrieved_at`. It is derived metadata; existing `hastaliklar: list[str]` remains untouched.

**Flow:** raw disease text → local Turkish normalization → optional WHO ICD-11 lookup with a hard deadline → validated candidate(s) → sidecar/runtime metadata → existing `profil_utils` and safety path. No candidate is diagnosis validation. Ambiguity yields `review_status=ambiguous`, no selected code. LLM output is never authoritative; at most it provides `mapping_method=llm_candidate` requiring review.

**Caching/version:** short-lived in-memory cache during request; only an approved, version-pinned sidecar cache after a schema/data review. Pin WHO release/API version and record it per result. No profile rewrite/backfill in phase 1. Failure returns existing disease string behaviour.

### C. LOINC lab normalization (`ENABLE_LOINC_NORMALIZATION=false`)

The current PDF extractor retains name/value/unit/date metadata. An optional adapter may append `candidate_loinc`, `loinc_version`, `analyte_normalized`, `unit_raw`, `specimen_raw`, `method_raw`, `mapping_status` to the extraction result or a non-production sidecar. It must not alter graph eligibility, reference range, normal/abnormal status, unit conversion or user wording. Historical records without metadata remain renderable because `name/value/unit` are still the source fields.

Require pathology/physician review for mapping rules involving specimen/method and every future conversion. Unknown or ambiguous analyte remains current text only. Tests cover HbA1c aliases, same label/different specimen, numeric/non-numeric result and historical record compatibility.

### D. USDA FoodData Central (`ENABLE_USDA_LOOKUP=false`)

Use a separate structured adapter only for generic-food search/result fields: `fdc_id`, `description`, `data_type`, nutrient IDs/amounts, basis (`100g` or serving), source release and retrieval time. Do not write FDC text into clinical RAG; do not alter plan generation, calories, safety actions or Turkish branded products.

Use server-side API key storage, a small bounded timeout, no user PII, request coalescing/rate limiter and cache keyed by FDC ID plus release. Start with **no persistent cache**; evaluate an optional dedicated cache after a data/retention review. On failure/429/stale result, omit enrichment and keep current response. Citation/attribution must name FDC and release.

### E. RxNorm candidate normalization (`ENABLE_RXNORM_NORMALIZATION=false`)

Raw medicine text → existing local normalizer/aliases → optional RxNorm candidate → candidate generic/RxCUI/version → reviewed local mapping only → unchanged deterministic medication rules. RxNorm is U.S.-centric; Turkish brand mapping is a separate pharmacist- and legal-approved TİTCK workstream. An unmatched/ambiguous/API-failed result leaves `src/medical_knowledge/medication_rules.py` exactly as it behaves today.

## RAG and shadow collection policy

Classify sources as structured lookup (USDA), terminology (ICD-11/LOINC/RxNorm), official-evidence RAG (only legally approved and professionally reviewed official documents), or offline research only. Do not put external records into the current collections.

For future evidence evaluation create a **new**, versioned shadow collection, e.g. `clinical_official_evidence_v2_shadow`, using the current embedding model first. Its manifest must contain source allowlist, URL, authority, jurisdiction, licence decision, retrieval date, document/page hash, source version and ingest-tool version. It receives no production reads initially. Compare offline against a frozen benchmark: recall of approved citations, source authority, unsupported-claim rate, latency and regression deltas. Never rebuild/delete `kullanici_hafizasi`, `klinik_kutuphane_v2` or `clinical_official_evidence_v1`.

## Failure-isolation defaults

| Adapter | Connection / total deadline | Retries | Cache | User experience | Circuit breaker |
|---|---|---|---|---|---|
| ICD-11 / LOINC / RxNorm | 0.5 s / 1.5 s | none on interactive request | memory only initially | no visible change; existing flow | no initially; add after measured repeated failures |
| USDA | 0.5 s / 2 s | at most one for idempotent lookup, never on 429 | bounded FDC-ID cache only after review | omit optional nutrient detail | yes if quota/5xx failures persist |
| official RAG shadow ingest | offline job, not request path | job-level controlled | manifest only | no production impact | job halt/review |

Logs carry adapter name, status class, latency, source/version and opaque request correlation only—never raw health text, profile name, phone or API key.

## Four development iterations

1. Freeze a current behaviour baseline and add flag/config test scaffolding with all flags false.
2. Create reviewed data specifications and isolated non-invoked adapter interfaces; unit-test failure contracts.
3. Build offline terminology fixtures plus the shadow-evidence ingest/evaluation tooling; no production reads/writes.
4. Deploy all flags false, compare baseline, then enable **one** metadata-only feature for internal/admin evaluation only after its legal/expert gate.

Details: [file change matrix](integration_file_change_matrix.csv), [benchmark plan](regression_benchmark_plan.md), [feature-flag plan](feature_flag_rollout.md), [compatibility plan](data_backward_compatibility_plan.md).
