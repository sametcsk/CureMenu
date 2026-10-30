"""Görev 43: mimari kapı commit/push anında zorlanır (scripts/kapi_denetimi.py + .githooks/*).

Her test geçici bir git deposunda, GERÇEK kapı hook'unun kopyasıyla çalışır; Edit/Write yerine python ile yazılan
korumalı dosya kapıyı atlayamaz. Gerçek depo ve gerçek kapı dosyasına dokunulmaz.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None or shutil.which("sh") is None, reason="git/sh gerekli")

KORUMALI = "src/rules/daily_limits.json"
KLINIK_VERI = "data/ilac_dipnotlari.json"


def _calistir(depo: Path, *args: str, girdi: str | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "KAPI_PYTHON": sys.executable, "PYTHONUTF8": "1"}
    return subprocess.run(list(args), cwd=depo, input=girdi, capture_output=True, text=True, encoding="utf-8", env=env)


@pytest.fixture()
def depo(tmp_path) -> Path:
    d = tmp_path / "depo"
    (d / ".claude" / "hooks").mkdir(parents=True)
    (d / "scripts").mkdir()
    (d / ".githooks").mkdir()
    shutil.copy2(KOK / ".claude" / "hooks" / "architecture_gate.py", d / ".claude" / "hooks")
    shutil.copy2(KOK / "scripts" / "kapi_denetimi.py", d / "scripts")
    for ad in ("pre-commit", "post-commit"):
        shutil.copy2(KOK / ".githooks" / ad, d / ".githooks" / ad)
    _calistir(d, GIT, "init", "-q", "-b", "main")
    for k, v in (("user.name", "t"), ("user.email", "t@t"), ("core.hooksPath", ".githooks"), ("core.autocrlf", "false")):
        _calistir(d, GIT, "config", k, v)
    # Başlangıç: kapı kapalı; ilk commit kancalar tamamen kapalıyken girer (iz yazılmaz, geçmiş sayılır).
    (d / "README.md").write_text("x", encoding="utf-8")
    (d / "src" / "rules").mkdir(parents=True)
    (d / KORUMALI).write_text("{}\n", encoding="utf-8")
    (d / "data").mkdir()
    (d / KLINIK_VERI).write_text("{}\n", encoding="utf-8")
    _calistir(d, GIT, "add", "-A")
    r = _calistir(d, GIT, "-c", "core.hooksPath=yok", "commit", "-q", "-m", "ilk")
    assert r.returncode == 0, r.stderr
    return d


def _kapi_ac(depo: Path, *yollar: str, dakika: int = 90, sonra: bool = False) -> None:
    simdi = datetime.now(timezone.utc)
    (depo / ".claude" / "architecture_gate.json").write_text(json.dumps({
        "approved_at": simdi.isoformat(), "expires_at": (simdi + timedelta(minutes=dakika)).isoformat(),
        "paths": list(yollar), "reason": "test",
    }), encoding="utf-8")


def _kapi_kapat(depo: Path) -> None:
    r = _calistir(depo, sys.executable, ".claude/hooks/architecture_gate.py", "--close")
    assert r.returncode == 0, r.stderr
    assert not (depo / ".claude" / "architecture_gate.json").exists()


def _yaz_commitle(depo: Path, rel: str, icerik: str = "{\"a\": 1}\n", *args: str, kanca_yok: bool = False) -> subprocess.CompletedProcess:
    """Korumalı dosyayı Edit/Write DEĞİL, python ile yazar (hook'un göremediği yol).
    `kanca_yok`: git kancalarını tamamen devre dışı bırakır (core.hooksPath boş dizin)."""
    hedef = depo / rel
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(icerik, encoding="utf-8")
    _calistir(depo, GIT, "add", rel)
    onek = ["-c", "core.hooksPath=yok"] if kanca_yok else []
    return _calistir(depo, GIT, *onek, "commit", "-q", *args, "-m", f"degisiklik {rel}")


def _push_kontrol(depo: Path, sha: str | None = None) -> subprocess.CompletedProcess:
    sha = sha or _calistir(depo, GIT, "rev-parse", "HEAD").stdout.strip()
    ata = _calistir(depo, GIT, "rev-parse", "HEAD~1").stdout.strip()
    return _calistir(depo, sys.executable, "scripts/kapi_denetimi.py", "pre-push",
                     girdi=f"refs/heads/main {sha} refs/heads/main {ata}\n")


# --- 1) pre-commit: python ile yazılmış korumalı dosya ---------------------------------------------------
def test_python_ile_yazilan_korumali_dosya_kapi_kapaliyken_reddedilir(depo):
    r = _yaz_commitle(depo, KORUMALI)
    assert r.returncode != 0
    assert KORUMALI in r.stderr and "--approve --paths" in r.stderr and "KAPALI" in r.stderr
    assert _calistir(depo, GIT, "rev-list", "--count", "HEAD").stdout.strip() == "1"  # commit oluşmadı


def test_kapi_acikken_gecer_ve_iz_yazilir(depo):
    _kapi_ac(depo, KORUMALI)
    r = _yaz_commitle(depo, KORUMALI)
    assert r.returncode == 0, r.stderr
    sha = _calistir(depo, GIT, "rev-parse", "HEAD").stdout.strip()
    izler = [json.loads(s) for s in (depo / ".claude" / "kapi_izi.jsonl").read_text(encoding="utf-8").splitlines()]
    kayit = next(k for k in izler if k.get("sha") == sha)
    assert kayit["korumali"] == [KORUMALI] and kayit["kapi"]["paths"] == [KORUMALI]
    assert _push_kontrol(depo).returncode == 0


def test_dizin_onayi_alt_dosyayi_kapsar(depo):
    _kapi_ac(depo, "src/rules")
    assert _yaz_commitle(depo, KORUMALI).returncode == 0


def test_baska_yol_icin_acik_kapi_reddedilir(depo):
    _kapi_ac(depo, "src/quality")
    r = _yaz_commitle(depo, KORUMALI)
    assert r.returncode != 0 and KORUMALI in r.stderr and "kapsam" in r.stderr


def test_kapi_close_sonrasi_commit_reddedilir(depo):
    _kapi_ac(depo, KORUMALI)
    _kapi_kapat(depo)
    assert _yaz_commitle(depo, KORUMALI).returncode != 0


def test_suresi_dolmus_kapi_reddedilir(depo):
    _kapi_ac(depo, KORUMALI, dakika=-5)
    assert _yaz_commitle(depo, KORUMALI).returncode != 0


# --- 2) kapsam: hook'un sınıflandırıcısı (v3 klinik veri dahil), silme, yeni dosya -----------------------
def test_klinik_veri_dosyasi_da_korumali(depo):
    assert _yaz_commitle(depo, KLINIK_VERI).returncode != 0
    _kapi_ac(depo, KLINIK_VERI)
    assert _yaz_commitle(depo, KLINIK_VERI).returncode == 0


def test_korumali_dosyayi_silmek_de_kapi_ister(depo):
    (depo / KORUMALI).unlink()
    _calistir(depo, GIT, "add", "-A")
    assert _calistir(depo, GIT, "commit", "-q", "-m", "sil").returncode != 0
    _kapi_ac(depo, KORUMALI)
    assert _calistir(depo, GIT, "commit", "-q", "-m", "sil").returncode == 0


def test_yeni_src_dosyasi_kapi_ister_mevcut_dosya_duzenlemesi_istemez(depo):
    (depo / "src" / "routers").mkdir(parents=True)
    ((depo / "src" / "routers" / "mevcut.py")).write_text("a = 1\n", encoding="utf-8")
    _calistir(depo, GIT, "add", "-A")
    _calistir(depo, GIT, "-c", "core.hooksPath=yok", "commit", "-q", "-m", "mevcut")
    r = _yaz_commitle(depo, "src/routers/mevcut.py", "a = 2\n")  # mevcut modül içi düzenleme: serbest
    assert r.returncode == 0, r.stderr
    r = _yaz_commitle(depo, "src/routers/yeni.py", "b = 1\n")  # yeni birim: kapı ister
    assert r.returncode != 0 and "yeni" in r.stderr
    _kapi_ac(depo, "src/routers/yeni.py")
    assert _yaz_commitle(depo, "src/routers/yeni.py", "b = 1\n").returncode == 0


@pytest.mark.parametrize("rel", ["docs/not.md", "tests/test_x.py", "scripts/arac.py", "frontend/a.js", "CLAUDE.md", "data/foods.json"])
def test_korumasiz_yollar_kapi_kapaliyken_gecer(depo, rel):
    r = _yaz_commitle(depo, rel, "x\n")
    assert r.returncode == 0, (rel, r.stderr)


# --- 3) pre-push: kanca atlanmış / aralık dışı / kapsam dışı commit'ler ---------------------------------
def _iz_baslat(depo: Path, saniye: int) -> None:
    (depo / ".claude").mkdir(exist_ok=True)
    (depo / ".claude" / "kapi_izi.jsonl").write_text(
        json.dumps({"tur": "baslangic", "zaman": int(time.time()) + saniye}) + "\n", encoding="utf-8")


def test_no_verify_ile_yapilan_korumali_commit_push_ta_yakalanir(depo):
    """--no-verify pre-commit'i atlar ama post-commit çalışır: iz "kapı kapalıymış" diye yazılır, push reddedilir."""
    _iz_baslat(depo, -3600)  # iz bir saat önce başladı
    r = _yaz_commitle(depo, KORUMALI, "{\"x\": 1}\n", "--no-verify")
    assert r.returncode == 0  # pre-commit atlandı
    p = _push_kontrol(depo)
    assert p.returncode != 0 and "KAPALIYMIŞ" in p.stderr and KORUMALI in p.stderr


def test_kancalari_tamamen_kapatan_commit_izsiz_push_ta_yakalanir(depo):
    _iz_baslat(depo, -3600)
    assert _yaz_commitle(depo, KORUMALI, "{\"x\": 1}\n", kanca_yok=True).returncode == 0
    p = _push_kontrol(depo)
    assert p.returncode != 0 and "izi YOK" in p.stderr and KORUMALI in p.stderr


def test_kanca_oncesi_gecmis_commit_push_ta_denetlenmez(depo):
    _iz_baslat(depo, +3600)  # iz gelecekte başlıyor → mevcut commit'ler "kanca öncesi geçmiş"
    assert _yaz_commitle(depo, KORUMALI, "{\"x\": 1}\n", "--no-verify").returncode == 0
    assert _push_kontrol(depo).returncode == 0


def test_commit_zamani_kapi_araligi_disindaysa_push_reddedilir(depo):
    _kapi_ac(depo, KORUMALI)
    assert _yaz_commitle(depo, KORUMALI).returncode == 0
    iz = depo / ".claude" / "kapi_izi.jsonl"
    satirlar = [json.loads(s) for s in iz.read_text(encoding="utf-8").splitlines()]
    for k in satirlar:
        if k.get("tur") == "commit":
            gecmis = datetime.now(timezone.utc) - timedelta(hours=3)
            k["kapi"]["approved_at"], k["kapi"]["expires_at"] = gecmis.isoformat(), (gecmis + timedelta(minutes=90)).isoformat()
    iz.write_text("".join(json.dumps(k) + "\n" for k in satirlar), encoding="utf-8")
    p = _push_kontrol(depo)
    assert p.returncode != 0 and "DIŞINDA" in p.stderr


def test_acik_kapi_commit_yolunu_kapsamiyorsa_push_reddedilir(depo):
    _kapi_ac(depo, KORUMALI)
    assert _yaz_commitle(depo, KORUMALI).returncode == 0
    iz = depo / ".claude" / "kapi_izi.jsonl"
    satirlar = [json.loads(s) for s in iz.read_text(encoding="utf-8").splitlines()]
    for k in satirlar:
        if k.get("tur") == "commit":
            k["kapi"]["paths"] = ["src/quality"]
    iz.write_text("".join(json.dumps(k) + "\n" for k in satirlar), encoding="utf-8")
    p = _push_kontrol(depo)
    assert p.returncode != 0 and "KAPSAMIYORDU" in p.stderr


def test_korumasiz_commit_push_ta_iz_istemez(depo):
    _iz_baslat(depo, -3600)
    assert _yaz_commitle(depo, "docs/a.md", "x\n").returncode == 0
    assert _push_kontrol(depo).returncode == 0


# --- 4) yapı: tek kaynak, hook değişmedi, kancalar kablolu ----------------------------------------------
def test_korumali_liste_kopyalanmadi_hook_ice_aktarilir():
    kaynak = (KOK / "scripts" / "kapi_denetimi.py").read_text(encoding="utf-8")
    for yasak in ("src/quality", "src/rules", "src/database.py", "clinical_evidence_registry", "requirements.txt"):
        assert yasak not in kaynak, yasak
    assert "_gate_reason" in kaynak and "_gate_allows" in kaynak


def test_pre_push_kapi_denetimini_cagirir_ve_sozdizimi_gecerli():
    metin = (KOK / ".githooks" / "pre-push").read_text(encoding="utf-8")
    assert "scripts/kapi_denetimi.py pre-push" in metin
    for ad in ("pre-commit", "post-commit", "pre-push"):
        assert subprocess.run(["sh", "-n", str(KOK / ".githooks" / ad)]).returncode == 0
