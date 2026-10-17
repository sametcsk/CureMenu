"""Genel günlük LLM harcama tavanı (Görev 28-2): GUNLUK_LLM_TAVAN_USD, APP_TZ günü, fiyatsız çağrı, v1/v2 nazik metin."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import pytest
from test_curebot_v2_araclar import _ACIK, _tb
from v2_sahte import calistir, sahte_llm  # noqa: F401  (fixture)

from src import llm, saat
from src.chat_guvenlik import hata_cevabi
from src.config import settings
from src.database import llm_usage_kaydet
from src.llm_telemetry import LLMGunlukTavanAsildi, gunluk_tavan_kontrol
from src.messages import LLM_GUNLUK_TAVAN_ASILDI, NOTR_HATA_CEVABI

pytestmark = pytest.mark.usefixtures("sabit_saat")  # 14 Ekim 2026 09:00 UTC = 12:00 İstanbul


@pytest.fixture(autouse=True)
def _kapat():
    yield
    while _ACIK:
        _ACIK.pop().close()


@pytest.fixture()
def tavan(monkeypatch):
    monkeypatch.setattr(settings, "GUNLUK_LLM_TAVAN_USD", 2.0)


def _satir(maliyet, ts=None):
    llm_usage_kaydet({"ts": (ts or saat.simdi()).isoformat(), "model": "m", "feature": "curebot", "estimated_cost": maliyet,
                      "currency": "USD", "success": 1})


def test_tavan_kapaliyken_kontrol_gecer(test_db_path):
    _satir(99.0)
    gunluk_tavan_kontrol()  # GUNLUK_LLM_TAVAN_USD = 0 → tavan yok


def test_tavan_altinda_gecer(test_db_path, tavan):
    _satir(0.6)
    _satir(0.9)
    gunluk_tavan_kontrol()


def test_tavan_ustunde_ve_esitte_asildi(test_db_path, tavan):
    _satir(1.5)
    _satir(0.5)  # toplam tam 2.0 → aşıldı (>=)
    with pytest.raises(LLMGunlukTavanAsildi):
        gunluk_tavan_kontrol()


def test_gun_donumu_dunun_harcamasi_bugune_sayilmaz(test_db_path, tavan, sabit_saat):
    dun_gece = saat.simdi().replace(hour=23, minute=30) - timedelta(days=1)
    _satir(5.0, ts=dun_gece)
    gunluk_tavan_kontrol()  # dün harcanan bugünü kapatmaz
    _satir(2.5)
    with pytest.raises(LLMGunlukTavanAsildi):
        gunluk_tavan_kontrol()
    # İstanbul gece yarısı geçti (UTC 21:00 = 00:00 TRT): yeni gün, sayaç sıfır
    sabit_saat.ayarla(datetime(2026, 10, 14, 21, 5, tzinfo=timezone.utc))
    gunluk_tavan_kontrol()


def test_fiyatsiz_model_temkinli_asildi_sayilir_ve_uyari_loglar(test_db_path, tavan, caplog):
    _satir(None)  # fiyatı bilinmeyen model → toplam bilinemez
    with caplog.at_level(logging.WARNING), pytest.raises(LLMGunlukTavanAsildi):
        gunluk_tavan_kontrol()
    assert any("fiyatsiz" in r.getMessage() for r in caplog.records)


def test_model_kapisi_tavan_asilinca_istemci_kurmaz(test_db_path, tavan, sahte_llm):
    _satir(3.0)
    with pytest.raises(LLMGunlukTavanAsildi):
        llm.invoke_with_model_fallback([("human", "merhaba")])
    assert sahte_llm.build_sayisi == 0  # LLM çağrılmadı, istemci bile kurulmadı


def test_model_kapisi_tavan_altinda_calisir(test_db_path, tavan, sahte_llm):
    _satir(0.1)
    sahte_llm.kuyruk = ["merhaba"]
    llm.invoke_with_model_fallback([("human", "merhaba")])
    assert sahte_llm.build_sayisi == 1


def test_v1_hata_cevabi_tavanda_sabit_metin_ogun_sablonu_dahil(test_db_path, tavan):
    _satir(3.0)
    sablon = lambda: "ÖĞÜN ŞABLONU"  # noqa: E731
    assert hata_cevabi(None, None, sablon) == LLM_GUNLUK_TAVAN_ASILDI
    assert "112" in LLM_GUNLUK_TAVAN_ASILDI


def test_v1_hata_cevabi_tavan_yokken_eski_davranis(test_db_path, tavan):
    assert hata_cevabi(None, None, lambda: "x").startswith(NOTR_HATA_CEVABI)


def test_v2_ajan_tavanda_llm_cagirmadan_sabit_metin(client, test_db_path, tavan, sahte_llm):
    tb = _tb(client, "5558880999", "Tavan Bir")
    _satir(3.0)
    s = calistir(tb, "bugün ne yesem")
    assert s.reply == LLM_GUNLUK_TAVAN_ASILDI
    assert sahte_llm.build_sayisi == 0


def test_tavan_cevabinda_kota_hakki_iade_edilir(client, test_db_path, tavan, monkeypatch):
    """Tavan cevabı 200 döner (ara katman yalnız 5xx'te iade eder): hak, cevabı kuran yerde geri verilir."""
    import src.quota_gate as qg
    from src.db.billing import kota_durumu_db
    from src.db.profiles import account_id_cozumle
    from test_api import login_with_profile

    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    monkeypatch.setattr(settings, "QUOTA_BYPASS", False)
    tuketim = []
    gercek = qg.kota_tuket_db
    monkeypatch.setattr(qg, "kota_tuket_db", lambda *a, **k: tuketim.append(1) or gercek(*a, **k))
    tel = "5559990101"
    login_with_profile(client, tel, "Tavan Iki")
    _satir(3.0)
    r = client.post("/api/chat/v2", json={"mesaj": "bugün ne yesem", "kimin_icin": "kendim"})
    assert r.status_code == 200 and r.json()["reply"] == LLM_GUNLUK_TAVAN_ASILDI
    assert tuketim == [1]  # hak gerçekten tüketildi...
    assert kota_durumu_db(account_id_cozumle(tel))["sayaclar"]["chat"] == 0  # ...ve iade edildi
