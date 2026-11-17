"""Görev 50b: sohbet ayrıştırıcısı (src/sohbet_ayristirici.py) — şema, fail-closed hata sınıfları, zero-PHI log,
kapsamlı telemetri bağlamı (`llm_baglami`). Gerçek fonksiyon sınanır (conftest'in nötr sahtesi atlanır)."""
from __future__ import annotations

import asyncio
import time

import pytest
from pydantic import ValidationError

import src.llm as llm
from src import sohbet_ayristirici as sa
from src.config import settings
from src.llm import gemini_semasi
from src.llm_telemetry import get_llm_context, llm_baglami, set_llm_context
from src.privacy.consent import RizaGerekli
from tests.sahte_ayristirici import GERCEK_AYRISTIR

MESAJ = "Annemin sorusu: nutella yiyebilir mi, fındık alerjisi var"


def _ayristir(metin=MESAJ, kaynak="mesaj"):
    return asyncio.run(GERCEK_AYRISTIR(metin, kaynak))


def _invoke(monkeypatch, davranis):
    cagrilar = []

    def sahte(payload, **kw):
        cagrilar.append({"payload": payload, "feature": get_llm_context().feature, **kw})
        return davranis()

    monkeypatch.setattr(llm, "invoke_with_model_fallback", sahte)
    return cagrilar


def test_basarili_ayristirma_tek_kapi_ucuz_model_semali(monkeypatch):
    beklenen = sa.Ayristirma(niyet="uygunluk_sorusu", besinler=[sa.Oge(ad="nutella")])
    cagrilar = _invoke(monkeypatch, lambda: beklenen)
    assert _ayristir() == beklenen
    assert len(cagrilar) == 1
    c = cagrilar[0]
    assert c["response_schema"] is sa.Ayristirma and c["preferred_model"] == settings.fast_model_name
    assert c["temperature"] == 0.0 and MESAJ in c["payload"]
    # Görev 76a B.3 (Antigravity): ayrıştırıcı gerçek yedek zincirini alır, pahalı eval modeline çıkmaz.
    assert c["fallback_models"] == settings.fast_model_fallback_list and settings.GEMINI_EVAL_MODEL not in c["fallback_models"]


def test_cagri_kapsamli_son_tarih_tasir_ve_disari_sizmaz(monkeypatch):
    goruldu = []

    def sahte(payload, **kw):
        goruldu.append(llm.kalan_sure())
        return sa.Ayristirma(niyet="sohbet")

    monkeypatch.setattr(llm, "invoke_with_model_fallback", sahte)
    assert llm.kalan_sure() is None
    _ayristir()
    assert goruldu[0] is not None and 0 < goruldu[0] <= settings.SOHBET_AYRISTIRMA_SURE_SN
    assert llm.kalan_sure() is None


@pytest.mark.parametrize("hata", [RuntimeError("sağlayıcı"), llm.StructuredOutputError("şema"), ValueError("x")])
def test_saglayici_ve_sema_hatasi_none_doner(monkeypatch, hata):
    def firlat():
        raise hata

    _invoke(monkeypatch, firlat)
    assert _ayristir() is None


def test_semaya_uymayan_donus_none(monkeypatch):
    _invoke(monkeypatch, lambda: "Nutella yiyebilirsin")
    assert _ayristir() is None


def test_zaman_asimi_none(monkeypatch):
    monkeypatch.setattr(settings, "SOHBET_AYRISTIRMA_SURE_SN", 0.05)
    _invoke(monkeypatch, lambda: time.sleep(0.5) or sa.Ayristirma(niyet="sohbet"))
    bas = time.monotonic()
    assert _ayristir() is None
    assert time.monotonic() - bas < 0.45


def test_istek_son_tarihi_dolmussa_cagri_yapilmaz(monkeypatch):
    cagrilar = _invoke(monkeypatch, lambda: sa.Ayristirma(niyet="sohbet"))
    monkeypatch.setattr("src.llm.kalan_sure", lambda: 0.0)
    assert _ayristir() is None and cagrilar == []


def test_riza_hatasi_yutulmaz(monkeypatch):
    def firlat():
        raise RizaGerekli("yurtdisi")

    _invoke(monkeypatch, firlat)
    with pytest.raises(RizaGerekli):
        _ayristir()


@pytest.mark.parametrize("veri", [
    {"niyet": "karar_ver", "besinler": []},
    {"niyet": "sohbet", "besinler": [{"ad": "x" * 81}]},
    {"niyet": "sohbet", "besinler": [{"ad": "elma", "sunum": "harika"}]},
    {"niyet": "sohbet", "besinler": [{"ad": "elma", "niteleyiciler": ["a"] * 6}]},
    {"niyet": "sohbet", "besinler": [{"ad": f"b{i}"} for i in range(31)]},
    {"niyet": "sohbet", "besinler": [{"ad": ""}]},
])
def test_sema_siniri_disi_reddedilir(veri):
    with pytest.raises(ValidationError):
        sa.Ayristirma.model_validate(veri)


def test_gemini_semasina_cevrilebilir():
    sema = gemini_semasi(sa.Ayristirma)
    # Görev 67: hedef çıkarımı alanları (kisiler/konusan/grup) — üye listesi enum'u YOK (profil modele gitmez).
    assert set(sema["properties"]) == {"niyet", "besinler", "kisiler", "konusan", "grup"}
    assert "uygunluk_sorusu" in sema["properties"]["niyet"]["enum"]
    assert set(sema["properties"]["konusan"]["enum"]) == {"dahil", "haric", "belirsiz"}
    assert "buyukanne" in sema["properties"]["kisiler"]["items"]["properties"]["yakinlik"]["enum"]


def test_log_zero_phi_metin_ve_besin_adi_yazilmaz(monkeypatch, caplog):
    _invoke(monkeypatch, lambda: sa.Ayristirma(niyet="uygunluk_sorusu", besinler=[sa.Oge(ad="nutella", niteleyiciler=["fındıklı"])]))
    with caplog.at_level("DEBUG"):
        _ayristir()
    metin = caplog.text.casefold()
    assert "event=sohbet_ayristirma" in metin and "oge_sayisi=1" in metin
    for yasak in ("nutella", "fındık", "findik", "annem", "alerji"):
        assert yasak not in metin


def test_telemetri_ayristirma_kendi_ozelligiyle_kaydedilir_ana_baglam_degismez(monkeypatch):
    set_llm_context(feature="curebot_v2", conversation_id="k1")
    cagrilar = _invoke(monkeypatch, lambda: sa.Ayristirma(niyet="sohbet"))
    _ayristir()
    assert cagrilar[0]["feature"] == "sohbet_ayristirma"
    assert get_llm_context().feature == "curebot_v2" and get_llm_context().conversation_id == "k1"


def test_llm_baglami_istisnada_da_geri_yukler():
    set_llm_context(feature="chat", conversation_id="k2")
    with pytest.raises(RuntimeError):
        with llm_baglami(feature="yan_cagri"):
            assert get_llm_context().feature == "yan_cagri" and get_llm_context().conversation_id == "k2"
            raise RuntimeError
    assert get_llm_context().feature == "chat"


def test_telemetri_kaydi_ayristirma_ozelligini_tasir(monkeypatch):
    """Kayıt anındaki bağlam: record_llm_usage ayrıştırma çağrısını `sohbet_ayristirma` olarak yazar."""
    from src import llm_telemetry

    kayitlar = []
    monkeypatch.setattr("src.database.llm_usage_kaydet", lambda satir: kayitlar.append(satir), raising=False)
    set_llm_context(feature="chat")

    def kaydeden():
        llm_telemetry.record_llm_usage(model="sahte", input_tokens=3, output_tokens=2)
        return sa.Ayristirma(niyet="sohbet")

    _invoke(monkeypatch, kaydeden)
    _ayristir()
    llm_telemetry.record_llm_usage(model="sahte", input_tokens=1, output_tokens=1)
    assert [k["feature"] for k in kayitlar] == ["sohbet_ayristirma", "chat"]
    assert all(MESAJ not in str(k) for k in kayitlar)
