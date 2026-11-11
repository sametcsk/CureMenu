"""Görev 28-3: canlı (Render) hazırlık sözleşmeleri — render.yaml, alembic açılışta, SQLite yedeği, CSP, üretim yer tutucu kapısı."""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from src import retention
from src.retention import sqlite_yedek_al

ROOT = Path(__file__).resolve().parents[1]
SERVIS = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))["services"][0]
ENV = {e["key"]: e for e in SERVIS["envVars"]}


# --- render.yaml -------------------------------------------------------------------------------------------------
def test_render_proxy_basliklari_ve_guvenilen_adres():
    komut = SERVIS["startCommand"]
    assert "--proxy-headers" in komut and "--forwarded-allow-ips" in komut  # rate limit gerçek istemci IP'sine göre sayılsın
    assert "uvicorn api:app" in komut and komut.index("bootstrap_staging") < komut.index("uvicorn")  # önce göç, sonra sunucu
    assert "--proxy-headers" in (ROOT / "scripts" / "start_railway.py").read_text(encoding="utf-8")


def test_render_beta_ayarlari():
    assert ENV["APP_TZ"]["value"] == "Europe/Istanbul"
    assert ENV["CUREMENU_VARSAYILAN_TIER"]["value"] == "beta"
    assert float(ENV["GUNLUK_LLM_TAVAN_USD"]["value"]) > 0
    assert ENV["CUREMENU_DB_BACKUP_SCHEDULER"]["value"] == "true" and ENV["CUREMENU_RETENTION_SCHEDULER"]["value"] == "true"


def test_render_davetli_epostalar_yalniz_anahtar_deger_yok():
    ayar = ENV["BETA_DAVETLI_EPOSTALAR"]
    assert ayar.get("sync") is False and "value" not in ayar and "generateValue" not in ayar  # kişisel veri: panelden girilir


def test_render_hukuki_alanlar_ve_sirlar_repoda_deger_tasimaz():
    from src.config import settings

    for ad in (*settings.LEGAL_TEXT_FIELDS, "GOOGLE_API_KEY"):
        assert ENV[ad].get("sync") is False and "value" not in ENV[ad], ad


def test_render_secili_tier_tiers_json_icinde_tanimli():
    import json

    tiers = json.loads((ROOT / "config" / "tiers.json").read_text(encoding="utf-8"))["tiers"]
    assert ENV["CUREMENU_VARSAYILAN_TIER"]["value"] in tiers


# --- alembic açılışta --------------------------------------------------------------------------------------------
def test_acilista_alembic_upgrade_head_calisir(monkeypatch):
    from scripts import bootstrap_staging

    cagrilar = []
    monkeypatch.setattr(bootstrap_staging.subprocess, "run", lambda argv, check: cagrilar.append((argv, check)))
    bootstrap_staging._upgrade_database()
    assert cagrilar == [([sys.executable, "-m", "alembic", "upgrade", "head"], True)]  # check=True: göç başarısızsa sunucu açılmaz


# --- SQLite günlük yedek -----------------------------------------------------------------------------------------
def _db(yol: Path) -> Path:
    with sqlite3.connect(yol) as c:
        c.execute("CREATE TABLE t (x TEXT)")
        c.execute("INSERT INTO t VALUES ('a'), ('b')")
    return yol


def test_yedek_tutarli_kopya_uretir_ve_kaynagi_degistirmez(tmp_path):
    kaynak = _db(tmp_path / "healmenu.db")
    once = kaynak.read_bytes()
    r = sqlite_yedek_al(kaynak, tmp_path / "yedek", simdi=datetime(2026, 10, 17, 12))
    assert r["yedek"] == "healmenu-20261017.db" and r["silinen_eski"] == 0 and r["saklama_gun"] == 7
    with sqlite3.connect(tmp_path / "yedek" / r["yedek"]) as c:
        assert c.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2
    assert kaynak.read_bytes() == once
    assert not list((tmp_path / "yedek").glob("*.tmp"))


def test_yedek_7_gun_saklar_eskisini_siler_ilgisiz_dosyaya_dokunmaz(tmp_path):
    kaynak = _db(tmp_path / "healmenu.db")
    hedef = tmp_path / "yedek"
    hedef.mkdir()
    for gun_once in range(0, 12):
        (hedef / f"healmenu-{(datetime(2026, 10, 17) - timedelta(days=gun_once)):%Y%m%d}.db").write_bytes(b"x")
    (hedef / "notlar.txt").write_text("dokunma")
    r = sqlite_yedek_al(kaynak, hedef, simdi=datetime(2026, 10, 17, 3))
    kalan = sorted(p.name for p in hedef.glob("healmenu-*.db"))
    assert len(kalan) == 7 and kalan[0] == "healmenu-20261011.db" and kalan[-1] == "healmenu-20261017.db"
    assert r["silinen_eski"] == 5 and (hedef / "notlar.txt").exists()


def test_ayni_gun_tekrar_yedek_gunun_kopyasini_yeniler(tmp_path):
    kaynak = _db(tmp_path / "healmenu.db")
    sqlite_yedek_al(kaynak, tmp_path / "y", simdi=datetime(2026, 10, 17, 1))
    with sqlite3.connect(kaynak) as c:
        c.execute("INSERT INTO t VALUES ('c')")
    sqlite_yedek_al(kaynak, tmp_path / "y", simdi=datetime(2026, 10, 17, 23))
    with sqlite3.connect(tmp_path / "y" / "healmenu-20261017.db") as c:
        assert c.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3


def test_butunluk_denetimi_gecmezse_hata_onceki_yedek_korunur(tmp_path, monkeypatch):
    kaynak = _db(tmp_path / "healmenu.db")
    hedef = tmp_path / "y"
    sqlite_yedek_al(kaynak, hedef, simdi=datetime(2026, 10, 16, 1))

    monkeypatch.setattr(retention, "_butunluk_denetimi", lambda baglanti: "bozuk")
    with pytest.raises(RuntimeError, match="bütünlük"):
        sqlite_yedek_al(kaynak, hedef, simdi=datetime(2026, 10, 17, 1))
    assert [p.name for p in hedef.iterdir()] == ["healmenu-20261016.db"]  # yarım/tmp dosya yok, eski yedek duruyor


def test_yedek_cli_ve_varsayilan_dizin(tmp_path, monkeypatch, capsys):
    from scripts import sqlite_yedek

    kaynak = _db(tmp_path / "healmenu.db")
    monkeypatch.setattr(retention.settings, "CUREMENU_DB_PATH", str(kaynak))
    assert sqlite_yedek.main([]) == 0
    assert (tmp_path / "backups").is_dir() and list((tmp_path / "backups").glob("healmenu-*.db"))
    assert "healmenu-" in capsys.readouterr().out


def test_yedek_zamanlayicisi_varsayilan_kapali():
    from src.config import Settings

    assert Settings.model_fields["CUREMENU_DB_BACKUP_SCHEDULER"].default is False


# --- CSP ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("yol", ["/", "/dashboard", "/giris", "/kayit", "/live"])
def test_csp_basligi_var_ve_dis_kaynak_yok(client, yol):
    csp = client.get(yol).headers["content-security-policy"]
    yonergeler = dict(p.strip().split(" ", 1) for p in csp.split(";"))
    assert yonergeler["default-src"] == "'self'"
    assert yonergeler["object-src"] == "'none'" and yonergeler["frame-ancestors"] == "'none'"
    assert yonergeler["base-uri"] == "'self'" and yonergeler["form-action"] == "'self'" and yonergeler["connect-src"] == "'self'"
    assert "http://" not in csp and "https://" not in csp and "*" not in csp  # dış kaynak izni yok


def test_csp_api_cevaplarinda_da_var_ve_gelistirme_belgelerinde_yok(client):
    assert "content-security-policy" in client.get("/api/public/metinler").headers
    assert "content-security-policy" not in client.get("/docs").headers  # CDN kullanır; üretimde zaten kapalı


def test_html_sayfalar_dis_kaynak_yuklemez_sri_gerekmez():
    import re

    for html in (ROOT / "frontend").glob("*.html"):
        dis = re.findall(r'(?:src|href)="(https?://[^"]+)"', html.read_text(encoding="utf-8"))
        assert dis == [], f"{html.name}: dış kaynak {dis} (varsa SRI + CSP izni gerekir)"


# --- üretim yer tutucu kapısı: render.yaml'daki gerçek ortamla uygulama başlıyor mu ------------------------------
def _render_ortami(tmp_path: Path, hukuk_dolu: bool) -> dict:
    env = {k: v["value"] for k, v in ENV.items() if "value" in v}
    env.update(
        JWT_SECRET_KEY="j" * 48, GOOGLE_API_KEY="test-anahtar", CUREMENU_DB_PATH=str(tmp_path / "healmenu.db"),
        CHROMA_PERSIST_DIR=str(tmp_path / "chroma"), CUREMENU_RETENTION_SCHEDULER="false", CUREMENU_DB_BACKUP_SCHEDULER="false",
    )
    for ad in ("LEGAL_CONTROLLER_NAME", "LEGAL_CONTROLLER_ADDRESS", "LEGAL_CONTACT_EMAIL", "DESTEK_ILETISIM", "HOSTING_PROVIDER",
               "HOSTING_COUNTRY", "AI_TRANSFER_REGION", "AI_TRANSFER_BASIS"):
        if hukuk_dolu:
            env[ad] = f"gercek-{ad.lower()}"
        else:
            env.pop(ad, None)  # panelde girilmemiş (sync: false)
    return {**os.environ, **env, "PYTHONPATH": str(ROOT)}


def _api_ac(env: dict) -> subprocess.CompletedProcess:
    env.pop("QUOTA_BYPASS", None)
    # Çocuğun stderr kodlaması ebeveyn ortamına bağlıydı (PYTHONIOENCODING varsa UTF-8, yoksa cp1254): iki uç da
    # UTF-8'e sabitlenir, Türkçe hata metni hangi kabukta koşulursa koşulsun aynı çözülür.
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, "-c", "import api"], cwd=ROOT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)


def test_render_ortaminda_hukuki_alanlar_bossa_uygulama_acilmaz(tmp_path):
    r = _api_ac(_render_ortami(tmp_path, hukuk_dolu=False))
    assert r.returncode != 0 and "Hukuki metin alanları" in r.stderr


def test_render_ortaminda_hukuki_alanlar_doluysa_uygulama_acilir(tmp_path):
    r = _api_ac(_render_ortami(tmp_path, hukuk_dolu=True))
    assert r.returncode == 0, r.stderr[-800:]


def test_render_yaml_forwarded_allow_ips_varsayimini_belgeler():
    metin = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "--forwarded-allow-ips '*'" in metin
    assert "VARSAYIM" in metin and "Render proxy" in metin and "doğrudan port açılmaz" in metin
