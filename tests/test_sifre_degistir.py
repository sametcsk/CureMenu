"""Oturumlu şifre değiştirme (Görev 28-3): eski şifre doğrulaması, politika, diğer oturumların yenileme jetonlarının iptali."""
from __future__ import annotations

import pytest
from test_api import login_with_profile

UC = "/api/account/password"
ESKI, YENI = "123456", "yeniSifre789"


def _refresh_cerezi(client) -> str:
    return [c.value for c in client.cookies.jar if c.name == "refresh_token"][-1]


def _giris(client, tel, sifre):
    return client.post("/api/login", json={"telefon": tel, "sifre": sifre})


def test_oturumsuz_401(client):
    assert client.post(UC, json={"eski_sifre": ESKI, "yeni_sifre": YENI}).status_code == 401


def test_degisim_eski_sifreyi_kapatir_yenisini_acar(client):
    tel = "5559992001"
    login_with_profile(client, tel, "Sifre Bir")
    assert client.post(UC, json={"eski_sifre": ESKI, "yeni_sifre": YENI}).json() == {"success": True}
    client.cookies.clear()
    assert _giris(client, tel, ESKI).status_code == 401
    assert _giris(client, tel, YENI).status_code == 200


def test_yanlis_eski_sifre_403_ve_sifre_degismez(client):
    tel = "5559992002"
    login_with_profile(client, tel, "Sifre Iki")
    yanlis = client.post(UC, json={"eski_sifre": "yanlisSifre", "yeni_sifre": YENI})
    assert yanlis.status_code == 403 and yanlis.json()["code"] == "sifre_hatali"  # Görev 72 K7a: 401 yalnız oturum
    client.cookies.clear()
    assert _giris(client, tel, ESKI).status_code == 200


@pytest.mark.parametrize("govde", [
    {"eski_sifre": ESKI, "yeni_sifre": "kisa"},          # politika: en az 6 karakter
    {"eski_sifre": ESKI, "yeni_sifre": ESKI},            # eskisiyle aynı olamaz
    {"eski_sifre": "", "yeni_sifre": YENI},
    {"eski_sifre": ESKI, "yeni_sifre": "x" * 300},
])
def test_gecersiz_govde_422(client, govde):
    login_with_profile(client, "5559992003", "Sifre Uc")
    assert client.post(UC, json=govde).status_code == 422


def test_diger_oturumun_yenileme_jetonu_iptal_bu_cihazin_oturumu_devam_eder(client):
    tel = "5559992004"
    login_with_profile(client, tel, "Sifre Dort")
    diger_cihaz_refresh = _refresh_cerezi(client)  # şifre değişmeden önce başka bir cihazda açılmış oturum
    assert client.post(UC, json={"eski_sifre": ESKI, "yeni_sifre": YENI}).status_code == 200
    assert client.post("/api/refresh").status_code == 200  # bu cihaz: yeni jeton, yenileme çalışır
    client.cookies.clear()
    client.cookies.set("refresh_token", diger_cihaz_refresh, path="/api")
    assert client.post("/api/refresh").status_code == 401  # diğer cihaz: iptal


def test_degisimden_sonra_bu_cihazda_erisim_jetonu_gecerli(client):
    login_with_profile(client, "5559992005", "Sifre Bes")
    client.post(UC, json={"eski_sifre": ESKI, "yeni_sifre": YENI})
    assert client.get("/api/account/export").status_code == 200


def test_kayit_ve_giris_jetonlari_yenilenebilir(client):
    tel = "5559992006"
    login_with_profile(client, tel, "Sifre Alti")
    assert client.post("/api/refresh").status_code == 200  # giriş/kayıt jetonu `pv` taşır
    client.cookies.clear()
    assert _giris(client, tel, ESKI).status_code == 200
    assert client.post("/api/refresh").status_code == 200


def test_pvsiz_eski_jeton_yenilenemez(client):
    """Bu sürümden önce verilmiş (pv taşımayan) yenileme jetonu şifre sürümünü kanıtlayamaz: reddedilir."""
    from src.auth import create_tokens

    tel = "5559992007"
    login_with_profile(client, tel, "Sifre Yedi")
    _, eski_tip_refresh = create_tokens(tel)  # sifre_hash verilmedi -> pv yok
    client.cookies.clear()
    client.cookies.set("refresh_token", eski_tip_refresh, path="/api")
    assert client.post("/api/refresh").status_code == 401


def test_sifre_yanitta_ve_logda_gorunmez(client, caplog):
    login_with_profile(client, "5559992008", "Sifre Sekiz")
    with caplog.at_level("DEBUG"):
        r = client.post(UC, json={"eski_sifre": ESKI, "yeni_sifre": YENI})
    assert YENI not in r.text and ESKI not in r.text
    assert YENI not in caplog.text and "yeniSifre" not in caplog.text
