"""Görev 56 (D-023): mimari kapı kendini ve dayanaklarını korur.

1. Yol kapsamı: hook/ayar/kanca/denetim betiği, şema-bağlantı-kimlik-rıza modülleri, üretim yapılandırması.
2. Fail-closed: korumalı yolda hook istisnası -> reddet; korumasız yolda mevcut davranış (izin).
3. Sınıflandırıcı güveni: pre-commit, HEAD'deki hook sürümü ∪ çalışma ağacı sürümüyle karar verir
   (çalışma ağacında gevşetilmiş hook kendi commit'ini onaylayamaz).
4. `.claude/settings.json` hook kaydını içerir (CI'da ayar silinirse test kırılır).

Hiçbir test gerçek `.claude/architecture_gate.json` dosyasına dokunmaz.
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
HOOK = KOK / ".claude" / "hooks" / "architecture_gate.py"
GIT = shutil.which("git")


def _yukle():
    spec = importlib.util.spec_from_file_location("architecture_gate_test56", HOOK)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


YENI_KORUNAN = [
    ".claude/hooks/architecture_gate.py",
    ".claude/hooks/secret_env_guard.py",
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".claude/kapi_izi.jsonl",
    ".githooks/pre-commit",
    ".githooks/post-commit",
    ".githooks/pre-push",
    ".git/config",
    ".git/hooks/pre-commit",
    "scripts/kapi_denetimi.py",
    "src/db/sema_tablolar.py",
    "src/db/sema_kimlik.py",
    "src/db/sema_ek.py",
    "src/db/baglanti.py",
    "src/db/dialect.py",
    "src/db/privacy.py",
    "src/auth.py",
    "src/privacy/consent.py",
    "src/llm_telemetry.py",
    "render.yaml",
    ".github/workflows/ci.yml",
]

SERBEST = [
    "docs/denetim/x.md",
    "CLAUDE.md",
    "tests/test_x.py",
    "scripts/arac.py",
    "scripts/zero_phi_temizlik_48.py",
    "frontend/modules/profile-privacy.js",
    "src/routers/privacy.py",
    "src/db/profiles.py",
    "src/db/analytics.py",
    "data/foods.json",
    ".claude/skills/mentor-architect/SKILL.md",
]


@pytest.mark.parametrize("rel", YENI_KORUNAN)
def test_kapi_dayanaklari_korumali(rel):
    assert _yukle()._gate_reason(rel), f"{rel} kapı dışında"


@pytest.mark.parametrize("rel", SERBEST)
def test_gundelik_yollar_serbest_kaldi(rel):
    assert _yukle()._gate_reason(rel) is None, f"{rel} gereksiz yere kapıda"


@pytest.mark.parametrize("rel", [
    "src/../src/db/privacy.py", "SRC/db/privacy.py", "src/db/Privacy.py", "./src/db/privacy.py",
    ".claude/hooks/../settings.json", ".GITHOOKS/pre-commit", "src//db/privacy.py",
])
def test_goreli_ve_buyuk_harfli_yol_kapiyi_atlatamaz(rel):
    assert _yukle()._gate_reason(rel), f"{rel} kapıyı atlattı"


def test_onay_karsilastirmasi_da_normalize(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    g = _yukle()
    kapi = tmp_path / "kapi.json"
    kapi.write_text(json.dumps({
        "paths": ["src/db/privacy.py"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    }), encoding="utf-8")
    monkeypatch.setattr(g, "GATE_FILE", kapi)
    assert g._gate_allows("src/../src/db/privacy.py") and g._gate_allows("SRC/DB/privacy.py")
    assert not g._gate_allows("src/db/baglanti.py")


def _hook_calistir(g, monkeypatch, rel: str, capsys) -> bool:
    """True = reddedildi."""
    # Gerçek kapı dosyası (Samet'in açtığı kapı olabilir) sonucu etkilemesin: var olmayan bir dosyaya yönlendir.
    monkeypatch.setattr(g, "GATE_FILE", KOK / ".tmp" / "yok_kapi_56.json")
    olay = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(KOK / rel)}})
    monkeypatch.setattr(sys, "stdin", io.StringIO(olay))
    g._run_hook()
    return '"deny"' in capsys.readouterr().out


def test_gate_allows_istisnasi_korumali_yolda_reddeder(monkeypatch, capsys):
    g = _yukle()

    def patla(_rel):
        raise RuntimeError("sentetik")

    monkeypatch.setattr(g, "_gate_allows", patla)
    assert _hook_calistir(g, monkeypatch, "src/quality/besin_karari.py", capsys)
    assert _hook_calistir(g, monkeypatch, ".claude/settings.json", capsys)


def test_gate_allows_istisnasi_korumasiz_yolda_izin_verir(monkeypatch, capsys):
    g = _yukle()
    monkeypatch.setattr(g, "_gate_allows", lambda _rel: (_ for _ in ()).throw(RuntimeError("sentetik")))
    assert not _hook_calistir(g, monkeypatch, "docs/not.md", capsys)
    assert not _hook_calistir(g, monkeypatch, "src/routers/privacy.py", capsys)


def test_gate_reason_istisnasi_korumali_yolda_reddeder(monkeypatch, capsys):
    g = _yukle()

    def patla(_rel):
        raise RuntimeError("sentetik")

    monkeypatch.setattr(g, "_gate_reason", patla)
    assert _hook_calistir(g, monkeypatch, "src/rules/daily_limits.json", capsys)
    assert _hook_calistir(g, monkeypatch, ".githooks/pre-commit", capsys)
    assert not _hook_calistir(g, monkeypatch, "tests/test_x.py", capsys)


def test_bozuk_json_ve_yolsuz_olay_izin_verir(monkeypatch, capsys):
    g = _yukle()
    monkeypatch.setattr(sys, "stdin", io.StringIO("{bozuk"))
    g._run_hook()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_input": {}})))
    g._run_hook()
    assert '"deny"' not in capsys.readouterr().out


def test_settings_json_iki_kapi_hook_kaydini_iceriyor():
    ayar = json.loads((KOK / ".claude" / "settings.json").read_text(encoding="utf-8"))
    girdiler = ayar["hooks"]["PreToolUse"]
    komutlar = [h["command"] for g in girdiler for h in g["hooks"]]
    assert any("architecture_gate.py" in k for k in komutlar)
    assert any("secret_env_guard.py" in k for k in komutlar)
    eslestirici = next(g["matcher"] for g in girdiler if any("architecture_gate.py" in h["command"] for h in g["hooks"]))
    for arac in ("Write", "Edit", "NotebookEdit"):
        assert arac in eslestirici


# --- pre-commit: HEAD ∪ çalışma ağacı --------------------------------------------------------------------
pytestmark_git = pytest.mark.skipif(GIT is None or shutil.which("sh") is None, reason="git/sh gerekli")


def _calistir(depo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "KAPI_PYTHON": sys.executable, "PYTHONUTF8": "1"}
    return subprocess.run(list(args), cwd=depo, capture_output=True, text=True, encoding="utf-8", env=env)


@pytest.fixture()
def depo(tmp_path) -> Path:
    d = tmp_path / "depo"
    for alt in (".claude/hooks", "scripts", ".githooks", "src/rules"):
        (d / alt).mkdir(parents=True)
    shutil.copy2(HOOK, d / ".claude" / "hooks")
    shutil.copy2(KOK / "scripts" / "kapi_denetimi.py", d / "scripts")
    for ad in ("pre-commit", "post-commit"):
        shutil.copy2(KOK / ".githooks" / ad, d / ".githooks" / ad)
    (d / "src" / "rules" / "r.json").write_text("{}\n", encoding="utf-8")
    _calistir(d, GIT, "init", "-q", "-b", "main")
    for k, v in (("user.name", "t"), ("user.email", "t@t"), ("core.hooksPath", ".githooks"), ("core.autocrlf", "false")):
        _calistir(d, GIT, "config", k, v)
    _calistir(d, GIT, "add", "-A")
    r = _calistir(d, GIT, "-c", "core.hooksPath=yok", "commit", "-q", "-m", "ilk")
    assert r.returncode == 0, r.stderr
    return d


@pytestmark_git
@pytest.mark.parametrize("rel", [".githooks/pre-commit", "scripts/kapi_denetimi.py", ".claude/settings.json"])
def test_kapi_dayanagi_commit_kapi_kapaliyken_reddedilir(depo, rel):
    hedef = depo / rel
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text((hedef.read_text(encoding="utf-8") if hedef.exists() else "{}\n") + "\n# degisti\n", encoding="utf-8")
    _calistir(depo, GIT, "add", rel)
    r = _calistir(depo, GIT, "commit", "-q", "-m", "x")
    assert r.returncode != 0 and rel in r.stderr


@pytestmark_git
def test_gevsetilmis_hook_kendi_commitini_onaylayamaz(depo):
    """Çalışma ağacındaki hook korumayı kaldırsa bile HEAD'deki sürüm src/rules'u korumalı sayar."""
    hook = depo / ".claude" / "hooks" / "architecture_gate.py"
    metin = hook.read_text(encoding="utf-8")
    gevsek = metin.replace('GATED_DIR_PREFIXES = (\n    "src/quality/",\n    "src/rules/",\n)', "GATED_DIR_PREFIXES = ()")
    assert gevsek != metin, "test varsayımı: hook metni beklenen biçimde değil"
    hook.write_text(gevsek, encoding="utf-8")
    (depo / "src" / "rules" / "r.json").write_text('{"a": 1}\n', encoding="utf-8")
    _calistir(depo, GIT, "add", "src/rules/r.json")  # hook dosyası stage'de DEĞİL: yalnız ağaçta gevşek
    r = _calistir(depo, GIT, "commit", "-q", "-m", "x")
    assert r.returncode != 0 and "src/rules/r.json" in r.stderr
