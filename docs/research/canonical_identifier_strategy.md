# Canonical identifier strategy (design only)

## Objective

Use canonical IDs to make a user-entered term, an evidence record and a deterministic rule traceable without turning an ontology lookup into clinical advice. The existing free-text fields remain the user-facing input; an identifier layer is an additive, reviewed internal representation.

```mermaid
flowchart LR
  A[User text or document] --> B[Local normalization]
  B --> C[Candidate canonical ID]
  C --> D[Reviewed CureMenu context]
  D --> E[Versioned evidence lookup]
  E --> F[Deterministic rule]
  F --> G[SAFE / CAUTION / BLOCK / REFER]
  G --> H[Decision + provenance event]
```

## Suggested entity envelope

Store, conceptually, `display_text`, `normalized_text`, `system`, `code`, `version`, `mapping_method`, `mapping_confidence`, `review_status`, `source_document_id`, `observed_at`, and `jurisdiction`. Do not overwrite original text. A model-suggested mapping must be `review_status=pending`, never authoritative.

| Domain | Candidate ID | First scope | Important limitation |
|---|---|---|---|
| Disease | WHO ICD-11 URI/code | user-entered disease normalization | terminology code is not a diagnosis validation |
| Lab | LOINC | analyte aliases, specimen/method/unit context | same display name can map differently by specimen/method |
| Drug | RxCUI plus reviewed Turkish product mapping | generic/brand alias normalization | RxNorm is U.S.-centric; active ingredient/route/dose remain required |
| Food | FoodOn ID | generic food and processing taxonomy | not a complete Turkish recipe or product database |
| Chemical/nutrient | ChEBI / PubChem CID | ingredient and nutrient component linking | no clinical interaction conclusion follows from a compound ID |
| Product | GTIN plus reviewed product source ID | barcode/ingredient record | authoritative Turkish source and licence are unresolved |
| Evidence | stable source URL/document ID + hash + publication/version date | provenance | source document must be retained or resolvable under its terms |

## Why this helps

* **Safety:** prevents a vague string match from silently becoming a medication or allergen match.
* **Deduplication:** joins aliases such as a brand/generic name or HbA1c spelling variants while retaining source text.
* **Explainability:** a decision can name the rule, source version and entity mapping used.
* **Multilingual support:** Turkish aliases can map to an ID without replacing Turkish display language.
* **Auditability:** retired IDs/source versions remain on historical decisions.

## Non-goals

This strategy does not create a clinical knowledge graph automatically, infer unrecorded ingredients, infer diagnoses, or permit a third-party dataset to create a safety rule. Mapping failures remain explicit `unmapped` / `needs_review` outcomes.
