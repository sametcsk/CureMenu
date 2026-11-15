"""Görev 72 K7b: silme uçlarının sonuç sözleşmesi.

Başkasının ya da var olmayan kaydın silinmesi 404 döner, hiçbir şeyi yazmaz,
gerçek kayıt yerinde kalır. Sahiplik/varlık bilgisi kaydın kendi verisinden
(profilin `aile_uyeleri` listesi, `dietitian_clients` satırı) türetilir.
"""
from __future__ import annotations

import json

from src.auth import create_tokens
from src.db.dietitians import (
    DURUM_ONAYLI,
    danisan_daveti_olustur,
    danisan_onami_ver,
    diyetisyen_kaydet,
)
from src.db.profiles import account_id_cozumle, profil_kaydet_db
from src.models import AileUyesi, Cinsiyet, KullaniciProfili


def _kayit(client, telefon: str) -> None:
    client.post("/api/register", json={"telefon": telefon, "kullanici_adi": "Test", "sifre": "123456"})
    client.post("/api/login", json={"telefon": telefon, "sifre": "123456"})
    assert client.post("/api/profile/save", json={
        "kullanici_adi": "Test", "ad": "Ana", "yas": 40, "cinsiyet": "kadın",
        "hastaliklar": [], "alerjiler": [], "ilaclar": [],
    }).status_code == 200


def _uye_ekle(client, ad: str) -> str:
    yanit = client.post("/api/family/add", json={"ad": ad, "yas": 10, "cinsiyet": "erkek"})
    assert yanit.status_code == 200
    return yanit.json()["uye_id"]


def _uye_idleri(client) -> list[str]:
    return [u["id"] for u in client.get("/api/profile/me").json()["profil"]["aile_uyeleri"]]


def test_baskasinin_uyesini_silmek_404_ve_uye_yerinde(client):
    _kayit(client, "5557272001")
    uye_id = _uye_ekle(client, "Cocuk")

    _kayit(client, "5557272002")
    yanit = client.delete(f"/api/family/{uye_id}")
    assert yanit.status_code == 404

    client.post("/api/login", json={"telefon": "5557272001", "sifre": "123456"})
    assert uye_id in _uye_idleri(client)


def test_olmayan_uyeyi_silmek_404_ve_profil_yazilmaz(client, monkeypatch):
    _kayit(client, "5557272003")
    kendi = _uye_ekle(client, "Cocuk")

    import src.routers.profile as profil_router

    yazmalar: list[str] = []
    asil = profil_router.profil_kaydet_db
    monkeypatch.setattr(
        profil_router, "profil_kaydet_db", lambda *a, **k: (yazmalar.append("yaz"), asil(*a, **k))[1]
    )
    yanit = client.delete("/api/family/olmayan-uye")
    assert yanit.status_code == 404
    assert yazmalar == []
    assert kendi in _uye_idleri(client)


def test_kendi_uyesini_silmek_200(client):
    _kayit(client, "5557272004")
    uye_id = _uye_ekle(client, "Cocuk")
    yanit = client.delete(f"/api/family/{uye_id}")
    assert yanit.status_code == 200
    assert uye_id not in _uye_idleri(client)


def _diyetisyen(telefon: str) -> tuple[str, str]:
    profil = KullaniciProfili()
    profil.ana_kullanici = AileUyesi(ad="Dyt", yas=35, cinsiyet=Cinsiyet.KADIN)
    profil_kaydet_db(telefon, "Dyt", profil)
    account_id = account_id_cozumle(telefon)
    dietitian_id = f"dyt_{telefon[-6:]}"
    diyetisyen_kaydet(
        dietitian_id=dietitian_id, telefon=telefon, ad_soyad="Dyt", dogrulama_durumu=DURUM_ONAYLI,
        account_id=account_id,
    )
    return account_id, dietitian_id


def _danisan(telefon: str) -> str:
    profil = KullaniciProfili()
    profil.ana_kullanici = AileUyesi(ad="Danisan", yas=30, cinsiyet=Cinsiyet.KADIN)
    profil_kaydet_db(telefon, "Danisan", profil)
    return account_id_cozumle(telefon)


def _cerez(telefon: str) -> dict[str, str]:
    return {"access_token": create_tokens(telefon)[0]}


def test_diyetisyen_baskasinin_danisanini_silemez_404(client, test_db_path):
    _, did_a = _diyetisyen("5557272101")
    _diyetisyen("5557272102")
    danisan = _danisan("5557272103")
    consent_id = danisan_daveti_olustur(did_a, danisan, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1")
    danisan_onami_ver(consent_id, danisan)

    yanit = client.delete(f"/api/dietitians/clients/{danisan}", cookies=_cerez("5557272102"))
    assert yanit.status_code == 404
    # A'nın danışanı yerinde: profil erişimi açık kalır.
    assert client.get(f"/api/dietitians/clients/{danisan}/profile", cookies=_cerez("5557272101")).status_code == 200


def test_diyetisyen_olmayan_danisani_silemez_404(client, test_db_path):
    _diyetisyen("5557272104")
    yanit = client.delete("/api/dietitians/clients/acc_yok_72", cookies=_cerez("5557272104"))
    assert yanit.status_code == 404
