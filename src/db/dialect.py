"""SQLite / PostgreSQL uyum katmanı (Görev 42-2).

Sorgular tek yazım kalır (`?` yer tutucu, `ON CONFLICT`, `RETURNING`); fark yalnız bağlantı,
havuz, işlem kilidi ve şema sorgusundadır. Bu modül `src.db.core`/`baglanti`'yi import ETMEZ.

Sır kuralı: bağlantı dizesi (DSN, parola dahil) ve psycopg hata metni log'a, istisna mesajına
ya da telemetriye ASLA girmez; bağlantı hataları sabit metinli `VeritabaniBaglantiHatasi` olur.
"""
import logging
import re
import sqlite3
import threading
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Iterator, Sequence

from src.config import settings

# Genel işlem kilidi anahtarı ("CUME"): PostgreSQL'de `BEGIN IMMEDIATE` yazıcı kilidinin birebir karşılığı.
# İnce (kaynak başına) kilit sonraki adımda; bu adımda davranış SQLite ile aynı kalır.
GENEL_YAZICI_KILIDI = 0x43554D45

# Havuz arka plan iş parçacığı bağlantı hatalarını (sunucu adı, kullanıcı) log'a yazar; sır kuralı gereği kapalı.
logging.getLogger("psycopg.pool").setLevel(logging.CRITICAL)
logging.getLogger("psycopg").setLevel(logging.CRITICAL)

_PG_ONEKLERI = ("postgresql://", "postgres://", "postgresql+psycopg://")


class VeritabaniBaglantiHatasi(RuntimeError):
    """Sabit metinli bağlantı hatası; DSN ve sürücü ayrıntısı taşımaz."""


class VeritabaniMesgul(RuntimeError):
    """Yazıcı kilidi süre içinde alınamadı (Görev 55); sabit metinli, sürücü ayrıntısı taşımaz. API'de 503 + Retry-After."""

    def __init__(self) -> None:
        super().__init__("Veritabanı şu an meşgul.")


def postgres_mi() -> bool:
    url = (getattr(settings, "CUREMENU_DATABASE_URL", None) or "").strip().lower()
    return url.startswith(_PG_ONEKLERI)


def _temiz_url() -> str:
    url = settings.CUREMENU_DATABASE_URL.strip()
    return "postgresql://" + url.split("://", 1)[1] if url.lower().startswith("postgresql+psycopg://") else url


@lru_cache(maxsize=2048)
def cevir(sql: str) -> str:
    """`?` -> `%s`; tırnak ve yorum içi korunur, tüm `%` -> `%%` (psycopg yer tutucu sözdizimi)."""
    cikti: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c in ("'", '"'):
            j = i + 1
            while j < n:
                if sql[j] == c:
                    if j + 1 < n and sql[j + 1] == c:  # kaçışlı çift tırnak
                        j += 2
                        continue
                    break
                j += 1
            cikti.append(sql[i:j + 1].replace("%", "%%"))
            i = j + 1
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            j = n if j == -1 else j
            cikti.append(sql[i:j].replace("%", "%%"))
            i = j
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            j = n if j == -1 else j + 2
            cikti.append(sql[i:j].replace("%", "%%"))
            i = j
        elif c == "?":
            cikti.append("%s")
            i += 1
        elif c == "%":
            cikti.append("%%")
            i += 1
        else:
            cikti.append(c)
            i += 1
    return "".join(cikti)


class PgBaglanti:
    """`sqlite3.Connection` arayüzünün çağıranların kullandığı alt kümesi (execute/commit/rollback/close)."""

    def __init__(self, havuz, ham):
        self._havuz = havuz
        self._ham = ham

    def execute(self, sql: str, params: Sequence[Any] = ()):
        return self._ham.execute(cevir(sql), tuple(params) if params else None)

    def executemany(self, sql: str, seri):
        imlec = self._ham.cursor()
        imlec.executemany(cevir(sql), [tuple(p) for p in seri])
        return imlec

    def cursor(self):
        return _PgImlec(self._ham.cursor())

    def commit(self) -> None:
        self._ham.commit()

    def rollback(self) -> None:
        self._ham.rollback()

    def close(self) -> None:
        ham, self._ham = self._ham, None
        if ham is None:
            return
        try:
            ham.rollback()  # yarım kalan işlem havuza sızmasın
        except Exception:
            pass
        self._havuz.putconn(ham)


class _PgImlec:
    """`cursor().execute(?-sorgu)` çağrılarını da çevirir."""

    def __init__(self, ham):
        self._ham = ham

    def execute(self, sql: str, params: Sequence[Any] = ()):
        self._ham.execute(cevir(sql), tuple(params) if params else None)
        return self

    def __getattr__(self, ad):
        return getattr(self._ham, ad)


_havuzlar: dict[str, Any] = {}
_havuz_kilidi = threading.Lock()


def _havuz():
    url = _temiz_url()
    with _havuz_kilidi:
        havuz = _havuzlar.get(url)
        if havuz is None:
            from psycopg_pool import ConnectionPool

            kwargs: dict[str, Any] = {}
            if settings.CUREMENU_DB_SSLMODE:
                kwargs["sslmode"] = settings.CUREMENU_DB_SSLMODE
            if settings.CUREMENU_DB_SSLROOTCERT:
                kwargs["sslrootcert"] = settings.CUREMENU_DB_SSLROOTCERT
            havuz = ConnectionPool(
                url,
                min_size=settings.CUREMENU_DB_POOL_MIN,
                max_size=settings.CUREMENU_DB_POOL_MAX,
                kwargs=kwargs,
                open=False,
                timeout=settings.CUREMENU_DB_TIMEOUT,
            )
            try:
                havuz.open(wait=True, timeout=settings.CUREMENU_DB_TIMEOUT)
            except Exception:
                havuz.close()
                raise VeritabaniBaglantiHatasi("Veritabanına bağlanılamadı.") from None
            _havuzlar[url] = havuz
        return havuz


def havuzlari_kapat() -> None:
    """Testler ve kapanış için; ayar değişince eski havuz sızmasın."""
    with _havuz_kilidi:
        for havuz in _havuzlar.values():
            try:
                havuz.close()
            except Exception:
                pass
        _havuzlar.clear()


def pg_baglan() -> PgBaglanti:
    havuz = _havuz()
    try:
        ham = havuz.getconn(timeout=settings.CUREMENU_DB_TIMEOUT)
    except Exception:
        raise VeritabaniBaglantiHatasi("Veritabanına bağlanılamadı.") from None
    return PgBaglanti(havuz, ham)


@contextmanager
def yazici_kilidi(conn) -> Iterator[None]:
    """İşlem başında genel yazıcı kilidi: SQLite `BEGIN IMMEDIATE` / PG tek `pg_advisory_xact_lock`."""
    if isinstance(conn, PgBaglanti):
        conn._ham.execute("SELECT pg_advisory_xact_lock(%s)", (GENEL_YAZICI_KILIDI,))
    elif not conn.in_transaction:
        # Çağıranın açık işlemi varsa işlemi o sahiplenmiştir: iç içe BEGIN denenmez (eski davranış).
        # Sınır: açık işlem yalnız SELECT ile başlamışsa yazıcı kilidi yoktur (mevcut çağıranlarda böylesi bulunmadı).
        # Aksi halde kilit alınamazsa HATA verilir; kilitsiz sürmek çift harcamaya yol açardı (Görev 55, D-013).
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as hata:
            if "locked" in str(hata).lower() or "busy" in str(hata).lower():
                raise VeritabaniMesgul() from None
            raise  # disk dolu / bozuk dosya gibi gerçek hatalar "meşgul" diye gizlenmez
    yield


def tablo_sutunlari(conn, tablo: str) -> list[str]:
    """`PRAGMA table_info` yerine: tablonun sütun adları, sıra korunarak."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tablo):
        raise ValueError("Geçersiz tablo adı.")
    if isinstance(conn, PgBaglanti):
        satirlar = conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = ? ORDER BY ordinal_position",
            (tablo,),
        ).fetchall()
        return [s[0] for s in satirlar]
    return [s[1] for s in conn.execute(f"PRAGMA table_info({tablo})").fetchall()]


def eklenen_id(conn, sql: str, params: Sequence[Any] = ()) -> int:
    """`cursor.lastrowid` yerine: INSERT'e `RETURNING id` ekler (SQLite >= 3.35 ve PG)."""
    govde = sql.rstrip().rstrip(";")
    satir = conn.execute(f"{govde} RETURNING id", params).fetchone()
    return int(satir[0])
