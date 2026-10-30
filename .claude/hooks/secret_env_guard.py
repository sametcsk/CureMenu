#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block accidental env/secret edits.

The hook receives tool-call JSON on stdin. It blocks direct edits to local
environment files and likely committed secret assignments in Write/Edit payloads.
It intentionally allows placeholders such as "your-key" and test-only values.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SENSITIVE_ENV_NAMES = {
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "BIOPORTAL_API_KEY",
    "LANGCHAIN_API_KEY",
    "TAVILY_API_KEY",
    "JWT_SECRET_KEY",
    "DATABASE_URL",
    "CUREMENU_DATABASE_URL",
    "RATE_LIMIT_STORAGE_URI",
    "SENTRY_DSN",
    "RAILWAY_TOKEN",
    "RENDER_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
}

SAFE_VALUE_MARKERS = (
    "test",
    "dummy",
    "fake",
    "example",
    "placeholder",
    "your-",
    "not-a-real",
    "changeme",
    "do_not_use",
    "local_dev",
    "<",
    "${",
)

SECRET_ASSIGNMENT_RE = re.compile(
    r"(?im)^\s*(?:export\s+)?(?P<name>"
    + "|".join(re.escape(name) for name in sorted(SENSITIVE_ENV_NAMES))
    + r")\s*[:=]\s*(?P<quote>[\"']?)(?P<value>[^\"'\s#][^\"'\r\n#]{7,})(?P=quote)\s*(?:#.*)?$"
)

# Tip bildirimli alan tanımı ve değeri yok/boş: `NAME: Optional[str] = None`, `NAME: str = ""`.
# Gerçek bir değer taşımaz; yalnız bu biçim muaf tutulur (değer ataması aşağıda ayrıca yakalanır).
EMPTY_ANNOTATED_RE = re.compile(
    r"^\s*[A-Za-z_]\w*\s*:\s*[A-Za-z_][\w\[\], .|]*?\s*=\s*(?:None|\"\"|'')\s*(?:#.*)?$"
)

# Tip bildirimli GERÇEK değer ataması: `NAME: str = "değer"`. Ana desen bu biçimi yakalayamıyordu.
ANNOTATED_ASSIGNMENT_RE = re.compile(
    r"(?im)^\s*(?P<name>"
    + "|".join(re.escape(name) for name in sorted(SENSITIVE_ENV_NAMES))
    + r")\s*:\s*[A-Za-z_][\w\[\], .|]*?\s*=\s*(?P<quote>[\"'])(?P<value>[^\"'\r\n]{8,})(?P=quote)"
)

GENERIC_SECRET_RE =re.compile(
    r"(?i)(api[_-]?key|secret|token|password|private[_-]?key)\s*[:=]\s*([\"']?)([A-Za-z0-9._~+/=-]{24,})\2"
)


class Blocked(Exception):
    pass


def _normalise_path(raw: str | None) -> Path | None:
    if not raw:
        return None
    try:
        return Path(raw).expanduser()
    except Exception:
        return Path(str(raw))


def _is_env_file(path: Path) -> bool:
    name = path.name.lower()
    if name == ".env.example":
        return False
    return name == ".env" or name.startswith(".env.")


def _looks_safe_placeholder(value: str) -> bool:
    lowered = value.strip().strip('"\'').lower()
    return any(marker in lowered for marker in SAFE_VALUE_MARKERS)


def _is_high_entropyish(value: str) -> bool:
    cleaned = value.strip().strip('"\'')
    if len(cleaned) < 16:
        return False
    classes = sum(
        bool(re.search(pattern, cleaned))
        for pattern in (r"[a-z]", r"[A-Z]", r"\d", r"[._~+/=-]")
    )
    return classes >= 2


def _check_text_for_secrets(text: str, source: str) -> None:
    if not text:
        return

    for match in ANNOTATED_ASSIGNMENT_RE.finditer(text):
        value = match.group("value").strip()
        if not _looks_safe_placeholder(value) and _is_high_entropyish(value):
            raise Blocked(
                f"Blocked likely secret assignment for {match.group('name')} in {source}. "
                "Use local secret storage or an ignored .env file instead."
            )

    for match in SECRET_ASSIGNMENT_RE.finditer(text):
        if EMPTY_ANNOTATED_RE.match(match.group(0)):
            continue
        name = match.group("name")
        value = match.group("value").strip()
        if _looks_safe_placeholder(value):
            continue
        if _is_high_entropyish(value):
            raise Blocked(
                f"Blocked likely secret assignment for {name} in {source}. "
                "Use local secret storage or an ignored .env file instead."
            )

    for match in GENERIC_SECRET_RE.finditer(text):
        value = match.group(3).strip()
        if _looks_safe_placeholder(value):
            continue
        raise Blocked(
            f"Blocked likely hard-coded secret in {source}. "
            "Use environment variables or secret storage instead."
        )


def _extract_payload(tool_input: dict[str, Any]) -> tuple[Path | None, list[tuple[str, str]]]:
    path = _normalise_path(
        tool_input.get("file_path")
        or tool_input.get("notebook_path")
        or tool_input.get("path")
    )
    chunks: list[tuple[str, str]] = []
    for key in ("content", "new_string", "old_string", "new_source"):
        value = tool_input.get(key)
        if isinstance(value, str):
            chunks.append((key, value))
    return path, chunks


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


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        _allow()
        return 0

    tool_input = event.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        _allow()
        return 0

    try:
        path, chunks = _extract_payload(tool_input)
        if path and _is_env_file(path):
            raise Blocked(
                f"Blocked edit to ignored environment file '{path.name}'. "
                "Keep secrets out of Claude-edited files; update it manually if needed."
            )

        label = str(path) if path else "tool input"
        for key, text in chunks:
            _check_text_for_secrets(text, f"{label}:{key}")
    except Blocked as exc:
        _deny(str(exc))
        return 0

    _allow()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
