"""Sonraki şema adımları: 0008, 0009, 0011, 0015-0019 (Görev 32: `core.py`'den taşındı; davranış aynen).

Her adım ilgili `alembic/versions/` revizyonuyla AYNI şemayı üretmek zorundadır. Bu modül `src.db.core`'u import ETMEZ.
"""
import sqlite3

from src.db.sema_tablolar import _VERIFIED_RECIPES_DDL, _VERIFIED_RECIPES_INDEKSLERI, _tablo_kolonlari, _tablo_yeniden_insa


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


# Hibrit karar katmanı (Görev 74 Aşama 1). `alembic/versions/20261116_0022_*.py` ile AYNI şema.
# İki tablo da KİŞİSİZ: hesap kimliği, profil, mesaj yok. `bosluk_sayaci`'nda ilaç boşluğu yalnız skaler (DUR-2,
# kurucu kararı 15 Kas 2026): CHECK, ilaç satırına ad yazılmasını veritabanı düzeyinde de engeller.
_FAZ0022_HIBRIT_DDL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS bilgi_onbellegi (
        tur TEXT NOT NULL CHECK (tur IN ('tipik_icerik', 'genel_bilgi', 'ilac_besin_taslak')),
        anahtar TEXT NOT NULL,
        surum TEXT NOT NULL,
        icerik_json TEXT NOT NULL,
        durum TEXT NOT NULL CHECK (durum IN ('tohum', 'canli_aday', 'reddedildi')),
        model TEXT,
        olusturma TEXT NOT NULL,
        PRIMARY KEY (tur, anahtar, surum)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bosluk_sayaci (
        ay TEXT NOT NULL,
        tur TEXT NOT NULL CHECK (tur IN ('icerik', 'ad', 'kuralsiz_ilac')),
        anahtar TEXT NOT NULL,
        sayi INTEGER NOT NULL DEFAULT 0 CHECK (sayi >= 0),
        PRIMARY KEY (ay, tur, anahtar),
        CHECK (tur <> 'kuralsiz_ilac' OR anahtar = '-')
    )
    """,
)


def _faz0022_hibrit(cursor: sqlite3.Cursor) -> None:
    # 0023 kurtarma (D1): yeniden kurma DROP ile RENAME arasında yarım kaldıysa tam kopya `_yeni` olarak kalmıştır.
    tablolar = {s[0] for s in cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "bilgi_onbellegi_yeni" in tablolar and "bilgi_onbellegi" not in tablolar:
        cursor.execute("ALTER TABLE bilgi_onbellegi_yeni RENAME TO bilgi_onbellegi")
    for ifade in _FAZ0022_HIBRIT_DDL:
        cursor.execute(ifade)
    # 0023 (Görev 74 A1): eski tablonun CHECK'i `ilac_besin_taslak`ı kabul etmez; SQLite CHECK'i değiştiremez → yeniden kur.
    # Sıra eskiyi SON anda silecek biçimde: yeni kur → kopyala → eskiyi sil → adlandır. DROP'tan önce çökerse eski tablo
    # sağlamdır, sonraki açılış baştan başlar.
    satir = cursor.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'bilgi_onbellegi'").fetchone()
    if satir and "ilac_besin_taslak" not in (satir[0] or ""):
        cursor.execute("DROP TABLE IF EXISTS bilgi_onbellegi_yeni")
        cursor.execute(_FAZ0022_HIBRIT_DDL[0].replace("EXISTS bilgi_onbellegi (", "EXISTS bilgi_onbellegi_yeni (", 1))
        cursor.execute("INSERT INTO bilgi_onbellegi_yeni SELECT tur, anahtar, surum, icerik_json, durum, model, olusturma "
                       "FROM bilgi_onbellegi")
        cursor.execute("DROP TABLE bilgi_onbellegi")
        cursor.execute("ALTER TABLE bilgi_onbellegi_yeni RENAME TO bilgi_onbellegi")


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
