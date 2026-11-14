---
name: mentor-architect
description: Stop and design before writing architecture code — draw a Mermaid diagram, explain the reasoning Senior-to-Founder in Turkish including which alternatives were eliminated and why, then wait for the Founder's approval. Use before a new DB table, a new architectural unit, a sweeping change to clinical logic, or an infrastructure decision. Enforced by .claude/hooks/architecture_gate.py.
---

# Mentor Architect

Derived from the method in `donnemartin/system-design-primer` and the Founder's principle: **"Kontrol Bende Olmalı"** — the person who owns the product must understand the architecture before it exists, not after.

This skill governs **sequence**, not content. `clinical-safety-review` still outranks everything on whether a design is clinically and privacy-correct; this skill only decides *when code may start being written*.

## When this engages

Four categories. All four were approved by the Founder.

1. **New DB table or schema change** — `src/db/` (`_ensure_db()` in `src/db/core.py`), any new file under `alembic/versions/`.
2. **New architectural unit** — a new router, a new package under `src/`, a new LangGraph node or edge (`src/graph.py`), a new external dependency in `requirements.txt`, or the Faz 2 (Next.js / Expo) skeleton.
3. **Complex logic** — a root change touching **three or more files (3+)** inside `src/quality/**` or `src/medical_knowledge/**`, or any change to a clinical decision path.
4. **Infrastructure decisions** — the Postgres migration, B2B multi-tenant architecture, and anything else with a macro plan under `docs/plan/`.

## When this does NOT engage

Do not slow these down. They flow at full speed:

- Bug fixes, including in clinical code.
- Adding or fixing tests.
- Documentation, comments, Turkish copy, `src/messages.py` strings.
- Refactoring a single function, renaming, formatting.
- Edits inside an existing router or an existing node.
- `frontend/` legacy maintenance and UI touch-ups.

If you are unsure which side a task falls on, the tell is: **am I deciding a structure someone will live with, or am I fixing something inside a structure that already exists?** Only the first one stops.

---

## Rule A — Visualize first

Before writing any code, produce a Mermaid diagram.

- Schema / data model → `erDiagram`
- Request or pipeline flow → `sequenceDiagram`
- Component and module layout → `flowchart TD`

The diagram must show what is **new** and what it **touches** — including the fail-closed path if the change sits anywhere near generation, and the trust boundary if PHI crosses it.

## Rule B — Teach it the way a Senior teaches a Founder

Follow the system-design-primer order, every time, in this sequence:

1. **State assumptions.** What is assumed about scale, usage, users, data volume — written down, not implied.
2. **Estimate the load.** Rows per user, requests per day, storage growth, LLM calls per operation, cost. Rough numbers beat none.
3. **High-level design.** The diagram plus a paragraph.
4. **Core components.** What each new piece is responsible for, and what it is explicitly *not* responsible for.
5. **Eliminated alternatives.** At least two real alternatives that were considered and **why each was rejected** — this is the part that transfers control to the Founder. An alternative nobody would choose is not an alternative.
6. **Disadvantages.** What this costs. Every design has a price; name it. If it has no downsides, it has not been analyzed.

Explain **why this architecture**, not just **what it does**. Assume a reader who is smart, owns the product, and is not going to read the code.

## Rule C — Wait for approval

Do not modify, create, or delete any code file until the Founder/CEO replies with:

> **"Mantığı anladım, kodu yaz"**

Until then: no Write, no Edit, no scaffolding, no "let me just start the file." Reading, searching, and writing the design itself are allowed.

This is not advisory. `.claude/hooks/architecture_gate.py` runs as a `PreToolUse` hook and physically denies Write/Edit on the gated paths while the gate is closed.

---

## Output format (Turkish — the Founder reads this)

````markdown
## Mimari Karar: <kısa başlık>

### 1. Varsayımlar
- ...

### 2. Yük Tahmini
- Kullanıcı başına satır / günlük istek / LLM çağrısı / depolama büyümesi / maliyet

### 3. Diyagram
```mermaid
erDiagram
    ...
```

### 4. Neden Bu Mimari
<Senior'dan Kurucu'ya anlatım. Ne değil, neden.>

### 5. Elenen Alternatifler
| Alternatif | Neden elendi |
|---|---|
| ... | ... |

### 6. Dezavantajlar (Ne pahasına)
- ...

### 7. Etkilenecek Dosyalar
- `src/...` — ne değişecek
- `alembic/versions/...` — migration paritesi için gerekli mi?

### 8. Güvenlik Etkisi
- 6 değişmez kural etkileniyor mu?
- Zero-PHI telemetri etkileniyor mu?
- Fail-closed (422) yolu etkileniyor mu?

---
**Onayınızı bekliyorum. Kodu yazmam için "Mantığı anladım, kodu yaz" demeniz yeterli.**
````

## How the gate opens

The Founder runs this in the terminal (with the `!` prefix in Claude Code, so the interactive prompt is visible):

```bash
python .claude/hooks/architecture_gate.py --approve --paths src/database.py --reason "menü geçmişi tablosu"
```

It asks for a confirmation word typed by hand, then writes `.claude/architecture_gate.json` with a **90-minute** expiry. The gate closes by itself; it also refuses to run without a real terminal, and the hook blocks Write/Edit to the gate file itself so it cannot be opened with file tools.

Honest limit: the hook matches `Write|Edit|NotebookEdit` only. It stops drift and forgetting — it is not a defense against a deliberate bypass. And it cannot count files across a session, so trigger #3 ("three or more files (3+)") stays a judgment call that lives in this skill, not in the hook.

## Self-check

1. Does this change decide a structure, or work inside one that exists?
2. Did I draw the diagram **before** thinking about code?
3. Did I name two real alternatives and why each lost?
4. Did I state what this costs?
5. Did I check the six invariants, zero-PHI, and the fail-closed path?
6. Do I have the Founder's exact approval sentence — or am I about to start writing anyway?
