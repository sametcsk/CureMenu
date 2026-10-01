"""Migration parity: `alembic upgrade head` must produce the same schema as `_ensure_db()`.

The project has two schema authorities -- raw SQL in `src/database.py` for local
and test runs, and `alembic/versions/` for deployed databases. Nothing enforced
that they agree until this test; a table added to only one of them silently
worked in development and broke on deploy.
"""

import os
import sqlite3

import pytest


def _schema(db_path: str) -> dict[str, set[str]]:
    """Return {table: {column, ...}} for one SQLite file, ignoring bookkeeping tables."""
    conn = sqlite3.connect(db_path)
    try:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
            ).fetchall()
        ]
        return {
            table: {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for table in tables
        }
    finally:
        conn.close()


def _indexes(db_path: str) -> set[str]:
    """Return every explicitly created index name in one SQLite file."""
    conn = sqlite3.connect(db_path)
    try:
        return {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' "
                "AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
    finally:
        conn.close()


def _config():
    """Alembic config that does NOT reconfigure logging.

    `Config("alembic.ini")` makes `alembic/env.py` call `fileConfig()`, which
    disables every logger already created in this process and silently breaks
    unrelated log-assertion tests later in the run. Only `script_location` is
    needed here; the database URL comes from `CUREMENU_DB_PATH` via env.py.
    """
    from alembic.config import Config

    config = Config()
    config.set_main_option("script_location", "alembic")
    return config


def _alembic_schema(tmp_path, monkeypatch) -> dict[str, set[str]]:
    """Build a database purely from the migration chain."""
    from alembic import command

    db_file = tmp_path / "alembic_head.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    command.upgrade(_config(), "head")
    return _schema(str(db_file))


def _ensure_db_schema(tmp_path, monkeypatch) -> dict[str, set[str]]:
    """Build a database purely from the raw-SQL bootstrap."""
    import src.database as db
    from src.config import settings

    db_file = tmp_path / "ensure_db.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    monkeypatch.setattr(settings, "CUREMENU_DB_PATH", str(db_file))
    db.reset_db_state()
    db._ensure_db()
    return _schema(str(db_file))


@pytest.fixture()
def schemas(tmp_path, monkeypatch):
    original = os.getenv("CUREMENU_DB_PATH")
    try:
        return _alembic_schema(tmp_path, monkeypatch), _ensure_db_schema(tmp_path, monkeypatch)
    finally:
        if original is None:
            monkeypatch.delenv("CUREMENU_DB_PATH", raising=False)
        else:
            monkeypatch.setenv("CUREMENU_DB_PATH", original)


def test_alembic_head_and_ensure_db_create_the_same_tables(schemas):
    alembic_schema, ensure_schema = schemas

    assert set(alembic_schema) == set(ensure_schema), (
        "Sadece Alembic'te: " + str(sorted(set(alembic_schema) - set(ensure_schema)))
        + " | Sadece _ensure_db'de: " + str(sorted(set(ensure_schema) - set(alembic_schema)))
    )


def test_alembic_head_and_ensure_db_create_the_same_columns(schemas):
    alembic_schema, ensure_schema = schemas

    farklar = {
        table: {
            "sadece_alembic": sorted(alembic_schema[table] - ensure_schema[table]),
            "sadece_ensure_db": sorted(ensure_schema[table] - alembic_schema[table]),
        }
        for table in set(alembic_schema) & set(ensure_schema)
        if alembic_schema[table] != ensure_schema[table]
    }

    assert not farklar, f"Kolon paritesi bozuk: {farklar}"


def test_curebot_tables_exist_in_both_authorities(schemas):
    alembic_schema, ensure_schema = schemas

    for table in ("dietitians", "dietitian_clients", "expert_rules", "verified_recipes", "daily_macros"):
        assert table in alembic_schema, f"{table} Alembic zincirinde yok"
        assert table in ensure_schema, f"{table} _ensure_db() içinde yok"


def test_migration_head_is_reversible(tmp_path, monkeypatch):
    """A migration that cannot be rolled back is not a safe deploy.

    Revizyondan bağımsızdır: head ne olursa olsun bir aşağı, bir yukarı gidip
    aynı şemaya dönmelidir. Belirli bir revizyonun neyi geri vermesi gerektiği
    aşağıdaki kendi testinde tutulur -- burada iddia edilirse, head ilerlediği
    anda test sessizce artık head olmayan bir adımı ölçmeye başlar.
    """
    from alembic import command

    db_file = tmp_path / "roundtrip.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "head")
    before = _schema(str(db_file))
    command.downgrade(config, "-1")
    command.upgrade(config, "head")
    after_upgrade = _schema(str(db_file))

    assert before == after_upgrade


def test_ensure_db_ile_kurulmus_db_0010den_head_e_hatasiz_yukselir(tmp_path, monkeypatch):
    """`_ensure_db()` şemayı zaten üretmiş bir DB'de `upgrade head` düşmemeli.

    Yerel geliştirmede uygulama önce açılır, migration sonra çalışır; 0011'in
    koşulsuz `create_table`'ı tam bu sırada `table meal_status already exists`
    ile düşmüştü. Sonuç, sıfırdan `upgrade head` ile aynı tablo/kolon/indeks
    kümesi olmalıdır.
    """
    from alembic import command

    import src.database as db
    from src.config import settings

    config = _config()

    sifirdan = tmp_path / "sifirdan.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(sifirdan))
    command.upgrade(config, "head")

    onceden = tmp_path / "ensure_sonra_alembic.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(onceden))
    monkeypatch.setattr(settings, "CUREMENU_DB_PATH", str(onceden))
    db.reset_db_state()
    db._ensure_db()
    command.stamp(config, "20260926_0010")
    command.upgrade(config, "head")

    assert _schema(str(onceden)) == _schema(str(sifirdan))
    assert _indexes(str(onceden)) == _indexes(str(sifirdan))


TELEFON_DARALTILAN_TABLOLAR = (
    "interaction_logs",
    "clinical_decisions",
    "daily_macros",
    "saved_artifacts",
    "media_assets",
    "dietitians",
    "dietitian_clients",
)


def test_0007_contract_geri_alininca_telefonu_iade_eder(tmp_path, monkeypatch):
    """0007 CONTRACT adımıdır: sahip olduğu ve geri vermesi gereken şey `telefon`.

    Kendisinden önceki EXPAND revizyonlarından farkı budur -- onlar `account_id`
    kolonlarını geri alışta bilerek yerinde bırakır. Test head'e değil 0007'ye
    çakılıdır; zincire yeni revizyon eklendiğinde ölçtüğü şey değişmez.
    """
    from alembic import command

    db_file = tmp_path / "contract_0007.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "20260920_0007")
    before = _schema(str(db_file))
    command.downgrade(config, "20260919_0006")
    after_downgrade = _schema(str(db_file))

    for tablo in TELEFON_DARALTILAN_TABLOLAR:
        assert "telefon" not in before[tablo], f"{tablo}.telefon 0007'de hâlâ var"
        assert "account_id" in before[tablo], f"{tablo}.account_id 0007'de yok"
        assert "telefon" in after_downgrade[tablo], f"{tablo}.telefon geri gelmedi"

    command.upgrade(config, "20260920_0007")
    assert _schema(str(db_file)) == before


def test_expand_revizyonu_profiles_verisini_kaybetmez(monkeypatch):
    """An EXPAND step that loses a row is not an expand.

    `profiles.account_id`/`email` survive a downgrade on purpose (see 0005's
    `downgrade` docstring): the identity is immutable, so dropping and regenerating
    it would hand every user a new one on the way back up.

    `CUREMENU_DB_PATH` `monkeypatch` ile kurulur. Ham `os.environ` ataması ve onu
    `pop` ile kaldıran bir söküm, değişkeni kabuğundan almış bir geliştiricide
    onu geri getirmez: kalan testler ve `alembic/env.py` sessizce varsayılan
    gerçek veritabanına düşer.
    """
    import sqlite3
    import tempfile
    from pathlib import Path

    from alembic import command

    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "expand.db"
        monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
        config = _config()

        command.upgrade(config, "20260916_0004")

        conn = sqlite3.connect(str(db_file))
        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, kullanici_adi, profil_data) VALUES (?, ?, ?)",
                ("05551112233", "Beta Kullanıcı", "{}"),
            )
        conn.close()

        command.upgrade(config, "head")

        conn = sqlite3.connect(str(db_file))
        satir = conn.execute(
            "SELECT telefon, kullanici_adi, account_id, email FROM profiles"
        ).fetchall()
        conn.close()

        assert len(satir) == 1
        telefon, kullanici_adi, account_id, email = satir[0]
        assert telefon == "05551112233", "telefon kaybolmuş"
        assert kullanici_adi == "Beta Kullanıcı"
        assert account_id and len(account_id) == 36, "account_id backfill edilmemiş"
        assert email is None, "e-postası olmayan beta kullanıcısı NULL kalmalı"


def test_0006_cocuk_tablolari_geri_doldurur_ve_0007_tasir(monkeypatch):
    """Göç öncesi yazılmış bir satır, iki adımın sonunda da hâlâ kullanıcısına bağlı.

    0006 (EXPAND) telefonla yazılmış satırlara `account_id` verir; 0007 (CONTRACT)
    tabloları o kimlik üzerine yeniden inşa eder ve `telefon` kolonunu düşürür. Bu
    test zinciri baştan sona yürütür, çünkü asıl risk tek bir revizyonda değil,
    ikisinin arasında: geri doldurulmayan bir satır 0007'nin inşasında yetim kalır.

    Profili olmayan satır da izlenir: göç veri silmez, yalnızca kimliksiz bırakır.
    """
    import sqlite3
    import tempfile
    from pathlib import Path

    from alembic import command

    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "backfill.db"
        monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
        config = _config()

        command.upgrade(config, "20260918_0005")

        conn = sqlite3.connect(str(db_file))
        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, kullanici_adi, profil_data, account_id) "
                "VALUES (?, ?, ?, ?)",
                ("05551112244", "Göç Testi", "{}", "acc-0006-test"),
            )
            conn.execute(
                "INSERT INTO interaction_logs (telefon, kullanici_adi, sayfa, istek, cevap, tarih) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("05551112244", "Göç Testi", "Sohbet", "istek", "cevap", "2026-09-18T10:00:00"),
            )
            conn.execute(
                "INSERT INTO daily_macros (telefon, target_key, tarih, ogun, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                ("05551112244", "self", "2026-09-18", "ogle", "2026-09-18T12:00:00"),
            )
            # Profili olmayan bir satır: göç bunu silmez, kimliksiz bırakır.
            conn.execute(
                "INSERT INTO interaction_logs (telefon, kullanici_adi, sayfa, istek, cevap, tarih) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("05559998877", "Yetim", "Sohbet", "istek", "cevap", "2026-09-18T10:00:00"),
            )
        conn.close()

        # --- EXPAND: telefon hâlâ yerinde, kimlik yanına eklenmiş olmalı.
        command.upgrade(config, "20260919_0006")

        conn = sqlite3.connect(str(db_file))
        try:
            log_account = conn.execute(
                "SELECT account_id FROM interaction_logs WHERE telefon = ?",
                ("05551112244",),
            ).fetchone()[0]
            makro_account = conn.execute(
                "SELECT account_id FROM daily_macros WHERE telefon = ?",
                ("05551112244",),
            ).fetchone()[0]
            yetim = conn.execute(
                "SELECT COUNT(*) FROM interaction_logs WHERE telefon = ?",
                ("05559998877",),
            ).fetchone()[0]
        finally:
            conn.close()

        assert log_account == "acc-0006-test", "interaction_logs geri doldurulmamış"
        assert makro_account == "acc-0006-test", "daily_macros geri doldurulmamış"
        assert yetim == 1, "profili olmayan satır silinmiş -- göç veri silmez"

        # --- CONTRACT: telefon kolonu düşer, satırlar kimlikleriyle taşınır.
        command.upgrade(config, "head")

        conn = sqlite3.connect(str(db_file))
        try:
            log_sayisi = conn.execute(
                "SELECT COUNT(*) FROM interaction_logs WHERE account_id = ?",
                ("acc-0006-test",),
            ).fetchone()[0]
            makro_sayisi = conn.execute(
                "SELECT COUNT(*) FROM daily_macros WHERE account_id = ?",
                ("acc-0006-test",),
            ).fetchone()[0]
            kimliksiz = conn.execute(
                "SELECT COUNT(*) FROM interaction_logs WHERE account_id IS NULL"
            ).fetchone()[0]
            toplam_log = conn.execute("SELECT COUNT(*) FROM interaction_logs").fetchone()[0]
        finally:
            conn.close()

        assert log_sayisi == 1, "interaction_logs satırı yeniden inşada kayboldu"
        assert makro_sayisi == 1, "daily_macros satırı yeniden inşada kayboldu"
        assert kimliksiz == 1, "kimliksiz satır 0007'de silinmiş -- CONTRACT veri silmez"
        assert toplam_log == 2, "yeniden inşa satır sayısını değiştirdi"


def test_0010_icd11_cache_satirlarini_siler_tabloyu_birakir(tmp_path, monkeypatch):
    """0010: LLM dönemi ICD-11 önbelleği boşaltılır; tablo DROP edilmez (§11.4-24)."""
    from alembic import command

    db_file = tmp_path / "icd11_0010.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "20260922_0009")
    conn = sqlite3.connect(db_file)
    conn.execute("INSERT INTO icd11_cache (cache_key, sonuc) VALUES (?, ?)",
                 ("kronik böbrek hastalığı", "[GB61.Z Chronic kidney disease] (kronik böbrek hastalığı)"))
    conn.commit()
    conn.close()

    command.upgrade(config, "20260926_0010")
    conn = sqlite3.connect(db_file)
    try:
        assert conn.execute("SELECT COUNT(*) FROM icd11_cache").fetchone()[0] == 0
    finally:
        conn.close()
    assert "icd11_cache" in _schema(str(db_file))
