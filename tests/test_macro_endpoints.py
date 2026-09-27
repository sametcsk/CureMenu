"""Günlük makro takibi HTTP yüzeyi.

`daily_macros` tablosu ve `src/db/macros.py` uzun süredir vardı, ama yalnızca CureBot
araçlarından erişilebiliyordu: kullanıcı öğününü ancak sohbet akışına yazarak
kaydedebiliyordu. Bu testler o katmanın HTTP sözleşmesini sabitler.

Sabitlenen üç şey:
1. Kayıt determinist bir işlemdir -- LLM çağrısı yoktur, bu yüzden **kota tüketmez**.
   Kullanıcı öğün kaydettiği için sohbet hakkını kaybetmemeli.
2. `target_key` çağıranın kendi profiline ait olmalı; başkasının günlüğüne yazılamaz.
3. Serbest metin açıklaması PHI taşıyabilir; yazılmadan önce maskelenir.
"""

from datetime import date

import pytest
from test_api import login_with_profile


def _bugun() -> str:
    return date.today().isoformat()


def test_ogun_eklenir_ve_ozette_gorunur(client):
    telefon = "05335550001"
    login_with_profile(client, telefon=telefon, kullanici_adi="makrouser", ad="Ayşe")

    ekle = client.post(
        "/api/macros/entry",
        json={"ogun": "kahvalti", "aciklama": "Yulaf ezmesi", "kalori": 320, "protein_g": 12},
    )
    assert ekle.status_code == 200, ekle.text
    assert ekle.json()["success"] is True

    ozet = client.get("/api/macros/summary")
    assert ozet.status_code == 200
    veri = ozet.json()["ozet"]

    assert veri["tarih"] == _bugun()
    assert veri["kayit_sayisi"] == 1
    assert veri["toplam_kalori"] == 320
    assert veri["toplam_protein_g"] == 12
    assert veri["ogunler"][0]["ogun"] == "kahvalti"


def test_ayni_gunun_ogunleri_toplanir(client):
    telefon = "05335550002"
    login_with_profile(client, telefon=telefon, kullanici_adi="toplamuser", ad="Veli")

    for kalori in (300, 450, 250):
        res = client.post(
            "/api/macros/entry",
            json={"ogun": "ara_ogun", "kalori": kalori, "protein_g": 10},
        )
        assert res.status_code == 200

    veri = client.get("/api/macros/summary").json()["ozet"]
    assert veri["kayit_sayisi"] == 3
    assert veri["toplam_kalori"] == 1000
    assert veri["toplam_protein_g"] == 30


def test_makro_kaydi_kota_tuketmez(client):
    """Öğün kaydı determinist bir yazma işlemidir; sağlayıcıya tek kuruş gitmez.

    Bunu metrelemek kullanıcıyı kendi verisini girdiği için cezalandırmak olurdu ve
    takip kartını kullandıkça sohbet hakkı eriyen bir ürün ortaya çıkarırdı.
    """
    from src.db.billing import kota_durumu_db
    from src.db.profiles import account_id_cozumle

    telefon = "05335550003"
    login_with_profile(client, telefon=telefon, kullanici_adi="kotasizuser", ad="Zeynep")
    account_id = account_id_cozumle(telefon)

    onceki = kota_durumu_db(account_id)["sayaclar"]["chat"]
    for _ in range(3):
        client.post("/api/macros/entry", json={"ogun": "ogle", "kalori": 500})
    client.get("/api/macros/summary")

    assert kota_durumu_db(account_id)["sayaclar"]["chat"] == onceki


def test_baskasinin_hedefine_yazilamaz(client):
    """`target_key` çağıranın profilinden gelmeli; uydurulmuş anahtar reddedilir."""
    telefon = "05335550004"
    login_with_profile(client, telefon=telefon, kullanici_adi="izolasyonuser", ad="Can")

    res = client.post(
        "/api/macros/entry",
        json={"target_key": "baskasinin-uye-idsi", "ogun": "aksam", "kalori": 600},
    )
    assert res.status_code == 404, res.text

    ozet = client.get("/api/macros/summary", params={"target_key": "baskasinin-uye-idsi"})
    assert ozet.status_code == 404


def test_aile_uyesinin_gunlugu_ana_kullanicidan_ayridir(client):
    telefon = "05335550005"
    login_with_profile(client, telefon=telefon, kullanici_adi="aileuser", ad="Murat")

    uye_id = client.post(
        "/api/family/add",
        json={"ad": "Deniz", "yakinlik": "es", "yas": 40, "cinsiyet": "kadın"},
    ).json()["uye_id"]

    client.post("/api/macros/entry", json={"ogun": "kahvalti", "kalori": 400})
    client.post(
        "/api/macros/entry",
        json={"target_key": uye_id, "ogun": "kahvalti", "kalori": 250},
    )

    assert client.get("/api/macros/summary").json()["ozet"]["toplam_kalori"] == 400
    uye_ozeti = client.get("/api/macros/summary", params={"target_key": uye_id}).json()
    assert uye_ozeti["ozet"]["toplam_kalori"] == 250


def test_ozet_hesaplanamayan_ogunu_sessizce_sifir_saymaz(client):
    """kurucu kararı 27.09 B6: bir öğün hesaplanamadıysa özet toplamı bunu gizlemez.

    HTTP giriş formu her zaman bir sayı ister (`MakroKayitRequest.kalori` zorunlu),
    ama CureBot yolundan (`makro_ekle_db`) hesaplanamayan bir satır da aynı güne
    düşebilir; `/api/macros/summary` bunu sayıp açıkça söylemeli.
    """
    from src.database import makro_ekle_db

    telefon = "05335550010"
    login_with_profile(client, telefon=telefon, kullanici_adi="eksikuser", ad="Zeynep")

    client.post("/api/macros/entry", json={"ogun": "kahvalti", "kalori": 300})
    makro_ekle_db(telefon, "self", _bugun(), "öğle", kaynak="hesaplanamadi")

    veri = client.get("/api/macros/summary").json()["ozet"]
    assert veri["toplam_kalori"] == 300
    assert veri["hesaplanamayan_sayisi"] == 1
    assert "1 öğünün kalorisi hesaplanamadı" in veri["hesaplanamadi_notu"]


def test_gecersiz_ogun_adi_reddedilir(client):
    telefon = "05335550006"
    login_with_profile(client, telefon=telefon, kullanici_adi="ogunuser", ad="Elif")

    res = client.post("/api/macros/entry", json={"ogun": "gece_atistirmasi", "kalori": 100})
    assert res.status_code == 422


@pytest.mark.parametrize("kalori", [-5, 99999])
def test_akil_disi_kalori_reddedilir(client, kalori):
    """Sınır, kullanıcıyı değil grafiği korur: tek hatalı giriş günü okunamaz yapmasın."""
    telefon = "05335550007"
    login_with_profile(client, telefon=telefon, kullanici_adi="sinirluser", ad="Burak")

    res = client.post("/api/macros/entry", json={"ogun": "ogle", "kalori": kalori})
    assert res.status_code == 422


def test_gecersiz_tarih_formati_reddedilir(client):
    telefon = "05335550008"
    login_with_profile(client, telefon=telefon, kullanici_adi="tarihuser", ad="Cem")

    res = client.get("/api/macros/summary", params={"tarih": "dun"})
    assert res.status_code == 422


def test_aciklama_maskelenir(client):
    """Serbest metin PHI taşıyabilir; `redact_text` yazma yolunda çalışmalı."""
    telefon = "05335550009"
    login_with_profile(client, telefon=telefon, kullanici_adi="maskeuser", ad="Selin")

    client.post(
        "/api/macros/entry",
        json={"ogun": "aksam", "aciklama": "Tarifi 05551234567 numarasından aldım", "kalori": 700},
    )

    ogunler = client.get("/api/macros/summary").json()["ozet"]["ogunler"]
    assert "05551234567" not in ogunler[0]["aciklama"]


def test_kimliksiz_istek_reddedilir(client):
    client.post("/api/logout")

    assert client.get("/api/macros/summary").status_code == 401
    assert client.post("/api/macros/entry", json={"ogun": "ogle", "kalori": 300}).status_code == 401
