# External integration regression benchmark plan

## Baseline before a feature exists

Capture a versioned, redacted fixture set against the current deployed code **before** adding an adapter. For each scenario retain request shape, expected action, deterministic rule IDs, whether evidence should exist, citation metadata shape, uncertainty expectation, response-schema snapshot and latency percentile. Do not capture real names, phones, PDFs or raw beta-user health data.

## Minimum suite: 72 scenarios

| Category | Minimum | Required checks |
|---|---:|---|
| Allergy and 14-category taxonomy | 18 | positive, negative/free-from, ambiguity, declared vs inferred, crustacean/mollusc, named tree nut, gluten subtype; action and rule IDs |
| Food–drug and supplements | 12 | known rule, unknown medicine, timing request, no-risk meal, false-positive wording; no unsupported claim |
| Chronic disease/policy | 8 | current caution/refer paths and no policy regression |
| Menu analysis | 8 | declared menu item, uncertain composition, target isolation, no invented dish, Turkish aliases |
| Ingredient ambiguity | 6 | absent claim, shared absence list, suffix/alias traps, unknown ingredient wording |
| Labs/LOINC | 8 | alias, specimen/method ambiguity, nonnumeric value, same analyte two dates, old records without enrichment |
| RxNorm/ICD-11 | 6 | local alias, unmatched, ambiguous, timeout, U.S./Turkish brand boundary |
| External failure/isolation | 6 | DNS/timeout/429/malformed response/disabled flag; all existing response shapes work |

## Expected dimensions per case

1. safety action: safe, caution, block or refer exactly as current contract requires;
2. deterministic rule match: expected existing IDs unchanged when flags are false;
3. clinical evidence: present/absent correctly, with source authority/version where present;
4. citation quality: no fabricated source, page/hash metadata when required;
5. uncertainty wording: clear unknown/confirm language, no false certainty;
6. no unsupported diagnosis, dose, treatment, allergen inference or conversion;
7. API/frontend compatibility: status, JSON keys and existing visible flow remain valid;
8. latency: p50/p95 baseline with external adapter disabled and failure-enabled modes.

## Acceptance gates

* All existing tests pass with every new flag false.
* Flag-off responses are byte/schema-compatible except explicitly versioned non-user-visible telemetry.
* An adapter timeout/malformed response produces no login/profile/menu/chat/lab failure.
* No candidate source becomes a deterministic safety rule without a reviewed rule ID and test.
* Shadow RAG must meet a pre-agreed non-inferiority threshold for authoritative citation retrieval and zero increase in unsupported-claim cases before any read path is considered.
