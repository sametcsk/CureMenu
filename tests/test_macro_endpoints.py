"""Günlük makro kayıtları — Görev 29 sonrası.

Ürün değişmezi: kullanıcı besin değeri girmez. `POST /api/macros/entry` ve `GET /api/macros/summary` 410 döner
(sözleşme `test_elle_giris_yok_29.py`); `daily_macros` tablosu ve `makro_ozeti_db` ESKİ kayıtlar ile CureBot izi için
kalır. Bu dosya o katmanın doğrudan davranışını sabitler (HTTP girişi yok).
"""

from datetime import date

from test_api import login_with_profile

from src.database import makro_ekle_db, makro_ozeti_db


def _bugun() -> str:
    return date.today().isoformat()


def test_eski_ogun_ozette_gorunur(client):
    telefon = "05335550001"
    login_with_profile(client, telefon=telefon, kullanici_adi="makrouser", ad="Ayşe")
    makro_ekle_db(telefon, "self", _bugun(), "kahvalti", "Yulaf ezmesi", 320, 12, kaynak="takip_karti")

    veri = makro_ozeti_db(telefon, "self", _bugun())

    assert veri["tarih"] == _bugun()
    assert veri["kayit_sayisi"] == 1
    assert veri["toplam_kalori"] == 320
    assert veri["toplam_protein_g"] == 12
    assert veri["ogunler"][0]["ogun"] == "kahvalti"


def test_ayni_gunun_ogunleri_toplanir(client):
    telefon = "05335550002"
    login_with_profile(client, telefon=telefon, kullanici_adi="toplamuser", ad="Veli")
    for kalori in (300, 450, 250):
        makro_ekle_db(telefon, "self", _bugun(), "ara_ogun", "", kalori, 10, kaynak="takip_karti")

    veri = makro_ozeti_db(telefon, "self", _bugun())

    assert veri["kayit_sayisi"] == 3
    assert veri["toplam_kalori"] == 1000
    assert veri["toplam_protein_g"] == 30


def test_aile_uyesinin_gunlugu_ana_kullanicidan_ayridir(client):
    telefon = "05335550005"
    login_with_profile(client, telefon=telefon, kullanici_adi="aileuser", ad="Murat")
    uye_id = client.post(
        "/api/family/add",
        json={"ad": "Deniz", "yakinlik": "es", "yas": 40, "cinsiyet": "kadın"},
    ).json()["uye_id"]
    makro_ekle_db(telefon, "self", _bugun(), "kahvalti", "", 400, kaynak="takip_karti")
    makro_ekle_db(telefon, uye_id, _bugun(), "kahvalti", "", 250, kaynak="takip_karti")

    assert makro_ozeti_db(telefon, "self", _bugun())["toplam_kalori"] == 400
    assert makro_ozeti_db(telefon, uye_id, _bugun())["toplam_kalori"] == 250


def test_ozet_hesaplanamayan_ogunu_sessizce_sifir_saymaz(client):
    """kurucu kararı 27.09 B6: bir öğün hesaplanamadıysa özet toplamı bunu gizlemez."""
    telefon = "05335550010"
    login_with_profile(client, telefon=telefon, kullanici_adi="eksikuser", ad="Zeynep")
    makro_ekle_db(telefon, "self", _bugun(), "kahvalti", "", 300, kaynak="takip_karti")
    makro_ekle_db(telefon, "self", _bugun(), "öğle", kaynak="hesaplanamadi")

    veri = makro_ozeti_db(telefon, "self", _bugun())

    assert veri["toplam_kalori"] == 300
    assert veri["hesaplanamayan_sayisi"] == 1
    assert "1 öğünün kalorisi hesaplanamadı" in veri["hesaplanamadi_notu"]


def test_aciklama_maskelenir(client):
    """Serbest metin PHI taşıyabilir; `redact_text` yazma yolunda çalışmalı."""
    telefon = "05335550009"
    login_with_profile(client, telefon=telefon, kullanici_adi="maskeuser", ad="Selin")
    makro_ekle_db(telefon, "self", _bugun(), "aksam", "Tarifi 05551234567 numarasından aldım", 700, kaynak="takip_karti")

    assert "05551234567" not in makro_ozeti_db(telefon, "self", _bugun())["ogunler"][0]["aciklama"]


def test_kimliksiz_istek_reddedilir(client):
    client.post("/api/logout")

    assert client.get("/api/macros/summary").status_code == 401
    assert client.post("/api/macros/entry", json={"ogun": "ogle", "kalori": 300}).status_code == 401
