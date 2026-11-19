"""Core database lifecycle and schema orchestration for CureMenu.

`_ensure_db` (merkezi tablo/indeks yaratma rutini), `_db_initialized` ve `reset_db_state` burada kalır.
Görev 32 bölmesi (davranış aynen): bağlantı -> `baglanti.py`, DDL sabitleri -> `sema_tablolar.py`,
kimlik göçü -> `sema_kimlik.py`, 0008+ adımlar -> `sema_ek.py`. Eski `src.db.core.<ad>` yolları
aşağıdaki yeniden ihraçla çalışmaya devam eder.
"""
import logging
import sqlite3
import uuid
from src.db.baglanti import (  # noqa: F401  -- geriye uyumlu yeniden ihraç (Görev 32)
    _connect,
    get_connection,
    get_db,
    immediate_transaction,
    kimlik_cozumle,
)
from src.db.sema_ek import (  # noqa: F401  -- geriye uyumlu yeniden ihraç (Görev 32)
    _BUTCE_DDL,
    _FAZ0017_KOLONLARI,
    _FAZ0018_MEAL_STATUS_KOLONLARI,
    _MEAL_STATUS_DDL,
    _MEAL_STATUS_INDEKSI,
    _USER_GOALS_0011_KOLONLARI,
    _faz0008_tarif_provenansi,
    _faz0009_besin_detay_json,
    _faz0011_ogun_durumu_ve_hedef_onayi,
    _faz0015_butce,
    _faz0016_makro_ek,
    _faz0017_mineraller,
    _faz0018_ogun_durumu_tarih,
    _faz0019_porsiyon_tarih,
    _faz0022_hibrit,
)
from src.db.sema_kimlik import (  # noqa: F401  -- geriye uyumlu yeniden ihraç (Görev 32)
    _FAZ0006_TABLOLAR,
    _faz0006_kimlik_genisletme,
    _faz0007_kimlik_daraltma,
    _faz2_kimlik_ve_ticarilesme,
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
    _faz0022_hibrit(cursor)  # 0022 hibrit önbellek + boşluk sayacı (Görev 74 Aşama 1)
    from src.db.silme_defteri import silme_defteri_ddl  # 0024 (DDL silme_defteri.py'de: core.py 800 satır borcu büyümesin)
    silme_defteri_ddl(cursor)

    conn.commit()
    conn.close()
    _db_initialized = True
