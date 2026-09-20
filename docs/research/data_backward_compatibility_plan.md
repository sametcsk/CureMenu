# Data, Chroma and backward-compatibility plan

## Compatibility invariant

Existing raw profile strings, profile IDs, SHA-256 fingerprints, SQLite records, interaction metadata, clinical decisions, memory namespaces and Chroma collections remain valid and readable without any external integration. A disabled feature must not create a database write or change an API response.

## Safe enrichment shape

Phase 1 uses derived runtime metadata or redacted test fixtures only. If later persistence is justified, prefer a new optional sidecar record keyed by account/target and raw-field hash, with `schema_version`, source/version, mapping status and timestamps. It must never replace `profiles.profil_data`, mutate a saved raw string, require a new field when loading an old record, or alter profile fingerprints/memory namespaces.

| Existing asset | Compatibility rule | Future safe approach | Unsafe operation |
|---|---|---|---|
| `profiles.profil_data` | JSON must parse exactly as now for every user | optional sidecar/derived envelope; old profiles have no enrichment | rewrite disease/allergy/drug arrays to IDs |
| `profiles`/auth | login/register schema and tokens are frozen | no adapter call in auth path | external lookup at registration/login |
| `interaction_logs` | historic metadata may be absent | optional new metadata only after explicit API contract review | make historical metadata mandatory |
| `clinical_decisions`/events | preserve existing citations/component versions | new evidence version references only in new decision fields after review | overwrite historical decisions/citations |
| profile fingerprint | controls caches/history/memory scope | canonical metadata excluded from V1 fingerprint until separately designed | include new mappings and silently invalidate users |
| `kullanici_hafizasi` | account-scoped opaque namespace and deletion behaviour frozen | no new collection writes for terminology | rebuild/delete/rename collection |
| `klinik_kutuphane_v2` | current clinical retrieval remains active | read-only baseline comparison | rebuild in place |
| `clinical_official_evidence_v1` | current official retrieval remains active | new `*_v2_shadow` only | delete or switch production reads without evaluation |
| Railway volume | paths and volume contents are authoritative | read-only manifest/count validation | path change, volume replacement or cleanup job |

## Chroma safety runbook (future)

1. Before any shadow work, take an approved volume/database backup and capture collection names/counts using read-only commands.
2. Create only a new versioned collection such as `clinical_official_evidence_v2_shadow`; never use a name matching an existing production collection.
3. Pin current embedding model first; record model name, ingest-tool commit, input manifest, source hashes and collection count.
4. Run offline retrieval benchmarks with explicit production reads disabled.
5. A future switch requires a separately approved release, feature flag, dual-read comparison and rollback plan. Rollback is setting the new read flag false; it is not a destructive collection action.
6. Account deletion/retention code must continue to target only `kullanici_hafizasi`; shadow evidence collections cannot be included in user-memory lifecycle code.

## Migration-risk table

| Proposed future action | Risk | Preconditions | Rollback |
|---|---|---|---|
| Runtime-only ICD/LOINC/RxNorm candidate | low | flag false by default; adapter test/failure isolation | disable flag |
| Optional sidecar mapping persistence | medium | data model, privacy and migration review; old-record tests | stop writes; retain sidecar read ignored |
| New USDA cache | medium | legal/retention review, source-version/cache eviction policy | disable lookup; cache remains non-authoritative |
| New shadow RAG collection | medium/high | backup, manifest, collection count, offline benchmark | disable reads; preserve collection |
| V2 allergen action path | high | dietitian/legal review, full regression, expert sign-off | disable flag and return V1 RuleEngine |
| Any rewrite of profile JSON/fingerprint/Chroma | very high | separate migration/recovery plan approved outside this rollout | not permitted in this plan |

## Railway operational preservation

`src/config.py` requires an explicit production `CUREMENU_DB_PATH` and uses configured `CHROMA_PERSIST_DIR`; the currently live persistent volume is a contract. Before any deploy, compare the current environment settings and read-only DB/collection counts to a recorded baseline. Never infer that a new container path is equivalent, and never run `clean_db.py`, collection rebuild or volume cleanup as part of an integration rollout.
