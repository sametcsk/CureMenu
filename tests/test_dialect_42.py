"""Görev 42-2: SQLite/PostgreSQL uyum katmanı (`src/db/dialect.py`).

`-m postgres` işaretli testler docker-compose.test.yml sunucusunu ister; sunucu yoksa atlanır.
Çeviri, SQLite yolu, ayar doğrulaması ve sır sızıntısı testleri sunucusuz da koşar.
"""
import logging
import threading
import time
import traceback

import pytest

from src.config import Settings, settings
from src.db import dialect
from src.db.baglanti import get_connection, immediate_transaction

postgres = pytest.mark.postgres


# --- ?→%s çevirisi ---------------------------------------------------------

@pytest.mark.parametrize(
    "girdi, beklenen",
    [
        ("SELECT * FROM t WHERE a = ? AND b = ?", "SELECT * FROM t WHERE a = %s AND b = %s"),
        ("SELECT '?' , ?", "SELECT '?' , %s"),
        ('SELECT "a?b" FROM t WHERE x = ?', 'SELECT "a?b" FROM t WHERE x = %s'),
        ("SELECT 'it''s ?' , ?", "SELECT 'it''s ?' , %s"),
        ("SELECT * FROM t WHERE n LIKE 'a%' AND x = ?", "SELECT * FROM t WHERE n LIKE 'a%%' AND x = %s"),
        ("SELECT * FROM t WHERE n LIKE ?", "SELECT * FROM t WHERE n LIKE %s"),
        ("SELECT 5 % 2, ?", "SELECT 5 %% 2, %s"),
        ("SELECT 1 -- soru ? yüzde %\nWHERE x = ?", "SELECT 1 -- soru ? yüzde %%\nWHERE x = %s"),
        ("SELECT /* ? % */ ?", "SELECT /* ? %% */ %s"),
        ("SELECT 1", "SELECT 1"),
        ("", ""),
        ("SELECT '", "SELECT '"),  # kapanmamış tırnak: çökmez, olduğu gibi bırakır
    ],
)
def test_cevir(girdi, beklenen):
    assert dialect.cevir(girdi) == beklenen


def test_cevir_sorgu_basina_onbellekli():
    dialect.cevir.cache_clear()
    dialect.cevir("SELECT ?")
    dialect.cevir("SELECT ?")
    bilgi = dialect.cevir.cache_info()
    assert (bilgi.hits, bilgi.misses) == (1, 1)


# --- SQLite yolu (değişmeden çalışır) ---------------------------------------

def test_sqlite_varsayilan_motor():
    assert dialect.postgres_mi() is False


def test_sqlite_tablo_sutunlari_ve_eklenen_id():
    with get_connection() as conn:
        conn.execute("CREATE TABLE d42 (id INTEGER PRIMARY KEY AUTOINCREMENT, ad TEXT)")
        assert dialect.tablo_sutunlari(conn, "d42") == ["id", "ad"]
        ilk = dialect.eklenen_id(conn, "INSERT INTO d42 (ad) VALUES (?)", ("a",))
        ikinci = dialect.eklenen_id(conn, "INSERT INTO d42 (ad) VALUES (?);", ("b",))
        assert (ilk, ikinci) == (1, 2)


def test_tablo_adi_enjeksiyonu_reddedilir():
    with get_connection() as conn:
        with pytest.raises(ValueError):
            dialect.tablo_sutunlari(conn, "t; DROP TABLE x")


# --- ayar doğrulaması --------------------------------------------------------

def _ayar(**kw):
    ayar = Settings(GOOGLE_API_KEY="x", **kw)
    ayar.validate_startup_security()
    return ayar


def test_ayar_postgres_disi_url_reddedilir():
    with pytest.raises(ValueError, match="postgresql"):
        _ayar(CUREMENU_DATABASE_URL="mysql://u@h/d")


def test_ayar_havuz_sinirlari():
    with pytest.raises(ValueError, match="POOL"):
        _ayar(CUREMENU_DB_POOL_MIN=5, CUREMENU_DB_POOL_MAX=2)


def test_ayar_gecersiz_sslmode():
    with pytest.raises(ValueError, match="sslmode"):
        _ayar(CUREMENU_DB_SSLMODE="yok")


def test_ayar_eski_db_path_geriye_uyumlu():
    s = _ayar(CUREMENU_DB_PATH="/tmp/x.db")
    assert s.postgres_kullaniliyor is False and s.CUREMENU_DB_PATH == "/tmp/x.db"


def test_ayar_repr_dsn_icermez():
    s = _ayar(CUREMENU_DATABASE_URL="postgresql://u:SIRPAROLA42@h/d")
    assert s.postgres_kullaniliyor is True
    assert "SIRPAROLA42" not in repr(s) and "SIRPAROLA42" not in str(s)


# --- sır sızıntısı -----------------------------------------------------------

def test_baglanti_hatasi_dsn_ve_surucu_metnini_sizdirmaz(monkeypatch, caplog):
    dsn = "postgresql://kullanici42:SIRPAROLA42@127.0.0.1:1/gizlidb42"
    monkeypatch.setattr(settings, "CUREMENU_DATABASE_URL", dsn)
    monkeypatch.setattr(settings, "CUREMENU_DB_TIMEOUT", 2)
    monkeypatch.setattr(settings, "CUREMENU_DB_SSLMODE", "disable")
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(dialect.VeritabaniBaglantiHatasi) as hata:
            dialect.pg_baglan()
    dialect.havuzlari_kapat()
    cikti = str(hata.value) + "".join(traceback.format_exception(hata.value)) + caplog.text
    for gizli in ("SIRPAROLA42", "kullanici42", "gizlidb42", "127.0.0.1"):
        assert gizli not in cikti


# --- PostgreSQL --------------------------------------------------------------

@postgres
def test_pg_yer_tutucu_ve_yuzde(pg_ayar):
    conn = dialect.pg_baglan()
    try:
        satir = conn.execute("SELECT ?::int, 'a%b' LIKE 'a%', 7 % 4", (5,)).fetchone()
        assert tuple(satir) == (5, True, 3)
    finally:
        conn.close()


@postgres
def test_pg_tablo_sutunlari_ve_eklenen_id(pg_ayar):
    conn = dialect.pg_baglan()
    try:
        conn.execute("DROP TABLE IF EXISTS d42")
        conn.execute("CREATE TABLE d42 (id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY, ad TEXT)")
        assert dialect.tablo_sutunlari(conn, "d42") == ["id", "ad"]
        assert dialect.eklenen_id(conn, "INSERT INTO d42 (ad) VALUES (?)", ("a",)) == 1
        assert dialect.eklenen_id(conn, "INSERT INTO d42 (ad) VALUES (?)", ("b",)) == 2
        conn.commit()
    finally:
        conn.close()


@postgres
def test_pg_close_yarim_islemi_havuza_sizdirmaz(pg_ayar):
    conn = dialect.pg_baglan()
    conn.execute("DROP TABLE IF EXISTS d42_rb")
    conn.execute("CREATE TABLE d42_rb (x INT)")
    conn.commit()
    conn.execute("INSERT INTO d42_rb VALUES (1)")
    conn.close()  # commit YOK
    kontrol = dialect.pg_baglan()
    try:
        assert kontrol.execute("SELECT count(*) FROM d42_rb").fetchone()[0] == 0
    finally:
        kontrol.close()


@postgres
def test_pg_immediate_transaction_hata_geri_alir(pg_ayar):
    with get_connection() as conn:
        conn.execute("DROP TABLE IF EXISTS d42_t")
        conn.execute("CREATE TABLE d42_t (x INT)")
        conn.commit()
    with pytest.raises(RuntimeError):
        with immediate_transaction() as conn:
            conn.execute("INSERT INTO d42_t VALUES (1)")
            raise RuntimeError("iptal")
    with get_connection() as conn:
        assert conn.execute("SELECT count(*) FROM d42_t").fetchone()[0] == 0


# --- iki motorda kilit paralelliği ------------------------------------------

@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=postgres)])
def motor(request):
    if request.param == "postgres":
        request.getfixturevalue("pg_ayar")
    return request.param


def _sayac_tablosu(motor):
    with get_connection() as conn:
        if motor == "postgres":
            conn.execute("DROP TABLE IF EXISTS d42_sayac")
        conn.execute("CREATE TABLE d42_sayac (id INTEGER PRIMARY KEY, n INTEGER NOT NULL)")
        conn.execute("INSERT INTO d42_sayac (id, n) VALUES (1, 0)")
        conn.commit()


def test_yazici_kilidi_okuma_degistirme_yazma_kaybi_olmaz(motor):
    """N iş parçacığı oku→bekle→yaz yapar; kilit varsa güncelleme kaybı yok, sonuç tam N."""
    _sayac_tablosu(motor)
    n_is = 8
    hatalar: list[BaseException] = []

    def is_parcasi():
        try:
            with immediate_transaction() as conn:
                n = conn.execute("SELECT n FROM d42_sayac WHERE id = 1").fetchone()[0]
                time.sleep(0.02)
                conn.execute("UPDATE d42_sayac SET n = ? WHERE id = 1", (n + 1,))
        except BaseException as e:  # noqa: BLE001
            hatalar.append(e)

    parcalar = [threading.Thread(target=is_parcasi) for _ in range(n_is)]
    for p in parcalar:
        p.start()
    for p in parcalar:
        p.join(60)
    assert not hatalar
    with get_connection() as conn:
        assert conn.execute("SELECT n FROM d42_sayac WHERE id = 1").fetchone()[0] == n_is


def test_yazici_kilidi_ikinci_islemi_bekletir(motor):
    """İlk işlem kilidi tutarken ikincisi içeri giremez; ilk bitince girer (sıra: a_giris, a_cikis, b_giris)."""
    _sayac_tablosu(motor)
    olaylar: list[str] = []
    a_icerde = threading.Event()

    def a():
        with immediate_transaction():
            olaylar.append("a_giris")
            a_icerde.set()
            time.sleep(0.5)
            olaylar.append("a_cikis")

    def b():
        a_icerde.wait(10)
        with immediate_transaction():
            olaylar.append("b_giris")

    ta, tb = threading.Thread(target=a), threading.Thread(target=b)
    ta.start()
    tb.start()
    ta.join(30)
    tb.join(30)
    assert olaylar == ["a_giris", "a_cikis", "b_giris"]
