#!/usr/bin/env python3
"""Claude Code PreToolUse hook (Bash|PowerShell): korumalı yollara komut satırından dosya yazmayı engeller.

CLAUDE.md 8c / Görev 43: src/, tests/, alembic/versions/, apps/ ve mimari kapının korumalı yollarına (klinik veri,
hook'lar, kapı dayanakları) yalnız Write/Edit ile yazılır; `sed -i`, heredoc ile python, `>` yönlendirme ve benzerleri
kapıyı ve inceleme izini atlar. Bu bir DİSİPLİN denetimidir: dürüst hatayı yakalar, kasıtlı atlatmayı (değişkenle
kurulan yol, `scripts/` içindeki betiğin yazdıkları, `$(...)` içi komutlar) görmez. Sade bir ayrıştırıcıdır, tam kabuk
ayrıştırıcısı DEĞİLDİR.

Korumalı yol listesi elle yazılmaz: `architecture_gate`'ten okunur (tek kaynak); `tests/` eklenir (kapı onu serbest
bırakır, 8c bırakmaz). Ayrıştırıcı hata verirse komut ENGELLENMEZ, stderr'e uyarı basılır (fail-open, geliştirme aracı).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import architecture_gate as gate  # noqa: E402  (tek kaynak: korumalı yol listeleri)

REPO_ROOT = gate.REPO_ROOT
ILKE = "yalnız Write/Edit kullan (CLAUDE.md 8c, Görev 43; korumalı yolda kapı açıkken)"


def korumali_mi(yol: str) -> bool:
    rel = gate._normalise(yol)
    if rel.startswith("tests/") or any(rel.startswith(p) for p in gate.GATED_NEW_FILE_PREFIXES):
        return True
    return gate._statik_neden(rel) is not None


# ---- ayrıştırma ---------------------------------------------------------------------------------------------------

_HEREDOC = re.compile(r"""<<-?\s*(?:(['"])(\w+)\1|([A-Za-z_]\w*))""")
_TIRNAK = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*\"""", re.S)
_BOL = re.compile(r"&&|\|\||[;|\n]|(?<![>&])&(?![>&])")
_YONLENDIRME = re.compile(r"^(?:\d*|&|\*)?>{1,2}(.*)$")
_PY_YAZMA = re.compile(
    r"""open\s*\([^)]*['"][rwxabtU+]*[wax+][rwxabtU+]*['"]|\bmode\s*=\s*['"][^'"]*[wax+]|\.write_text\s*\("""
    r"""|\.write_bytes\s*\(|shutil\.(?:copy\w*|move)\s*\(|os\.(?:replace|rename)\s*\("""
)
_PS_YAZMA = {"set-content", "add-content", "out-file", "copy-item", "move-item", "rename-item", "new-item",
             "tee-object", "export-csv", "clear-content"}
_SARMALAYICI = {"bash", "sh", "zsh", "powershell", "pwsh", "cmd"}
_ATLA = {"sudo", "time", "command", "nohup", "env"}


def _heredoclari_ayir(komut: str) -> tuple[str, list[tuple[str, str]]]:
    """(gövdesiz komut, [(tüketici metni, gövde)]). Gövde VERİdir; yalnız python/bash tüketicisiyse incelenir."""
    satirlar, cikti, govdeler, i = komut.split("\n"), [], [], 0
    while i < len(satirlar):
        satir = satirlar[i]
        cikti.append(satir)
        i += 1
        for m in _HEREDOC.finditer(satir):
            kelime, govde = m.group(2) or m.group(3), []
            while i < len(satirlar) and satirlar[i].strip() != kelime:
                govde.append(satirlar[i])
                i += 1
            i += 1
            govdeler.append((satir[: m.start()], "\n".join(govde)))
    return "\n".join(cikti), govdeler


def _maskele(metin: str) -> tuple[str, list[str]]:
    sakla: list[str] = []

    def yer(m: re.Match) -> str:
        sakla.append(m.group(0))
        return f"\x00{len(sakla) - 1}\x00"

    return _TIRNAK.sub(yer, metin), sakla


def _ac(token: str, sakla: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda m: sakla[int(m.group(1))].strip("'\""), token)


def _mutlak(token: str, sakla: list[str], cwd: str) -> Path | None:
    t = _ac(token, sakla).strip().replace("${CLAUDE_PROJECT_DIR}", str(REPO_ROOT)).replace("$CLAUDE_PROJECT_DIR", str(REPO_ROOT))
    if not t or "$" in t or t.startswith("-"):
        return None  # çözülemeyen değişken/seçenek: engellenmez (disiplin denetimi)
    t = t.replace("\\", "/")
    if m := re.match(r"^/([a-zA-Z])/(.*)", t):  # git-bash: /c/Users/...
        t = f"{m.group(1).upper()}:/{m.group(2)}"
    yol = Path(t)
    return yol if yol.is_absolute() else Path(cwd) / yol


def _korunan(token: str, sakla: list[str], cwd: str) -> str | None:
    """Token korumalı bir yolsa repo-göreli yolu, değilse None."""
    mutlak = _mutlak(token, sakla, cwd)
    rel = gate._relative_path(str(mutlak)) if mutlak is not None else None
    return rel if rel and korumali_mi(rel) else None


def _sebep(rel: str, ne: str) -> str:
    return f"`{rel}` korumalı yol ({ne}): Bash/PowerShell ile yazma yasak, {ILKE}."


def _python_kodu_yaziyor_mu(kod: str, cwd: str) -> str | None:
    if not _PY_YAZMA.search(kod):
        return None
    harfler = re.findall(r"""['"]([^'"\n]+)['"]""", kod)
    for harf in harfler:
        if rel := _korunan(harf, [], cwd):
            return _sebep(rel, "satır içi python ile dosya yazma")
    if not any(re.search(r"[/\\.]", h) for h in harfler):  # hiç yol literali yok: hedef belirsiz (argv/değişken)
        return f"satır içi python ile dosya yazma (hedef belirsiz): {ILKE}."
    return None  # hedefler görünür ve korumasız (.tmp, docs/, scratchpad): serbest


def _python_stdin_mi(tokenlar: list[str]) -> bool:
    if not tokenlar or Path(tokenlar[0]).stem.lower() not in {"python", "python3", "py"}:
        return False
    return not any(not t.startswith("-") for t in tokenlar[1:]) or "-" in tokenlar[1:]


def _segment(tokenlar: list[str], sakla: list[str], cwd: str, derinlik: int) -> str | None:
    if not tokenlar:
        return None
    for i, t in enumerate(tokenlar):  # yönlendirme: > >> 2> &> *>
        if (m := _YONLENDIRME.match(t)) is None:
            continue
        hedef = m.group(1) or (tokenlar[i + 1] if i + 1 < len(tokenlar) else "")
        if not hedef or hedef.startswith("&") or _ac(hedef, sakla).lower() in {"/dev/null", "nul", "$null"}:
            continue
        if rel := _korunan(hedef, sakla, cwd):
            return _sebep(rel, "yönlendirme")
    ad = Path(tokenlar[0].lstrip("({").replace("\\", "/")).stem.lower() if tokenlar[0] else ""
    args = tokenlar[1:]
    korunanlar = [r for t in args if (r := _korunan(t, sakla, cwd))]
    sonuncu = next((r for t in reversed(args) if not t.startswith("-") and (r := _korunan(t, sakla, cwd))), None)
    sade = [t for t in args if not t.startswith("-")]
    if ad == "sed" and any(re.match(r"^-[A-Za-z]*i|^--in-place", t) for t in args) and korunanlar:
        return _sebep(korunanlar[0], "sed -i")
    if ad == "perl" and any(re.match(r"^-[A-Za-z]*i", t) for t in args) and korunanlar:
        return _sebep(korunanlar[0], "perl -i")
    if ad in {"awk", "gawk"} and "-i" in args and korunanlar:
        return _sebep(korunanlar[0], "awk -i inplace")
    if ad in {"ed", "ex", "tee"} and korunanlar:
        return _sebep(korunanlar[0], ad)
    if ad in {"cp", "mv", "install", "rsync", "ln"} and sade and (r := _korunan(sade[-1], sakla, cwd)):
        return _sebep(r, f"{ad} hedefi")
    if ad == "dd" and (r := next((_korunan(t[3:], sakla, cwd) for t in args if t.startswith("of=")), None)):
        return _sebep(r, "dd of=")
    if ad == "patch" or (ad == "git" and "apply" in args and not {"--check", "--stat", "--numstat", "--summary"} & set(args)):
        return f"yama uygulama (patch/git apply) korumalı yolları değiştirebilir: {ILKE}."
    if ad in {"python", "python3", "py"} and "-c" in args:
        kod = _ac(args[args.index("-c") + 1], sakla) if args.index("-c") + 1 < len(args) else ""
        if sebep := _python_kodu_yaziyor_mu(kod, cwd):
            return sebep
    if ad in _SARMALAYICI and derinlik < 2:
        for bayrak in ("-c", "-command", "/c"):
            kucuk = [t.lower() for t in args]
            if bayrak in kucuk and kucuk.index(bayrak) + 1 < len(args):
                return incele(_ac(args[kucuk.index(bayrak) + 1], sakla), "Bash", cwd, derinlik + 1)
    metin = " ".join(_ac(t, sakla) for t in tokenlar)
    if ad in _PS_YAZMA or re.search(r"::write\w+\(", metin, re.I):
        adaylar = [sade[-1]] if ad in {"copy-item", "move-item"} and sade else [
            p for t in tokenlar for p in re.split(r"[(),]", _ac(t, sakla))]
        for aday in adaylar:
            if rel := _korunan(aday, [], cwd):
                return _sebep(rel, ad or "dosya yazma")
    return None


def incele(komut: str, arac: str = "Bash", cwd: str | None = None, derinlik: int = 0) -> str | None:
    """Engelleme gerekçesi ya da None (serbest). `arac` bilgi amaçlı: ayrıştırma iki kabuk için ortaktır."""
    if not isinstance(komut, str) or derinlik > 2:
        return None
    cwd = cwd or str(REPO_ROOT)
    govdesiz, heredoclar = _heredoclari_ayir(komut)
    for tuketici, govde in heredoclar:
        tokenlar = re.split(r"[;|&(\n]", tuketici)[-1].split()
        if _python_stdin_mi(tokenlar):
            if sebep := _python_kodu_yaziyor_mu(govde, cwd):
                return sebep
        elif tokenlar and Path(tokenlar[0]).stem.lower() in {"bash", "sh"} and (sebep := incele(govde, arac, cwd, derinlik + 1)):
            return sebep
    maskeli, sakla = _maskele(govdesiz.replace(">|", ">"))
    for parca in _BOL.split(maskeli):
        tokenlar = parca.split()
        while tokenlar and (re.match(r"^\w+=\S*$", tokenlar[0]) or tokenlar[0].lstrip("(").lower() in _ATLA):
            tokenlar = tokenlar[1:]
        if len(tokenlar) >= 2 and tokenlar[0].lstrip("({") == "cd":
            if (yeni := _mutlak(tokenlar[1], sakla, cwd)) is not None:
                cwd = os.path.normpath(str(yeni))
            continue
        if sebep := _segment(tokenlar, sakla, cwd, derinlik):
            return sebep
    return None


def main() -> int:
    for akis in (sys.stdin, sys.stdout):  # Windows'ta varsayılan cp1254: Türkçe gerekçe ve komut UTF-8 gitmeli
        try:
            akis.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        olay = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        return 0
    girdi = olay.get("tool_input") if isinstance(olay, dict) else None
    komut = girdi.get("command") if isinstance(girdi, dict) else None
    if not isinstance(komut, str):
        return 0
    try:
        sebep = incele(komut, str(olay.get("tool_name") or "Bash"), olay.get("cwd"))
    except Exception as exc:  # noqa: BLE001 — geliştirme aracı: bozuk ayrıştırıcı oturumu kilitlememeli (fail-open)
        print(f"UYARI: bash_yazma_engeli ayrıştırıcı hatası ({type(exc).__name__}); komut ENGELLENMEDİ.", file=sys.stderr)
        return 0
    if sebep:
        gate._deny(sebep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
