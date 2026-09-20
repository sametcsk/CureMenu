"""Persistence of computed metabolic targets.

Two properties matter here and neither is about storage. The first is that a refusal
survives the round trip: if the clinical gate declined to produce numbers, reading
the row back must still decline. A stored blocker that reads as success on the way
out would defeat the gate from the database side.

The second is staleness. `user_goals` holds derived values whose inputs live in
`profiles.profil_data`, so a weight change makes the stored target wrong. Showing a
calorie target computed from last month's weight is a clinical error, not an
untidiness, which is why invalidation is tested as hard as writing.
"""

import pytest


@pytest.fixture()
def kurulu_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


def _profil(**overrides):
    temel = {
        "cinsiyet": "erkek",
        "yas": 30,
        "boy": 180,
        "kilo": 80,
        "hedef": "Sağlıklı Yaşam",
        "aktivite_duzeyi": "orta",
    }
    temel.update(overrides)
    return temel


def _hesaplanabilir_hedef():
    from src.quality.metabolic import hesapla_metabolik_hedef

    hedef = hesapla_metabolik_hedef(_profil())
    assert hedef.hesaplanabilir, "fixture hesaplanabilir olmalı"
    return hedef


def _engelli_hedef():
    from src.quality.metabolic import hesapla_metabolik_hedef

    hedef = hesapla_metabolik_hedef(_profil(yas=15))
    assert not hedef.hesaplanabilir, "fixture engelli olmalı"
    return hedef


# --------------------------------------------------------------------------
# Round trip
# --------------------------------------------------------------------------


def test_hesaplanan_hedef_kaydedilir_ve_okunur(kurulu_db):
    from src.db.goals import hedef_getir_db, hedef_kaydet_db

    hedef = _hesaplanabilir_hedef()
    hedef_kaydet_db("acc-1", "self", hedef)

    okunan = hedef_getir_db("acc-1", "self")

    assert okunan["hesaplanabilir"] is True
    assert okunan["bmr_kcal"] == hedef.bmr_kcal
    assert okunan["tdee_kcal"] == hedef.tdee_kcal
    assert okunan["hedef_kcal"] == hedef.hedef_kcal
    assert okunan["protein_g"] == hedef.protein_g
    assert okunan["formul_versiyonu"] == hedef.formul_versiyonu


def test_hic_hesaplanmamis_hedef_none_doner(kurulu_db):
    from src.db.goals import hedef_getir_db

    assert hedef_getir_db("acc-yok", "self") is None


def test_engelli_hedef_de_kaydedilir(kurulu_db):
    """A refusal is a record, not an absence -- it answers 'why no number?'."""
    from src.db.goals import hedef_getir_db, hedef_kaydet_db
    from src.quality.metabolic import ENGEL_PEDIATRIK_YAS

    hedef_kaydet_db("acc-2", "self", _engelli_hedef())
    okunan = hedef_getir_db("acc-2", "self")

    assert okunan is not None
    assert okunan["hesaplanabilir"] is False
    assert ENGEL_PEDIATRIK_YAS in okunan["engel_nedenleri"]
    assert okunan["bmr_kcal"] is None


def test_engelli_hedef_sayi_tasimaz(kurulu_db):
    """Fail-closed must survive persistence: no blocked row may carry numbers."""
    from src.db.goals import hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-3", "self", _engelli_hedef())
    okunan = hedef_getir_db("acc-3", "self")

    for alan in ("bmr_kcal", "tdee_kcal", "hedef_kcal", "protein_g", "karbonhidrat_g", "yag_g"):
        assert okunan[alan] is None, f"{alan} engelli satırda dolu"


def test_bozuk_engel_kaydi_basari_gibi_okunmaz(kurulu_db):
    """A corrupt blocker list must not silently become 'no blockers'."""
    import sqlite3

    from src.db.goals import hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-4", "self", _hesaplanabilir_hedef())

    conn = sqlite3.connect(kurulu_db)
    try:
        with conn:
            conn.execute(
                "UPDATE user_goals SET engel_nedeni_json = ? WHERE account_id = ?",
                ("{bozuk json", "acc-4"),
            )
    finally:
        conn.close()

    okunan = hedef_getir_db("acc-4", "self")
    assert okunan["hesaplanabilir"] is False
    assert okunan["engel_nedenleri"] == ("engel_kaydi_okunamadi",)


# --------------------------------------------------------------------------
# Upsert and isolation
# --------------------------------------------------------------------------


def test_yeniden_hesap_satiri_cogaltmaz(kurulu_db):
    import sqlite3

    from src.db.goals import hedef_kaydet_db

    for _ in range(3):
        hedef_kaydet_db("acc-10", "self", _hesaplanabilir_hedef())

    conn = sqlite3.connect(kurulu_db)
    try:
        adet = conn.execute(
            "SELECT COUNT(*) FROM user_goals WHERE account_id = ?", ("acc-10",)
        ).fetchone()[0]
    finally:
        conn.close()

    assert adet == 1


def test_yeniden_hesap_engeli_temizler(kurulu_db):
    """A user who turns 18 must stop being blocked -- the upsert cannot be additive."""
    from src.db.goals import hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-11", "self", _engelli_hedef())
    hedef_kaydet_db("acc-11", "self", _hesaplanabilir_hedef())

    okunan = hedef_getir_db("acc-11", "self")
    assert okunan["hesaplanabilir"] is True
    assert okunan["engel_nedenleri"] == ()


def test_aile_uyeleri_ayri_hedef_tasir(kurulu_db):
    """Multi-profile isolation: one account, one row per target_key."""
    from src.db.goals import hedef_getir_db, hedef_kaydet_db
    from src.quality.metabolic import hesapla_metabolik_hedef

    hedef_kaydet_db("acc-12", "self", _hesaplanabilir_hedef())
    hedef_kaydet_db("acc-12", "es", hesapla_metabolik_hedef(_profil(cinsiyet="kadın", kilo=62)))

    kendisi = hedef_getir_db("acc-12", "self")
    esi = hedef_getir_db("acc-12", "es")

    assert kendisi["bmr_kcal"] != esi["bmr_kcal"]


def test_hesaplar_birbirinin_hedefini_gormez(kurulu_db):
    from src.db.goals import hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-13", "self", _hesaplanabilir_hedef())

    assert hedef_getir_db("acc-14", "self") is None


# --------------------------------------------------------------------------
# Invalidation -- the staleness contract
# --------------------------------------------------------------------------


def test_gecersizlestirme_sayilari_siler(kurulu_db):
    """Biometrics changed, so the numbers derived from them may no longer be shown."""
    from src.db.goals import hedef_gecersizlestir_db, hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-20", "self", _hesaplanabilir_hedef())
    etkilenen = hedef_gecersizlestir_db("acc-20", "self")

    okunan = hedef_getir_db("acc-20", "self")
    assert etkilenen == 1
    assert okunan["hesaplanabilir"] is False
    assert okunan["hedef_kcal"] is None
    assert "biyometri_degisti" in okunan["engel_nedenleri"]


def test_gecersizlestirme_satiri_silmez(kurulu_db):
    """The audit trail survives; only the stale numbers go."""
    from src.db.goals import hedef_gecersizlestir_db, hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-21", "self", _hesaplanabilir_hedef())
    hedef_gecersizlestir_db("acc-21", "self")

    assert hedef_getir_db("acc-21", "self") is not None


def test_hedef_belirtilmezse_hesabin_tumu_gecersizlesir(kurulu_db):
    from src.db.goals import hedef_gecersizlestir_db, hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-22", "self", _hesaplanabilir_hedef())
    hedef_kaydet_db("acc-22", "es", _hesaplanabilir_hedef())

    etkilenen = hedef_gecersizlestir_db("acc-22")

    assert etkilenen == 2
    assert hedef_getir_db("acc-22", "self")["hesaplanabilir"] is False
    assert hedef_getir_db("acc-22", "es")["hesaplanabilir"] is False


def test_gecersizlestirme_baska_hesaba_dokunmaz(kurulu_db):
    from src.db.goals import hedef_gecersizlestir_db, hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-23", "self", _hesaplanabilir_hedef())
    hedef_kaydet_db("acc-24", "self", _hesaplanabilir_hedef())

    hedef_gecersizlestir_db("acc-23")

    assert hedef_getir_db("acc-24", "self")["hesaplanabilir"] is True


def test_gecersizlestirme_yeniden_hesapla_geri_alinir(kurulu_db):
    from src.db.goals import hedef_gecersizlestir_db, hedef_getir_db, hedef_kaydet_db

    hedef_kaydet_db("acc-25", "self", _hesaplanabilir_hedef())
    hedef_gecersizlestir_db("acc-25", "self")
    hedef_kaydet_db("acc-25", "self", _hesaplanabilir_hedef())

    okunan = hedef_getir_db("acc-25", "self")
    assert okunan["hesaplanabilir"] is True
    assert okunan["hedef_kcal"] is not None


# --------------------------------------------------------------------------
# Privacy
# --------------------------------------------------------------------------


def test_hedef_satiri_hastalik_adi_tasimaz(kurulu_db):
    """PCOS lowers the carb share, but the *reason* is stored as a macro profile.

    'Why is this user's carbohydrate share lower?' stays answerable without writing
    a diagnosis into a derived table.
    """
    import sqlite3

    from src.db.goals import hedef_kaydet_db
    from src.quality.metabolic import hesapla_metabolik_hedef

    hedef = hesapla_metabolik_hedef(_profil(hastaliklar=["PCOS"]))
    hedef_kaydet_db("acc-30", "self", hedef)

    conn = sqlite3.connect(kurulu_db)
    try:
        satir = conn.execute(
            "SELECT * FROM user_goals WHERE account_id = ?", ("acc-30",)
        ).fetchone()
    finally:
        conn.close()

    metin = " ".join(str(alan).lower() for alan in satir)
    for sizinti in ("pcos", "polikistik", "diyabet", "insülin"):
        assert sizinti not in metin, f"hastalık adı hedef satırına sızmış: {sizinti}"
    assert hedef.makro_profili == "dusuk_glisemik"


# --------------------------------------------------------------------------
# Plan §6.3 -- profil kaydı ile hedef arasındaki bayatlama sözleşmesi
# --------------------------------------------------------------------------


def _kullanici_profili(**overrides):
    from src.models import AileUyesi, KullaniciProfili

    return KullaniciProfili(ana_kullanici=AileUyesi(ad="Ayse", **_profil(**overrides)))


def _hesap_kur(telefon="05551112233", **overrides):
    """Profili kaydeder ve hesaplanmış bir hedefi yerine yazar."""
    from src.db.goals import hedef_kaydet_db
    from src.db.profiles import account_id_cozumle, profil_kaydet_db

    profil_kaydet_db(telefon, "Ayse", _kullanici_profili(**overrides))
    account_id = account_id_cozumle(telefon)
    assert account_id, "yeni profil account_id almalı"
    hedef_kaydet_db(account_id, "self", _hesaplanabilir_hedef())
    return account_id


def test_kilo_degisince_hedef_gecersizlesir(kurulu_db):
    """Kilo güncellendiğinde eski kiloyla hesaplanmış kalori artık gösterilemez."""
    from src.db.goals import hedef_getir_db
    from src.db.profiles import profil_kaydet_db

    account_id = _hesap_kur()
    assert hedef_getir_db(account_id, "self")["hesaplanabilir"] is True

    profil_kaydet_db("05551112233", "Ayse", _kullanici_profili(kilo=92))

    okunan = hedef_getir_db(account_id, "self")
    assert okunan["hesaplanabilir"] is False
    assert "biyometri_degisti" in okunan["engel_nedenleri"]
    assert okunan["hedef_kcal"] is None


def test_hastalik_eklenince_hedef_gecersizlesir(kurulu_db):
    """Hastalık makro dağılımının girdisidir; değişimi hedefi bayatlatır."""
    from src.db.goals import hedef_getir_db
    from src.db.profiles import profil_kaydet_db

    account_id = _hesap_kur(telefon="05551112244")
    profil_kaydet_db(
        "05551112244", "Ayse", _kullanici_profili(hastaliklar=["PCOS"])
    )

    assert hedef_getir_db(account_id, "self")["hesaplanabilir"] is False


def test_alakasiz_alan_degisince_hedef_korunur(kurulu_db):
    """Notlar veya ad değişimi hedefi bozmaz -- aksi halde her kayıt hedefi siler."""
    from src.db.goals import hedef_getir_db
    from src.db.profiles import profil_kaydet_db

    account_id = _hesap_kur(telefon="05551112255")
    onceki = hedef_getir_db(account_id, "self")

    profil_kaydet_db("05551112255", "Ayse", _kullanici_profili(notlar="zeytin sevmez"))

    sonraki = hedef_getir_db(account_id, "self")
    assert sonraki["hesaplanabilir"] is True
    assert sonraki["hedef_kcal"] == onceki["hedef_kcal"]


def test_aile_uyesi_degisimi_diger_uyenin_hedefini_bozmaz(kurulu_db):
    """Eşin kilosu değiştiğinde ana kullanıcının hedefi yerinde kalır."""
    from src.db.goals import hedef_getir_db, hedef_kaydet_db
    from src.db.profiles import account_id_cozumle, profil_kaydet_db
    from src.models import AileUyesi, KullaniciProfili

    es = AileUyesi(id="es-1", ad="Mehmet", **_profil(cinsiyet="erkek", kilo=88))
    ana = AileUyesi(ad="Ayse", **_profil())

    profil_kaydet_db(
        "05551112266", "Ayse", KullaniciProfili(ana_kullanici=ana, aile_uyeleri=[es])
    )
    account_id = account_id_cozumle("05551112266")
    hedef_kaydet_db(account_id, "self", _hesaplanabilir_hedef())
    hedef_kaydet_db(account_id, "es-1", _hesaplanabilir_hedef())

    es_yeni = AileUyesi(id="es-1", ad="Mehmet", **_profil(cinsiyet="erkek", kilo=95))
    profil_kaydet_db(
        "05551112266",
        "Ayse",
        KullaniciProfili(ana_kullanici=ana, aile_uyeleri=[es_yeni]),
    )

    assert hedef_getir_db(account_id, "es-1")["hesaplanabilir"] is False
    assert hedef_getir_db(account_id, "self")["hesaplanabilir"] is True
