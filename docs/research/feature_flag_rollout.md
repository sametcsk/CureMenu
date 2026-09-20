# Feature-flag rollout and deployment plan

## Flag policy

| Flag | Default | Owner before enablement | Enables | Never enables |
|---|---:|---|---|---|
| `ENABLE_ALLERGEN_V2` | false | dietitian + legal + software | candidate taxonomy metadata, later reviewed V2 evaluation | diagnosis, automatic cross-reactivity, unreviewed blocks |
| `ENABLE_ICD11_NORMALIZATION` | false | clinical terminology reviewer + software | candidate ICD-11 envelope | profile rewrite or diagnosis validation |
| `ENABLE_LOINC_NORMALIZATION` | false | pathology/physician + software | biomarker metadata enrichment | interpretation, reference ranges, unit conversion |
| `ENABLE_USDA_LOOKUP` | false | dietitian + legal + software | generic-food structured enrichment | meal-plan/calorie/safety decision change |
| `ENABLE_RXNORM_NORMALIZATION` | false | clinical pharmacist + legal + software | U.S.-scoped candidate generic/RxCUI | Turkish-brand inference or rule replacement |
| `ENABLE_CLINICAL_EVIDENCE_V2` | false | legal + domain expert + software | shadow/approved evidence evaluation path | replacement/deletion of current official collection |

Flags belong in the existing settings/config layer (`src/config.py`) as explicit booleans defaulting false; missing environment variables therefore preserve current behaviour. Their status should be logged once at startup using names only, never user input or secrets. Tests override settings in an isolated process/fixture. A flag must be independent: no flag may activate another feature.

## Deployment stages

| Stage | Entry criteria | What runs | Tests/evidence | Rollback trigger and method | Data risk |
|---|---|---|---|---|---|
| 0 — design | plans and licences documented | nothing | document review | N/A | none |
| 1 — isolated code | contract + test fixtures approved | modules compiled; all flags false | unit tests, existing full regression | revert isolated code; flags remain false | none |
| 2 — inert production deploy | baseline snapshot exists | current paths only | login/profile/chat/menu/lab/plan smoke; collection/db counts | redeploy prior image or set all flags false | low |
| 3 — offline/shadow | source and licence approved | shadow evaluation job, no production reads | benchmark delta and manifest validation | stop job; leave collections intact | no user-data risk |
| 4 — internal one-feature | relevant expert gate signed | one metadata-only flag for staff/admin | flag-on/off compatibility, timeout fault injection | set that flag false; do not delete metadata | low |
| 5 — small beta | stage-4 acceptance and monitoring | opt-in/small cohort if product supports it | same safety/latency/citation metrics | disable flag globally | low to moderate |
| 6 — broader beta | expert/legal approval + no regression | one reviewed feature | release checklist and retrospective audit | disable flag / revert adapter only | managed |

No external service is called in stages 0–2. A failed adapter must be operationally equivalent to its flag being false.

## Railway pre-deploy checklist (do not execute automatically)

1. Record current `CUREMENU_DB_PATH`, `CHROMA_PERSIST_DIR`, `RAILWAY_VOLUME_MOUNT_PATH`, app environment and flags from the live service settings without exposing secrets.
2. Confirm database path exists, is writable, has non-zero size and profile count matches a pre-deploy read-only count.
3. Confirm Chroma directory exists and expected collection names are present: `kullanici_hafizasi`, configured clinical collection, configured official collection.
4. Record collection counts and a volume listing/hash manifest; do not run rebuild or cleanup commands.
5. Deploy with all new flags false; re-run authenticated smoke flows and compare counts.
6. If any path, count, profile load, memory retrieval or current API response differs, roll back the application release without changing volume contents.
