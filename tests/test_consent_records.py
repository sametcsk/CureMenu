"""Sürümlü, yalnız eklemeli rıza kaydı ve API (Görev 21c, Adım 2)."""
import sqlite3


import pytest

pytestmark = pytest.mark.rizasiz  # rızasız hesaptan başlar

from src.db.profiles import account_id_cozumle


def _kayit(client, telefon: str):
    response = client.post(
        "/api/register",
        json={"telefon": telefon, "kullanici_adi": "Rıza Test", "sifre": "123456"},
    )
    assert response.status_code == 200
    return response


def _ver(client, tur, surum, granted=True, **ek):
    return client.post("/api/consent", json={"consent_type": tur, "version": surum, "granted": granted, **ek})


def test_rizasiz_hesapta_zorunlular_eksik(client):
    _kayit(client, "5559001001")
    veri = client.get("/api/consent").json()
    assert veri["eksik_zorunlu"] == ["aydinlatma_okundu", "kullanim_kosullari", "saglik"]
    assert veri["yurtdisi_gecerli"] is False
    assert veri["guncel_surumler"]["saglik"] == "riza-saglik-v1"
    assert veri["durumlar"] == {} and veri["aile_beyanlari"] == []


def test_kimlik_dogrulamasiz_401(client):
    assert client.get("/api/consent").status_code == 401
    assert _ver(client, "saglik", "riza-saglik-v1").status_code == 401


def test_rıza_verilir_ve_guncel_durum_gorunur(client):
    _kayit(client, "5559001002")
    assert _ver(client, "saglik", "riza-saglik-v1", source="kayit").status_code == 200
    durum = client.get("/api/consent").json()["durumlar"]["saglik"]
    assert durum["granted"] is True and durum["gecerli"] is True and durum["version"] == "riza-saglik-v1"
    assert durum["created_at"].endswith("+00:00")  # UTC


def test_surum_uyusmazligi_409(client):
    _kayit(client, "5559001003")
    yanit = _ver(client, "saglik", "riza-saglik-v0")
    assert yanit.status_code == 409
    assert yanit.json()["code"] == "consent_version_mismatch" and yanit.json()["guncel_surum"] == "riza-saglik-v1"
    # başka türün sürümü de uyuşmaz
    assert _ver(client, "saglik", "riza-yurtdisi-v1").status_code == 409
    assert client.get("/api/consent").json()["durumlar"] == {}


def test_gecersiz_tur_ve_kaynak_422(client):
    _kayit(client, "5559001004")
    assert _ver(client, "pazarlama", "x-v1").status_code == 422
    assert _ver(client, "saglik", "riza-saglik-v1", source="bilinmeyen").status_code == 422


def test_geri_alma_yeni_satirdir_eski_satir_degismez(client, test_db_path):
    _kayit(client, "5559001005")
    _ver(client, "yurtdisi", "riza-yurtdisi-v1", True)
    _ver(client, "yurtdisi", "riza-yurtdisi-v1", False)
    durum = client.get("/api/consent").json()
    assert durum["durumlar"]["yurtdisi"]["granted"] is False and durum["yurtdisi_gecerli"] is False
    with sqlite3.connect(test_db_path) as db:
        satirlar = db.execute("SELECT granted FROM consent_records ORDER BY id").fetchall()
    assert satirlar == [(1,), (0,)]


def test_satir_guncellenemez_tetikleyici(client, test_db_path):
    _kayit(client, "5559001006")
    _ver(client, "saglik", "riza-saglik-v1")
    with sqlite3.connect(test_db_path) as db:
        with pytest.raises(sqlite3.IntegrityError, match="yalniz eklemelidir"):
            db.execute("UPDATE consent_records SET granted = 0")


def test_hesaplar_birbirinin_rizasini_gormez(client):
    _kayit(client, "5559001007")
    _ver(client, "saglik", "riza-saglik-v1")
    client.cookies.clear()
    _kayit(client, "5559001008")
    assert client.get("/api/consent").json()["durumlar"] == {}


def test_aile_beyani_member_id_ister(client):
    _kayit(client, "5559001009")
    assert _ver(client, "aile_beyan", "aile-beyan-v1").status_code == 422
    assert _ver(client, "aile_beyan", "aile-beyan-v1", member_id="yok").status_code == 404
    assert _ver(client, "saglik", "riza-saglik-v1", member_id="x").status_code == 422


def test_disa_aktarma_riza_gecmisini_icerir_ve_hesap_silinince_gider(client, test_db_path):
    _kayit(client, "5559001010")
    account_id = account_id_cozumle("5559001010")
    _ver(client, "saglik", "riza-saglik-v1")
    _ver(client, "saglik", "riza-saglik-v1", False)
    gecmis = client.get("/api/account/export").json()["consent_history"]
    assert [(g["consent_type"], g["granted"], g["version"]) for g in gecmis] == [
        ("saglik", True, "riza-saglik-v1"),
        ("saglik", False, "riza-saglik-v1"),
    ]
    silme = client.request("DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"})
    assert silme.status_code == 200, silme.text
    with sqlite3.connect(test_db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM consent_records WHERE user_id = ?", (account_id,)).fetchone()[0] == 0
