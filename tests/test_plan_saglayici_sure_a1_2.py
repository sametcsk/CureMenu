"""Görev 84 A1-2 (kararlar 2-3): haftalık plan görevi Gemini'ye bağlanır (EVREN açıkken); toplam bekleme uç noktanın 55 sn'sini aşmaz.

Test verisi uydurmadır; gerçek sağlık verisi yok.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from test_api import login_with_profile

from src import llm as llm_modulu
from src import nodes
from src.config import settings
from src.models import PlanTaslagi
from src.routers import tools as tools_modulu


# --- Karar 2: görev bazlı sağlayıcı ----------------------------------------------------------

def _ortam(monkeypatch, *, app_env, provider, evren_anahtar="x"):
    monkeypatch.setattr(settings, "APP_ENV", app_env)
    monkeypatch.setattr(settings, "LLM_PROVIDER", provider)
    monkeypatch.setattr(settings, "EVREN_API_KEY", evren_anahtar)


def _plan_kwargs(aday=None):
    taslak = PlanTaslagi.model_validate({
        "days": [{"day": "Pazartesi", "breakfast": "a", "lunch": "b", "dinner": "c", "snacks": [], "notes": [],
                  "meal_details": {k: {"name": "yemek", "ingredients": ["x"]} for k in ("breakfast", "lunch", "dinner")},
                  "snack_details": []}],
        "summary": "s", "warnings": [], "confidence": {"medical_risk": 0.1}})
    with patch.object(nodes, "invoke_with_model_fallback", return_value=taslak) as cagri:
        nodes.haftalik_plan_olustur("kisit yok", "yok", False, "balanced", [], [])
    return cagri.call_args.kwargs


@pytest.mark.parametrize("app_env", ["development", "pilot"])
def test_evren_aciksa_plan_gemini_zincirine_gider(monkeypatch, app_env):
    _ortam(monkeypatch, app_env=app_env, provider="auto")
    assert settings.evren_aktif  # sohbet gibi kısa işler EVREN'de kalır
    kw = _plan_kwargs()
    assert kw["preferred_model"].startswith("gemini-")
    assert kw["fallback_models"] and all(m.startswith("gemini-") for m in kw["fallback_models"])  # EVREN'e düşmez


@pytest.mark.parametrize("app_env", ["production", "staging", "beta"])
def test_gercek_kullanici_ortaminda_plan_secimi_degismez(monkeypatch, app_env):
    _ortam(monkeypatch, app_env=app_env, provider="auto")
    assert not settings.evren_aktif
    kw = _plan_kwargs()
    assert "preferred_model" not in kw and "fallback_models" not in kw


def test_gemini_secili_gelistirmede_plan_secimi_degismez(monkeypatch):
    _ortam(monkeypatch, app_env="development", provider="gemini")
    kw = _plan_kwargs()
    assert "preferred_model" not in kw


def test_sohbet_yolu_plan_secimine_dokunulmaz(monkeypatch):
    _ortam(monkeypatch, app_env="development", provider="auto")
    assert settings.text_model_name == settings.EVREN_TEXT_MODEL  # genel metin modeli hâlâ EVREN


# --- Karar 3: toplam bekleme sınırı -----------------------------------------------------------

class _SahteSaat:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    perf_counter = monotonic

    def sleep(self, sn):
        self.t += sn


def _zaman_asimi_senaryosu(monkeypatch, saat, *, son_tarih, siki=True):
    """Her model çağrısı kendi `timeout`'unu tüketip TimeoutError verir (sağlayıcı yanıt vermiyor)."""
    cagrilar = []

    class _Istemci:
        def __init__(self, timeout):
            self.timeout = timeout

        def with_structured_output(self, *a, **k):
            return self

        def invoke(self, payload):
            saat.t += self.timeout
            raise TimeoutError("zaman aşımı")

    def _build(model_adi, temperature=0.7, timeout=None, **k):
        sure = min(settings.LLM_TIMEOUT_SECONDS, timeout) if timeout else settings.LLM_TIMEOUT_SECONDS
        cagrilar.append((model_adi, sure))
        return _Istemci(sure)

    monkeypatch.setattr(llm_modulu, "time", saat)
    monkeypatch.setattr(llm_modulu, "build_llm", _build)
    monkeypatch.setattr(llm_modulu, "llm_izni_kontrol", lambda: None)
    monkeypatch.setattr(llm_modulu, "gunluk_tavan_kontrol", lambda: None)
    monkeypatch.setattr(llm_modulu, "record_llm_usage", lambda **k: None)
    baslangic = saat.t
    belirtec = llm_modulu.istek_suresi_baslat(son_tarih) if son_tarih else None
    try:
        with pytest.raises(TimeoutError):
            llm_modulu.invoke_with_model_fallback("x", preferred_model="gemini-a", fallback_models=["gemini-a", "gemini-b", "gemini-c"],
                                                  son_tarih_siki=siki)
    finally:
        if belirtec is not None:
            llm_modulu.istek_suresi_bitir(belirtec)
    return saat.t - baslangic, cagrilar


def test_son_tarih_varken_toplam_bekleme_son_tarihi_asmaz(monkeypatch):
    toplam, cagrilar = _zaman_asimi_senaryosu(monkeypatch, _SahteSaat(), son_tarih=53.0)
    assert toplam <= 55.0, f"toplam bekleme {toplam} sn, çağrılar {cagrilar}"
    assert len(cagrilar) == 1  # kalan süre API alt sınırının (10 sn) altında: yeni model denenmez


def test_siki_olmayan_cagri_eski_davranisi_korur(monkeypatch):
    """Sohbet yolu değişmez: `son_tarih_siki` kapalıyken kısa kalan sürede yedek model 10 sn alt sınırıyla denenir."""
    toplam, cagrilar = _zaman_asimi_senaryosu(monkeypatch, _SahteSaat(), son_tarih=53.0, siki=False)
    assert len(cagrilar) >= 2 and toplam > 55.0


def test_plan_cagrilari_siki_son_tarih_ister():
    kw = _plan_kwargs()
    assert kw["son_tarih_siki"] is True


def test_plan_uc_noktasi_istek_son_tarihini_kurar(client):
    login_with_profile(client, telefon="05322220092", kullanici_adi="plansuresiuser", ad="Deniz")
    gorulen = {}

    def _sahte(*a, **k):
        gorulen["kalan"] = llm_modulu.kalan_sure()
        raise RuntimeError("Plan format validation failed")

    with patch("src.routers.tools.hafizadakini_getir", return_value=[]), \
            patch("src.routers.tools.haftalik_plan_olustur", side_effect=_sahte):
        res = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})
    assert res.status_code == 503
    assert gorulen["kalan"] is not None and gorulen["kalan"] <= tools_modulu.PLAN_ISTEK_SURESI_SN
    assert tools_modulu.PLAN_ISTEK_SURESI_SN == 100 and tools_modulu.MODEL_CALL_TIMEOUT_SECONDS == 55  # yalnız plan uzar


def test_plan_ekraninda_bir_dakika_mesaji_var():
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "frontend" / "modules" / "weekly-plan-manager.js").read_text(encoding="utf-8")
    assert "Planın hazırlanıyor, 1 dakikayı bulabilir" in js and "15-30 saniye" not in js
