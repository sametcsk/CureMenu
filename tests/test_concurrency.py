"""Eşzamanlılık (Concurrency) ve Çift Harcama (Double-Spending) Kalkanı Testleri.

SQLite WAL modu + BEGIN IMMEDIATE kilitlenme ve atomik CAS (Compare-And-Swap)
mekanizmalarının çoklu iş parçacığı (multi-threading) altında kotayı ve
güvenlik durumlarını asla deldirmediğini doğrular.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import sqlite3
import pytest

from src.db import (
    _ensure_db,
    abonelik_kaydet_db,
    account_id_cozumle,
    get_connection,
    immediate_transaction,
    kota_durumu_db,
    kota_iade_et_db,
    kota_tuket_db,
    profil_kaydet_db,
    refresh_token_jti_consume_db,
    refresh_token_jti_is_revoked_db,
)
from src.models import AileUyesi, KullaniciProfili


@pytest.fixture(autouse=True)
def _temizle(test_db_path):
    _ensure_db()


def _hesap_olustur(telefon: str = "5551112233") -> str:
    from src.db.profiles import account_id_cozumle

    profil_kaydet_db(
        telefon,
        "Concurrency Test",
        KullaniciProfili(ana_kullanici=AileUyesi(ad="Test", yas=25, cinsiyet="kadın")),
    )
    return account_id_cozumle(telefon)


def test_concurrent_quota_consumption_cannot_oversell():
    """Son 5 hakkı kalan kotaya aynı anda 25 eşzamanlı istek geldiğinde tam 5 istek geçer."""
    account_id = _hesap_olustur("5551110001")

    # 20 limitli free planında 15 kullanım yapılmış olsun (kalan = 5)
    for _ in range(15):
        assert kota_tuket_db(account_id, "chat") is True

    # Kalan 5 hak için 25 eşzamanlı tüketim isteği fırlat
    sonuclar = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [
            executor.submit(kota_tuket_db, account_id, "chat")
            for _ in range(25)
        ]
        for f in as_completed(futures):
            sonuclar.append(f.result())

    basarili_sayisi = sum(1 for r in sonuclar if r is True)
    reddedilen_sayisi = sum(1 for r in sonuclar if r is False)

    assert basarili_sayisi == 5, f"Tam 5 hak tüketilmeliydi, {basarili_sayisi} tüketildi (KOTA DELİNDİ!)"
    assert reddedilen_sayisi == 20

    # Nihai sayaç tam olarak limit (20) olmalı, asla aşılmamalı
    durum = kota_durumu_db(account_id)
    assert durum["sayaclar"]["chat"] == 20
    assert durum["kalan"]["chat"] == 0


def test_concurrent_quota_refund_cannot_go_negative():
    """Tüketilen 2 birim için aynı anda 10 iade isteği fırlatıldığında en fazla 2 iade geçer ve sayaç eksiye düşmez."""
    account_id = _hesap_olustur("5551110002")
    an = datetime.now()
    tuketim_ani = an.isoformat()

    # 2 birim tüket
    assert kota_tuket_db(account_id, "chat", simdi=an) is True
    assert kota_tuket_db(account_id, "chat", simdi=an) is True

    # 10 eşzamanlı iade isteği
    sonuclar = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [
            executor.submit(kota_iade_et_db, account_id, "chat", tuketim_ani)
            for _ in range(10)
        ]
        for f in as_completed(futures):
            sonuclar.append(f.result())

    basarili_iade = sum(1 for r in sonuclar if r is True)
    assert basarili_iade == 2, f"Yalnızca 2 iade başarılı olmalıydı, {basarili_iade} oldu"

    # Sayaç sıfır olmalı, negatif olmamalı
    durum = kota_durumu_db(account_id)
    assert durum["sayaclar"]["chat"] == 0


def test_concurrent_refresh_token_rotation_allows_only_one():
    """Aynı refresh JTI token'ı aynı anda 10 paralel istek ile tüketilmeye çalışıldığında yalnızca 1 tanesi geçer."""
    jti = "test-concurrent-jti-uuid-12345"
    expires_at = datetime.now().timestamp() + 3600

    sonuclar = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [
            executor.submit(refresh_token_jti_consume_db, jti, expires_at)
            for _ in range(10)
        ]
        for f in as_completed(futures):
            sonuclar.append(f.result())

    basarili = sum(1 for r in sonuclar if r is True)
    reddedilen = sum(1 for r in sonuclar if r is False)

    assert basarili == 1, f"Yalnızca 1 token tüketimi başarılı olmalıydı, {basarili} oldu (Replay Attack Açığı!)"
    assert reddedilen == 9
    assert refresh_token_jti_is_revoked_db(jti) is True


def test_immediate_transaction_acquires_lock_and_commits():
    """immediate_transaction context manager'ı BEGIN IMMEDIATE ile işlem başlatır ve otomatik commit eder."""
    account_id = _hesap_olustur("5551110003")

    with immediate_transaction() as conn:
        conn.execute(
            "UPDATE profiles SET kullanici_adi = 'Updated Name' WHERE account_id = ?",
            (account_id,),
        )

    # Yeni bağlantıda güncellenen verinin commit edildiğini doğrula
    with get_connection() as conn:
        row = conn.execute("SELECT kullanici_adi FROM profiles WHERE account_id = ?", (account_id,)).fetchone()
        assert row[0] == "Updated Name"
