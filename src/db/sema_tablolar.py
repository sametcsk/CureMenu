"""Faz 1 tabloları için nihai (0007) şema, çekirdek besin / doğrulanmış tarif DDL'leri ve ortak şema yardımcıları
(Görev 32: `core.py`'den taşındı; davranış aynen).

Bu modül `src.db.core`'u import ETMEZ. Alembic paritesi: `alembic/versions/` ile AYNI şemayı üretmek zorundadır.
"""
import sqlite3


def _tablo_kolonlari(cursor: sqlite3.Cursor, tablo: str) -> set[str]:
    """Bir tablonun kolon adları; tablo yoksa boş küme."""
    return {row[1] for row in cursor.execute(f"PRAGMA table_info({tablo})")}


# --- 0008: deterministik besin motoru ------------------------------------------
#
# `core_foods`, USDA SR Legacy'nin 100 g bazlı referans tablosudur. Tarif makroları
# LLM'e tahmin ettirilmek yerine buradan hesaplanır, bu yüzden tablo salt okunur bir
# referans gibi davranır: `scripts/seed_core_foods.py` doldurur, ürün akışı yalnızca
# okur.
#
# `food_id` USDA'nın kendi kimliğidir ve birincil anahtardır: aynı gıdayı ikinci kez
# yüklemek sessizce çoğaltmak yerine çakışmalıdır.
_CORE_FOODS_DDL = """
    CREATE TABLE IF NOT EXISTS core_foods (
        food_id TEXT PRIMARY KEY,
        name_en TEXT NOT NULL,
        name_tr TEXT,
        kategori TEXT,
        kalori_100g REAL,
        protein_100g REAL,
        karbonhidrat_100g REAL,
        yag_100g REAL,
        lif_100g REAL,
        sodyum_100g REAL,
        aktif INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    )
"""


_CORE_FOODS_INDEKSLERI: tuple[str, ...] = (
    # Her tarif hesabı malzeme adıyla arar; indekssiz arama 8.000 satırlık tam
    # tarama olurdu.
    "CREATE INDEX IF NOT EXISTS idx_core_foods_name_tr ON core_foods (name_tr)",
)


# `verified_recipes`'in 0008 sonrası şekli. 0004'ten iki farkı var ve ikisi de
# provenansla ilgili:
#
# `onaylayan_uzman` artık NOT NULL değil. Eski şema her satıra bir uzman adı
# yazılmasını zorunlu kılıyordu; hasat script'i bunu sabit bir varsayılanla
# doldurduğu için alan "bu tarifi bir diyetisyen onayladı" demiyor, yalnızca
# "bir şey yazılmak zorundaydı" diyordu. Doğrulanmamış sayılara gerçek bir sağlık
# profesyonelinin adını iliştirmek, şemanın zorlamaması gereken bir şeydi.
#
# `icerik_kaynagi` yeni. Tarifin nereden geldiği (atıf) ile makronun nasıl
# hesaplandığı (`besin_kaynagi`: usda_sr_legacy_v1 / usda_partial_v1) ayrı
# gerçeklerdir; tek alanda taşınınca ikisinden biri her zaman yanlış oluyordu.
_VERIFIED_RECIPES_DDL = """
    CREATE TABLE IF NOT EXISTS verified_recipes (
        recipe_id TEXT PRIMARY KEY,
        ad TEXT NOT NULL,
        kategori TEXT NOT NULL,
        malzemeler_json TEXT NOT NULL DEFAULT '[]',
        hazirlanis TEXT NOT NULL DEFAULT '',
        porsiyon TEXT NOT NULL DEFAULT '',
        kalori REAL,
        protein_g REAL,
        karbonhidrat_g REAL,
        yag_g REAL,
        lif_g REAL,
        sodyum_mg REAL,
        icerik_kaynagi TEXT NOT NULL DEFAULT '',
        besin_kaynagi TEXT NOT NULL DEFAULT '',
        katalog_cozuldu INTEGER NOT NULL DEFAULT 0,
        cozulmeyen_json TEXT NOT NULL DEFAULT '[]',
        onaylayan_uzman TEXT,
        aktif INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        besin_detay_json TEXT NOT NULL DEFAULT '{}'
    )
"""


_VERIFIED_RECIPES_INDEKSLERI: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_verified_recipes_kategori_aktif "
    "ON verified_recipes (kategori, aktif)",
)


# Faz 1 tablolarının CONTRACT (0007) sonrası nihai şekli. Bu demet iki işi birden
# görür: yeni kurulumlarda tablolar doğrudan buradan yaratılır, göç öncesi kurulmuş
# bir veritabanında ise `_faz0007_kimlik_daraltma()` tabloları bu şekle yeniden
# inşa eder. Tek kopya olması, "yeni kurulum" ile "göç edilmiş kurulum" şemalarının
# birbirinden sessizce ayrılmasını imkânsız kılar.
#
# UNIQUE kısıtlar tablo gövdesinde değil adlandırılmış indekstedir: 0006 aynı üçlüyü
# zaten UNIQUE indeks olarak yarattı, gövdeye ikinci kez yazmak aynı kuralı iki yerde
# tutmak olurdu. SQLite `ON CONFLICT(...)` hedefini adlandırılmış indeksle de çözer.
_FAZ0007_SEMA: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "profiles",
        """
        CREATE TABLE IF NOT EXISTS profiles (
            telefon TEXT,
            kullanici_adi TEXT,
            sifre_hash TEXT,
            profil_data TEXT,
            kayit_tarihi TEXT DEFAULT CURRENT_TIMESTAMP,
            son_guncelleme TEXT DEFAULT CURRENT_TIMESTAMP,
            account_id TEXT NOT NULL,
            email TEXT,
            PRIMARY KEY (account_id)
        )
        """,
        (
            # SQLite'ta `TEXT PRIMARY KEY` NULL kabul eder (rowid tablolarındaki
            # tarihî davranış); `account_id` bu yüzden ayrıca NOT NULL ilan edildi.
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_account_id "
            "ON profiles (account_id)",
            # Telefon artık birincil anahtar değil ama hâlâ tekil bir giriş
            # kimliği. UNIQUE indeks birden fazla NULL'a izin verdiği için
            # yalnızca e-postayla kayıtlı hesaplar sorunsuz yaşar.
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_telefon "
            "ON profiles (telefon)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_email "
            "ON profiles (email)",
        ),
    ),
    (
        "interaction_logs",
        """
        CREATE TABLE IF NOT EXISTS interaction_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT,
            kullanici_adi TEXT,
            sayfa TEXT,
            istek TEXT,
            cevap TEXT,
            metadata TEXT,
            tarih TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (account_id) REFERENCES profiles(account_id)
        )
        """,
        (
            "CREATE INDEX IF NOT EXISTS idx_interaction_logs_account_id "
            "ON interaction_logs (account_id)",
        ),
    ),
    (
        "clinical_decisions",
        """
        CREATE TABLE IF NOT EXISTS clinical_decisions (
            decision_id TEXT PRIMARY KEY,
            account_id TEXT,
            kimin_icin TEXT,
            istek TEXT,
            final_answer TEXT,
            final_action TEXT,
            risk_score REAL,
            confidence_score REAL,
            confidence_data TEXT,
            component_versions TEXT,
            citations TEXT,
            created_at TEXT,
            completed_at TEXT,
            FOREIGN KEY (account_id) REFERENCES profiles(account_id)
        )
        """,
        (
            "CREATE INDEX IF NOT EXISTS idx_clinical_decisions_account_id "
            "ON clinical_decisions (account_id)",
        ),
    ),
    (
        "daily_macros",
        """
        CREATE TABLE IF NOT EXISTS daily_macros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            tarih TEXT NOT NULL,
            ogun TEXT NOT NULL,
            kaynak TEXT NOT NULL DEFAULT 'curebot_tool',
            recipe_id TEXT,
            aciklama TEXT NOT NULL DEFAULT '',
            kalori REAL,
            protein_g REAL,
            karbonhidrat_g REAL,
            yag_g REAL,
            created_at TEXT NOT NULL
        )
        """,
        (
            "CREATE INDEX IF NOT EXISTS idx_daily_macros_account_tarih "
            "ON daily_macros (account_id, tarih)",
        ),
    ),
    (
        "saved_artifacts",
        """
        CREATE TABLE IF NOT EXISTS saved_artifacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            artifact_type TEXT NOT NULL,
            ref_id TEXT,
            data_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_saved_artifacts_account "
            "ON saved_artifacts (account_id, target_key, artifact_type)",
        ),
    ),
    (
        "media_assets",
        """
        CREATE TABLE IF NOT EXISTS media_assets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            media_type TEXT NOT NULL,
            content_type TEXT,
            data BLOB NOT NULL,
            byte_size INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """,
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_media_assets_account "
            "ON media_assets (account_id, target_key, media_type)",
        ),
    ),
    (
        "dietitians",
        """
        CREATE TABLE IF NOT EXISTS dietitians (
            dietitian_id TEXT PRIMARY KEY,
            -- Tek NOT NULL olmayan kimlik: bir diyetisyenin tüketici profili
            -- olmayabilir ve bu satır kendi birincil anahtarı (`dietitian_id`)
            -- üzerinden zaten erişilebilir. Kimlik uydurmak, olmayan bir hesabı
            -- varmış gibi göstermek olurdu.
            account_id TEXT,
            ad_soyad TEXT NOT NULL,
            diploma_hash TEXT,
            dogrulama_durumu TEXT NOT NULL DEFAULT 'pending',
            aktif INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """,
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_dietitians_account_id "
            "ON dietitians (account_id)",
        ),
    ),
    (
        "dietitian_clients",
        """
        CREATE TABLE IF NOT EXISTS dietitian_clients (
            consent_id TEXT PRIMARY KEY,
            dietitian_id TEXT NOT NULL,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            riza_durumu TEXT NOT NULL DEFAULT 'pending',
            riza_kapsami_json TEXT NOT NULL DEFAULT '{}',
            riza_metni_versiyonu TEXT NOT NULL,
            riza_verildi_at TEXT,
            riza_bitis_at TEXT,
            riza_geri_alindi_at TEXT,
            created_at TEXT NOT NULL
        )
        """,
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_dietitian_clients_account "
            "ON dietitian_clients (dietitian_id, account_id, target_key)",
            "CREATE INDEX IF NOT EXISTS idx_dietitian_clients_dietitian_durum "
            "ON dietitian_clients (dietitian_id, riza_durumu)",
            "CREATE INDEX IF NOT EXISTS idx_dietitian_clients_account_id "
            "ON dietitian_clients (account_id)",
        ),
    ),
)


def _faz0007_tablolari_yarat(cursor: sqlite3.Cursor) -> None:
    """Faz 1 tablolarını nihai (0007) şekliyle yaratır.

    Eski bir kurulumda `IF NOT EXISTS` sayesinde hiçbir şey yapmaz; o veritabanını
    bugüne getiren adımlar `_faz0006_kimlik_genisletme` ve
    `_faz0007_kimlik_daraltma`'dır.

    İndeksler yalnızca `account_id` kolonu varsa yaratılır: henüz göç etmemiş bir
    veritabanında bu kolon yoktur ve indeks yaratmak "no such column" ile patlardı.
    """
    for ad, ddl, indeksler in _FAZ0007_SEMA:
        cursor.execute(ddl)
        if "account_id" not in _tablo_kolonlari(cursor, ad):
            continue
        for indeks_sql in indeksler:
            cursor.execute(indeks_sql)


def _tablo_yeniden_insa(
    cursor: sqlite3.Cursor, tablo: str, ddl: str, indeksler: tuple[str, ...]
) -> None:
    """Tabloyu `ddl`'in tarif ettiği şekle taşır; ortak kolonları kopyalar.

    Taşınacak kolonlar iki şemanın kesişiminden **çalışma anında** hesaplanır.
    Sabit bir kolon listesi yazmak, eski bir kurulumda `ALTER TABLE ADD COLUMN`
    ile eklenmiş bir kolonu sessizce düşürme riski taşırdı.
    """
    if "account_id" in _tablo_kolonlari(cursor, tablo):
        yetim = cursor.execute(
            f"SELECT COUNT(*) FROM {tablo} WHERE account_id IS NULL"
        ).fetchone()[0]
        if yetim and "NOT NULL" in ddl.split("account_id", 1)[1].split(",", 1)[0]:
            raise RuntimeError(
                f"0007 durduruldu: {tablo} tablosunda kimliksiz {yetim} satir var. "
                "Once 0006'nin yetim raporunu cozun; bu adim veri silmez."
            )

    eski_kolonlar = _tablo_kolonlari(cursor, tablo)
    gecici = f"{tablo}__0007"
    cursor.execute(ddl.replace(f"IF NOT EXISTS {tablo}", gecici, 1))

    ortak = [
        kolon
        for kolon in (row[1] for row in cursor.execute(f"PRAGMA table_info({gecici})"))
        if kolon in eski_kolonlar
    ]
    cursor.execute(
        f"INSERT INTO {gecici} ({', '.join(ortak)}) "
        f"SELECT {', '.join(ortak)} FROM {tablo}"
    )
    cursor.execute(f"DROP TABLE {tablo}")
    cursor.execute(f"ALTER TABLE {gecici} RENAME TO {tablo}")

    for indeks_sql in indeksler:
        cursor.execute(indeks_sql)
