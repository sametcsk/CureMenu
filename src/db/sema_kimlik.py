"""Kimlik göçü adımları: Faz 2 genişletme, 0006 EXPAND ve 0007 CONTRACT (Görev 32: `core.py`'den taşındı; davranış aynen).

Çağrı sırası `src.db.core._ensure_db` içinde sabittir (0006 -> 0007). Bu modül `src.db.core`'u import ETMEZ.
"""
import logging
import sqlite3
import uuid

from src.db.sema_tablolar import _FAZ0007_SEMA, _tablo_kolonlari, _tablo_yeniden_insa


logger = logging.getLogger("healmenu.db.core")  # kayıt adı taşımadan önceki ile aynı (caplog uyumu)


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
    #
    # Görev 42-3a: bağlantılar FK=ON açılır; DROP/RENAME FK açıkken çocukları kırar.
    # SQLite resmi ALTER prosedürü: FK yalnız bu blokta kapalı, sonda foreign_key_check.
    # `PRAGMA foreign_keys` açık transaction içinde SESSİZCE etkisizdir -> önce commit,
    # sonra değer geri okunur. Göç yetim satır bırakırsa tamamı geri alınır (veri silinmez).
    conn = cursor.connection
    conn.commit()
    cursor.execute("PRAGMA foreign_keys=OFF")
    if cursor.execute("PRAGMA foreign_keys").fetchone()[0] != 0:
        raise RuntimeError("0007 durduruldu: foreign_keys kapatılamadı, yeniden inşa başlatılmadı.")
    try:
        cursor.execute("BEGIN")
        cursor.execute("PRAGMA legacy_alter_table=ON")
        try:
            sirali = sorted(daraltilacak, key=lambda kayit: kayit[0] == "profiles")
            for ad, ddl, indeksler in sirali:
                _tablo_yeniden_insa(cursor, ad, ddl, indeksler)
        finally:
            cursor.execute("PRAGMA legacy_alter_table=OFF")
        # Yalnız yeniden inşa edilen tablolar: göçle ilgisiz eski bir yetim bu adımı kilitlemesin.
        ihlaller = [
            satir
            for ad, _ddl, _indeksler in sirali
            for satir in cursor.execute(f"PRAGMA foreign_key_check({ad})").fetchall()
        ]
        if ihlaller:
            conn.rollback()
            tablolar = sorted({satir[0] for satir in ihlaller})
            raise RuntimeError(
                f"0007 durduruldu: foreign_key_check {len(ihlaller)} ihlal ({', '.join(tablolar)}). "
                "Göç geri alındı, veri silinmedi; yetim satırları çözün."
            )
        conn.commit()
    finally:
        if conn.in_transaction:
            conn.rollback()
        cursor.execute("PRAGMA foreign_keys=ON")
        if cursor.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("0007 sonrası foreign_keys yeniden açılamadı.")
