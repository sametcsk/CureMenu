"""Görev 55 (D-013): yazıcı kilidi alınamazsa işlem kilitsiz DEVAM ETMEZ (fail-closed, 503)."""
from __future__ import annotations

import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from src.config import settings
from src.db import (
    _ensure_db,
    immediate_transaction,
    kota_tuket_db,
    profil_kaydet_db,
    refresh_token_jti_consume_db,
)
from src.db.baglanti import _connect
from src.db.dialect import VeritabaniMesgul
from src.models import AileUyesi, KullaniciProfili


@pytest.fixture(autouse=True)
def _hazir(test_db_path, monkeypatch):
    _ensure_db()
    monkeypatch.setattr(settings, "CUREMENU_DB_TIMEOUT", 1)  # kilit bekleme süresi testte 1 sn


@pytest.fixture
def kilit_tutan():
    """Ayrı bir bağlantıda yazıcı kilidini tutar (başka bir istek/süreç gibi)."""
    tutucu = _connect()
    tutucu.execute("BEGIN IMMEDIATE")
    try:
        yield tutucu
    finally:
        tutucu.rollback()
        tutucu.close()


def _hesap(telefon: str) -> str:
    from src.db.profiles import account_id_cozumle

    profil_kaydet_db(telefon, "Kilit Test", KullaniciProfili(ana_kullanici=AileUyesi(ad="T", yas=30, cinsiyet="kadın")))
    return account_id_cozumle(telefon)


def test_kilit_alinamazsa_govde_calismaz(kilit_tutan):
    """Eskiden `locked` yutulur, gövde (okuma-sonra-yazma) kilitsiz çalışırdı."""
    calisti = []
    with pytest.raises(VeritabaniMesgul):
        with immediate_transaction() as c:
            calisti.append(c.execute("SELECT 1").fetchone())
    assert calisti == []


def test_kilit_varken_kota_dusmez_ve_mesgul_hatasi_verir():
    account_id = _hesap("5550550001")
    once = _connect()
    once.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(VeritabaniMesgul):
            kota_tuket_db(account_id, "chat")
    finally:
        once.rollback()
        once.close()
    # kilit bırakıldı: kota hâlâ tam (hiçbir şey düşmedi) -> 20 hakkın tamamı kullanılabilir
    assert all(kota_tuket_db(account_id, "chat") for _ in range(5))


def test_kilit_varken_yenileme_jetonu_tuketilmez(kilit_tutan):
    with pytest.raises(VeritabaniMesgul):
        refresh_token_jti_consume_db("jti-55-a", time.time() + 600)
    kilit_tutan.rollback()
    assert refresh_token_jti_consume_db("jti-55-a", time.time() + 600) is True  # tüketilmemişti


def test_ayni_yenileme_jetonu_eszamanli_yalniz_bir_kez_tuketilir(monkeypatch):
    monkeypatch.setattr(settings, "CUREMENU_DB_TIMEOUT", 10)
    bitis = time.time() + 600
    with ThreadPoolExecutor(max_workers=8) as havuz:
        sonuc = list(havuz.map(lambda _: refresh_token_jti_consume_db("jti-55-b", bitis), range(16)))
    assert sonuc.count(True) == 1


def test_cagiranin_acik_islemi_varsa_ic_ice_begin_denenmez():
    """Çağıran işlemi sahiplenmişse (`in_transaction`) eski davranış korunur: 'within a transaction' hata değildir."""
    c = _connect()
    try:
        c.execute("CREATE TABLE IF NOT EXISTS _t55 (x INTEGER)")
        c.execute("INSERT INTO _t55 VALUES (1)")  # örtük BEGIN
        assert c.in_transaction
        with immediate_transaction(c) as ic:
            ic.execute("INSERT INTO _t55 VALUES (2)")
        assert c.execute("SELECT COUNT(*) FROM _t55").fetchone()[0] == 2
    finally:
        c.close()


def test_http_refresh_kilit_varken_503_ve_retry_after_sonra_basarili(client, monkeypatch):
    from test_api import login_with_profile

    login_with_profile(client, "5559955101", "Kilit Http")
    monkeypatch.setattr(settings, "CUREMENU_DB_TIMEOUT", 1)
    tutucu = _connect()
    tutucu.execute("BEGIN IMMEDIATE")
    try:
        r = client.post("/api/refresh")
    finally:
        tutucu.rollback()
        tutucu.close()
    assert r.status_code == 503 and r.headers.get("Retry-After") and "locked" not in r.text.lower()
    assert client.post("/api/refresh").status_code == 200  # jeton tüketilmemişti: aynı jetonla yeniden dene


def test_http_logout_kilit_varken_503_cerez_silinmez(client, monkeypatch):
    from test_api import login_with_profile

    login_with_profile(client, "5559955102", "Kilit Cikis")
    monkeypatch.setattr(settings, "CUREMENU_DB_TIMEOUT", 1)
    tutucu = _connect()
    tutucu.execute("BEGIN IMMEDIATE")
    try:
        r = client.post("/api/logout")
    finally:
        tutucu.rollback()
        tutucu.close()
    assert r.status_code == 503 and "Çıkış tamamlanamadı" in r.text
    assert "set-cookie" not in {k.lower() for k in r.headers}  # çerez silme başlığı yok
    assert client.post("/api/logout").status_code == 200  # kilit bitti: çıkış tamamlanır


def test_mesgul_hatasi_sabit_metinli_ve_sqlite_ayrintisi_tasimaz(kilit_tutan):
    with pytest.raises(VeritabaniMesgul) as hata:
        with immediate_transaction():
            pass
    assert "locked" not in str(hata.value).lower()
    assert isinstance(hata.value, RuntimeError)
    assert not isinstance(hata.value, sqlite3.Error)
