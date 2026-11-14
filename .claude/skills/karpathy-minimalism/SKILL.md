---
name: karpathy-minimalism
description: Write minimal, slop-free CureMenu code — raw sqlite3 instead of an ORM, no unrequested UI library bloat, surgical diffs, and verifiable success criteria. Use before and while writing or refactoring code; to audit slop already present in the codebase use slop-detector, and to review a finished diff use google-cr-standards.
---

# Karpathy Minimalism

Behavioural guidelines for writing CureMenu code, derived from Andrej Karpathy's observations on where LLMs go wrong when they write code, then bound to this repository's stack.

These guidelines bias toward caution over speed. For trivial edits, use judgment.

## 1. Think before coding

Do not assume. Do not hide confusion. Surface tradeoffs.

- State assumptions explicitly.
- If the request has multiple readings, name them. Ask only when choosing between them is a Founder decision; otherwise take the most defensible reading, say which, and proceed. A conflict with `docs/architecture/principles.md` or a clinical-safety ambiguity is always a stop-and-ask.
- If a simpler approach exists, say so. Push back when warranted.

## 2. Simplicity first

The minimum code that solves the problem. Nothing speculative.

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or configurability that was not requested.
- If you wrote 200 lines and it could be 50, rewrite it.

Ask: would a senior engineer call this overcomplicated? If yes, simplify.

## 3. Surgical changes

Touch only what you must. Clean up only your own mess.

- Do not "improve" adjacent code, comments, or formatting.
- Do not refactor what is not broken.
- Match existing style, including the Turkish domain vocabulary (`telefon`, `profil`, `kimin_icin`, `hedef`) and Turkish docstrings, even if you would write it differently.
- If you notice unrelated dead code, mention it — do not delete it.
- Remove imports and variables that *your* change orphaned; leave pre-existing dead code alone.

The test: every changed line traces directly to the request.

## 4. Goal-driven execution

Define success criteria, then loop until verified.

- "Add validation" → "write tests for invalid input, then make them pass"
- "Fix the bug" → "write a test that reproduces it, then make it pass"
- "Refactor X" → "tests pass before and after"

For multi-step work, know how each step will be verified. Strong criteria let you work independently; weak criteria ("make it work") force constant clarification.

## CureMenu stack constraints

These are settled decisions, not preferences. Do not relitigate them inside an unrelated task.

**No ORM.** The `src/db/` package (behind the `src/database.py` façade) uses raw `sqlite3` with `PRAGMA journal_mode=WAL`. `SQLAlchemy` appears in `requirements.txt` only because Alembic depends on it — it is never imported under `src/`. Keep it that way: no declarative models, no query builder, no session layer. Alembic stays for schema versioning only. Always use parameterized `?` placeholders; never build SQL by string concatenation. The data layer is deliberately isolated so a future PostgreSQL move stays cheap.

**Legacy web surface — frozen (Faz 1).** `frontend/` is plain HTML pages plus ES6 modules under `frontend/modules/`, loaded directly by the browser. It has no `package.json`, no bundler and no build step, and it never will — do not add one, and do not port it to a framework in place. This surface is in maintenance mode: bug fixes and security patches yes, **new screens and new features no**. Those go to the Faz 2 apps below.

**Faz 2 frontend.** New web work is React (Next.js) + Tailwind CSS + Shadcn UI, following v0.dev / 21st.dev conventions. New mobile work is React Native (Expo) + NativeWind. These live as separate applications; never mix them into `frontend/`. Switching to React is not permission for framework bloat — no heavyweight component or animation libraries, no state-management layer nobody asked for. Tailwind and Shadcn cover it.

**Pinned CDN dependencies — legacy surface only.** In `frontend/`: Tailwind `3.4.17`, marked `12.0.2`, DOMPurify `3.4.12`, Chart.js `4.4.7` — exact versions, never `@latest`. This is enforced, not merely encouraged: `tests/test_frontend_dependencies.py` holds an exact per-page allowlist (`EXPECTED_EXTERNAL_ASSETS`), so adding or bumping any external asset fails the suite. Freezing the surface does not relax this: the allowlist stays green. If a change requires touching it, update the allowlist deliberately and say why in the commit — never to make a red test green. Faz 2 apps use build-time Tailwind/NativeWind and are governed by their own dependency manifests, not by these CDN pins.

**No casual dependencies.** Prefer the standard library. A new entry in `requirements.txt` needs a reason that survives being asked "what breaks if we write the ten lines ourselves?"

**User-facing Turkish copy** goes through `src/messages.py`, not inline string literals.

## Where minimalism yields

Applied carelessly, three of the rules above will damage the safety layer. When they collide with clinical safety, safety wins — every time.

1. **Surgical changes yield to single source of truth for safety logic.** Duplicated safety code diverges, and divergence between two copies is silent invariant drift. Never copy a constraint check, an allergen filter, or a repair loop to a second location because editing the shared one felt invasive. The bounded repair loop is the live example: `generate_with_safety_repair` exists in `src/quality/food_constraints.py`, yet routers still re-implement it inline. That is a known divergence to converge, not a pattern to copy.

2. **"No error handling for impossible scenarios" does not cover fail-closed guards.** A `422` on unsafe generated content is not defensive clutter for an impossible case — it is the clinical contract, and the unsafe case is real. Never remove a guard, widen a repair bound, or downgrade a block to a warning in the name of simplicity.

3. **Simplicity never means moving a deterministic rule into a prompt.** The constraint layer is deterministic precisely because an LLM cannot be trusted with it. "Just let the model handle it" deletes the guarantee while appearing to delete only code.

If a simplification touches `src/quality/**`, `src/medical_knowledge/**`, or `src/privacy/**`, stop and justify it explicitly before writing.

## Self-check before submitting

1. Does every changed line trace to the request?
2. Could this be meaningfully shorter without losing a guarantee?
3. Did I add an abstraction used exactly once?
4. Did I add an ORM import, a build step to the legacy surface, or a UI library beyond Tailwind/Shadcn?
5. Did I touch a safety path — and if so, did I state why it is still safe?
6. Do the tests I wrote actually fail when the code is broken?

```bash
python -m pytest -q tests/test_food_constraints.py tests/test_generative_repair.py tests/test_guardrail.py -rf --tb=short > .tmp/reports/km_invariant.txt 2>&1
python -m pytest -q tests/test_frontend_dependencies.py tests/test_static_integrity.py tests/test_messages.py -rf --tb=short > .tmp/reports/km_frontend.txt 2>&1
```
