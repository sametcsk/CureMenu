"""Görev 76a (Antigravity): EVREN dev sağlayıcısı kilidi, OpenAI-uyumlu yapısal/araç istemcisi ve ayrıştırıcı yedek modeli."""
from __future__ import annotations

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

import src.llm as llm
from src import sohbet_ayristirici as sa
from src.config import Settings, settings
from src.llm import gemini_semasi
from tests.sahte_ayristirici import GERCEK_AYRISTIR


def test_gercek_kullanici_ortaminda_evren_baslangicta_ve_cagrida_reddedilir(monkeypatch):
    with pytest.raises(ValueError, match="EVREN"):
        s = Settings(
            APP_ENV="staging",
            LLM_PROVIDER="evren",
            EVREN_API_KEY="k",
            JWT_SECRET_KEY="x" * 32,
            ALLOWED_HOSTS="example.com",
            CORS_ORIGINS="https://example.com",
            CUREMENU_COOKIE_SECURE=True,
            DEBUG=False,
            CUREMENU_DB_PATH="/tmp/x.db",
            LEGAL_CONTROLLER_NAME="A",
            LEGAL_CONTROLLER_ADDRESS="B",
            LEGAL_CONTACT_EMAIL="a@b.com",
            DESTEK_ILETISIM="a@b.com",
            HOSTING_PROVIDER="H",
            HOSTING_COUNTRY="TR",
            AI_TRANSFER_REGION="AB",
            AI_TRANSFER_BASIS="r",
        )
        s.validate_startup_security()

    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "evren")
    monkeypatch.setattr(settings, "EVREN_API_KEY", "sentetik-anahtar")
    with pytest.raises(RuntimeError, match="EVREN"):
        llm.invoke_with_model_fallback("merhaba")


def test_evren_otomotik_modu_testte_kapali_yerel_anahtarla_acik(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(settings, "EVREN_API_KEY", "")
    assert settings.evren_aktif is False
    assert settings.text_model_name == settings.GEMINI_TEXT_MODEL

    monkeypatch.setattr(settings, "EVREN_API_KEY", "sentetik-evren-anahtar")
    assert settings.evren_aktif is True
    assert settings.text_model_name == settings.EVREN_TEXT_MODEL
    assert settings.fast_model_name == settings.EVREN_FAST_MODEL
    assert "gemma-4-31b" in settings.model_fallback_list
    assert "qwen3.8-flash-next" in settings.model_fallback_list

    monkeypatch.setattr(settings, "APP_ENV", "staging")
    assert settings.evren_aktif is False


@pytest.mark.llm_istemci_yapilandirmasi
def test_evren_yapisal_cikti_strict_sema_ve_ayristirma(monkeypatch):
    import httpx

    yakalanan = {}

    class _SahteResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": json.dumps({
                    "niyet": "uygunluk_sorusu",
                    "besinler": [{"ad": "menemen", "niteleyiciler": [], "sunum": "notr"}],
                    "kisiler": [],
                    "konusan": "dahil",
                    "grup": "yok",
                })}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
            }

    def sahte_post(_self, url, headers=None, json=None):
        yakalanan["url"], yakalanan["headers"], yakalanan["json"] = url, headers, json
        return _SahteResp()

    monkeypatch.setattr(httpx.Client, "post", sahte_post)
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "evren")
    monkeypatch.setattr(settings, "EVREN_API_KEY", "sentetik-evren-anahtar")

    sonuc = llm.invoke_with_model_fallback(
        "Lezzetli menemen yiyebilir miyim?",
        preferred_model="gemma-4-31b",
        fallback_models=["gemma-4-31b", "qwen3.8-flash-next"],
        temperature=0.0,
        response_schema=sa.Ayristirma,
    )
    assert isinstance(sonuc, sa.Ayristirma)
    assert sonuc.niyet == "uygunluk_sorusu" and sonuc.besinler[0].ad == "menemen"
    rf = yakalanan["json"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False
    assert yakalanan["url"] == f"{settings.EVREN_BASE_URL.rstrip('/')}/chat/completions"
    assert yakalanan["json"]["thinking"] is False


def test_ayristirici_gercek_yedek_model_zinciri_ve_gecici_hata_kurtarma(monkeypatch):
    modeller = settings.fast_model_fallback_list
    assert len(modeller) >= 2
    assert settings.GEMINI_EVAL_MODEL not in modeller  # pahalı eval modeline geçilmez

    denenen = []

    def sahte_build(name, temperature=0.0, timeout=None):
        denenen.append(name)

        class _Istemci:
            def with_structured_output(self, schema, method="json_schema", include_raw=True):
                class _Sar:
                    def invoke(self, _p):
                        if name == modeller[0]:
                            raise RuntimeError("429 Too Many Requests")
                        return {
                            "raw": AIMessage(content="", usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}),
                            "parsed": {"niyet": "oneri", "besinler": [], "kisiler": [], "konusan": "dahil", "grup": "yok"},
                            "parsing_error": None,
                        }

                return _Sar()

        return _Istemci()

    monkeypatch.setattr(llm, "build_llm", sahte_build)
    monkeypatch.setattr(llm.time, "sleep", lambda _s: None)
    sonuc = asyncio.run(GERCEK_AYRISTIR("Akşam ne yesem?", "mesaj"))
    assert sonuc is not None and sonuc.niyet == "oneri"
    assert denenen[:2] == modeller[:2]


def test_ayristirici_tum_modeller_duserse_fail_closed_none(monkeypatch):
    monkeypatch.setattr(llm, "invoke_with_model_fallback", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    assert asyncio.run(GERCEK_AYRISTIR("Akşam ne yesem?", "mesaj")) is None
