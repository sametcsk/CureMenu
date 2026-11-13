"""Görev 59: LangSmith kaldırıldı; izleme ya da anahtar gelirse uygulama BAŞLAMAZ (fail-closed).

Gerekçe: tracing istem/yanıtı (PHI) yurt dışındaki bir sunucuya kopyalar. `langsmith` paketi
langchain-core'un zorunlu alt bağımlılığı olduğu için kaldırılamaz; kod onu hiç açmaz ve
ortamdan açılmaya çalışılırsa başlatma reddedilir. Ret mesajında yalnız değişken ADI geçer.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
BAYRAKLAR = ("LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGSMITH_TRACING_V2")
ANAHTARLAR = ("LANGCHAIN_API_KEY", "LANGSMITH_API_KEY", "LANGSMITH_RUNS_ENDPOINTS")  # sonuncusu JSON içinde anahtar taşır
GIZLEME = (
    "LANGCHAIN_HIDE_INPUTS",
    "LANGCHAIN_HIDE_OUTPUTS",
    "LANGCHAIN_HIDE_METADATA",
    "LANGSMITH_HIDE_INPUTS",
    "LANGSMITH_HIDE_OUTPUTS",
    "LANGSMITH_HIDE_METADATA",
)
SIR_DEGERI = "sahte-sir-59-degeri-asla-basilmaz"


@pytest.fixture()
def temiz_ortam(monkeypatch, tmp_path):
    """Bayraklar 'false', anahtarlar boş; .env yok (tmp_path içinde boş yol)."""
    for ad in BAYRAKLAR:
        monkeypatch.setenv(ad, "false")
    for ad in ANAHTARLAR:
        monkeypatch.setenv(ad, "")
    return tmp_path / ".env"


def _dogrula(env_dosyasi):
    from src.config import langsmith_kapali_dogrula

    langsmith_kapali_dogrula(env_file=str(env_dosyasi))


@pytest.mark.parametrize("app_env", ["development", "test", "production", "closed_beta"])
@pytest.mark.parametrize("bayrak", BAYRAKLAR)
@pytest.mark.parametrize("deger", ["true", "1", "YES", " on "])
def test_izleme_bayragi_her_ortamda_baslatmayi_reddeder(temiz_ortam, monkeypatch, app_env, bayrak, deger):
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv(bayrak, deger)
    with pytest.raises(RuntimeError) as hata:
        _dogrula(temiz_ortam)
    assert bayrak in str(hata.value)
    assert "Görev 59" in str(hata.value)


@pytest.mark.parametrize("anahtar", ANAHTARLAR)
def test_dolu_api_anahtari_baslatmayi_reddeder_ve_degeri_basmaz(temiz_ortam, monkeypatch, anahtar):
    monkeypatch.setenv(anahtar, SIR_DEGERI)
    with pytest.raises(RuntimeError) as hata:
        _dogrula(temiz_ortam)
    mesaj = str(hata.value)
    sizdi = SIR_DEGERI in mesaj
    assert anahtar in mesaj
    assert not sizdi, "ret mesajı anahtar değerini içeriyor"


def test_env_dosyasindaki_anahtar_da_reddedilir(temiz_ortam, monkeypatch):
    """`api.py` `.env`'i `load_dotenv` ile ortama yükler; dosyadaki değer de sayılır."""
    monkeypatch.delenv("LANGCHAIN_API_KEY")
    monkeypatch.delenv("LANGCHAIN_TRACING_V2")
    temiz_ortam.write_text(f"LANGCHAIN_API_KEY={SIR_DEGERI}\nLANGCHAIN_TRACING_V2=true\n", encoding="utf-8")
    with pytest.raises(RuntimeError) as hata:
        _dogrula(temiz_ortam)
    mesaj = str(hata.value)
    sizdi = SIR_DEGERI in mesaj
    assert "LANGCHAIN_API_KEY" in mesaj and "LANGCHAIN_TRACING_V2" in mesaj
    assert not sizdi


def test_ortamdaki_bos_deger_env_dosyasini_bastirir(temiz_ortam):
    """pydantic-settings önceliğiyle aynı: ortamda tanımlı (boş da olsa) değer `.env`'den önce gelir."""
    temiz_ortam.write_text(f"LANGCHAIN_API_KEY={SIR_DEGERI}\nLANGSMITH_TRACING=true\n", encoding="utf-8")
    _dogrula(temiz_ortam)
    assert os.environ["LANGSMITH_TRACING"] == "false"  # doğrulama gerçekten koştu


def test_varsayilan_env_yolu_cwdden_bagimsiz_proje_kokudur():
    """`load_dotenv` çağıran dosyadan yukarı arar; kontrol cwd'ye bağlı kalırsa başka dizinden başlatmada .env'i görmez."""
    import inspect

    from src.config import langsmith_kapali_dogrula

    varsayilan = inspect.signature(langsmith_kapali_dogrula).parameters["env_file"].default
    assert Path(varsayilan) == KOK / ".env"


def test_langsmith_onbellegi_temizlenir_erken_true_kalmaz(temiz_ortam, monkeypatch):
    """langsmith `get_env_var` lru_cache'lidir; daha önce 'true' okunduysa zorlama sonrası da kapalı görünmeli."""
    from langsmith import utils as ls_utils

    monkeypatch.setenv("LANGSMITH_TRACING_V2", "true")
    ls_utils.get_env_var.cache_clear()
    assert ls_utils.tracing_is_enabled() is True  # önbelleğe 'true' girdi
    monkeypatch.setenv("LANGSMITH_TRACING_V2", "false")  # ortam düzeldi, önbellek eski
    _dogrula(temiz_ortam)
    try:
        assert ls_utils.tracing_is_enabled() is False
    finally:
        ls_utils.get_env_var.cache_clear()


def test_gecen_dogrulama_saglayici_bayraklarini_kapatir_ve_govdeleri_gizler(temiz_ortam, monkeypatch):
    for ad in GIZLEME:
        monkeypatch.setenv(ad, "false")
    monkeypatch.setenv("LANGCHAIN_TRACING", "0")
    _dogrula(temiz_ortam)
    assert {ad: os.environ[ad] for ad in BAYRAKLAR} == {ad: "false" for ad in BAYRAKLAR}
    assert {ad: os.environ[ad] for ad in GIZLEME} == {ad: "true" for ad in GIZLEME}


def test_validate_startup_security_izlemeyi_reddeder(temiz_ortam, monkeypatch):
    from src.config import settings

    monkeypatch.chdir(temiz_ortam.parent)  # gerçek .env okunmasın
    monkeypatch.setenv("LANGSMITH_TRACING_V2", "true")
    with pytest.raises(RuntimeError, match="LANGSMITH_TRACING_V2"):
        settings.validate_startup_security()


def test_uygulama_modulu_izleme_acikken_yuklenmez(tmp_path):
    """Gerçek başlatma: `src.config` içe aktarımı süreç düzeyinde başarısız olur (değer basılmadan)."""
    ortam = {k: v for k, v in os.environ.items() if not k.startswith(("LANGCHAIN_", "LANGSMITH_"))}
    ortam.update({"PYTHONPATH": str(KOK), "LANGCHAIN_TRACING_V2": "true", "LANGSMITH_API_KEY": SIR_DEGERI})
    sonuc = subprocess.run(
        [sys.executable, "-c", "import src.config"],
        cwd=tmp_path,  # .env yok
        env=ortam,
        capture_output=True,
        text=True,
        timeout=120,
    )
    cikti = sonuc.stdout + sonuc.stderr
    sizdi = SIR_DEGERI in cikti
    assert sonuc.returncode != 0
    assert "LANGCHAIN_TRACING_V2" in cikti and "LANGSMITH_API_KEY" in cikti
    assert not sizdi, "başlatma hatası anahtar değerini bastı"


def test_ayarlarda_langsmith_alani_ve_acma_yolu_yok():
    from src.config import Settings

    kalan = sorted(ad for ad in Settings.model_fields if ad.startswith(("LANGCHAIN_", "LANGSMITH_")))
    assert kalan == []
    assert not hasattr(Settings, "configure_langsmith_tracing")


def test_src_altinda_langsmith_kullanilmaz():
    bulunan = sorted(
        yol.relative_to(KOK).as_posix()
        for yol in (KOK / "src").rglob("*.py")
        if re.search(r"^\s*(import|from)\s+langsmith\b", yol.read_text(encoding="utf-8"), re.MULTILINE)
    )
    assert bulunan == []
