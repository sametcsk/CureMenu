"""contract the identity migration: drop telefon from the seven tables, key on account_id

Revision ID: 20260920_0007
Revises: 20260919_0006
Create Date: 2026-09-20

0006 was the EXPAND + BACKFILL step: every one of the seven Faz 1 tables gained a
nullable `account_id`, the application started dual-writing, and reads kept going
through `telefon`. This is the CONTRACT step -- the physical key swap.

SQLite has no `ALTER COLUMN` and no way to change a primary key, so each table is
rebuilt: `CREATE <tablo>_yeni -> INSERT SELECT -> DROP <tablo> -> RENAME`. The
`telefon` column disappears from all seven; `profiles` keeps it, demoted from
primary key to a nullable UNIQUE login identity so an account can exist with only
an e-mail.

Three decisions in here deviate from the written plan. Each is deliberate:

1. **Nullability is preserved, not tightened.** The plan said `account_id NOT NULL`
   for all seven. Two of them (`interaction_logs`, `clinical_decisions`) carried a
   *nullable* `telefon`, and the audit log is written for callers who may not have
   a profile yet. Tightening those would make a failed identity lookup swallow an
   audit row -- the opposite of what an audit trail is for. Each column keeps
   exactly the nullability of the column it replaces.

2. **One transaction, not one per table.** 0005's docstring argued for per-table
   transactions so a mid-run failure could not leave `dietitian_clients` consent
   records ambiguous. SQLite's DDL is transactional, so a single transaction gives
   all-or-nothing -- which answers that concern more strongly than partial
   application does. Nothing half-migrated can survive this revision.

3. **`telefon_by_account_id` survives.** The plan had it deleted here. Its only
   caller is `src/routers/auth.py`, where it builds the JWT `sub` -- and the same
   plan freezes `sub` = telefon for this sprint. Deleting it would invalidate every
   access token in the field. It reads `profiles.telefon`, which this revision keeps.

Rows whose `account_id` is still NULL in a table that requires one abort the
migration instead of being dropped. A CONTRACT step refuses; it does not delete.
Run 0006's orphan report and resolve them first.

Must stay equivalent to `_faz0007_kimlik_daraltma()` in `src/db/sema_kimlik.py`;
`tests/test_migration_parity.py` enforces it.
"""

from __future__ import annotations

from typing import NamedTuple

import sqlalchemy as sa
from alembic import op

revision = "20260920_0007"
down_revision = "20260919_0006"
branch_labels = None
depends_on = None


class Tablo(NamedTuple):
    """Bir tablonun CONTRACT öncesi ve sonrası şekli.

    `ddl` içindeki `{ad}` yer tutucusu, yeniden inşa sırasında önce geçici adla
    sonra gerçek adla doldurulur.
    """

    ad: str
    yeni_ddl: str
    yeni_indeksler: tuple[str, ...]
    eski_ddl: str
    eski_indeksler: tuple[str, ...]
    kimlik_zorunlu: bool


# UNIQUE kısıtlar tablo gövdesine değil adlandırılmış indekse konur: 0006 zaten
# aynı üçlüyü UNIQUE indeks olarak yarattı, gövdeye ikinci kez yazmak aynı kuralı
# iki yerde tutmak olurdu. SQLite `ON CONFLICT(...)` hedefini adlandırılmış UNIQUE
# indeksle de çözer, yani yazıcılar bundan etkilenmez.
_TABLOLAR: tuple[Tablo, ...] = (
    Tablo(
        ad="interaction_logs",
        yeni_ddl="""
            CREATE TABLE {ad} (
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
        yeni_indeksler=(
            "CREATE INDEX idx_interaction_logs_account_id "
            "ON interaction_logs (account_id)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telefon TEXT,
                kullanici_adi TEXT,
                sayfa TEXT,
                istek TEXT,
                cevap TEXT,
                metadata TEXT,
                tarih TEXT DEFAULT CURRENT_TIMESTAMP,
                account_id TEXT,
                FOREIGN KEY (telefon) REFERENCES profiles(telefon)
            )
        """,
        eski_indeksler=(
            "CREATE INDEX idx_interaction_logs_account_id "
            "ON interaction_logs (account_id)",
        ),
        kimlik_zorunlu=False,
    ),
    Tablo(
        ad="clinical_decisions",
        yeni_ddl="""
            CREATE TABLE {ad} (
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
        yeni_indeksler=(
            "CREATE INDEX idx_clinical_decisions_account_id "
            "ON clinical_decisions (account_id)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                decision_id TEXT PRIMARY KEY,
                telefon TEXT,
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
                account_id TEXT,
                FOREIGN KEY (telefon) REFERENCES profiles(telefon)
            )
        """,
        eski_indeksler=(
            "CREATE INDEX idx_clinical_decisions_account_id "
            "ON clinical_decisions (account_id)",
        ),
        kimlik_zorunlu=False,
    ),
    Tablo(
        ad="daily_macros",
        yeni_ddl="""
            CREATE TABLE {ad} (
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
        yeni_indeksler=(
            "CREATE INDEX idx_daily_macros_account_tarih "
            "ON daily_macros (account_id, tarih)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telefon TEXT NOT NULL,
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
                created_at TEXT NOT NULL,
                account_id TEXT
            )
        """,
        eski_indeksler=(
            "CREATE INDEX idx_daily_macros_telefon_tarih "
            "ON daily_macros (telefon, tarih)",
            "CREATE INDEX idx_daily_macros_account_tarih "
            "ON daily_macros (account_id, tarih)",
        ),
        kimlik_zorunlu=True,
    ),
    Tablo(
        ad="saved_artifacts",
        yeni_ddl="""
            CREATE TABLE {ad} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id TEXT NOT NULL,
                target_key TEXT NOT NULL,
                artifact_type TEXT NOT NULL,
                ref_id TEXT,
                data_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """,
        yeni_indeksler=(
            "CREATE UNIQUE INDEX idx_saved_artifacts_account "
            "ON saved_artifacts (account_id, target_key, artifact_type)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telefon TEXT NOT NULL,
                target_key TEXT NOT NULL,
                artifact_type TEXT NOT NULL,
                ref_id TEXT,
                data_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                account_id TEXT,
                UNIQUE (telefon, target_key, artifact_type)
            )
        """,
        eski_indeksler=(
            "CREATE UNIQUE INDEX idx_saved_artifacts_account "
            "ON saved_artifacts (account_id, target_key, artifact_type)",
        ),
        kimlik_zorunlu=True,
    ),
    Tablo(
        ad="media_assets",
        yeni_ddl="""
            CREATE TABLE {ad} (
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
        yeni_indeksler=(
            "CREATE UNIQUE INDEX idx_media_assets_account "
            "ON media_assets (account_id, target_key, media_type)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telefon TEXT NOT NULL,
                target_key TEXT NOT NULL,
                media_type TEXT NOT NULL,
                content_type TEXT,
                data BLOB NOT NULL,
                byte_size INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                account_id TEXT,
                UNIQUE (telefon, target_key, media_type)
            )
        """,
        eski_indeksler=(
            "CREATE UNIQUE INDEX idx_media_assets_account "
            "ON media_assets (account_id, target_key, media_type)",
        ),
        kimlik_zorunlu=True,
    ),
    Tablo(
        ad="dietitians",
        yeni_ddl="""
            CREATE TABLE {ad} (
                dietitian_id TEXT PRIMARY KEY,
                -- Yedi tablonun tek NOT NULL olmayan kimliği: bir diyetisyenin
                -- tüketici profili olmayabilir ve bu satıra kendi birincil
                -- anahtarından (`dietitian_id`) zaten erişilir. Kimlik uydurmak,
                -- olmayan bir hesabı varmış gibi göstermek olurdu.
                account_id TEXT,
                ad_soyad TEXT NOT NULL,
                diploma_hash TEXT,
                dogrulama_durumu TEXT NOT NULL DEFAULT 'pending',
                aktif INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """,
        yeni_indeksler=(
            "CREATE UNIQUE INDEX idx_dietitians_account_id "
            "ON dietitians (account_id)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                dietitian_id TEXT PRIMARY KEY,
                telefon TEXT NOT NULL UNIQUE,
                ad_soyad TEXT NOT NULL,
                diploma_hash TEXT,
                dogrulama_durumu TEXT NOT NULL DEFAULT 'pending',
                aktif INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                account_id TEXT
            )
        """,
        eski_indeksler=(
            "CREATE UNIQUE INDEX idx_dietitians_account_id "
            "ON dietitians (account_id)",
        ),
        kimlik_zorunlu=False,
    ),
    Tablo(
        ad="dietitian_clients",
        yeni_ddl="""
            CREATE TABLE {ad} (
                consent_id TEXT PRIMARY KEY,
                dietitian_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                target_key TEXT NOT NULL,
                riza_durumu TEXT NOT NULL DEFAULT 'pending',
                riza_kapsami_json TEXT NOT NULL DEFAULT '{{}}',
                riza_metni_versiyonu TEXT NOT NULL,
                riza_verildi_at TEXT,
                riza_bitis_at TEXT,
                riza_geri_alindi_at TEXT,
                created_at TEXT NOT NULL
            )
        """,
        yeni_indeksler=(
            "CREATE UNIQUE INDEX idx_dietitian_clients_account "
            "ON dietitian_clients (dietitian_id, account_id, target_key)",
            "CREATE INDEX idx_dietitian_clients_dietitian_durum "
            "ON dietitian_clients (dietitian_id, riza_durumu)",
            "CREATE INDEX idx_dietitian_clients_account_id "
            "ON dietitian_clients (account_id)",
        ),
        eski_ddl="""
            CREATE TABLE {ad} (
                consent_id TEXT PRIMARY KEY,
                dietitian_id TEXT NOT NULL,
                telefon TEXT NOT NULL,
                target_key TEXT NOT NULL,
                riza_durumu TEXT NOT NULL DEFAULT 'pending',
                riza_kapsami_json TEXT NOT NULL DEFAULT '{{}}',
                riza_metni_versiyonu TEXT NOT NULL,
                riza_verildi_at TEXT,
                riza_bitis_at TEXT,
                riza_geri_alindi_at TEXT,
                created_at TEXT NOT NULL,
                account_id TEXT,
                UNIQUE (dietitian_id, telefon, target_key)
            )
        """,
        eski_indeksler=(
            "CREATE UNIQUE INDEX idx_dietitian_clients_account "
            "ON dietitian_clients (dietitian_id, account_id, target_key)",
            "CREATE INDEX idx_dietitian_clients_dietitian_durum "
            "ON dietitian_clients (dietitian_id, riza_durumu)",
            "CREATE INDEX idx_dietitian_clients_telefon "
            "ON dietitian_clients (telefon)",
        ),
        kimlik_zorunlu=True,
    ),
)

# `profiles` ayrı tutulur: yedi tablonun aksine `telefon`'unu kaybetmez, yalnızca
# birincil anahtarlıktan düşer. Çocuklar önce yeniden inşa edilir (eski şekilleri
# `profiles(telefon)`'a FK tutuyor), `profiles` en son.
_PROFILES_YENI = """
    CREATE TABLE {ad} (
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
"""

_PROFILES_ESKI = """
    CREATE TABLE {ad} (
        telefon TEXT PRIMARY KEY,
        kullanici_adi TEXT,
        sifre_hash TEXT,
        profil_data TEXT,
        kayit_tarihi TEXT DEFAULT CURRENT_TIMESTAMP,
        son_guncelleme TEXT DEFAULT CURRENT_TIMESTAMP,
        account_id TEXT,
        email TEXT
    )
"""

# SQLite'ta `TEXT PRIMARY KEY` NULL kabul eder (rowid tablolarındaki tarihî
# davranış), bu yüzden `account_id` ayrıca NOT NULL ilan edilir -- yoksa kimliksiz
# bir profil birincil anahtarın altından sessizce geçerdi.
_PROFILES_YENI_INDEKSLER = (
    "CREATE UNIQUE INDEX idx_profiles_account_id ON profiles (account_id)",
    "CREATE UNIQUE INDEX idx_profiles_telefon ON profiles (telefon)",
    "CREATE UNIQUE INDEX idx_profiles_email ON profiles (email)",
)

_PROFILES_ESKI_INDEKSLER = (
    "CREATE UNIQUE INDEX idx_profiles_account_id ON profiles (account_id)",
    "CREATE UNIQUE INDEX idx_profiles_email ON profiles (email)",
)


def _kolonlar(insp, tablo: str) -> list[str]:
    return [kolon["name"] for kolon in insp.get_columns(tablo)]


def _yeniden_insa(
    bind,
    tablo: str,
    ddl: str,
    indeksler: tuple[str, ...],
    turetilmis: dict[str, str] | None = None,
) -> None:
    """Bir tabloyu yeni şemasıyla yeniden inşa eder ve verisini taşır.

    Taşınacak kolonlar iki şemanın kesişiminden **çalışma anında** hesaplanır; sabit
    bir kolon listesi yazmak, eski bir kurulumda `ALTER TABLE ADD COLUMN` ile
    eklenmiş bir kolonu sessizce düşürme riski taşırdı.

    `turetilmis`, kesişimde olmayan bir kolonun nereden doldurulacağını söyler
    (ör. downgrade'de `telefon`, `profiles`'tan geri çevrilir).
    """
    insp = sa.inspect(bind)
    eski_kolonlar = set(_kolonlar(insp, tablo))

    gecici = f"{tablo}__0007"
    op.execute(ddl.format(ad=gecici))

    yeni_kolonlar = _kolonlar(sa.inspect(bind), gecici)
    turetilmis = turetilmis or {}

    hedef: list[str] = []
    kaynak: list[str] = []
    for kolon in yeni_kolonlar:
        if kolon in turetilmis:
            hedef.append(kolon)
            kaynak.append(turetilmis[kolon])
        elif kolon in eski_kolonlar:
            hedef.append(kolon)
            kaynak.append(kolon)

    op.execute(
        f"INSERT INTO {gecici} ({', '.join(hedef)}) "
        f"SELECT {', '.join(kaynak)} FROM {tablo}"
    )
    op.execute(f"DROP TABLE {tablo}")
    op.execute(f"ALTER TABLE {gecici} RENAME TO {tablo}")

    for indeks_sql in indeksler:
        op.execute(indeks_sql)


def _kimliksiz_satirlari_reddet(bind, tablo: str) -> None:
    """`account_id NOT NULL` uygulanamayacaksa göçü durdurur.

    Satırları silmek bu adımın işi değil: 0006 yetimleri zaten sayıp raporladı.
    Sessizce düşürmek, bir kullanıcının klinik geçmişini göç sırasında kaybetmek
    demektir -- bu yüzden burada yüksek sesle durulur.
    """
    yetim = bind.execute(
        sa.text(f"SELECT COUNT(*) FROM {tablo} WHERE account_id IS NULL")
    ).scalar()
    if yetim:
        raise RuntimeError(
            f"0007 durduruldu: {tablo} tablosunda kimliksiz {yetim} satir var. "
            "Once 0006'nin yetim raporunu cozun; bu revizyon veri silmez."
        )


def upgrade() -> None:
    bind = op.get_bind()

    # Tablo yeniden inşası sırasında SQLite, RENAME'i diğer tabloların FK
    # göndermelerine yansıtmaya çalışır ve `profiles` geçici olarak yokken hata
    # verir. Eski davranış bu yeniden yazımı hiç yapmaz -- SQLite'ın kendi
    # "Making Other Kinds Of Table Schema Changes" reçetesi.
    op.execute("PRAGMA legacy_alter_table=ON")
    try:
        for tablo in _TABLOLAR:
            insp = sa.inspect(bind)
            if not insp.has_table(tablo.ad):
                continue
            if "telefon" not in set(_kolonlar(insp, tablo.ad)):
                continue  # zaten daraltılmış (örn. `_ensure_db()` önce çalışmış)

            if tablo.kimlik_zorunlu:
                _kimliksiz_satirlari_reddet(bind, tablo.ad)

            _yeniden_insa(bind, tablo.ad, tablo.yeni_ddl, tablo.yeni_indeksler)

        insp = sa.inspect(bind)
        if insp.has_table("profiles"):
            birincil = [
                kolon["name"]
                for kolon in insp.get_columns("profiles")
                if kolon.get("primary_key")
            ]
            if birincil != ["account_id"]:
                _kimliksiz_satirlari_reddet(bind, "profiles")
                _yeniden_insa(
                    bind, "profiles", _PROFILES_YENI, _PROFILES_YENI_INDEKSLER
                )
    finally:
        op.execute("PRAGMA legacy_alter_table=OFF")


def downgrade() -> None:
    """`telefon`'u geri getirir ve `profiles`'tan yeniden türetir.

    0005 ve 0006'nın aksine bu adım gerçekten geri alınabilir: `profiles.telefon`
    hiç silinmediği için çeviri hâlâ mümkün. Kimliği olup telefonu olmayan bir
    hesap (yalnızca e-posta ile kayıtlı) geri dönüşte `telefon`'u NULL olan bir
    satır üretir; `profiles`'ın eski birincil anahtarı bunu kabul etmez, bu yüzden
    böyle bir hesap varsa downgrade durur.
    """
    bind = op.get_bind()

    op.execute("PRAGMA legacy_alter_table=ON")
    try:
        insp = sa.inspect(bind)
        if insp.has_table("profiles"):
            birincil = [
                kolon["name"]
                for kolon in insp.get_columns("profiles")
                if kolon.get("primary_key")
            ]
            if birincil == ["account_id"]:
                telefonsuz = bind.execute(
                    sa.text("SELECT COUNT(*) FROM profiles WHERE telefon IS NULL")
                ).scalar()
                if telefonsuz:
                    raise RuntimeError(
                        f"0007 geri alinamaz: telefonu olmayan {telefonsuz} hesap var. "
                        "Eski sema telefonu birincil anahtar olarak istiyor."
                    )
                _yeniden_insa(
                    bind, "profiles", _PROFILES_ESKI, _PROFILES_ESKI_INDEKSLER
                )

        for tablo in reversed(_TABLOLAR):
            insp = sa.inspect(bind)
            if not insp.has_table(tablo.ad):
                continue
            if "telefon" in set(_kolonlar(insp, tablo.ad)):
                continue

            _yeniden_insa(
                bind,
                tablo.ad,
                tablo.eski_ddl,
                tablo.eski_indeksler,
                turetilmis={
                    "telefon": (
                        "(SELECT p.telefon FROM profiles p "
                        f"WHERE p.account_id = {tablo.ad}.account_id)"
                    )
                },
            )
    finally:
        op.execute("PRAGMA legacy_alter_table=OFF")
