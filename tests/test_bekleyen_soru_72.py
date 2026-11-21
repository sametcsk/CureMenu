"""Görev 72 K1: netleştirme sorusu sunucuda "bekleyen soru" durumudur.

Netleştirme turu sunduğu seçeneklerin kimliklerini günlük metadata'sına yazar; sonraki turda mesaj o sorunun
seçeneklerinden birine birebir eşitse hedef o seçenek olur ve ASIL mesaj (netleştirme turunun `istek` alanı) işlenir.
Seçenek etiketleri hesabın üye adlarından + sabit Kendim/Tüm aile etiketlerinden türetilir (kelime listesi yok).
Eşleşmeyen cevapta durum düşer; başka konuşmanın bekleyen sorusu etkilemez. Ayrıştırıcı düşünce yine sorulur (karar 1).
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.sohbet_ayristirici import Ayristirma


class _Dur(Exception):
    """Tur, işlenen mesaj ve hedef kaydedildikten sonra kesilir (LLM/hafıza çağrılmaz)."""


ASIL = "tavuk soteyi nasıl yaparım"


def _uyeli_hesap(client, telefon) -> str:
    from tests.test_api import login_with_profile

    login_with_profile(client, telefon, "Bekleyen Soru")
    r = client.post("/api/family/add", json={"ad": "Ece Demir", "yas": 9, "cinsiyet": "kadın", "yakinlik": "çocuk",
                                             "aile_beyan_surumu": "aile-beyan-v1"})
    assert r.status_code == 200, r.text
    return r.json()["uye_id"]


def _yakala(monkeypatch, modul: str) -> list[dict]:
    kayit: list[dict] = []

    def sahte(snapshot, mesaj, ilaclar, mesaj_ayristirma=None):
        kayit.append({"mesaj": mesaj, "hedef": snapshot.target_key})
        raise _Dur

    monkeypatch.setattr(f"{modul}.tur_baslat", sahte)
    return kayit


def _v1(client, mesaj, konusma="konusma-72-a"):
    return client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim", "conversation_id": konusma})


def _secenek_olayi(sse: str) -> list[dict]:
    for blok in sse.split("\n\n"):
        if blok.startswith("event: secenekler"):
            return json.loads(blok.split("data: ", 1)[1])["secenekler"]
    return []


def test_v1_secenek_cevabi_asil_soruyu_secilen_kisiyle_isler(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5557272201")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    monkeypatch.setattr("src.routers.chat.langgraph_app", MagicMock())
    kayit = _yakala(monkeypatch, "src.routers.chat")

    soru = _v1(client, ASIL)
    assert soru.status_code == 200 and "Bu soru kimin için?" in soru.text
    secenekler = _secenek_olayi(soru.text)
    assert {s["etiket"] for s in secenekler} >= {"Ece Demir", "Kendim", "Tüm aile"}  # hızlı yanıt düğmeleri

    with pytest.raises(_Dur):
        _v1(client, "Ece Demir")
    assert kayit == [{"mesaj": ASIL, "hedef": uye_id}]


def test_v1_ayristirici_calisirken_de_bekleyen_cevap_asil_mesaji_ayristirir(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5557272202")
    ayr = AsyncMock(side_effect=[None, Ayristirma(niyet="tarif")])
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", ayr)
    kayit = _yakala(monkeypatch, "src.routers.chat")

    assert "Bu soru kimin için?" in _v1(client, ASIL).text
    with pytest.raises(_Dur):
        _v1(client, "Ece Demir")
    assert kayit == [{"mesaj": ASIL, "hedef": uye_id}]
    assert ayr.await_args_list[-1].args[0] == ASIL  # ikinci ayrıştırma asıl mesaj üzerinde


def test_v1_secenek_disi_cevap_yeniden_sorar_ve_eski_soru_duser(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5557272203")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    kayit = _yakala(monkeypatch, "src.routers.chat")

    assert "Bu soru kimin için?" in _v1(client, ASIL).text
    assert "Bu soru kimin için?" in _v1(client, "bilmiyorum").text  # eşleşmedi → yeniden soru
    with pytest.raises(_Dur):
        _v1(client, "Ece Demir")
    assert kayit == [{"mesaj": "bilmiyorum", "hedef": uye_id}]  # asıl soru korunmaz; son bekleyen işlenir


def test_v1_baska_konusmanin_bekleyen_sorusu_etkilemez(client, monkeypatch):
    uye_id = _uyeli_hesap(client, "5557272204")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    kayit = _yakala(monkeypatch, "src.routers.chat")

    assert "Bu soru kimin için?" in _v1(client, ASIL, "konusma-72-a").text
    # Görev 84 A1-3(b): bekleyen soru yok (başka konuşmanın) → çıplak ad artık LLM'siz hedef onayıdır, normal tur değil.
    # Değişmez aynı: konuşma-a'nın asıl sorusu (ASIL) konuşma-b'de İŞLENMEZ.
    r = _v1(client, "Ece Demir", "konusma-72-b")
    assert "Ece Demir için devam ediyorum" in r.text and ASIL not in r.text
    assert kayit == []


def _v2(client, mesaj, konusma="konusma-72-v2"):
    return client.post("/api/chat/v2", json={"mesaj": mesaj, "kimin_icin": "kendim", "conversation_id": konusma})


def test_v2_secenek_cevabi_asil_soruyu_isler(client, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    uye_id = _uyeli_hesap(client, "5557272205")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    kayit = _yakala(monkeypatch, "src.routers.chat_v2")

    g = _v2(client, ASIL).json()
    assert g["mod"] == "netlestirme"
    assert {s["etiket"] for s in g["secenekler"]} >= {"Ece Demir", "Kendim", "Tüm aile"}
    with pytest.raises(_Dur):
        _v2(client, "Ece Demir")
    assert kayit == [{"mesaj": ASIL, "hedef": uye_id}]


def test_arayuz_secenek_olayini_dugme_olarak_textcontent_ile_cizer():
    from pathlib import Path

    kaynak = Path("frontend/modules/chat-widget.js").read_text(encoding="utf-8")
    assert 'eventName === "secenekler"' in kaynak and "showChoiceButtons(payload)" in kaynak
    govde = kaynak.split("showChoiceButtons(data) {", 1)[1].split("\n    },", 1)[0]
    assert "textContent" in govde and "innerHTML" not in govde  # etiket üye adıdır: HTML olarak yorumlanmaz


def test_v2_secenek_disi_cevap_yeniden_sorar(client, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    _uyeli_hesap(client, "5557272206")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    _yakala(monkeypatch, "src.routers.chat_v2")

    assert _v2(client, ASIL).json()["mod"] == "netlestirme"
    assert _v2(client, "bilmiyorum").json()["mod"] == "netlestirme"
