#!/usr/bin/env python3
"""Claude Code PreToolUse hook: hold architecture changes until the Founder approves.

The hook receives tool-call JSON on stdin and denies Write/Edit on a small set of
architectural paths (schema, new modules, graph wiring, dependencies) while the
gate is closed. Everyday work -- tests, docs, markdown, the frozen legacy
frontend, edits inside existing routers -- is never touched.

The gate is opened by a human, in a real terminal:

    python .claude/hooks/architecture_gate.py --approve \
        --paths src/database.py --reason "menu gecmisi tablosu"

It expires on its own after 90 minutes. See .claude/skills/mentor-architect.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_FILE = REPO_ROOT / ".claude" / "architecture_gate.json"
GATE_REL = ".claude/architecture_gate.json"
GATE_TTL_MINUTES = 90
CONFIRMATION_WORD = "ONAYLIYORUM"

# Always allowed, whatever the gate says. Checked before anything else.
NEVER_GATED_PREFIXES = (
    "tests/",
    "docs/",
    "frontend/",
    "scripts/",
    "experiments/",
)

# Gated no matter whether the file already exists.
GATED_FILES = (
    "src/database.py",
    "src/graph.py",
    "requirements.txt",
)

# Gated for EVERY write/edit, existing files included (klinik güvenlik katmanı; CLAUDE.md "Sahiplik").
GATED_DIR_PREFIXES = (
    "src/quality/",
    "src/rules/",
)

# Gated for EVERY write/edit: kararı, kanıtı veya hasta metnini belirleyen klinik/kural VERİSİ (Görev 41 sonrası).
# Dosya adı tam eşleşir; sonu "/" olan girdi dizin önekidir. Bilerek DIŞARIDA: data/estimated_price_bands.json (fiyat),
# data/foods.json, data/golden_dataset.json (kodda kullanılmıyor), data/eval/ (tests/ gibi değerlendirme verisi).
GATED_CLINICAL_DATA = (
    "data/clinical_evidence_registry.json",      # kural onay durumu (kural_taslak_mi), uzman onayı, kanıt
    "data/catalog_decisions.provenance.json",    # katalog/alan eşleme kararlarının provenansı
    "data/ilac_dipnotlari.json",                 # hastaya gösterilen ilaç notları (Hüsna'dan AYNEN)
    "data/klinik_onay/",                         # uzman onay formları (sha256 ile kayıtlı)
    "data/migration_backups/",                   # onaylayan_uzman kayıtlarının yedeği
    "data/rag_candidates/",                      # resmî kaynak PDF'leri (sha256 doğrulanır)
    "data/rag_knowledge_catalog.json",           # RAG klinik bilgi içeriği
    "data/rag_source_policy.json",               # RAG kaynak politikası
    "data/standart_yemekler.json",               # doğrulanmış yemek besin değerleri
    "data/yemek_eslemeleri.json",                # yemek -> malzeme eşlemesi (karar kartı kaynağı)
    "data/ingredient_nutrition_map.json",        # malzeme -> USDA eşlemesi (besin sayıları)
    "data/ingredient_nutrition_map.provenance.json",
    "data/core_foods_usda_sr_legacy.csv",        # USDA referans besin verisi
    "data/core_foods_usda_sr_legacy.provenance.json",
    "data/malzeme_es_anlamlilari.json",          # malzeme eş anlamlıları (alerjen/kural eşleşmesini genişletir)
    "data/malzeme_esleme_kararlari.csv",         # malzeme eşleme karar kaydı
    "data/malzeme_sodyum_belirsiz.json",         # sodyumu bilinmeyen malzeme politikası (sayı uydurmama)
)

# Gated for EVERY write/edit (Görev 56, D-023): kapının kendisi ve dayanakları. Sonu "/" olan girdi dizin önekidir,
# diğerleri tam yol ya da dosya adı öneki (`src/db/sema_` -> sema_*.py). `scripts/` ve `.md` istisnasından ÖNCE bakılır.
GATED_KAPI_DAYANAKLARI = (
    ".claude/hooks/",                 # bu dosya + secret_env_guard
    ".claude/settings.json",          # hook kaydı
    ".claude/settings.local.json",
    ".claude/kapi_izi.jsonl",         # push denetiminin dayandığı iz
    ".githooks/",                     # pre-commit / post-commit / pre-push
    ".git/",                          # core.hooksPath (.git/config) ve .git/hooks ile zinciri kapatmayı önler
    "scripts/kapi_denetimi.py",
    "src/db/sema_",                   # gerçek şema: sema_tablolar / sema_kimlik / sema_ek
    "src/db/baglanti.py",
    "src/db/dialect.py",
    "src/db/privacy.py",              # hesap silme / dışa aktarma
    "src/auth.py",
    "src/privacy/consent.py",
    "src/llm_telemetry.py",           # sıfır-PHI telemetri
    "render.yaml",                    # üretim ayarları
    ".github/workflows/ci.yml",       # bağımsız son savunma hattı
)

# Gated only when the file does not exist yet (i.e. a brand-new unit).
GATED_NEW_FILE_PREFIXES = (
    "src/",
    "apps/",
    "alembic/versions/",
)


class Blocked(Exception):
    pass


def _normalise(rel: str) -> str:
    """Strip a leading './' -- character-wise lstrip would eat '.claude/'."""
    rel = rel.strip().replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    rel = rel.lstrip("/")
    if not rel:
        return rel
    # Görev 56: `src/../src/db/x.py` ve büyük/küçük harf (Windows dosya sistemi duyarsız) kapıyı atlatmasın.
    return posixpath.normpath(rel).casefold()


def _relative_path(raw: str | None) -> str | None:
    """Return a repo-relative POSIX path, or None when it cannot be determined."""
    if not raw:
        return None
    try:
        candidate = Path(raw).expanduser()
    except Exception:
        return None
    try:
        if candidate.is_absolute():
            candidate = candidate.resolve().relative_to(REPO_ROOT)
    except Exception:
        # Absolute path outside this repo -- not ours to gate.
        return None
    return _normalise(candidate.as_posix())


def _gate_allows(rel: str) -> bool:
    """True when a human-approved, unexpired gate covers this path."""
    try:
        gate = json.loads(GATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    try:
        expires = datetime.fromisoformat(str(gate.get("expires_at")))
    except (TypeError, ValueError):
        return False
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) >= expires:
        return False

    rel = _normalise(rel)
    approved = gate.get("paths")
    if not isinstance(approved, list):
        return False
    for entry in approved:
        entry = _normalise(str(entry))
        if not entry:
            continue
        if rel == entry or rel.startswith(entry.rstrip("/") + "/"):
            return True
    return False


def _kapi_dayanagi_mi(rel: str) -> bool:
    for entry in GATED_KAPI_DAYANAKLARI:
        if rel == entry or rel.startswith(entry) and (entry.endswith("/") or entry.endswith("_")):
            return True
    return False


def _statik_neden(rel: str) -> str | None:
    """Dosya sistemine bakmayan sınıflandırma (yeni-dosya dalı hariç). `_gate_reason` istisna verirse yedek olarak
    kullanılır: korumalı yolda hook istisnası reddedilir (fail-closed)."""
    rel = _normalise(rel)
    if rel == GATE_REL:
        return (
            "The architecture gate file itself cannot be edited with file tools. "
            "It is opened from a terminal by the Founder:\n"
            "  python .claude/hooks/architecture_gate.py --approve --paths <path> --reason \"...\""
        )

    if _kapi_dayanagi_mi(rel):
        return f"`{rel}` is part of the gate itself or its enforcement chain (hooks, settings, git hooks, schema/identity/privacy core)"

    if rel.endswith(".md"):
        return None
    if any(rel.startswith(prefix) for prefix in NEVER_GATED_PREFIXES):
        return None

    if rel in GATED_FILES:
        what = {
            "src/database.py": "a schema / table change",
            "src/graph.py": "LangGraph structural wiring",
            "requirements.txt": "a new external dependency",
        }[rel]
        return f"`{rel}` is {what}"

    for prefix in GATED_DIR_PREFIXES:
        if rel.startswith(prefix):
            return f"`{rel}` is in the clinical safety layer `{prefix}`"

    for entry in GATED_CLINICAL_DATA:
        if rel == entry or (entry.endswith("/") and rel.startswith(entry)):
            return f"`{rel}` is clinical rule/evidence data (`{entry}`): it decides or documents a safety outcome"

    return None


def _gate_reason(rel: str) -> str | None:
    """Return why this path is gated, or None when it is free to edit."""
    rel = _normalise(rel)
    neden = _statik_neden(rel)
    if neden:
        return neden
    if rel.endswith(".md") or any(rel.startswith(prefix) for prefix in NEVER_GATED_PREFIXES):
        return None

    for prefix in GATED_NEW_FILE_PREFIXES:
        if rel.startswith(prefix) and not (REPO_ROOT / rel).exists():
            return f"`{rel}` is a new architectural unit under `{prefix}`"

    return None


def _denial_message(rel: str, why: str) -> str:
    return (
        f"MIMARI KAPISI KAPALI -- {why}.\n\n"
        "Use the `mentor-architect` skill first: draw the Mermaid diagram, explain the "
        "reasoning in Turkish (assumptions, load, alternatives eliminated, downsides), "
        "and wait for the Founder to reply \"Mantigi anladim, kodu yaz\".\n\n"
        "The Founder opens the gate from the terminal:\n"
        f"  python .claude/hooks/architecture_gate.py --approve --paths {rel} --reason \"...\"\n\n"
        "Bug fixes, tests, docs and edits inside existing modules are never gated."
    )


def _extract_path(tool_input: dict[str, Any]) -> str | None:
    return _relative_path(
        tool_input.get("file_path")
        or tool_input.get("notebook_path")
        or tool_input.get("path")
    )


def _allow() -> None:
    # Silent success: Claude Code only needs output when we block.
    return


def _deny(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                },
                "systemMessage": reason,
            },
            ensure_ascii=False,
        )
    )


def _run_hook() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        _allow()
        return 0

    tool_input = event.get("tool_input") if isinstance(event, dict) else None
    if not isinstance(tool_input, dict):
        _allow()
        return 0

    try:
        rel = _extract_path(tool_input)
        if not rel:
            _allow()
            return 0
        # Görev 56: korumalı yolda hook istisnası REDDEDİLİR (fail-closed); korumasız yolda dış `except` izin verir.
        try:
            why = _gate_reason(rel)
        except Exception:
            why = _statik_neden(rel)
        if why:
            try:
                izinli = _gate_allows(rel)
            except Exception:
                izinli = False
            if not izinli:
                raise Blocked(_denial_message(rel, why))
    except Blocked as exc:
        _deny(str(exc))
        return 0
    except Exception:
        # A broken gate must never wedge the session.
        _allow()
        return 0

    _allow()
    return 0


def _approve(paths: list[str], reason: str) -> int:
    """Open the gate. Requires a real terminal and a hand-typed confirmation."""
    if not sys.stdin.isatty():
        print(
            "Refused: --approve needs an interactive terminal.\n"
            "Run it yourself in the shell (in Claude Code, prefix the line with `!`).",
            file=sys.stderr,
        )
        return 1

    cleaned = [_normalise(p) for p in paths if p.strip()]
    if not cleaned:
        print("Refused: --paths is empty.", file=sys.stderr)
        return 1
    glob_olanlar = [p for p in cleaned if any(ch in p for ch in "*?[")]
    if glob_olanlar:
        # Eşleştirici dizin önekidir (`rel.startswith(entry + "/")`); glob SESSİZCE hiçbir yolla eşleşmez.
        print(f"Refused: glob desteklenmez, dizin yolu ver (ör. src/curebot_v2): {glob_olanlar}", file=sys.stderr)
        return 1

    print("Mimari kapisi acilacak:")
    for path in cleaned:
        print(f"  - {path}")
    print(f"  gerekce: {reason}")
    print(f"  sure   : {GATE_TTL_MINUTES} dakika")
    try:
        answer = input(f'Onaylamak icin "{CONFIRMATION_WORD}" yazin: ').strip()
    except (EOFError, KeyboardInterrupt):
        print(
            "\nRefused: no hand-typed confirmation (stdin is not a real terminal).\n"
            "Run it yourself in the shell (in Claude Code, prefix the line with `!`).",
            file=sys.stderr,
        )
        return 1
    if answer != CONFIRMATION_WORD:
        print("Iptal edildi. Kapi kapali kaldi.", file=sys.stderr)
        return 1

    now = datetime.now(timezone.utc)
    GATE_FILE.write_text(
        json.dumps(
            {
                "approved_at": now.isoformat(),
                "expires_at": (now + timedelta(minutes=GATE_TTL_MINUTES)).isoformat(),
                "paths": cleaned,
                "reason": reason,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Kapi acildi, {GATE_TTL_MINUTES} dakika gecerli.")
    return 0


def _status() -> int:
    if not GATE_FILE.exists():
        print("Kapi KAPALI (onay dosyasi yok).")
        return 0
    try:
        gate = json.loads(GATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("Kapi KAPALI (onay dosyasi okunamadi).")
        return 0
    open_paths = [p for p in gate.get("paths", []) if _gate_allows(_normalise(str(p)))]
    state = "ACIK" if open_paths else "KAPALI (suresi dolmus)"
    print(f"Kapi {state}")
    print(f"  paths  : {gate.get('paths')}")
    print(f"  reason : {gate.get('reason')}")
    print(f"  expires: {gate.get('expires_at')}")
    return 0


def _close() -> int:
    if GATE_FILE.exists():
        GATE_FILE.unlink()
    print("Kapi kapatildi.")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return _run_hook()

    parser = argparse.ArgumentParser(description="CureMenu architecture gate")
    parser.add_argument("--approve", action="store_true", help="open the gate (interactive)")
    parser.add_argument("--status", action="store_true", help="show gate state")
    parser.add_argument("--close", action="store_true", help="close the gate now")
    parser.add_argument("--paths", nargs="+", default=[], help="repo-relative paths to unlock")
    parser.add_argument("--reason", default="", help="why this change is approved")
    args = parser.parse_args(argv)

    if args.status:
        return _status()
    if args.close:
        return _close()
    if args.approve:
        return _approve(args.paths, args.reason)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
