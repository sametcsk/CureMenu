"""Görev 56: D-016 (hesap silme atomik) ve D-017 (e-posta değişince eski takma kimlikler).

Hata enjeksiyonu SQLite tetikleyicisiyle yapılır; böylece test, silmenin hangi katmanda yapıldığından bağımsızdır.
"""
import sqlite3

import pytest

from src.analytics import pseudonymous_account_id
from src.database import profil_getir_db
from src.db.analytics import analytics_event_kaydet_db
from src.db.telemetry import llm_usage_kaydet
from src.llm_telemetry import anonymize_account


def _kayit(client, telefon="5558561001", **ek):
    r = client.post("/api/register", json={"telefon": telefon, "kullanici_adi": "Atomik", "sifre": "123456", **ek})
    assert r.status_code == 200, r.text


def _sayac_satirlari_ekle(kimlik: str) -> None:
    llm_usage_kaydet({"anon_user_id": anonymize_account(kimlik), "feature": "t", "success": 1})
    analytics_event_kaydet_db({
        "anonymous_user_id": pseudonymous_account_id(kimlik), "session_id": "s", "event_name": "e",
        "event_time": "2026-11-12T10:00:00+00:00",
    })


def _say(test_db_path, kimlik: str) -> tuple[int, int]:
    with sqlite3.connect(test_db_path) as c:
        llm = c.execute("SELECT COUNT(*) FROM llm_usage WHERE anon_user_id = ?", (anonymize_account(kimlik),)).fetchone()[0]
        ana = c.execute("SELECT COUNT(*) FROM analytics_events WHERE anonymous_user_id = ?", (pseudonymous_account_id(kimlik),)).fetchone()[0]
    return llm, ana


def _sil(client):
    try:
        return client.request("DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"})
    except Exception:  # sentetik DB hatası: TestClient sunucu istisnasını yeniden fırlatır
        return None


@pytest.fixture()
def _hafiza_yok(monkeypatch):
    monkeypatch.setattr("src.routers.privacy.delete_account_memory", lambda *_a, **_k: 0)


# --- D-016 ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("tablo", ["analytics_events", "llm_usage"])
def test_sayac_silmesi_patlarsa_iliskisel_silme_geri_alinir(client, test_db_path, _hafiza_yok, tablo):
    _kayit(client)
    _sayac_satirlari_ekle("5558561001")
    with sqlite3.connect(test_db_path) as c:
        c.execute(f"CREATE TRIGGER engel BEFORE DELETE ON {tablo} BEGIN SELECT RAISE(ABORT, 'sentetik'); END")
    yanit = _sil(client)
    assert yanit is None or yanit.status_code >= 500
    assert profil_getir_db("5558561001") is not None, "profil gitti: silme yarım kaldı"
    assert client.post("/api/login", json={"telefon": "5558561001", "sifre": "123456"}).status_code == 200


def test_basarili_silme_sayaclari_da_siler(client, test_db_path, _hafiza_yok):
    _kayit(client)
    _sayac_satirlari_ekle("5558561001")
    yanit = _sil(client)
    assert yanit is not None and yanit.status_code == 200
    govde = yanit.json()["deleted"]
    assert govde["analytics_events"] == 1 and govde["llm_usage"] == 1 and govde["profiles"] == 1
    assert _say(test_db_path, "5558561001") == (0, 0)


# --- D-017 ---------------------------------------------------------------------------------------------
def test_eposta_degisince_eski_anahtarli_sayaclar_ayni_islemde_silinir(client, test_db_path, monkeypatch):
    cagrilar = []
    monkeypatch.setattr("src.routers.privacy.delete_account_memory", lambda a, n: cagrilar.append(a) or 0)
    client.post("/api/register", json={"email": "eski@example.test", "kullanici_adi": "Eposta Hesap", "sifre": "123456"})
    _sayac_satirlari_ekle("eski@example.test")
    assert _say(test_db_path, "eski@example.test") == (1, 1)

    r = client.put("/api/account/contact", json={"sifre": "123456", "email": "yeni@example.test"})

    assert r.status_code == 200 and r.json()["email_degisti"] is True
    assert _say(test_db_path, "eski@example.test") == (0, 0)
    assert cagrilar == ["eski@example.test"]
    assert "eski_kimlik" not in r.text and "temizlenemeyen" not in r.json()


def test_eposta_degisimi_geri_alinmaz_hafiza_temizlenemezse_uyari_doner(client, test_db_path, monkeypatch):
    def patla(*_a, **_k):
        raise RuntimeError("sentetik chroma")

    monkeypatch.setattr("src.routers.privacy.delete_account_memory", patla)
    client.post("/api/register", json={"email": "eski2@example.test", "kullanici_adi": "Eposta Hesap", "sifre": "123456"})
    r = client.put("/api/account/contact", json={"sifre": "123456", "email": "yeni2@example.test"})
    assert r.status_code == 200 and r.json()["email_degisti"] is True
    assert r.json()["temizlenemeyen"] == ["hafiza"]
    assert client.get("/api/account/export").json()["profile"]["email"] == "yeni2@example.test"


def test_hafiza_alanlari_cozulemezse_da_uyari_doner(client, test_db_path, monkeypatch):
    monkeypatch.setattr("src.routers.privacy.delete_account_memory", lambda a, n: 0)

    def patla(*_a, **_k):
        raise RuntimeError("sentetik")

    monkeypatch.setattr("src.routers.privacy._current_memory_namespaces", patla)
    client.post("/api/register", json={"email": "eski3@example.test", "kullanici_adi": "Eposta Hesap", "sifre": "123456"})
    r = client.put("/api/account/contact", json={"sifre": "123456", "email": "yeni3@example.test"})
    assert r.status_code == 200 and r.json()["temizlenemeyen"] == ["hafiza"]


def test_telefonlu_hesapta_eposta_degisimi_sayaclara_dokunmaz(client, test_db_path, monkeypatch):
    cagrilar = []
    monkeypatch.setattr("src.routers.privacy.delete_account_memory", lambda a, n: cagrilar.append(a) or 0)
    _kayit(client, "5558561002", email="t@example.test")
    _sayac_satirlari_ekle("5558561002")
    r = client.put("/api/account/contact", json={"sifre": "123456", "email": "t2@example.test"})
    assert r.status_code == 200
    assert _say(test_db_path, "5558561002") == (1, 1)
    assert cagrilar == []
