"""Core database connection, lifecycle, and schema initialization for CureMenu.

Implements raw SQLite3 connection management with WAL pragma and the
central _ensure_db table/index creation routine.
"""
from contextlib import contextmanager
import logging
import sqlite3
import time
import uuid
from typing import Generator

from src.config import settings
from src.db.baglanti import (  # noqa: F401  -- geriye uyumlu yeniden ihraç (Görev 32)
    _connect,
    get_connection,
    get_db,
    immediate_transaction,
    kimlik_cozumle,
)
from src.db.sema_tablolar import (  # noqa: F401  -- geriye uyumlu yeniden ihraç (Görev 32)
    _CORE_FOODS_DDL,
    _CORE_FOODS_INDEKSLERI,
    _FAZ0007_SEMA,
    _VERIFIED_RECIPES_DDL,
    _VERIFIED_RECIPES_INDEKSLERI,
    _faz0007_tablolari_yarat,
    _tablo_kolonlari,
    _tablo_yeniden_insa,
)

logger = logging.getLogger("healmenu.db.core")

_db_initialized = False


def reset_db_state() -> None:
    """Reset the module-level database initialization flag.
    Used by tests and fixtures to force table recreation in fresh test databases.
    """
    global _db_initialized
    _db_initialized = False


def _faz2_kimlik_ve_ticarilesme(cursor: sqlite3.Cursor) -> None:
    """Faz 2 şeması: kimlik genişletmesi (EXPAND) + hedef/abonelik/kota tabloları.

    Bu adım **yalnızca ekler**. `profiles.telefon` fiziksel birincil anahtar olarak
    yerinde kalır ve hiçbir çocuk tablo değişmez, yani sıfır yıkıcı işlem ve sıfır
    kesinti. `account_id` bu turda mantıksal anahtardır; fiziksel takas (CONTRACT)
    ayrı bir revizyondur.

    `alembic/versions/20260918_0005_*.py` ile **birebir aynı şemayı** üretmek
    zorundadır — parite `tests/test_migration_parity.py` tarafından zorlanır.
    """
    # EXPAND: SQLite'ta ADD COLUMN O(1)'dir, tablo yeniden yazılmaz.
    for kolon, tanim in (("account_id", "TEXT"), ("email", "TEXT")):
        try:
            cursor.execute(f"ALTER TABLE profiles ADD COLUMN {kolon} {tanim}")
        except sqlite3.OperationalError:
            logger.debug("Column %s already exists, skipping", kolon)

    # Mevcut satırlara değişmez bir kimlik ver. `WHERE account_id IS NULL` sayesinde
    # tekrar çalıştırmak güvenlidir; UUID Python tarafında üretilir çünkü SQLite'ın
    # randomblob/hex çıktısı UUID biçimi vermez.
    eksik = cursor.execute(
        "SELECT telefon FROM profiles WHERE account_id IS NULL"
    ).fetchall()
    if eksik:
        cursor.executemany(
            "UPDATE profiles SET account_id = ? WHERE telefon = ? AND account_id IS NULL",
            [(str(uuid.uuid4()), row[0]) for row in eksik],
        )

    # SQLite'ta UNIQUE indeks birden fazla NULL'a izin verir; e-postası olmayan beta
    # kullanıcıları bu yüzden sorunsuz yaşar.
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_account_id ON profiles (account_id)"
    )
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_email ON profiles (email)"
    )

    # Türetilmiş metabolik hedefler. Biyometri burada DEĞİL, `profil_data` JSON'unda
    # durur — kopyalamak iki gerçek kaynak yaratır ve bayat kiloyla hesaplanmış bir
    # kalori hedefi gösterilmesine yol açar. Burası önbellek ve denetim izidir.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            hedef_kodu TEXT,
            aktivite_duzeyi TEXT,
            bmr_kcal REAL,
            tdee_kcal REAL,
            hedef_kcal REAL,
            protein_g REAL,
            karbonhidrat_g REAL,
            yag_g REAL,
            makro_profili TEXT,
            hesaplanabilir INTEGER NOT NULL DEFAULT 0,
            engel_nedeni_json TEXT,
            formul_versiyonu TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_user_goals_account_target
        ON user_goals (account_id, target_key)
    """)

    # Abonelik. Yalnızca iyzico'nun opak referansları tutulur; kart numarası, son
    # kullanma, CVC, BIN veya kart sahibi adı asla bu veritabanına girmez.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users_premium (
            account_id TEXT PRIMARY KEY,
            tier TEXT NOT NULL DEFAULT 'free',
            abonelik_durumu TEXT NOT NULL DEFAULT 'active',
            iyzico_customer_ref TEXT,
            iyzico_subscription_ref TEXT,
            baslangic_at TEXT,
            bitis_at TEXT,
            iptal_at TEXT,
            updated_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_users_premium_durum_bitis
        ON users_premium (abonelik_durumu, bitis_at)
    """)

    # Kota sayaçları. Dönem içinde yerinde güncellenir (olay başına satır değil),
    # sıfırlama tembeldir — tüketimden hemen önce süresi geçmişse sıfırlanır.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_quotas (
            account_id TEXT PRIMARY KEY,
            donem_baslangic TEXT NOT NULL,
            sifirlanma_tarihi TEXT NOT NULL,
            chat_sayaci INTEGER NOT NULL DEFAULT 0,
            plan_sayaci INTEGER NOT NULL DEFAULT 0,
            lab_scan_sayaci INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)


# Faz 1 tablolarının hepsi ve her birinin 0006'da (EXPAND) kazandığı indeks.
# UNIQUE olanlar bugünkü telefon bazlı UNIQUE kısıtların account_id karşılığıdır:
# telefon <-> account_id birebir olduğu için bugün ihlal üretemezler, ama çift-yazım
# yanlış bir account_id yazarsa bunu sessizce geçirmek yerine yüksek sesle kırarlar.
_FAZ0006_TABLOLAR: tuple[tuple[str, str], ...] = (
    (
        "interaction_logs",
        "CREATE INDEX IF NOT EXISTS idx_interaction_logs_account_id "
        "ON interaction_logs (account_id)",
    ),
    (
        "clinical_decisions",
        "CREATE INDEX IF NOT EXISTS idx_clinical_decisions_account_id "
        "ON clinical_decisions (account_id)",
    ),
    (
        "daily_macros",
        "CREATE INDEX IF NOT EXISTS idx_daily_macros_account_tarih "
        "ON daily_macros (account_id, tarih)",
    ),
    (
        "saved_artifacts",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_saved_artifacts_account "
        "ON saved_artifacts (account_id, target_key, artifact_type)",
    ),
    (
        "media_assets",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_media_assets_account "
        "ON media_assets (account_id, target_key, media_type)",
    ),
    (
        "dietitians",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dietitians_account_id "
        "ON dietitians (account_id)",
    ),
    (
        "dietitian_clients",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_dietitian_clients_account "
        "ON dietitian_clients (dietitian_id, account_id, target_key)",
    ),
)


def _faz0006_kimlik_genisletme(cursor: sqlite3.Cursor) -> None:
    """Faz 1 tablolarını `account_id` ile genişletir ve geri doldurur (EXPAND + BACKFILL).

    0005 yalnızca `profiles`'ı genişletmişti; kalan yedi tablo hâlâ telefonla
    anahtarlıydı. Bu adım da **yalnızca ekler**: kolon nullable, telefon kolonu ve
    telefon indeksleri yerinde kalır, hiçbir tablo yeniden yazılmaz. Fiziksel
    anahtar takası (CONTRACT) ayrı bir revizyondur (0007).

    Geri doldurma tek bir ilişkisel UPDATE'tir — 0005'teki UUID üretimi Python
    döngüsü gerektiriyordu, burada kimlik zaten `profiles`'ta mevcut.

    `profiles`'ta karşılığı olmayan satırlar (yetim) **silinmez**: bir göç adımı
    veri silmez. Yalnızca sayılır ve loglanır. Log'a satırın kendisi değil sadece
    adet girer (zero-PHI).

    `alembic/versions/20260919_0006_*.py` ile birebir aynı şemayı üretmek
    zorundadır — parite `tests/test_migration_parity.py` tarafından zorlanır.
    """
    for tablo, indeks_sql in _FAZ0006_TABLOLAR:
        # Yeni kurulumlarda tablolar zaten 0007 şeklinde doğar, yani taşınacak bir
        # `telefon` kolonu yoktur. Bu adım yalnızca göç öncesi kurulmuş bir
        # veritabanı için anlamlıdır.
        if "telefon" not in _tablo_kolonlari(cursor, tablo):
            continue

        try:
            cursor.execute(f"ALTER TABLE {tablo} ADD COLUMN account_id TEXT")
        except sqlite3.OperationalError:
            logger.debug("Column account_id already exists in %s, skipping", tablo)

        cursor.execute(
            f"UPDATE {tablo} SET account_id = "
            f"(SELECT p.account_id FROM profiles p WHERE p.telefon = {tablo}.telefon) "
            f"WHERE account_id IS NULL"
        )
        cursor.execute(indeks_sql)

        yetim = cursor.execute(
            f"SELECT COUNT(*) FROM {tablo} WHERE account_id IS NULL"
        ).fetchone()[0]
        if yetim:
            logger.warning(
                "0006 geri doldurma: %s tablosunda profili olmayan %d satir kaldi",
                tablo,
                yetim,
            )


def _faz0007_kimlik_daraltma(cursor: sqlite3.Cursor) -> None:
    """`telefon` kolonunu düşürür ve tabloları `account_id` üzerine yeniden inşa eder.

    SQLite'ta `ALTER COLUMN` ve birincil anahtar değişimi yoktur; her tablo
    `CREATE yeni -> INSERT SELECT -> DROP eski -> RENAME` ile yeniden yazılır.

    Yeni kurulumlarda hiçbir şey yapmaz: tablolar zaten `_FAZ0007_SEMA` şeklinde
    doğduğu için taşınacak `telefon` kolonu yoktur. Yalnızca göç öncesi kurulmuş
    bir geliştirici veritabanını bugünün şemasına getirir.

    Kimliksiz satır bulursa **durur, silmez**. 0006 yetimleri zaten sayıp
    raporladı; göç adımının işi ölçmek, veri yok etmek değil.

    `alembic/versions/20260920_0007_*.py` ile birebir aynı şemayı üretmek
    zorundadır -- parite `tests/test_migration_parity.py` tarafından zorlanır.
    """
    daraltilacak = [
        (ad, ddl, indeksler)
        for ad, ddl, indeksler in _FAZ0007_SEMA
        if "telefon" in _tablo_kolonlari(cursor, ad)
    ]
    # `profiles` hâlâ telefon taşır; onu ayıran şey kolon değil, birincil anahtar.
    profiles_pk = [
        row[1] for row in cursor.execute("PRAGMA table_info(profiles)") if row[5]
    ]
    daraltilacak = [
        (ad, ddl, indeksler)
        for ad, ddl, indeksler in daraltilacak
        if ad != "profiles" or profiles_pk != ["account_id"]
    ]
    if not daraltilacak:
        return

    # Yeniden inşa sırasında SQLite, RENAME'i diğer tabloların FK göndermelerine
    # yansıtmaya çalışır ve `profiles` geçici olarak yokken hata verir. Eski
    # davranış bu yeniden yazımı hiç yapmaz -- SQLite'ın kendi tablo değiştirme
    # reçetesi. Çocuklar önce, `profiles` en son inşa edilir; eski çocuk şemaları
    # `profiles(telefon)`'a FK tutuyor.
    cursor.execute("PRAGMA legacy_alter_table=ON")
    try:
        sirali = sorted(daraltilacak, key=lambda kayit: kayit[0] == "profiles")
        for ad, ddl, indeksler in sirali:
            _tablo_yeniden_insa(cursor, ad, ddl, indeksler)
    finally:
        cursor.execute("PRAGMA legacy_alter_table=OFF")


def _faz0008_tarif_provenansi(cursor: sqlite3.Cursor) -> None:
    """`verified_recipes`'i 0008 şekline taşır: uzman adı zorunlu olmaktan çıkar.

    Yeni kurulumlarda hiçbir şey yapmaz -- tablo zaten `_VERIFIED_RECIPES_DDL`
    şeklinde doğar. Yalnızca 0004 şemasıyla kurulmuş bir veritabanını bugüne
    getirir.

    `icerik_kaynagi` tek başına `ALTER TABLE ADD COLUMN` ile eklenebilirdi, ama
    `onaylayan_uzman`'ın NOT NULL kısıtını düşürmek SQLite'ta yeniden inşa
    gerektiriyor; ikisini tek adımda yapmak tabloyu iki kez yazmaktan ucuz.

    `alembic/versions/20260921_0008_*.py` ile birebir aynı şemayı üretmek
    zorundadır -- parite `tests/test_migration_parity.py` tarafından zorlanır.
    """
    kolonlar = _tablo_kolonlari(cursor, "verified_recipes")
    if not kolonlar:
        return

    uzman_not_null = any(
        row[1] == "onaylayan_uzman" and row[3]
        for row in cursor.execute("PRAGMA table_info(verified_recipes)")
    )
    if "icerik_kaynagi" in kolonlar and not uzman_not_null:
        return

    _tablo_yeniden_insa(
        cursor, "verified_recipes", _VERIFIED_RECIPES_DDL, _VERIFIED_RECIPES_INDEKSLERI
    )


def _faz0009_besin_detay_json(cursor: sqlite3.Cursor) -> None:
    """`verified_recipes` tablosuna `besin_detay_json` kolonunu ekler (Faz 3).

    Yeni kurulumlarda tablo zaten `_VERIFIED_RECIPES_DDL` ile bu kolona sahip
    olarak doğar. Bu fonksiyon 0008 veya öncesinden gelen mevcut bir veritabanına
    kolonu ekler.

    `alembic/versions/20260922_0009_*.py` ile birebir aynı şemayı üretmek
    zorundadır -- parite `tests/test_migration_parity.py` tarafından zorlanır.
    """
    kolonlar = _tablo_kolonlari(cursor, "verified_recipes")
    if not kolonlar or "besin_detay_json" in kolonlar:
        return

    cursor.execute(
        "ALTER TABLE verified_recipes ADD COLUMN besin_detay_json TEXT NOT NULL DEFAULT '{}'"
    )


# Öğün durumu. Satır yokluğu "girilmedi" demektir ve bilerek saklanmaz: varsayılanı
# yazmak, girilmemiş bir öğünün bir gün "yemedim" okunmasının kapısını açardı.
_MEAL_STATUS_DDL = """
    CREATE TABLE IF NOT EXISTS meal_status (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL,
        target_key TEXT NOT NULL,
        plan_ref TEXT NOT NULL,
        gun INTEGER NOT NULL,
        ogun TEXT NOT NULL,
        durum TEXT NOT NULL CHECK (durum IN ('yedim', 'farkli', 'yemedim')),
        updated_at TEXT NOT NULL
    )
"""
_MEAL_STATUS_INDEKSI = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_meal_status_slot "
    "ON meal_status (account_id, target_key, plan_ref, gun, ogun)"
)

# Diyetisyen onayı ve hesap zinciri kolonları. `onaylanan_hedef_kcal`, onaylanan
# sayının kendisidir: biyometri değişip yeni hesap farklı çıkarsa onay kendiliğinden
# düşer, eski onay yeni bir sayıyı aktifleştiremez.
_USER_GOALS_0011_KOLONLARI: tuple[tuple[str, str], ...] = (
    ("hiz_kodu", "TEXT"),
    ("hedef_farki_kcal", "REAL"),
    ("onay_durumu", "TEXT NOT NULL DEFAULT 'aktif'"),
    ("onaylanan_hedef_kcal", "REAL"),
    ("onaylayan_dietitian_id", "TEXT"),
    ("onay_at", "TEXT"),
)


def _faz0011_ogun_durumu_ve_hedef_onayi(cursor: sqlite3.Cursor) -> None:
    """`meal_status` tablosunu ve `user_goals` onay kolonlarını ekler.

    `alembic/versions/20260930_0011_*.py` ile aynı şemayı üretmek zorundadır.
    """
    cursor.execute(_MEAL_STATUS_DDL)
    if "tarih" not in _tablo_kolonlari(cursor, "meal_status"):
        # 0018 sonrası eski (gün indeksli) benzersizlik geri gelmemeli: tarihli satırlar onu ihlal eder.
        cursor.execute(_MEAL_STATUS_INDEKSI)
    kolonlar = _tablo_kolonlari(cursor, "user_goals")
    for kolon, tanim in _USER_GOALS_0011_KOLONLARI:
        if kolon not in kolonlar:
            cursor.execute(f"ALTER TABLE user_goals ADD COLUMN {kolon} {tanim}")


# Günlük beslenme bütçesi (Görev 23a). `alembic/versions/20261006_0015_*.py` ile AYNI şema.
# `budget_portions.oran` alt sınırı (%70) veritabanı düzeyinde de zorlanır: uygulama katmanı
# bir hata yapsa bile %70'in altına küçültme yazılamaz.
_BUTCE_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS budget_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL,
        target_key TEXT NOT NULL,
        tarih TEXT NOT NULL,
        ad TEXT NOT NULL,
        kalori REAL,
        sodyum_mg REAL,
        yaklasik INTEGER NOT NULL DEFAULT 0,
        kaynak TEXT NOT NULL CHECK (kaynak IN ('atistirmalik', 'plan_disi')),
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_budget_items_gun ON budget_items (account_id, target_key, tarih)",
    """
    CREATE TABLE IF NOT EXISTS budget_suggestions (
        oneri_id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL,
        target_key TEXT NOT NULL,
        tarih TEXT NOT NULL,
        plan_ref TEXT,
        tur TEXT NOT NULL CHECK (tur IN ('porsiyon_kucult', 'yemek_degistir', 'bilgi')),
        payload_json TEXT NOT NULL,
        durum TEXT NOT NULL DEFAULT 'bekliyor' CHECK (durum IN ('bekliyor', 'uygulandi')),
        olusturma_at TEXT NOT NULL,
        son_gecerlilik_at TEXT NOT NULL,
        uygulama_at TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_budget_suggestions_hesap ON budget_suggestions (account_id, target_key, tarih)",
    """
    CREATE TABLE IF NOT EXISTS budget_portions (
        account_id TEXT NOT NULL,
        target_key TEXT NOT NULL,
        plan_ref TEXT NOT NULL,
        gun INTEGER NOT NULL,
        ogun TEXT NOT NULL,
        oran REAL NOT NULL CHECK (oran >= 0.7 AND oran <= 1.0),
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_portions_slot "
    "ON budget_portions (account_id, target_key, plan_ref, gun, ogun)",
    """
    CREATE TABLE IF NOT EXISTS budget_habits (
        habit_id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL,
        target_key TEXT NOT NULL,
        ad TEXT NOT NULL,
        kalori REAL,
        sodyum_mg REAL,
        saat_dilimi TEXT NOT NULL CHECK (saat_dilimi IN ('sabah', 'ogle', 'aksam', 'gece')),
        siklik TEXT NOT NULL CHECK (siklik IN ('her_gun', 'hafta_ici', 'hafta_sonu')),
        onay_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_budget_habits_hesap ON budget_habits (account_id, target_key)",
    """
    CREATE TABLE IF NOT EXISTS budget_overrides (
        account_id TEXT NOT NULL,
        target_key TEXT NOT NULL,
        alan TEXT NOT NULL CHECK (alan IN ('sodyum_mg_ust', 'eklenmis_seker_g_ust', 'potasyum_mg_ust')),
        deger REAL NOT NULL CHECK (deger > 0),
        dietitian_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (account_id, target_key, alan)
    )
    """,
)


def _faz0016_makro_ek(cursor: sqlite3.Cursor) -> None:
    """`daily_macros.ek` (Görev 23b): kullanıcı "plandaki öğüne EK olarak yedim" dediyse 1.

    `alembic/versions/20261007_0016_*.py` ile AYNI şemayı üretmek zorundadır."""
    if "ek" not in _tablo_kolonlari(cursor, "daily_macros"):
        cursor.execute("ALTER TABLE daily_macros ADD COLUMN ek INTEGER NOT NULL DEFAULT 0")


def _faz0017_mineraller(cursor: sqlite3.Cursor) -> None:
    """Potasyum/fosfor (Görev 23a-2): `core_foods` (mg/100 g), `verified_recipes` (porsiyon başı mg) ve
    `budget_items` (+ besin kaynağı). Boş = ölçülmedi/bilinmiyor, ASLA 0 değil.

    `alembic/versions/20261008_0017_*.py` ile AYNI şemayı üretmek zorundadır."""
    for tablo, kolonlar in _FAZ0017_KOLONLARI.items():
        mevcut = _tablo_kolonlari(cursor, tablo)
        for kolon, tanim in kolonlar:
            if kolon not in mevcut:
                cursor.execute(f"ALTER TABLE {tablo} ADD COLUMN {kolon} {tanim}")


_FAZ0017_KOLONLARI: dict[str, tuple[tuple[str, str], ...]] = {
    "core_foods": (("potasyum_100g", "REAL"), ("fosfor_100g", "REAL")),
    "verified_recipes": (("potasyum_mg", "REAL"), ("fosfor_mg", "REAL"), ("mineral_kaynagi", "TEXT")),
    "budget_items": (("potasyum_mg", "REAL"), ("fosfor_mg", "REAL"), ("besin_kaynagi", "TEXT")),
}


# Tarihli öğün durumu + "yedim" anındaki besin anlık görüntüsü (Görev 23c).
# `alembic/versions/20261014_0018_*.py` ile AYNI şema. Boş = bilinmiyor, 0 değil.
_FAZ0018_MEAL_STATUS_KOLONLARI: tuple[tuple[str, str], ...] = (
    ("tarih", "TEXT"),
    ("tarih_kaynagi", "TEXT NOT NULL DEFAULT 'eski_kayit'"),
    ("ogun_adi", "TEXT"),
    ("kcal", "REAL"),
    ("sodyum_mg", "REAL"),
    ("potasyum_mg", "REAL"),
    ("fosfor_mg", "REAL"),
    ("besin_bayraklari_json", "TEXT"),
    ("tarif_ref", "TEXT"),
    ("besin_kaynagi", "TEXT"),
    ("porsiyon_orani", "REAL"),
)


def _faz0018_ogun_durumu_tarih(cursor: sqlite3.Cursor) -> None:
    """`meal_status.tarih` + besin anlık görüntüsü; benzersizlik (plan_ref, tarih, ogun)."""
    mevcut = _tablo_kolonlari(cursor, "meal_status")
    for kolon, tanim in _FAZ0018_MEAL_STATUS_KOLONLARI:
        if kolon not in mevcut:
            cursor.execute(f"ALTER TABLE meal_status ADD COLUMN {kolon} {tanim}")
    cursor.execute("DROP INDEX IF EXISTS idx_meal_status_slot")
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_meal_status_slot_tarih "
        "ON meal_status (account_id, target_key, plan_ref, tarih, ogun)"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_meal_status_tarih ON meal_status (account_id, target_key, tarih)")


def _faz0015_butce(cursor: sqlite3.Cursor) -> None:
    for ifade in _BUTCE_DDL:
        # 0019 sonrası eski (gün indeksli) porsiyon benzersizliği geri gelmemeli: tarihli satırlar onu ihlal eder.
        if "idx_budget_portions_slot " in ifade and "tarih" in _tablo_kolonlari(cursor, "budget_portions"):
            continue
        cursor.execute(ifade)


def _faz0019_porsiyon_tarih(cursor: sqlite3.Cursor) -> None:
    """`budget_portions.tarih` (Görev 23c): onaylı porsiyon yalnız o tarih için. Mevcut satır 'eski_kayit' (hesaba girmez).

    `alembic/versions/20261014_0019_*.py` ile AYNI şemayı üretmek zorundadır."""
    mevcut = _tablo_kolonlari(cursor, "budget_portions")
    for kolon, tanim in (("tarih", "TEXT"), ("tarih_kaynagi", "TEXT NOT NULL DEFAULT 'eski_kayit'")):
        if kolon not in mevcut:
            cursor.execute(f"ALTER TABLE budget_portions ADD COLUMN {kolon} {tanim}")
    cursor.execute("DROP INDEX IF EXISTS idx_budget_portions_slot")
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_portions_slot_tarih "
        "ON budget_portions (account_id, target_key, plan_ref, tarih, ogun)"
    )


def _ensure_db() -> None:
    """Sunucu kalkarken veritabanı tablolarımızı sadece bir kez (singleton) initialize ediyoruz."""
    global _db_initialized
    if _db_initialized:
        return
    conn = _connect()
    cursor = conn.cursor()

    # `profiles`, `interaction_logs`, `clinical_decisions`, `daily_macros`,
    # `saved_artifacts`, `media_assets`, `dietitians` ve `dietitian_clients`
    # tek bir yerden -- `_FAZ0007_SEMA` -- doğar.
    _faz0007_tablolari_yarat(cursor)

    # Geriye dönük uyumluluk (migration)
    try:
        cursor.execute("ALTER TABLE profiles ADD COLUMN sifre_hash TEXT")
    except sqlite3.OperationalError:
        logger.debug("Column sifre_hash already exists, skipping")

    try:
        cursor.execute("ALTER TABLE interaction_logs ADD COLUMN metadata TEXT")
    except sqlite3.OperationalError:
        logger.debug("Column metadata already exists in interaction_logs, skipping")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS icd11_cache (
            cache_key TEXT PRIMARY KEY,
            sonuc TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS decision_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            decision_id TEXT,
            sequence_no INTEGER,
            event_type TEXT,
            component TEXT,
            status TEXT,
            metadata TEXT,
            created_at TEXT,
            FOREIGN KEY (decision_id) REFERENCES clinical_decisions(decision_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS revoked_refresh_tokens (
            jti_hash TEXT PRIMARY KEY,
            expires_at INTEGER NOT NULL,
            revoked_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # KVKK rıza kaydı (Görev 21c): YALNIZ EKLEME. Geri alma = granted=0 yeni satır; güncel durum,
    # (user_id, consent_type, member_id) için en yüksek id'li satırdır. `user_id` = account_id.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS consent_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            consent_type TEXT NOT NULL CHECK (consent_type IN
                ('aydinlatma_okundu', 'kullanim_kosullari', 'saglik', 'yurtdisi', 'aile_beyan')),
            version TEXT NOT NULL,
            granted INTEGER NOT NULL CHECK (granted IN (0, 1)),
            created_at TEXT NOT NULL,
            member_id TEXT,
            source TEXT NOT NULL CHECK (source IN ('kayit', 'profil', 'ayarlar'))
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_consent_records_user "
        "ON consent_records (user_id, consent_type, member_id, id)"
    )
    cursor.execute(
        "CREATE TRIGGER IF NOT EXISTS consent_records_no_update "
        "BEFORE UPDATE ON consent_records "
        "BEGIN SELECT RAISE(ABORT, 'consent_records yalniz eklemelidir'); END"
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS analytics_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anonymous_user_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            event_name TEXT NOT NULL,
            screen TEXT,
            feature TEXT,
            event_time TEXT NOT NULL,
            active_duration_ms INTEGER,
            app_version TEXT,
            research_cohort TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}'
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_analytics_events_user_time
        ON analytics_events (anonymous_user_id, event_time)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_analytics_events_name_time
        ON analytics_events (event_name, event_time)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_revoked_refresh_tokens_expires_at
        ON revoked_refresh_tokens(expires_at)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS llm_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            request_id TEXT,
            conversation_id TEXT,
            anon_user_id TEXT,
            feature TEXT,
            provider TEXT,
            model TEXT,
            graph_used INTEGER DEFAULT 0,
            node TEXT,
            input_tokens INTEGER DEFAULT 0,
            output_tokens INTEGER DEFAULT 0,
            total_tokens INTEGER DEFAULT 0,
            cached_tokens INTEGER DEFAULT 0,
            image_input INTEGER DEFAULT 0,
            image_count INTEGER DEFAULT 0,
            call_count INTEGER DEFAULT 1,
            latency_ms INTEGER DEFAULT 0,
            success INTEGER DEFAULT 1,
            retry_count INTEGER DEFAULT 0,
            estimated_cost REAL,
            currency TEXT
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_llm_usage_feature_ts
        ON llm_usage (feature, ts)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_llm_usage_user_ts
        ON llm_usage (anon_user_id, ts)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expert_rules (
            rule_id TEXT PRIMARY KEY,
            kural_turu TEXT NOT NULL,
            tetikleyici_alan TEXT NOT NULL,
            tetikleyici_aliases_json TEXT NOT NULL DEFAULT '[]',
            ingredient_group TEXT,
            risk_terms_json TEXT NOT NULL DEFAULT '[]',
            severity TEXT NOT NULL DEFAULT 'medium',
            mesaj TEXT NOT NULL,
            kaynak_json TEXT NOT NULL DEFAULT '{}',
            onaylayan_uzman TEXT NOT NULL,
            yururluk_at TEXT,
            aktif INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_expert_rules_alan_aktif
        ON expert_rules (tetikleyici_alan, aktif)
    """)

    cursor.execute(_VERIFIED_RECIPES_DDL)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_verified_recipes_kategori_aktif
        ON verified_recipes (kategori, aktif)
    """)

    cursor.execute(_CORE_FOODS_DDL)
    for indeks_sql in _CORE_FOODS_INDEKSLERI:
        cursor.execute(indeks_sql)

    _faz2_kimlik_ve_ticarilesme(cursor)

    # Sıra önemli: 0006'nın geri doldurması `profiles.account_id`'yi okur, onu da
    # yukarıdaki 0005 adımı üretir. Ters sırada yeni profiller yetim görünürdü.
    _faz0006_kimlik_genisletme(cursor)

    # 0007 daraltması 0006'nın geri doldurmasına dayanır: her satırın kimliği
    # olmadan `account_id NOT NULL` uygulanamaz.
    _faz0007_kimlik_daraltma(cursor)

    # 0008 tarif provenansını ayırır. Kimlik göçünden sonra gelir: ikisi farklı
    # tablolara dokunur, ama sıranın sabit olması şemanın tek bir okunuşu olmasını
    # sağlar.
    _faz0008_tarif_provenansi(cursor)

    # 0009 besin_detay_json kolonunu ekler (Faz 3).
    _faz0009_besin_detay_json(cursor)

    _faz0011_ogun_durumu_ve_hedef_onayi(cursor)

    _faz0015_butce(cursor)

    _faz0016_makro_ek(cursor)

    _faz0017_mineraller(cursor)

    _faz0018_ogun_durumu_tarih(cursor)

    _faz0019_porsiyon_tarih(cursor)

    from src.db.telemetry import geri_bildirim_ddl  # 0020 (DDL telemetry.py'de: core.py 800 satır borcu büyümesin)
    geri_bildirim_ddl(cursor)
    from src.db.profiles import sifirlama_ddl  # 0021 (DDL profiles.py'de)
    sifirlama_ddl(cursor)

    conn.commit()
    conn.close()
    _db_initialized = True
