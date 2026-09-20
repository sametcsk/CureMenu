"""Identity migration: the contract step, and the ratchet that keeps it closed.

Revision 0007 swapped the physical key: `profiles` is keyed on `account_id` and the
seven Faz 1 tables no longer carry a `telefon` column at all. `telefon` survives on
`profiles` alone, as a nullable unique login handle -- so a phone number can change
without taking the user's clinical history, macros and consents with it.

The ratchet below is now an equality, not a ceiling: `profiles` is the only table
allowed to carry `telefon`. A table that reaches for it again -- out of habit, or by
copying an old example -- reopens a migration that is finished, and turns this file
red before it reaches a database.
"""

import sqlite3

import pytest


# Kapalı ratchet: 0007 sonrası `telefon` taşıyan TEK tablo `profiles`. Bu küme
# büyüyemez; bir tablo daha eklemek bitmiş bir göçü yeniden açmaktır.
TELEFON_ILE_ANAHTARLANAN_TABLOLAR = {"profiles"}

# 0007'de yeniden inşa edilen yedi tablo. Hepsi `account_id` taşır, hiçbiri
# `telefon` taşımaz.
KIMLIGE_GOCEN_TABLOLAR = {
    "clinical_decisions",
    "daily_macros",
    "dietitian_clients",
    "dietitians",
    "interaction_logs",
    "media_assets",
    "saved_artifacts",
}

# Everything Faz 2 adds is born on account_id, so none of it ever has to migrate.
ACCOUNT_ID_ILE_ANAHTARLANAN_TABLOLAR = {
    "profiles",
    "user_goals",
    "user_quotas",
    "users_premium",
}


def _kolon_tasiyan_tablolar(db_path: str, kolon: str) -> set[str]:
    conn = sqlite3.connect(db_path)
    try:
        tablolar = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
            )
        ]
        return {
            tablo
            for tablo in tablolar
            if any(row[1] == kolon for row in conn.execute(f"PRAGMA table_info({tablo})"))
        }
    finally:
        conn.close()


@pytest.fixture()
def kurulu_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


# --------------------------------------------------------------------------
# Ratchet
# --------------------------------------------------------------------------


def test_telefon_yalnizca_profiles_tablosunda_kalir(kurulu_db):
    """0007 sonrası ratchet bir tavan değil, bir eşitlik."""
    mevcut = _kolon_tasiyan_tablolar(kurulu_db, "telefon")

    assert mevcut == TELEFON_ILE_ANAHTARLANAN_TABLOLAR, (
        "Fazladan telefon taşıyan: " + str(sorted(mevcut - TELEFON_ILE_ANAHTARLANAN_TABLOLAR))
        + " | Eksik: " + str(sorted(TELEFON_ILE_ANAHTARLANAN_TABLOLAR - mevcut))
    )


def test_gocen_tablolar_account_id_tasir(kurulu_db):
    """Yedi tablonun tek anahtarı artık `account_id`."""
    mevcut = _kolon_tasiyan_tablolar(kurulu_db, "account_id")

    assert KIMLIGE_GOCEN_TABLOLAR <= mevcut, (
        "account_id taşımayan: " + str(sorted(KIMLIGE_GOCEN_TABLOLAR - mevcut))
    )


def test_faz2_tablolari_account_id_ile_dogar(kurulu_db):
    mevcut = _kolon_tasiyan_tablolar(kurulu_db, "account_id")

    assert ACCOUNT_ID_ILE_ANAHTARLANAN_TABLOLAR <= mevcut


def test_account_id_profiles_birincil_anahtaridir(kurulu_db):
    """0007 fiziksel anahtarı devraldı: değişebilen telefon artık kimlik değil."""
    conn = sqlite3.connect(kurulu_db)
    try:
        sutunlar = list(conn.execute("PRAGMA table_info(profiles)"))
    finally:
        conn.close()

    pk = [row[1] for row in sutunlar if row[5]]
    assert pk == ["account_id"]

    # `TEXT PRIMARY KEY` SQLite'ta NULL kabul eder; kimliğin boş kalamayacağını
    # söyleyen tek şey bu NOT NULL.
    account_id_notnull = [row[3] for row in sutunlar if row[1] == "account_id"]
    assert account_id_notnull == [1], "account_id NOT NULL değil"


def test_telefon_artik_zorunlu_degildir(kurulu_db):
    """E-posta ile kayıt için telefon NULL kalabilmeli -- ama hâlâ tekil."""
    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO profiles (account_id, email) VALUES (?, ?)",
                ("acc-telefonsuz-1", "telefonsuz@example.com"),
            )
            conn.execute(
                "INSERT INTO profiles (account_id, email) VALUES (?, ?)",
                ("acc-telefonsuz-2", "telefonsuz2@example.com"),
            )
        assert conn.execute(
            "SELECT COUNT(*) FROM profiles WHERE telefon IS NULL"
        ).fetchone()[0] == 2

        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, account_id) VALUES (?, ?)",
                ("05551110099", "acc-telefonlu-1"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                conn.execute(
                    "INSERT INTO profiles (telefon, account_id) VALUES (?, ?)",
                    ("05551110099", "acc-telefonlu-2"),
                )
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Identity columns
# --------------------------------------------------------------------------


def test_account_id_ve_email_tekildir(kurulu_db):
    """Two accounts cannot share an identity, and NULL email must stay allowed."""
    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, account_id, email) VALUES (?, ?, ?)",
                ("05551110001", "acc-1", "a@example.com"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                conn.execute(
                    "INSERT INTO profiles (telefon, account_id) VALUES (?, ?)",
                    ("05551110002", "acc-1"),
                )
        with pytest.raises(sqlite3.IntegrityError):
            with conn:
                conn.execute(
                    "INSERT INTO profiles (telefon, account_id, email) VALUES (?, ?, ?)",
                    ("05551110003", "acc-3", "a@example.com"),
                )
    finally:
        conn.close()


def test_epostasiz_birden_fazla_hesap_yasayabilir(kurulu_db):
    """A UNIQUE index permits multiple NULLs; beta users have no email (V4)."""
    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, account_id) VALUES (?, ?)",
                ("05551110011", "acc-11"),
            )
            conn.execute(
                "INSERT INTO profiles (telefon, account_id) VALUES (?, ?)",
                ("05551110012", "acc-12"),
            )
        assert conn.execute(
            "SELECT COUNT(*) FROM profiles WHERE email IS NULL"
        ).fetchone()[0] == 2
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Identity resolver
# --------------------------------------------------------------------------


def test_yeni_profil_kaydi_account_id_uretir(kurulu_db):
    """Every account created from now on gets its immutable id at insert time."""
    from src.database import profil_kaydet_db
    from src.models import AileUyesi, KullaniciProfili

    profil = KullaniciProfili(
        ana_kullanici=AileUyesi(ad="Test", yas=30, cinsiyet="erkek")
    )
    profil_kaydet_db("05559990001", "Test", profil)

    conn = sqlite3.connect(kurulu_db)
    try:
        account_id = conn.execute(
            "SELECT account_id FROM profiles WHERE telefon = ?", ("05559990001",)
        ).fetchone()[0]
    finally:
        conn.close()

    assert account_id and len(account_id) == 36


def test_account_id_guncellemede_degismez(kurulu_db):
    """Immutable means immutable -- a profile update must not rotate the identity."""
    from src.database import profil_kaydet_db
    from src.models import AileUyesi, KullaniciProfili

    profil = KullaniciProfili(ana_kullanici=AileUyesi(ad="Test", yas=30, cinsiyet="erkek"))
    profil_kaydet_db("05559990002", "Test", profil)

    def _oku() -> str:
        conn = sqlite3.connect(kurulu_db)
        try:
            return conn.execute(
                "SELECT account_id FROM profiles WHERE telefon = ?", ("05559990002",)
            ).fetchone()[0]
        finally:
            conn.close()

    once = _oku()
    profil.ana_kullanici.kilo = 82.0
    profil_kaydet_db("05559990002", "Test", profil)

    assert _oku() == once


@pytest.mark.parametrize("alan", ["telefon", "email", "account_id"])
def test_kimlik_cozucu_uc_girdiyi_de_ayni_hesaba_baglar(kurulu_db, alan):
    """Auth passes whatever the user typed; everything downstream sees account_id only."""
    from src.db.profiles import account_id_cozumle

    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, account_id, email) VALUES (?, ?, ?)",
                ("05557770001", "acc-777", "user@example.com"),
            )
    finally:
        conn.close()

    girdiler = {
        "telefon": "05557770001",
        "email": "user@example.com",
        "account_id": "acc-777",
    }

    assert account_id_cozumle(girdiler[alan]) == "acc-777"


def test_kimlik_cozucu_eposta_buyuk_kucuk_harf_ayirmaz(kurulu_db):
    from src.db.profiles import account_id_cozumle

    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO profiles (telefon, account_id, email) VALUES (?, ?, ?)",
                ("05557770002", "acc-778", "user@example.com"),
            )
    finally:
        conn.close()

    assert account_id_cozumle("User@Example.COM") == "acc-778"


@pytest.mark.parametrize("girdi", [None, "", "   ", "bilinmeyen@example.com", "05550000000"])
def test_kimlik_cozucu_bilinmeyen_girdide_none_doner(kurulu_db, girdi):
    """Fails closed: an unresolvable identity is never invented into an account."""
    from src.db.profiles import account_id_cozumle

    assert account_id_cozumle(girdi) is None


# --------------------------------------------------------------------------
# Tek anahtar (0007 sonrası)
# --------------------------------------------------------------------------


@pytest.fixture()
def kayitli_hesap(kurulu_db):
    """Gerçek bir profil yazar ve `account_id`'sini döndürür."""
    from src.database import profil_kaydet_db
    from src.db.profiles import account_id_cozumle
    from src.models import AileUyesi, KullaniciProfili

    telefon = "05556660001"
    profil_kaydet_db(
        telefon,
        "Tek Anahtar",
        KullaniciProfili(ana_kullanici=AileUyesi(ad="Test", yas=30, cinsiyet="erkek")),
    )
    return telefon, account_id_cozumle(telefon)


def _account_id_sutunu(db_path: str, tablo: str, account_id: str):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            f"SELECT account_id FROM {tablo} WHERE account_id = ?", (account_id,)
        ).fetchone()
    finally:
        conn.close()


def test_yazicilar_account_id_ile_yazar(kurulu_db, kayitli_hesap):
    """Yazıcılar telefonu `account_id`'ye çevirip öyle yazar.

    Çağıranın elinde hâlâ JWT'den gelen telefon var; çeviri veri katmanında, tek
    bir yerde yapılır. Bu testin koruduğu şey, o çevirinin sessizce atlanmaması:
    kimliksiz yazılan bir satır hiçbir okuma yolundan geri gelmez.
    """
    from src.db.artifacts import artifact_kaydet
    from src.db.clinical import klinik_karar_kaydet
    from src.db.logs import etkilesim_logla
    from src.db.macros import makro_ekle_db
    from src.db.media import media_kaydet

    telefon, account_id = kayitli_hesap
    assert account_id, "profil account_id üretmemiş"

    etkilesim_logla(telefon, "Tek Anahtar", "Sohbet", "istek", "cevap")
    makro_ekle_db(telefon, "self", "2026-09-19", "ogle", kalori=400)
    artifact_kaydet(telefon, "self", "weekly_plan", '{"plan": "x"}')
    media_kaydet(telefon, "self", "menu_photo", b"\xff\xd8\xff\xe0test")
    klinik_karar_kaydet(
        {
            "decision_id": "dec-tek-anahtar-1",
            "telefon": telefon,
            "kimin_icin": "self",
            "request": "istek",
            "final_answer": "cevap",
            "final_action": "ANSWER",
        }
    )

    for tablo in (
        "interaction_logs",
        "daily_macros",
        "saved_artifacts",
        "media_assets",
        "clinical_decisions",
    ):
        satir = _account_id_sutunu(kurulu_db, tablo, account_id)
        assert satir is not None, f"{tablo} satırı kimliğiyle yazılmamış"


def test_kimliksiz_cagiran_icin_kimlik_uydurulmaz(kurulu_db):
    """Profili olmayan bir telefon için `account_id` NULL kalır, uydurulmaz."""
    from src.db.logs import etkilesim_logla

    etkilesim_logla("05550009999", "Profilsiz", "Sohbet", "istek", "cevap")

    conn = sqlite3.connect(kurulu_db)
    try:
        kimliksiz = conn.execute(
            "SELECT COUNT(*) FROM interaction_logs WHERE account_id IS NULL"
        ).fetchone()[0]
    finally:
        conn.close()

    assert kimliksiz == 1


@pytest.mark.parametrize(
    "yazici",
    [
        "makro_ekle_db",
        "artifact_kaydet",
        "media_kaydet",
    ],
)
def test_kimliksiz_cagiran_zorunlu_tablolarda_sessizce_yazamaz(kurulu_db, yazici):
    """`account_id NOT NULL` olan tablolarda kimliksiz yazım yüksek sesle kırılır.

    Denetim satırı (`interaction_logs`) kimliksiz de olsa tutulur, ama kullanıcının
    geri okuyacağı bir kayıt -- makro, plan, yüklenen görüntü -- kimliksiz yazılırsa
    hiçbir zaman geri gelmez. Sessiz veri kaybı yerine `ValueError`.
    """
    from src.db.artifacts import artifact_kaydet
    from src.db.macros import makro_ekle_db
    from src.db.media import media_kaydet

    cagrilar = {
        "makro_ekle_db": lambda: makro_ekle_db(
            "05550008888", "self", "2026-09-19", "ogle", kalori=400
        ),
        "artifact_kaydet": lambda: artifact_kaydet(
            "05550008888", "self", "weekly_plan", '{"plan": "x"}'
        ),
        "media_kaydet": lambda: media_kaydet(
            "05550008888", "self", "menu_photo", b"\xff\xd8\xff\xe0test"
        ),
    }

    with pytest.raises(ValueError):
        cagrilar[yazici]()


def test_kimlik_degisimi_tabloda_yetim_birakmaz(kurulu_db, kayitli_hesap):
    """Telefon değişince kullanıcının geçmişi onunla birlikte kalır.

    Göçün asıl gerekçesi bu: 0007 öncesinde numarasını değiştiren bir kullanıcı
    klinik geçmişini, makrolarını ve planlarını kaybediyordu.
    """
    from src.db.logs import etkilesim_logla, loglari_getir_db

    telefon, account_id = kayitli_hesap
    etkilesim_logla(telefon, "Tek Anahtar", "Sohbet", "eski istek", "eski cevap")

    yeni_telefon = "05556660002"
    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "UPDATE profiles SET telefon = ? WHERE account_id = ?",
                (yeni_telefon, account_id),
            )
    finally:
        conn.close()

    loglar = loglari_getir_db(yeni_telefon)
    assert len(loglar) == 1, "numara değişince geçmiş kayboldu"
    assert loglar[0]["istek"] == "eski istek"
