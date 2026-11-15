"""Görev 72 K7a: 401'in iki anlamı ayrılır.

- Yanlış şifre → 403 + `code: sifre_hatali` (oturum geçerli; istemci jeton yenileyip TEKRAR GÖNDERMEZ, hak yakmaz).
- 401 yalnız oturum anlamında: erişim jetonu bitti → istemci yeniler ve aynı isteği bir kez tekrarlar.
- "Gizlilik sayfası 15+ dk açık kaldı" yolu: süresi dolmuş erişim jetonu + geçerli yenileme jetonu → doğru şifreyle silme başarılı.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.config import settings
from src.messages import SIFRE_DOGRULANAMADI
from tests.test_api import login_with_profile

def _onay_metni():
    return "DELETE"  # AccountDeletionRequest.confirmation: Literal["DELETE"]


def _sifre_hatali(res):
    assert res.status_code == 403, res.text[:200]
    assert res.json() == {"code": "sifre_hatali", "detail": SIFRE_DOGRULANAMADI}


def test_yanlis_sifre_hesap_silme_403_sifre_hatali(client):
    login_with_profile(client, "5557272601", "Sifre Test")
    res = client.request("DELETE", "/api/account", json={"sifre": "yanlis1", "confirmation": _onay_metni()})
    _sifre_hatali(res)


def test_yanlis_sifre_iletisim_guncelleme_403(client):
    login_with_profile(client, "5557272602", "Sifre Test")
    _sifre_hatali(client.put("/api/account/contact", json={"sifre": "yanlis1", "kullanici_adi": "Yeni Ad"}))


def test_yanlis_sifre_sifre_degistirme_403(client):
    login_with_profile(client, "5557272603", "Sifre Test")
    _sifre_hatali(client.post("/api/account/password", json={"eski_sifre": "yanlis1", "yeni_sifre": "yenisifre1"}))


def test_oturum_suresi_dolmus_401_yenile_tekrarla_dogru_sifreyle_silme_basarili(client, monkeypatch):
    """Sayfa 15+ dk açık: erişim jetonu bitmiş, yenileme jetonu geçerli. 401 = oturum; yenileme sonrası aynı istek geçer."""
    telefon = "5557272604"
    login_with_profile(client, telefon, "Sifre Test")
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", -1)  # bu girişte üretilen erişim jetonu zaten bitmiş
    assert client.post("/api/login", json={"telefon": telefon, "sifre": "123456"}).status_code == 200
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 15)
    govde = {"sifre": "123456", "confirmation": _onay_metni()}
    ilk = client.request("DELETE", "/api/account", json=govde)
    assert ilk.status_code == 401 and ilk.json().get("code") != "sifre_hatali"  # şifre doğru: 401 yalnız oturum
    assert client.post("/api/refresh").status_code == 200
    assert client.request("DELETE", "/api/account", json=govde).status_code == 200


@pytest.mark.parametrize("dosya", ["frontend/modules/profile-privacy.js"])
def test_gizlilik_sayfasi_401de_yeniler_403te_tekrarlamaz_429_ayri_mesaj(dosya):
    kaynak = Path(dosya).read_text(encoding="utf-8")
    assert kaynak.count("fetch(") == 1  # ham fetch yalnız tek yardımcıda (oturumluIstek)
    yardimci = kaynak.split("async function oturumluIstek(", 1)[1].split("\n    }", 1)[0]
    assert "fetch(" in yardimci and "res.status === 401" in yardimci and "refreshAccessToken" in yardimci
    assert "403" not in yardimci  # yanlış şifrede yenileme/tekrar yok
    assert kaynak.count("await sifreHatasiMi(res)") == 3  # silme, iletişim, şifre değiştirme
    assert kaynak.count("res.status === 429") >= 4  # dışa aktarma + üç şifreli uç: ayrı mesaj
