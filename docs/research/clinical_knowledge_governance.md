# Clinical knowledge governance

## Candidate-rule pipeline

```mermaid
flowchart TD
  A[External source] --> B[Candidate fact]
  B --> C[Source and licence check]
  C --> D[Evidence-class assignment]
  D --> E[Duplicate and conflict check]
  E --> F[Domain expert review]
  F --> G{Decision}
  G -->|approved| H[Versioned CureMenu rule]
  G -->|rejected| I[Rejected register]
  G -->|more evidence| J[Research queue]
  H --> K[Regression test + provenance]
  K --> L[Production]
```

## Required records

Each candidate carries immutable source URL, retrieval date, source version/date, licence status, jurisdiction, evidence class, exact quoted/paraphrased claim with location, entities/IDs, uncertainty, proposed user wording, conflict links, reviewer decision and expiry/recheck date. A production rule additionally records rule version, test IDs and effective/deprecated dates.

## Decision rights

| Question | Required reviewer |
|---|---|
| Food–drug, dosing, administration timing, brand/active ingredient mapping, supplements | pharmacist / clinical pharmacist |
| Diet-disease constraint, food substitution, allergen-safe menu wording, portions | dietitian |
| Urgent symptoms, diagnostic interpretation, complex disease interaction | physician where appropriate |
| Consent, storage, licence, redistribution, cross-border provider use | privacy/legal counsel |
| schema, provenance, versioning, regression coverage, access control | software reviewer |

## Hard gates

1. Evidence class D–G is **candidate discovery only**.
2. `LICENSE_STATUS=UNKNOWN_REQUIRES_LEGAL_REVIEW` blocks local storage, commercial exposure and redistribution.
3. A rule requires an applicable jurisdiction, exact source/version, expert approval, test case and expiry/review date.
4. A label/research conflict is unresolved until recorded and reviewed; it must yield caution/refer, not a silent “safe”.
5. Historical decisions retain the source/rule versions used at the time.

## Refresh and revocation

Poll APIs or manifests at the documented cadence; record a hash/version and detect deleted/changed records. Do not overwrite a used source snapshot: mark it superseded and retain the audit pointer subject to source licence and retention policy. New/changed official labels trigger pharmacist triage before rules change.
