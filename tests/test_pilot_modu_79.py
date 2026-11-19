"""Görev 79 Adım B: `pilot` modu. Production ile aynı kapılar; tek gevşeme EVREN yasağı; davet listesi boşsa açılmaz."""
from __future__ import annotations

import pytest

import src.llm as llm
from src.config import Settings, settings
from src.messages import PILOT_SERIT_METNI


def _ayar(**uzerine) -> Settings:
    temel = dict(
        APP_ENV="pilot",
        LLM_PROVIDER="evren",
        EVREN_API_KEY="sentetik",
        JWT_SECRET_KEY="x" * 32,
        ALLOWED_HOSTS="example.com",
        CORS_ORIGINS="https://example.com",
        CUREMENU_COOKIE_SECURE=True,
        DEBUG=False,
        CUREMENU_DB_PATH="/tmp/x.db",
        BETA_DAVETLI_EPOSTALAR="a@example.com",
        LEGAL_CONTROLLER_NAME="A",
        LEGAL_CONTROLLER_ADDRESS="B",
        LEGAL_CONTACT_EMAIL="a@example.com",
        DESTEK_ILETISIM="a@example.com",
        HOSTING_PROVIDER="H",
        HOSTING_COUNTRY="AB",
        AI_TRANSFER_REGION="EVREN ve Google",
        AI_TRANSFER_BASIS="Yalnız kurgu veri",
    )
    temel.update(uzerine)
    return Settings(**temel)


def test_pilot_production_ve_gercek_kullanici_kumesinde():
    s = _ayar()
    assert s.is_production is True
    assert s.is_real_user_environment is True


def test_pilot_evren_acik_ve_baslangic_gecer():
    s = _ayar()
    assert s.evren_yasak is False
    assert s.evren_aktif is True
    s.validate_startup_security()


@pytest.mark.parametrize("mod", ["staging", "production", "prod", "beta", "closed-beta", "closed_beta"])
def test_pilot_disindaki_gercek_kullanici_modlarinda_evren_yasak_kalir(mod):
    s = _ayar(APP_ENV=mod)
    assert s.evren_yasak is True
    assert s.evren_aktif is False
    with pytest.raises(ValueError, match="EVREN"):
        s.validate_startup_security()


def test_gelistirme_ortaminda_evren_yasak_degil():
    assert _ayar(APP_ENV="development").evren_yasak is False


def test_pilot_davet_listesi_bossa_acilmaz():
    for bos in ("", "  ", " , "):
        with pytest.raises(ValueError, match="BETA_DAVETLI_EPOSTALAR"):
            _ayar(BETA_DAVETLI_EPOSTALAR=bos).validate_startup_security()


def test_davet_zorunlulugu_yalniz_pilota_ozgu():
    _ayar(APP_ENV="staging", LLM_PROVIDER="gemini", BETA_DAVETLI_EPOSTALAR="").validate_startup_security()


@pytest.mark.parametrize(
    "alan, deger, parca",
    [
        ("JWT_SECRET_KEY", None, "JWT_SECRET_KEY"),
        ("CORS_ORIGINS", "*", "CORS_ORIGINS"),
        ("CUREMENU_COOKIE_SECURE", False, "CUREMENU_COOKIE_SECURE"),
        ("DEBUG", True, "DEBUG"),
        ("ALLOWED_HOSTS", "*", "ALLOWED_HOSTS"),
        ("AI_TRANSFER_REGION", "[YER TUTUCU]", "Hukuki"),
        ("HOSTING_COUNTRY", "", "Hukuki"),
    ],
)
def test_pilot_production_kapilarinin_hicbirini_gevsetmez(alan, deger, parca):
    with pytest.raises(ValueError, match=parca):
        _ayar(**{alan: deger}).validate_startup_security()


def test_pilot_model_secimi_evren_gorsel_gemini(monkeypatch):
    """Metin EVREN'e, görüntü modeli (`gemini-` önekli) Gemini'ye gider; conftest gerçek istemci kurmayı yasaklar."""
    monkeypatch.setattr(settings, "APP_ENV", "pilot")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "evren")
    monkeypatch.setattr(settings, "EVREN_API_KEY", "sentetik")
    assert settings.evren_yasak is False
    assert settings.text_model_name == settings.EVREN_TEXT_MODEL
    assert settings.fast_model_name == settings.EVREN_FAST_MODEL
    assert settings.GEMINI_VISION_MODEL.startswith("gemini-")


def test_staging_model_kurulumunda_evren_reddedilir(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "staging")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "evren")
    monkeypatch.setattr(settings, "EVREN_API_KEY", "sentetik")
    with pytest.raises(RuntimeError, match="EVREN"):
        llm.invoke_with_model_fallback("merhaba")


@pytest.mark.parametrize("yol", ["/kayit", "/dashboard"])
def test_pilot_seridi_yalniz_pilotta_gorunur(client, monkeypatch, yol):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    assert PILOT_SERIT_METNI not in client.get(yol).text
    monkeypatch.setattr(settings, "APP_ENV", "pilot")
    govde = client.get(yol).text
    assert PILOT_SERIT_METNI in govde
    assert "<!--PILOT_SERIT-->" not in govde


def test_pilot_serit_metni_sabit():
    assert PILOT_SERIT_METNI == "Bu bir test ortamıdır; gerçek hasta bilgisi girmeyin."
