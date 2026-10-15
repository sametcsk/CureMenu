"""POST /api/chat/v2 (Görev 25d-2): bayrak kapalıyken 404; ön kapılar v1 ile ortak; ajan henüz yok (501)."""
from __future__ import annotations

import pytest
from test_api import login_with_profile

from src.config import settings

GOVDE = {"mesaj": "merhaba", "kimin_icin": "kendim"}


def test_bayrak_varsayilan_kapali():
    assert settings.CUREBOT_V2 is False and settings.CUREBOT_V2_MAX_ARAC_ADIMI == 4


def test_bayrak_kapaliyken_404_oturumlu_ve_oturumsuz(client):
    assert client.post("/api/chat/v2", json=GOVDE).status_code == 404  # oturumsuz bile: uç yokmuş gibi
    login_with_profile(client, "5557770001", "Vee Ucuk")
    assert client.post("/api/chat/v2", json=GOVDE).status_code == 404


def test_bayrak_aciksa_kapilardan_gecince_501(client, monkeypatch):
    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    login_with_profile(client, "5557770002", "Vee Ucuk Iki")
    r = client.post("/api/chat/v2", json=GOVDE)
    assert r.status_code == 501 and "henüz etkin değil" in r.json()["detail"]


@pytest.mark.rizasiz
def test_riza_yoksa_v1_ile_ayni_kapi(client, monkeypatch):
    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    tel = "5557770003"  # profil kaydı da rıza ister; yalnız kayıt + giriş
    assert client.post("/api/register", json={"telefon": tel, "kullanici_adi": "Vee Ucuk Uc", "sifre": "123456"}).status_code in (200, 409)
    assert client.post("/api/login", json={"telefon": tel, "sifre": "123456"}).status_code == 200
    v1 = client.post("/api/chat", json=GOVDE)
    v2 = client.post("/api/chat/v2", json=GOVDE)
    assert v1.status_code == v2.status_code and v2.status_code not in (200, 404, 501)


def test_ayni_hiz_siniri_12_dakika(client, monkeypatch):
    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    login_with_profile(client, "5557770004", "Vee Ucuk Dort")
    kodlar = [client.post("/api/chat/v2", json=GOVDE).status_code for _ in range(13)]
    assert kodlar[:12] == [501] * 12 and kodlar[12] == 429


def test_v1_bayraktan_etkilenmez(client, monkeypatch):
    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    login_with_profile(client, "5557770005", "Vee Ucuk Bes")
    assert client.post("/api/chat/v2", json=GOVDE).status_code == 501
    assert client.post("/api/chat", json=GOVDE).status_code != 404  # v1 ucu yerinde
