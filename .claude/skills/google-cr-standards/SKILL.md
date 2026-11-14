---
name: google-cr-standards
description: Review CureMenu changes against Google's engineering code review standard — code health over perfection, complexity and over-engineering detection, and severity-labeled findings. Use when reviewing a diff, a pull request, or code that was just written; for clinical, evidence, or privacy regressions use clinical-safety-review instead.
---

# Google Code Review Standards

Use this skill when reviewing any CureMenu change. It adapts Google's `eng-practices` reviewer guide to this repository.

Review the code, never the author. Every finding states what the code does and why that matters — not what the author should have known.

## The standard

Approve a change once it is in a state where it **definitely improves the overall code health** of the system, even if it is not perfect. There is no perfect code, only better code. Seek continuous improvement rather than perfection, and do not block on personal preference when the author's approach is defensible on technical grounds. Technical facts overrule opinion; where neither settles it, consistency with surrounding code wins.

**The one CureMenu exception.** A change that weakens any of the six deterministic food-safety invariants does not improve code health, however well written it is. The same holds for the zero-PHI telemetry policy and for fail-closed behaviour. These are CRITICAL and block the change outright. Everything else in this skill is subordinate to that rule.

## Review order

Do not read the diff top to bottom. Work outward from risk:

1. **Broad view.** Does the change make sense at all? If it should not be built, say so immediately and courteously — before the author invests more work.
2. **Safety layer first.** If `src/quality/**`, `src/medical_knowledge/**`, or `src/privacy/**` is touched, review that first. It gives context for everything else.
3. **Then the router or node** carrying the bulk of the logic, then its tests, then frontend.
4. **Send major design problems immediately**, without finishing the review. Continuing is wasted effort if the code under review is about to disappear.

## What to look for

- **Design** — does the change belong here, and does it integrate with the rest of the system?
- **Functionality** — does it do what the author intended, and is that good for users? Users means end users *and* the next developer. Look for edge cases visible from reading.
- **Complexity** — too complex means it "can't be understood quickly by code readers", or that developers are likely to introduce bugs when they modify it. Check lines, functions, and modules.
- **Over-engineering** — code made more generic than it needs to be, or functionality not presently needed. Push the author to solve today's problem, not the one they speculate *might* need solving later. See the `karpathy-minimalism` skill.
- **Tests** — appropriate unit or integration tests in the same change. Tests do not test themselves: would they actually fail if the code broke? Test code is maintained code; complexity there is a finding too.
- **Naming** — long enough to communicate what the thing does, short enough to read.
- **Comments** — should explain *why*, not *what*. Unclear code should be simplified, not annotated. Check whether existing comments or TODOs became stale.
- **Consistency** — match surrounding code. Turkish domain vocabulary (`telefon`, `profil`, `kimin_icin`, `hedef`) is established; do not anglicize it in passing.
- **Every line** — actually read every line you are responsible for. If it is too hard to read, ask the author to clarify rather than guessing; if you cannot follow it, neither will the next reader.
- **Context** — look beyond the diff window. Four new lines may sit in a function that now needs splitting. Do not accept changes that degrade the code health of the system; small decreases accumulate.
- **Good things** — say what was done well. Praise carries more mentoring value than criticism.

## CureMenu gates

Four checks that no general review guide will catch. Each is CRITICAL when violated.

1. **Invariant gate.** Health conditions must never become forbidden ingredients; allergies resolve through the deterministic catalog rather than raw strings; health-label and hard-avoid sets stay disjoint; every constraint carries provenance; unresolved text stays in `unresolved_profile_items`; `profile_hard_avoid_ingredients` goes through `resolve_food_constraints`. Any diff touching `src/quality/food_constraints.py` is reviewed line by line against `handoff_context.md` §3.
2. **Zero-PHI gate.** `src/llm_telemetry.py` writes a fixed allowlist of scalar fields. No prompt text, chat content, disease, medication, allergy, lab value, image content, or raw account identifier may be added to telemetry, analytics, logs, or beta-admin payloads. Account identifiers are HMAC-hashed before use.
3. **Fail-closed gate.** Generative food paths must keep GENERATE → CHECK → REPAIR (≤2) → fail closed. Removing a `422` guard, widening a repair bound, or letting an unchecked draft reach the client is a block, regardless of how much simpler it makes the code.
4. **Migration gate.** Tables created by raw SQL in `_ensure_db()` (`src/db/core.py`) must have a matching Alembic revision in `alembic/versions/`. A schema change in only one of the two places is drift — a database built from Alembic alone will be missing tables.

## File-size ratchet

Several files already exceed the 800-line maintainability ceiling; the current list lives in `CLAUDE.md` → "Known debt".

This is **known, accepted debt**. Do not re-open it on every review — that is noise, and it trains the author to ignore the reviewer. Instead apply a ratchet: flag as HIGH any change that adds *new logic* to one of these files, and ask whether it could land in a new module instead.

The ratchet measures responsibility, not line count. A few lines inside an existing handler — a telemetry call, a guard, a parameter — cannot be extracted into a module, so growth alone is not a finding. Flag it when the file takes on something it did not do before. A change that shrinks one of these files deserves explicit praise.

## Severity labels

Label every finding so the author knows what is mandatory. Unlabeled comments are read as blocking.

- **CRITICAL** — invariant, PHI, fail-closed, auth, or injection regression. Blocks.
- **HIGH** — a real bug, a missing test for changed behaviour, or growth of an already-oversized file. Should be fixed before merge.
- **MEDIUM** — maintainability: over-engineering, complexity, an unexplained file over 800 lines.
- **Nit:** — minor and technically worth doing, but low impact. Never blocks.
- **Optional:** / **FYI:** — a suggestion, or context for future work. Explicitly not for this change.

It is the author's job to fix the change, not the reviewer's. Naming the problem and letting the author solve it usually teaches more and produces a better fix, since they know the code best. Offer concrete code when the problem is subtle.

## Regression tests to consider

Run the narrowest relevant subset first:

```bash
python -m pytest -q tests/test_food_constraints.py tests/test_food_constraint_resolution.py tests/test_profile_snapshot_invariants.py -rf --tb=short > .tmp/reports/cr_invariant.txt 2>&1
python -m pytest -q tests/test_generative_repair.py tests/test_family_plan_repair.py tests/test_guardrail.py -rf --tb=short > .tmp/reports/cr_repair.txt 2>&1
python -m pytest -q tests/test_llm_telemetry.py tests/test_privacy_redaction.py tests/test_runtime_log_privacy.py -rf --tb=short > .tmp/reports/cr_privacy.txt 2>&1
python -m pytest -q tests/test_database.py tests/test_persistence.py tests/test_api.py -rf --tb=short > .tmp/reports/cr_db.txt 2>&1
```

Before merging anything that touches the safety or persistence layers:

```bash
python -m pytest -q tests --ignore=tests/e2e --basetemp=.tmp/pytest-review -p no:cacheprovider -rf --tb=short > .tmp/reports/cr_tam_paket.txt 2>&1
```

## Output format

```markdown
## Code Review

### Verdict
Approve / Approve with comments / Needs changes / Block

### Findings
- [SEVERITY] `path:line` — what the code does, why it matters, and the exact fix.

### Gates
- Invariants / Zero-PHI / Fail-closed / Migration: pass or the specific failure.

### Tests
- Ran: ...
- Recommended: ...

### Done well
- ...
```
