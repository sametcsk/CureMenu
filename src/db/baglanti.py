"""Bağlantı yaşam döngüsü ve kimlik çözümü (Görev 32: `core.py`'den taşındı; davranış aynen).

Raw SQLite3 bağlantısı WAL kipinde açılır (`_connect`, Görev 31 WAL geçiş yeniden denemesi
dahil). Bu modül `src.db.core`'u import ETMEZ -- şema modülleri ve `core` bunun üstüne kurulur.
"""
import sqlite3
import time
from contextlib import contextmanager
from typing import Generator

from src.config import settings
import src.db.dialect as dialect


def _connect():
    """`CUREMENU_DATABASE_URL` doluysa PostgreSQL havuzundan, değilse SQLite dosyasından bağlantı verir."""
    if dialect.postgres_mi():
        return dialect.pg_baglan()
    return _sqlite_baglan()


def _sqlite_baglan() -> sqlite3.Connection:
    """Eşzamanlı (Concurrent) isteklerde kilitlenmeyi (Lock) önlemek için WAL modunda bağlanıyoruz."""
    conn = sqlite3.connect(
        settings.CUREMENU_DB_PATH,
        timeout=settings.CUREMENU_DB_TIMEOUT,
        check_same_thread=False,
    )
    # WAL'a geçiş kilidi busy_timeout'a rağmen hemen reddedilebilir (taze DB, eşzamanlı ilk bağlantılar): mod zaten WAL ise
    # dokunma, değilse kısa aralıklarla yeniden dene (Görev 31; anonim analytics 500'ünün kök nedeni).
    for deneme in range(100):
        try:
            if conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal":
                break
            conn.execute("PRAGMA journal_mode=WAL")
            break
        except sqlite3.OperationalError:
            if deneme == 99:
                raise
            time.sleep(0.05)
    conn.execute(f"PRAGMA busy_timeout = {int(settings.CUREMENU_DB_TIMEOUT * 1000)}")
    # FK bağlantı başınadır, SQLite varsayılanı kapalı; PG her zaman uygular (Görev 42-3a). Tek açma noktası burası:
    # `src/` altında başka SQLite bağlantısı açılamaz (`tests/test_fk_acik_42_3a.py`).
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI Dependency Injection (Bağımlılık Enjeksiyonu) için kullanılan jeneratör.
    Her HTTP isteğinde güvenli bir bağlantı açar ve istek bitince bağlantıyı kapatır.
    """
    conn = _connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_connection(conn: sqlite3.Connection = None) -> Generator[sqlite3.Connection, None, None]:
    """Mevcut bağlantıyı kullan veya yenisini oluşturup iş bitince kapat (DRY)."""
    own_conn = conn is None
    _conn = conn or _connect()
    try:
        yield _conn
    finally:
        if own_conn:
            _conn.close()


@contextmanager
def immediate_transaction(conn: sqlite3.Connection = None) -> Generator[sqlite3.Connection, None, None]:
    """Kritik yazma işlemlerini SQLite BEGIN IMMEDIATE kilidi altında atomik yürütür.

    Çoklu iş parçacığı (multi-threading) ortamında aynı anda gelen isteklerin
    çift harcama (double-spending) veya kota aşımı yapmasını kesin olarak engeller.
    """
    own_conn = conn is None
    _conn = conn or _connect()
    try:
        with dialect.yazici_kilidi(_conn):
            yield _conn
        _conn.commit()
    except Exception:
        try:
            _conn.rollback()
        except Exception:
            pass
        raise
    finally:
        if own_conn:
            _conn.close()


# Faz 1 tabloları hâlâ `telefon` ile anahtarlı, Faz 2 tabloları `account_id` ile.
# Çift-yazım penceresinde (0006 → 0007) her iki anahtar da yazılır ve çeviri tam
# burada, çağıranın bağlantısı/transaction'ı içinde yapılır.
#
# Bu çeviriyi router'lara değil veri katmanına koymak bilinçli bir karardır:
# `account_id`'yi 17 ayrı çağrı noktasından geçirmek, bir tanesinin unutulduğu
# gün sessizce yetim satır üretir. Buradan geçince unutulması imkânsızdır.
def kimlik_cozumle(conn: sqlite3.Connection, kimlik: str | None) -> str | None:
    """Telefon, e-posta **veya** `account_id` -> değişmez `account_id`.

    0007 `profiles.telefon`'u nullable bir UNIQUE kolona indirdi; artık telefonu
    olmayan hesaplar var. Yalnızca telefona bakan eski sürüm böyle bir hesapta
    sessizce `None` döner ve çağıran bunu "profil yok" sanardı -- veri kaybının
    hata vermeyen türü. Üç kolona birden bakmak bu sınıfı tümden kapatır.

    E-posta `LOWER()` ile eşleşir: adres kullanıcı için büyük/küçük harfe duyarlı
    değildir, kayıt yolu da aynı kuralı uygular (`_eposta_normalize`).

    Profili yoksa None döner -- kimlik asla uydurulmaz.
    """
    if not kimlik:
        return None
    aday = str(kimlik).strip()
    if not aday:
        return None
    row = conn.execute(
        """
        SELECT account_id FROM profiles
        WHERE account_id = ? OR telefon = ? OR LOWER(email) = LOWER(?)
        LIMIT 1
        """,
        (aday, aday, aday),
    ).fetchone()
    return row[0] if row and row[0] else None
