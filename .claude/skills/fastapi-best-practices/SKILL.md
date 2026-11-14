---
name: fastapi-best-practices
description: Place and shape FastAPI backend code in CureMenu — thin routers that delegate, chained Depends(), run_in_threadpool for every blocking call, ValueError to 422, and module-owned exceptions. Use when adding or changing an endpoint, a dependency, or a request/response model under src/. For the minimalism and no-ORM rules use karpathy-minimalism; for a finished diff use google-cr-standards.
---

# FastAPI Best Practices (CureMenu edition)

Adapted from `zhanymkanov/fastapi-best-practices`, bound to this repository. Where the upstream repo assumes SQLAlchemy and a domain-package layout, this file overrides it — see **What this repo does not take from upstream**.

## 1. Routers stay thin

An endpoint does three things: **validate → delegate → respond**. Business logic lives in a module under `src/`, not in the route function.

- New domain logic goes in a new or existing `src/<domain>.py` module; the router imports and calls it.
- If you are about to paste more than ~30 lines of logic into a route, that logic wants a module.
- Routers own HTTP concerns only: status codes, `response_model`, auth dependencies, `HTTPException` translation.

**Do not re-report the existing oversized routers.** `src/routers/chat.py` and `src/routers/tools.py` are declared debt in `CLAUDE.md` and governed by the file-size ratchet in `google-cr-standards`; their net line count must not grow. This skill's job is *placement* — keeping new code out of them — not flagging them again. If your change makes one of them longer, that is the ratchet's call.

## 2. Blocking work never runs in `async def` — this is a house rule

FastAPI runs `def` endpoints in a threadpool but runs `async def` endpoints on the event loop. A blocking call inside `async def` stalls every other request on the worker.

Blocking in CureMenu means: raw `sqlite3` access, any Gemini/LLM call, Chroma embedding or query, PDF generation, image processing, filesystem reads.

Two correct shapes:

```python
# A. Sync endpoint — FastAPI gives it a worker thread automatically.
@router.get("/profil")
def get_profil(telefon: str = Depends(current_telefon)):
    return database.get_profil(telefon)

# B. Async endpoint that must touch blocking work — wrap it.
from fastapi.concurrency import run_in_threadpool

@router.post("/sohbet")
async def sohbet(req: SohbetRequest):
    profil = await run_in_threadpool(database.get_profil, req.telefon)
    ...
```

The repo already does this correctly — find the existing `run_in_threadpool` call sites in `src/routers/chat.py` and `src/routers/tools.py` with Grep and follow them; do not invent a new pattern.

Prefer plain `def` unless the endpoint genuinely awaits something (an async client, `asyncio.gather` over several calls). `async def` with no `await` is a liability, not a speedup.

## 3. Dependencies: extract, then chain

Repeated validation belongs in a `Depends()`, and dependencies compose.

```python
def current_telefon(...) -> str: ...                    # authenticates
def owned_profil(telefon: str = Depends(current_telefon)): ...  # builds on it
```

FastAPI caches a dependency's result **per request**, so listing `Depends(current_telefon)` in both the chain and the endpoint costs one execution, not two. Use that instead of passing values down by hand.

Dependencies are also the right home for "does this row exist and belong to this caller" — the endpoint then receives a validated object and never re-checks.

Note the imbalance: `src/routers/tools.py` uses `Depends()` widely, `src/routers/chat.py` barely. When touching `chat.py`, prefer extracting a dependency over adding another inline validation block.

## 4. Errors

- **Validation errors belong to Pydantic.** Raising `ValueError` inside a validator produces FastAPI's standard `422` with field detail. Do not hand-roll that shape.
- **Domain errors belong to the domain module.** A module under `src/` raises its own exception type; the router catches it and translates to `HTTPException`. Do not raise `HTTPException` from non-router code — it hardwires HTTP into logic that has other callers (LangGraph nodes, scripts, tests).
- **Fail-closed stays fail-closed.** Unsafe generated content returns `422` — that is the clinical contract in `CLAUDE.md`, not defensive clutter. Never downgrade it to a warning or a partial response.
- **Error bodies carry no PHI.** No prompt text, chat content, disease, medication, allergy, or lab value in a `detail` string or a log line. User-facing Turkish text comes from `src/messages.py`.

## 5. Request and response models

- Set `response_model` on every endpoint that returns structured data — it documents the contract and strips fields that were never meant to leave.
- Set `status_code` explicitly when it is not `200` (`201` on create, `204` on delete).
- Validate at the boundary: if a field has a legal range, express it in the Pydantic model, not in an `if` inside the route.
- Keep the Turkish domain vocabulary in field names (`telefon`, `profil`, `kimin_icin`, `hedef`).

## What this repo does not take from upstream

The upstream repo is SQLAlchemy-first. CureMenu is not. These upstream items are **rejected here**:

| Upstream advice | CureMenu rule |
|---|---|
| SQLAlchemy 2.0 async API, `MetaData(naming_convention=...)` | **No ORM.** Raw `sqlite3`, parameterized `?` placeholders, WAL. `SQLAlchemy` exists only as Alembic's dependency and is never imported under `src/`. |
| "SQL-first, Pydantic-second" (push joins/aggregation into the DB) | Keep SQL readable and parameterized. Aggregation that needs a query builder is a signal to stop and use `mentor-architect`, not to import an ORM. |
| Domain packages (`src/auth/router.py`, `src/auth/service.py`, …) | Existing layout stands: `src/routers/*.py` plus domain modules directly under `src/`. Place new code into that layout; do not propose a restructure as part of a feature. |
| Migrations as a general Alembic practice | `CLAUDE.md` **migration parity** wins: a table created by raw SQL in `_ensure_db()` needs a matching revision in `alembic/versions/`. Both, always. |
| `BackgroundTasks` vs. a real queue | No queue exists and none is being added casually. A new external dependency triggers `mentor-architect` first. |

## Before you write

Adding a **new router**, a **new `src/` module**, a **new table**, or a **new dependency in `requirements.txt`** is an architecture decision, not a code task — `mentor-architect` runs first, and `.claude/hooks/architecture_gate.py` will block the write until the gate is open. Adding an endpoint to an existing router is normal work; just follow the rules above.

## Self-check

1. Does any blocking call sit directly inside an `async def`?
2. Did logic land in the router that a `src/` module should own?
3. Is a repeated check inline where a chained `Depends()` belongs?
4. Does a non-router module raise `HTTPException`?
5. Could any error `detail` or log line contain PHI?
6. If a table changed: is there a matching Alembic revision?

```bash
python -m pytest -q tests/test_api.py tests/test_auth_security.py -rf --tb=short > .tmp/reports/fbp_api.txt 2>&1
python -m pytest -q tests/test_llm_telemetry.py tests/test_privacy_redaction.py -rf --tb=short > .tmp/reports/fbp_privacy.txt 2>&1
```
