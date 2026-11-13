"""Görev 42-3a: SQLite'ta foreign key'ler her uygulama bağlantısında AÇIK.

PG FK'leri her zaman uygular; SQLite varsayılanda uygulamaz (`PRAGMA foreign_keys` bağlantı
başınadır, varsayılan 0). Bu dosya üç şeyi sabitler:

1. Tek bağlantı kapısından (`_sqlite_baglan`) geçen her yol FK=1 verir ve yetim satır reddedilir.
2. `src/` altında başka bir SQLite bağlantı noktası doğmaz (FK'siz yan kapı olmasın).
3. 0007 tablo yeniden inşası (SQLite resmi ALTER prosedürü) FK'yi yalnız kendi süresince kapatır;
   hata olsa da FK yeniden açılır, yetim satır varsa göç geri alınır ve veri kaybolmaz.
"""

import re
import sqlite3
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]


def _fk(conn) -> int:
    return conn.execute("PRAGMA foreign_keys").fetchone()[0]


# --- 1. Dört bağlantı yolu -------------------------------------------------------------------


def test_dort_baglanti_yolunda_fk_acik(test_db_path):
    import src.db.baglanti as baglanti

    conn = baglanti._connect()
    try:
        assert _fk(conn) == 1, "_connect"
    finally:
        conn.close()

    gen = baglanti.get_db()
    conn = next(gen)
    try:
        assert _fk(conn) == 1, "get_db"
    finally:
        gen.close()

    with baglanti.get_connection() as conn:
        assert _fk(conn) == 1, "get_connection"

    with baglanti.immediate_transaction() as conn:
        assert _fk(conn) == 1, "immediate_transaction"


def test_yetim_satir_eklemesi_reddedilir(test_db_path):
    """PRAGMA'yı okumak yetmez: FK'nin fiilen uygulandığını davranışla kanıtla."""
    import src.database as db
    from src.db.baglanti import get_connection

    db._ensure_db()
    with get_connection() as conn:
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            conn.execute(
                "INSERT INTO decision_events (decision_id, sequence_no, event_type) VALUES (?, ?, ?)",
                ("olmayan-karar", 1, "deneme"),
            )
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            conn.execute(
                "INSERT INTO interaction_logs (account_id, istek) VALUES (?, ?)",
                ("olmayan-hesap", "x"),
            )


# --- 2. Yan kapı yok ------------------------------------------------------------------------

# Yalnız bu üç dosya `sqlite3.connect` çağırabilir:
#   baglanti.py  -> tek uygulama kapısı (FK=ON burada verilir)
#   readiness.py -> salt hazırlık denetimi, yazmaz
#   retention.py -> `sqlite_yedek_al`, backup API kopyası, satır yazmaz
IZINLI_BAGLANTI_DOSYALARI = {"src/db/baglanti.py", "src/readiness.py", "src/retention.py"}


def test_src_altinda_sqlite_baglantisi_yalniz_izinli_dosyalarda():
    bulunan = {
        yol.relative_to(KOK).as_posix()
        for yol in (KOK / "src").rglob("*.py")
        if re.search(
            r"sqlite3\s*\.\s*connect\s*\(|from\s+sqlite3\s+import[^\n]*\bconnect\b",
            yol.read_text(encoding="utf-8"),
        )
    }
    assert bulunan == IZINLI_BAGLANTI_DOSYALARI, (
        "Yeni SQLite bağlantı noktası FK=ON'u atlar; `src.db.baglanti` üzerinden bağlanın. "
        f"Fazla: {sorted(bulunan - IZINLI_BAGLANTI_DOSYALARI)}, eksik: {sorted(IZINLI_BAGLANTI_DOSYALARI - bulunan)}"
    )


# --- Hesap silme FK altında -----------------------------------------------------------------


def test_hesap_silme_sonrasi_foreign_key_check_bos(test_db_path):
    import src.database as db
    from src.db.baglanti import get_connection
    from src.db.privacy import delete_account_relational_db

    db._ensure_db()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO profiles (account_id, kullanici_adi, profil_data) VALUES (?, ?, ?)",
            ("acc-fk-sil", "FK", "{}"),
        )
        conn.execute(
            "INSERT INTO clinical_decisions (decision_id, account_id) VALUES (?, ?)",
            ("karar-fk-sil", "acc-fk-sil"),
        )
        conn.execute(
            "INSERT INTO decision_events (decision_id, sequence_no, event_type) VALUES (?, ?, ?)",
            ("karar-fk-sil", 1, "deneme"),
        )
        conn.execute(
            "INSERT INTO interaction_logs (account_id, istek) VALUES (?, ?)", ("acc-fk-sil", "x")
        )
        conn.commit()

    delete_account_relational_db("acc-fk-sil")

    with get_connection() as conn:
        assert _fk(conn) == 1
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT COUNT(*) FROM profiles WHERE account_id='acc-fk-sil'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM decision_events WHERE decision_id='karar-fk-sil'").fetchone()[0] == 0


# --- 3. 0007 yeniden inşası ------------------------------------------------------------------


def _alembic_config():
    from alembic.config import Config

    config = Config()  # alembic.ini DEĞİL: fileConfig loglayıcıları kapatır (test_migration_parity notu)
    config.set_main_option("script_location", str(KOK / "alembic"))
    return config


@pytest.fixture()
def eski_semali_db(test_db_path):
    """0006 (EXPAND) sonrası, 0007 (CONTRACT) öncesi şema: `telefon` sütunlu, FK `profiles(telefon)`'a."""
    from alembic import command

    command.upgrade(_alembic_config(), "20260919_0006")
    conn = sqlite3.connect(test_db_path)
    with conn:
        conn.execute(
            "INSERT INTO profiles (telefon, kullanici_adi, profil_data, account_id) VALUES (?, ?, ?, ?)",
            ("05551112233", "Eski", "{}", "acc-eski"),
        )
        conn.execute(
            "INSERT INTO interaction_logs (telefon, account_id, kullanici_adi, sayfa, istek, cevap, tarih) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("05551112233", "acc-eski", "Eski", "Sohbet", "istek", "cevap", "2026-09-19T10:00:00"),
        )
    conn.close()
    return test_db_path


class _IzlenenBaglanti:
    """`_ensure_db`'nin bağlantısını tutar; kapanırken FK değerini kaydeder (yeniden açıldı mı?)."""

    def __init__(self, conn):
        self._conn = conn
        self.kapanista_fk = None

    def __getattr__(self, ad):
        return getattr(self._conn, ad)

    def close(self):
        self.kapanista_fk = _fk(self._conn)
        self._conn.close()


@pytest.fixture()
def izlenen_baglanti(monkeypatch):
    import src.db.baglanti as baglanti
    import src.db.core as core

    tutulan: list[_IzlenenBaglanti] = []

    def _izle():
        tutulan.append(_IzlenenBaglanti(baglanti._connect()))
        return tutulan[-1]

    monkeypatch.setattr(core, "_connect", _izle)
    return tutulan


def _telefon_sutunu_var(db_path: str, tablo: str) -> bool:
    conn = sqlite3.connect(db_path)
    try:
        return any(r[1] == "telefon" for r in conn.execute(f"PRAGMA table_info({tablo})"))
    finally:
        conn.close()


def test_0007_yolu_fk_acikken_calisir_ve_fk_acik_kalir(eski_semali_db, izlenen_baglanti):
    import src.database as db

    db.reset_db_state()
    db._ensure_db()

    assert not _telefon_sutunu_var(eski_semali_db, "interaction_logs"), "0007 koşmadı"
    assert izlenen_baglanti[0].kapanista_fk == 1
    conn = sqlite3.connect(eski_semali_db)
    try:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute(
            "SELECT COUNT(*) FROM interaction_logs WHERE account_id='acc-eski'"
        ).fetchone()[0] == 1, "göç veri kaybetti"
    finally:
        conn.close()


def test_0007_yeniden_insa_sirasinda_fk_kapali(eski_semali_db, izlenen_baglanti, monkeypatch):
    """Casus: PRAGMA transaction içinde verilirse sessizce etkisizdir; gerçekten 0 olduğu görülür."""
    import src.database as db
    import src.db.sema_kimlik as sema_kimlik

    asil = sema_kimlik._tablo_yeniden_insa
    gorulen: list[int] = []

    def _casus(cursor, *args, **kwargs):
        gorulen.append(cursor.execute("PRAGMA foreign_keys").fetchone()[0])
        return asil(cursor, *args, **kwargs)

    monkeypatch.setattr(sema_kimlik, "_tablo_yeniden_insa", _casus)
    db.reset_db_state()
    db._ensure_db()

    assert gorulen, "yeniden inşa hiç çağrılmadı"
    assert set(gorulen) == {0}
    assert izlenen_baglanti[0].kapanista_fk == 1


def test_0007_hata_enjekte_edilince_fk_yeniden_acilir(eski_semali_db, izlenen_baglanti, monkeypatch):
    import src.database as db
    import src.db.sema_kimlik as sema_kimlik

    def _patla(cursor, *args, **kwargs):
        raise RuntimeError("enjekte edilmiş hata")

    monkeypatch.setattr(sema_kimlik, "_tablo_yeniden_insa", _patla)
    db.reset_db_state()
    with pytest.raises(RuntimeError, match="enjekte"):
        db._ensure_db()

    conn = izlenen_baglanti[0]
    try:
        assert _fk(conn) == 1
        assert not conn.in_transaction
    finally:
        conn.close()
    assert _telefon_sutunu_var(eski_semali_db, "interaction_logs"), "yarım göç kalmamalı"


def test_0007_yetim_satirda_goc_geri_alinir_veri_kaybolmaz(eski_semali_db, izlenen_baglanti):
    """`account_id` dolu ama profili olmayan satır: FK ihlali -> ROLLBACK + RuntimeError, eski şema ve veri yerinde."""
    import src.database as db

    conn = sqlite3.connect(eski_semali_db)
    with conn:
        conn.execute(
            "INSERT INTO interaction_logs (telefon, account_id, kullanici_adi, sayfa, istek, cevap, tarih) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("05550000000", "acc-profilsiz", "Yetim", "Sohbet", "istek", "cevap", "2026-09-19T10:00:00"),
        )
    once = conn.execute("SELECT COUNT(*) FROM interaction_logs").fetchone()[0]
    conn.close()

    db.reset_db_state()
    with pytest.raises(RuntimeError, match="foreign_key_check"):
        db._ensure_db()

    tutulan = izlenen_baglanti[0]
    try:
        assert _fk(tutulan) == 1
        assert not tutulan.in_transaction
    finally:
        tutulan.close()

    assert _telefon_sutunu_var(eski_semali_db, "interaction_logs"), "göç geri alınmalıydı"
    conn = sqlite3.connect(eski_semali_db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM interaction_logs").fetchone()[0] == once, "veri kaybı"
    finally:
        conn.close()
