"""Görev 81: DELETE /api/account hem değişmez account_id hem giriş kimliğiyle (telefon/e-posta) yazılmış izleri siler.

Veri iki kimlik uzayında yazılabiliyor: hafıza (`account_key` + ad alanı), `llm_usage` ve `analytics_events` takma kimlikleri.
Eski route yalnız giriş kimliğiyle siliyordu; account_id ile yazılmış satırlar kalıyordu (Görev 80 ölçümü)."""
from __future__ import annotations

import sqlite3

import pytest

from src.analytics import pseudonymous_account_id
from src.config import settings
from src.db.analytics import analytics_event_kaydet_db
from src.db.baglanti import kimlik_cozumle
from src.db.telemetry import llm_usage_kaydet
from src.llm_telemetry import anonymize_account
from src.memory import build_account_memory_key, geri_bildirim_ekle

TEL = "5559810001"
DIGER_TEL = "5559810002"


def _kayit(client, tel):
    r = client.post("/api/register", json={"telefon": tel, "kullanici_adi": "Kimlik Test", "sifre": "123456"})
    assert r.status_code == 200
    return r


def _hafiza(**where):
    import src.memory as memory

    return len(memory._get_vector_db()._collection.get(where=where, include=[])["ids"])


@pytest.fixture()
def iki_kimlikli(client, monkeypatch, test_db_path):
    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_HASH_KEY", "kimlik-81-test-anahtari")
    _kayit(client, TEL)
    _kayit(client, DIGER_TEL)
    with sqlite3.connect(test_db_path) as c:
        aid, diger_aid = kimlik_cozumle(c, TEL), kimlik_cozumle(c, DIGER_TEL)
    assert aid != TEL
    for kimlik in (TEL, aid, DIGER_TEL, diger_aid):
        # hafıza: hem account_key hem opak ad alanı, iki kimlik uzayında
        from src.memory import build_memory_namespace

        geri_bildirim_ekle(build_memory_namespace(kimlik, "self:ana:profile:eski-parmak-izi"), "not", account_id=kimlik)
        with sqlite3.connect(test_db_path) as c:
            llm_usage_kaydet({"anon_user_id": anonymize_account(kimlik), "request_id": f"r-{kimlik}", "feature": "chat"}, conn=c)
            analytics_event_kaydet_db(
                {"anonymous_user_id": pseudonymous_account_id(kimlik), "session_id": "s", "event_name": "screen_view",
                 "event_time": "2026-10-01T10:00:00"}, conn=c)
    return aid, diger_aid


def _sil(client):
    return client.request("DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"})


def test_giris_kimligi_ve_account_id_izleri_birlikte_silinir(client, iki_kimlikli, test_db_path):
    aid, diger_aid = iki_kimlikli
    giris = client.post("/api/login", json={"telefon": TEL, "sifre": "123456"})
    assert giris.status_code == 200
    assert _hafiza(account_key=build_account_memory_key(aid)) == 1
    assert _hafiza(account_key=build_account_memory_key(TEL)) == 1

    cevap = _sil(client)
    assert cevap.status_code == 200, cevap.text

    assert _hafiza(account_key=build_account_memory_key(aid)) == 0
    assert _hafiza(account_key=build_account_memory_key(TEL)) == 0
    from src.memory import build_memory_namespace

    assert _hafiza(kullanici_id=build_memory_namespace(aid, "self:ana:profile:eski-parmak-izi")) == 0  # saklı yaşam: ad alanı
    with sqlite3.connect(test_db_path) as c:
        llm = {r[0] for r in c.execute("SELECT anon_user_id FROM llm_usage")}
        analitik = {r[0] for r in c.execute("SELECT anonymous_user_id FROM analytics_events")}
    for kimlik in (TEL, aid):
        assert anonymize_account(kimlik) not in llm
        assert pseudonymous_account_id(kimlik) not in analitik


def test_baska_hesabin_izleri_dokunulmaz(client, iki_kimlikli, test_db_path):
    aid, diger_aid = iki_kimlikli
    client.post("/api/login", json={"telefon": TEL, "sifre": "123456"})
    assert _sil(client).status_code == 200
    assert _hafiza(account_key=build_account_memory_key(diger_aid)) == 1
    assert _hafiza(account_key=build_account_memory_key(DIGER_TEL)) == 1
    with sqlite3.connect(test_db_path) as c:
        llm = {r[0] for r in c.execute("SELECT anon_user_id FROM llm_usage")}
        analitik = {r[0] for r in c.execute("SELECT anonymous_user_id FROM analytics_events")}
    for kimlik in (DIGER_TEL, diger_aid):
        assert anonymize_account(kimlik) in llm
        assert pseudonymous_account_id(kimlik) in analitik


def test_silme_defteri_tek_satir_yazar_ve_hafiza_sayisi_ikisini_toplar(client, iki_kimlikli, test_db_path):
    aid, _ = iki_kimlikli
    client.post("/api/login", json={"telefon": TEL, "sifre": "123456"})
    cevap = _sil(client)
    assert cevap.json()["deleted"]["user_memory_records"] == 2
    with sqlite3.connect(test_db_path) as c:
        assert c.execute("SELECT COUNT(*) FROM silme_defteri").fetchone()[0] == 1
