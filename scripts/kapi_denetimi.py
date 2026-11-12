"""Mimari kapıyı commit ve push anında zorlar (Görev 43).

Kapı hook'u (`.claude/hooks/architecture_gate.py`) yalnız Write/Edit/NotebookEdit'i görür; Bash/PowerShell/python ile
yazılan korumalı dosya commit'e girebilir. Bu betik açığı git kancalarında kapatır:

  pre-commit : commit'e giren korumalı yollar için kapı AÇIK ve o yolları kapsıyor olmalı; değilse commit reddedilir.
  post-commit: korumalı yola dokunan commit için kapı durumunu `.claude/kapi_izi.jsonl`'e yazar (zaman damgalı iz).
  pre-push   : gönderilen her commit için iz aranır; iz yoksa, commit anında kapı kapalıysa, commit zamanı kapı
               aralığının dışındaysa ya da kapı yolları kapsamıyorsa push reddedilir.

Korumalı yol listeleri BURADA YOKTUR: hook modülü içe aktarılır ve kendi `_gate_reason` / `_gate_allows` işlevleri
kullanılır (tek kaynak). Hook dosyası değiştirilmez. Yalnız standart kütüphane.
İz dosyası yereldir (.gitignore); kanca atlanmış (`--no-verify`) commit'ler izsiz kalır ve push'ta yakalanır.
Sınır: bu bir disiplin denetimidir, kasıtlı sahteciliğe (iz dosyasını elle yazmak) karşı savunma değildir.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
HOOK = KOK / ".claude" / "hooks" / "architecture_gate.py"
IZ = KOK / ".claude" / "kapi_izi.jsonl"
SIFIR_SHA = "0" * 40


class _HepVar:
    """`REPO_ROOT / rel` -> var olan dosya: hook'un "yeni dosya" dalı commit anında anlamsız (dosya zaten var);
    yeni dosya kuralını `_neden` kendisi durum bilgisiyle (A) uygular."""

    def exists(self) -> bool:
        return True


class _KokKalibi:
    def __truediv__(self, _other) -> _HepVar:
        return _HepVar()


def _hook_yukle():
    if not HOOK.is_file():
        raise SystemExit(f"kapi_denetimi: kapı hook'u bulunamadı ({HOOK}); fail-closed.")
    spec = importlib.util.spec_from_file_location("architecture_gate_kanca", HOOK)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=KOK, check=True, capture_output=True).stdout


_REF_MODULLERI: dict[str, object] = {}


def _hook_yukle_ref(ref: str):
    """`ref`'teki (commit'lenmiş) hook sürümünü yükler; yoksa (kök commit, dosya yok) None.
    Görev 56: çalışma ağacında gevşetilmiş hook kendi commit'ini onaylayamasın diye karar iki sürümün birleşimiyle verilir."""
    if ref in _REF_MODULLERI:
        return _REF_MODULLERI[ref]
    modul = None
    try:
        kaynak = _git("show", f"{ref}:.claude/hooks/architecture_gate.py")
    except subprocess.CalledProcessError:
        kaynak = None
    if kaynak:
        with tempfile.TemporaryDirectory() as d:
            dosya = Path(d) / "architecture_gate_ref.py"
            dosya.write_bytes(kaynak)
            spec = importlib.util.spec_from_file_location("architecture_gate_ref", dosya)
            modul = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(modul)
            except Exception as exc:
                modul = None  # bozuk eski sürüm: çalışma ağacı sürümü yine de uygulanır
                print(f"kapi_denetimi: UYARI {ref} hook sürümü yüklenemedi ({type(exc).__name__}); yalnız çalışma ağacı sürümü uygulanıyor.", file=sys.stderr)
    _REF_MODULLERI[ref] = modul
    return modul


def _siniflandiricilar(*refs: str) -> list:
    """[çalışma ağacı hook'u, her `ref`'in hook'u (varsa)]. Bir yol herhangi biri korumalı derse korumalıdır."""
    g = _hook_yukle()
    eskiler = [m for m in (_hook_yukle_ref(r) for r in refs) if m is not None]
    return [g] + eskiler


def _ad_durum(ham: bytes) -> list[tuple[str, str]]:
    """`--name-status -z --no-renames` çıktısı -> [(yol, A|M|D|...)]."""
    parcalar = [p for p in ham.decode("utf-8", "replace").split("\0") if p]
    return [(parcalar[i + 1], parcalar[i][0]) for i in range(0, len(parcalar) - 1, 2)]


def _neden(g, rel: str, durum: str) -> str | None:
    """Yol korumalı mı? Hook'un sınıflandırıcısı + yeni dosya (A) kuralı."""
    asil = g.REPO_ROOT
    g.REPO_ROOT = _KokKalibi()
    try:
        neden = g._gate_reason(rel)
    finally:
        g.REPO_ROOT = asil
    if neden:
        return neden
    if (
        durum == "A"
        and not rel.endswith(".md")
        and not any(rel.startswith(p) for p in g.NEVER_GATED_PREFIXES)
        and any(rel.startswith(p) for p in g.GATED_NEW_FILE_PREFIXES)
    ):
        return f"`{rel}` yeni bir mimari birim"
    return None


def _korumali(gs, dosyalar: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """`gs`: tek modül ya da modül listesi (ilki çalışma ağacı sürümü); birleşim korumalı sayar."""
    gs = gs if isinstance(gs, list) else [gs]
    sonuc = []
    for rel, durum in dosyalar:
        rel = gs[0]._normalise(rel)
        neden = next((n for n in (_neden(g, rel, durum) for g in gs) if n), None)
        if neden:
            sonuc.append((rel, durum, neden))
    return sonuc


def _kapi_anlik() -> dict | None:
    try:
        return json.loads(Path(KOK / ".claude" / "architecture_gate.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _iz_oku() -> list[dict]:
    kayitlar = []
    try:
        for satir in IZ.read_text(encoding="utf-8").splitlines():
            try:
                kayitlar.append(json.loads(satir))
            except json.JSONDecodeError:
                continue
    except OSError:
        pass
    return kayitlar


def _iz_ekle(kayit: dict) -> None:
    IZ.parent.mkdir(parents=True, exist_ok=True)
    with IZ.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def _baslangic() -> int:
    """İzin başladığı an (epoch saniye). Bundan ÖNCEKİ commit'ler (kanca öncesi geçmiş) push'ta denetlenmez."""
    for k in _iz_oku():
        if k.get("tur") == "baslangic":
            return int(k["zaman"])
    # git commit zamanını kancalardan ÖNCE yakalar; ilk kanca çalışırken commit damgası birkaç sn geride kalabilir.
    simdi = int(time.time()) - 120
    _iz_ekle({"tur": "baslangic", "zaman": simdi, "not": "kapı izi başladı (120 sn pay); öncesi denetlenmez"})
    return simdi


def _onay_komutu(yollar: list[str]) -> str:
    return (
        "python .claude/hooks/architecture_gate.py --approve --paths "
        + " ".join(sorted(dict.fromkeys(yollar)))
        + ' --reason "<neden>"   # kendi terminalinde (Claude Code\'da başına ! koy)'
    )


def _pre_commit() -> int:
    _baslangic()
    if _git_var("MERGE_HEAD"):
        print("kapi_denetimi: birleştirme commit'i; içerik özgün commit'lerde denetlendi, atlanıyor.", file=sys.stderr)
        return 0
    gs = _siniflandiricilar("HEAD")
    g = gs[0]
    dosyalar = _ad_durum(_git("diff", "--cached", "--name-status", "-z", "--no-renames"))
    reddedilen = [(r, d, n) for r, d, n in _korumali(gs, dosyalar) if not g._gate_allows(r)]
    if not reddedilen:
        return 0
    kapi = _kapi_anlik()
    print("\npre-commit: MİMARİ KAPISI — korumalı yollar kapı onayı olmadan commit'e girmeye çalışıyor.", file=sys.stderr)
    print(f"  kapı durumu: {'açık ama bu yolları kapsamıyor / süresi dolmuş' if kapi else 'KAPALI (onay dosyası yok)'}", file=sys.stderr)
    for rel, durum, neden in reddedilen:
        print(f"  - [{durum}] {rel}\n      {neden.splitlines()[0]}", file=sys.stderr)
    print("\nÇözüm (Samet, kendi terminalinde):", file=sys.stderr)
    print("  " + _onay_komutu([r for r, _, _ in reddedilen]), file=sys.stderr)
    print("Korumalı yollara yalnız kapı açıkken ve dosya araçlarıyla (Write/Edit) yazılır; Bash/python/PowerShell ile yazmak yasaktır.", file=sys.stderr)
    return 1


def _git_var(ad: str) -> bool:
    return subprocess.run(["git", "rev-parse", "-q", "--verify", ad], cwd=KOK, capture_output=True).returncode == 0


def _commit_bilgi(sha: str) -> tuple[int, list[str], list[tuple[str, str]]]:
    ham = _git("show", "-s", "--format=%ct%x00%P", sha).decode().strip().split("\0")
    ts, ebeveynler = int(ham[0]), ham[1].split()
    dosyalar = _ad_durum(_git("diff-tree", "--root", "--no-commit-id", "-r", "--name-status", "-z", "--no-renames", sha))
    return ts, ebeveynler, dosyalar


def _post_commit() -> int:
    _baslangic()
    sha = _git("rev-parse", "HEAD").decode().strip()
    ts, ebeveynler, dosyalar = _commit_bilgi(sha)
    if len(ebeveynler) > 1:
        return 0
    korumali = _korumali(_siniflandiricilar(f"{sha}^", sha), dosyalar)
    if korumali:
        kapi = _kapi_anlik()
        _iz_ekle({
            "tur": "commit", "sha": sha, "zaman": ts,
            "korumali": [r for r, _, _ in korumali],
            "kapi": {k: kapi.get(k) for k in ("approved_at", "expires_at", "paths", "reason")} if kapi else None,
        })
    return 0


def _kapsiyor(g, kapi: dict, rel: str) -> bool:
    """Eşleştirme hook'un `_gate_allows` işleviyle yapılır; geçmiş commit için süre kontrolü ayrıca (aralık) yapıldığından
    geçici anlık görüntünün bitişi uzak geleceğe çekilir."""
    with tempfile.TemporaryDirectory() as d:
        dosya = Path(d) / "kapi.json"
        dosya.write_text(json.dumps({"expires_at": "2999-01-01T00:00:00+00:00", "paths": kapi.get("paths") or []}), encoding="utf-8")
        asil = g.GATE_FILE
        g.GATE_FILE = dosya
        try:
            return bool(g._gate_allows(rel))
        finally:
            g.GATE_FILE = asil


def _zaman(deger) -> int | None:
    try:
        t = datetime.fromisoformat(str(deger))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return int(t.timestamp())


def _gonderilen_commitler(yerel: str, uzak: str) -> list[str]:
    if uzak == SIFIR_SHA:
        cikti = _git("rev-list", "--no-merges", yerel, "--not", "--remotes")
    else:
        cikti = _git("rev-list", "--no-merges", f"{uzak}..{yerel}")
    return cikti.decode().split()


def _pre_push(stdin) -> int:
    baslangic = _baslangic()
    g = _hook_yukle()
    izler = {k["sha"]: k for k in _iz_oku() if k.get("tur") == "commit" and k.get("sha")}
    sorunlar: list[tuple] = []
    for satir in stdin.read().splitlines():
        parcalar = satir.split()
        if len(parcalar) < 4 or parcalar[1] == SIFIR_SHA:
            continue
        for sha in _gonderilen_commitler(parcalar[1], parcalar[3]):
            ts, _, dosyalar = _commit_bilgi(sha)
            if ts < baslangic:
                continue  # kanca öncesi geçmiş
            korumali = _korumali(_siniflandiricilar(f"{sha}^", sha), dosyalar)
            if not korumali:
                continue
            izi = izler.get(sha)
            konu = _git("show", "-s", "--format=%s", sha).decode().strip()[:70]
            yollar = [r for r, _, _ in korumali]
            if not izi:
                sorunlar.append((sha, konu, yollar, "kapı onay izi YOK (kanca atlanmış ya da başka makinede yapılmış commit)"))
                continue
            kapi = izi.get("kapi")
            if not kapi:
                sorunlar.append((sha, konu, yollar, "commit anında kapı KAPALIYMIŞ"))
                continue
            acilis, bitis = _zaman(kapi.get("approved_at")), _zaman(kapi.get("expires_at"))
            if acilis is None or bitis is None or not acilis <= ts <= bitis + 1:
                sorunlar.append((sha, konu, yollar, "commit zamanı kapı aralığının DIŞINDA"))
                continue
            kapsanmayan = [r for r in yollar if not _kapsiyor(g, kapi, r)]
            if kapsanmayan:
                sorunlar.append((sha, konu, kapsanmayan, "açık kapı bu yolları KAPSAMIYORDU"))
    if not sorunlar:
        return 0
    print("\npre-push: MİMARİ KAPISI — korumalı yola dokunan commit'ler kapı onayıyla yapılmamış.", file=sys.stderr)
    for sha, konu, yollar, neden in sorunlar:
        print(f"  - {sha[:10]} {konu}\n      {neden}\n      yollar: {', '.join(yollar)}", file=sys.stderr)
    print("\nÇözüm: Samet kapıyı açar (aşağıdaki komut), değişiklik yeniden commit edilir (--amend / --no-verify yasak).", file=sys.stderr)
    print("  " + _onay_komutu([y for _, _, ys, _ in sorunlar for y in ys]), file=sys.stderr)
    return 1


def main(argv: list[str]) -> int:
    for akis in (sys.stdin, sys.stdout, sys.stderr):  # Windows'ta yerel kod sayfası yerine UTF-8 (git/sh iletileri gibi)
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    komut = argv[0] if argv else ""
    if komut == "pre-commit":
        return _pre_commit()
    if komut == "post-commit":
        return _post_commit()
    if komut == "pre-push":
        return _pre_push(sys.stdin)
    print("kullanım: kapi_denetimi.py pre-commit | post-commit | pre-push", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
