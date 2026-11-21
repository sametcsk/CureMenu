"""Görev 84 A1-3: "29 sn döngüsü" — netleştirme kaydı senkron, çıplak kişi adı LLM'siz onay, çıkış denetimine süre rezervi.

(a) Netleştirme turu arka plan görevine bırakılınca tıklama anında DB'de yoktu → seçenek cevabı bekleyen soruyu bulamıyordu.
(b) Çıplak kişi adı ("Ece Demir") hızlı yola girmiyor, ayrıştırıcıya + grafiğe düşüyordu.
(c) Üretim tüm son tarihi tüketince çıkış denetimine süre kalmıyordu.
Test verisi uydurmadır; gerçek sağlık verisi yok.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import src.llm as llm
from src.config import settings
from src.sohbet_ayristirici import Ayristirma

ASIL = "tavuk soteyi nasıl yaparım"


class _Dur(Exception):
    """Tur işlenen mesaj ve hedef kaydedildikten sonra kesilir."""


def _uyeli_hesap(client, telefon) -> str:
    from tests.test_api import login_with_profile

    login_with_profile(client, telefon, "Dongu Test")
    r = client.post("/api/family/add", json={"ad": "Ece Demir", "yas": 9, "cinsiyet": "kadın", "yakinlik": "çocuk",
                                             "aile_beyan_surumu": "aile-beyan-v1"})
    assert r.status_code == 200, r.text
    return r.json()["uye_id"]


def _yakala(monkeypatch) -> list[dict]:
    kayit: list[dict] = []

    def sahte(snapshot, mesaj, ilaclar, mesaj_ayristirma=None):
        kayit.append({"mesaj": mesaj, "hedef": snapshot.target_key})
        raise _Dur

    monkeypatch.setattr("src.routers.chat.tur_baslat", sahte)
    return kayit


def _sohbet(client, mesaj):
    return client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim", "conversation_id": "konusma-a13"})


def _arka_plan_dusur():
    """Arka plan görevleri HİÇ çalışmaz: kayıt yalnız senkron yazıldıysa DB'de olur (yarış deterministik kurulur)."""
    return patch("starlette.background.BackgroundTasks.add_task", lambda self, *a, **k: None)


# --- (a) netleştirme kaydı senkron --------------------------------------------------------------

def test_a_netlestirme_kaydi_tiklama_aninda_db_de(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5558413001")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    kayit = _yakala(monkeypatch)
    with _arka_plan_dusur():
        assert "Bu soru kimin için?" in _sohbet(client, ASIL).text
        with pytest.raises(_Dur):  # bekleyen soru bulundu → asıl mesaj seçilen kişiyle işlenir
            _sohbet(client, "Ece Demir")
    assert kayit == [{"mesaj": ASIL, "hedef": uye_id}]


# --- (b) çıplak kişi adı: LLM'siz onay ----------------------------------------------------------

def test_b_ciplak_kisi_adi_llm_cagirmadan_onaylanir(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5558413002")
    ayr = AsyncMock(side_effect=AssertionError("çıplak ad ayrıştırıcıyı (LLM) çağırmamalı"))
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", ayr)
    monkeypatch.setattr("src.routers.chat.langgraph_app", MagicMock())
    kayit = _yakala(monkeypatch)
    with _arka_plan_dusur():
        r = _sohbet(client, "Ece Demir")
    assert r.status_code == 200 and "Ece Demir" in r.text and "event: done" in r.text
    assert "Bu soru kimin için?" not in r.text
    assert ayr.await_count == 0 and kayit == []  # ne ayrıştırıcı ne de tur/grafik


def test_b_onaydan_sonraki_mesaj_ayni_kisiyle_surer(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5558413003")
    ayr = AsyncMock(side_effect=[Ayristirma(niyet="tarif")])  # yalnız ikinci mesaj ayrıştırılır
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", ayr)
    kayit = _yakala(monkeypatch)
    with _arka_plan_dusur():
        _sohbet(client, "Ece Demir")
        with pytest.raises(_Dur):
            _sohbet(client, ASIL)
    assert kayit == [{"mesaj": ASIL, "hedef": uye_id}]


def test_b_ciplak_ad_olmayan_mesaj_normal_yolda_kalir(client, monkeypatch):
    _uyeli_hesap(client, "5558413004")
    ayr = AsyncMock(return_value=None)
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", ayr)
    _yakala(monkeypatch)
    r = _sohbet(client, "Ece Demir tavuk yiyebilir mi")
    assert ayr.await_count == 1 and "Ece Demir için devam" not in r.text


def test_izolasyon_senkron_kayit_bekleyen_soruyu_konusmalar_arasi_tasimaz(client, monkeypatch):
    """Senkron kayıt bir konuşmanın bekleyen sorusunu başka konuşmaya TAŞIMAZ (test_bekleyen_soru_72 izolasyon değişmezi)."""
    uye_id = _uyeli_hesap(client, "5558413006")
    ikinci = "mercimek çorbası nasıl yapılır"
    ayr = AsyncMock(side_effect=[None, Ayristirma(niyet="tarif"), Ayristirma(niyet="tarif")])
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", ayr)
    kayit = _yakala(monkeypatch)

    def _k(mesaj, konusma):
        return client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim", "conversation_id": konusma})

    with _arka_plan_dusur():  # yalnız SENKRON yazılan kayıtlar DB'de
        assert "Bu soru kimin için?" in _k(ASIL, "izolasyon-a").text  # a: bekleyen soru
        b = _k("Ece Demir", "izolasyon-b")  # b: bekleyen soru YOK → yalnız onay
        assert "Ece Demir için devam ediyorum" in b.text and ASIL not in b.text
        assert kayit == []  # a'nın asıl sorusu b'de işlenmedi
        with pytest.raises(_Dur):  # b kendi sürekliliğiyle (kendi senkron kaydı) sürer; a'nın sorusu karışmaz
            _k(ikinci, "izolasyon-b")
        assert kayit == [{"mesaj": ikinci, "hedef": uye_id}]
        with pytest.raises(_Dur):  # a'nın bekleyen sorusu b'nin yazılarından sonra da bozulmadı
            _k("Ece Demir", "izolasyon-a")
    assert kayit[-1] == {"mesaj": ASIL, "hedef": uye_id}


# --- (c) çıkış denetimi için süre rezervi -------------------------------------------------------

def test_c_uretim_suresi_rezervi_dusurur(monkeypatch):
    from src.chat_guvenlik import uretim_suresi

    monkeypatch.setattr(settings, "CHAT_CIKIS_REZERV_SN", 6.0)
    monkeypatch.setattr(llm, "kalan_sure", lambda: 30.0)
    assert uretim_suresi() == 24.0
    monkeypatch.setattr(llm, "kalan_sure", lambda: 4.0)
    assert uretim_suresi() == 0.0  # rezerv kalandan büyük: üretime süre yok → fail-closed
    monkeypatch.setattr(llm, "kalan_sure", lambda: None)
    assert uretim_suresi() == settings.CHAT_TOPLAM_SURE_SN - 6.0


def test_c_grafik_zaman_asiminda_cikis_denetimi_icin_sure_kalir(client, monkeypatch):
    from tests.test_api import login_with_profile

    monkeypatch.setattr(settings, "CHAT_TOPLAM_SURE_SN", 6.0)
    monkeypatch.setattr(settings, "CHAT_CIKIS_REZERV_SN", 3.0)
    login_with_profile(client, "5558413005", "Rezerv Test", ad="Ece", yas=35, cinsiyet="kadın", hastaliklar=["hipertansiyon"])

    async def asili_akis(*a, **k):
        import asyncio

        await asyncio.sleep(30)
        yield {}

    gorulen: list[float | None] = []
    gercek = __import__("src.routers.chat", fromlist=["hata_cevabi"]).hata_cevabi

    def izle(*a, **k):
        gorulen.append(llm.kalan_sure())
        return gercek(*a, **k)

    graf = MagicMock()
    graf.astream = asili_akis
    with patch("src.routers.chat.langgraph_app", graf), patch("src.routers.chat.hafizadakini_getir", return_value=[]), \
            patch("src.routers.chat.hata_cevabi", izle):
        r = client.post("/api/chat", json={"mesaj": "Akşam ne yiyebilirim?", "kimin_icin": "kendim"})
    assert r.status_code == 200 and "event: done" in r.text
    assert gorulen and gorulen[-1] is not None and gorulen[-1] >= 2.0, gorulen  # rezerv (3 sn) korunmuş
    llm._ISTEK_SON_TARIHI.set(None)
