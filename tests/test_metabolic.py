"""Metabolic goal engine: deterministic arithmetic plus a fail-closed clinical gate.

Two things are under test and they are not the same thing.

The first is arithmetic. BMR, TDEE and the macro split must be reproducible to the
decimal, because a calorie target is shown to a user as a number and a number that
moves between two identical requests is not a recommendation, it is noise. No LLM
touches this path.

The second is the gate, and it is the reason this module exists in `src/quality/`
rather than next to the database code. There are profiles for which the Mifflin-St
Jeor equation is not validated -- children, declared pregnancy, declared renal
failure, a body-mass index outside the range the formula was derived on -- and for
those the correct output is not a cautious number. It is no number at all, plus a
machine-readable reason. `hesaplanabilir=False` is the contract that carries that
refusal into the database and out to the user.
"""

import pytest

from src.quality.metabolic import (
    AKTIVITE_CARPANLARI,
    ENGEL_BIYOMETRI_ONAYSIZ,
    ENGEL_BMI_ARALIK_DISI,
    ENGEL_BOBREK_YETMEZLIGI,
    ENGEL_GEBELIK_EMZIRME,
    ENGEL_PEDIATRIK_YAS,
    FORMUL_VERSIYONU,
    hesapla_metabolik_hedef,
)


def _profil(**overrides) -> dict:
    """A profile that computes cleanly, so each test can break exactly one thing."""
    taban = {
        "ad": "Test",
        "yas": 30,
        "cinsiyet": "erkek",
        "boy": 180,
        "kilo": 80.0,
        "hedef": "Sağlıklı Yaşam",
        "aktivite_duzeyi": "orta",
        "hastaliklar": [],
        "ilaclar": [],
    }
    taban.update(overrides)
    return taban


# --------------------------------------------------------------------------
# Arithmetic -- Mifflin-St Jeor
# --------------------------------------------------------------------------


def test_erkek_bmr_mifflin_st_jeor_formulunu_izler():
    # Arrange: 10*80 + 6.25*180 - 5*30 + 5 = 1780
    profil = _profil()

    # Act
    sonuc = hesapla_metabolik_hedef(profil)

    # Assert
    assert sonuc.hesaplanabilir is True
    assert sonuc.bmr_kcal == pytest.approx(1780.0)


def test_kadin_bmr_erkekten_166_kcal_dusuktur():
    """The male and female constants differ by exactly 166 kcal (+5 vs -161)."""
    erkek = hesapla_metabolik_hedef(_profil(cinsiyet="erkek"))
    kadin = hesapla_metabolik_hedef(_profil(cinsiyet="kadın"))

    assert erkek.bmr_kcal - kadin.bmr_kcal == pytest.approx(166.0)


def test_cinsiyet_turkce_i_harfi_olmadan_da_cozulur():
    """`kadin` and `kadın` are the same person; normalization is not optional."""
    noktali = hesapla_metabolik_hedef(_profil(cinsiyet="kadın"))
    noktasiz = hesapla_metabolik_hedef(_profil(cinsiyet="Kadin"))

    assert noktasiz.hesaplanabilir is True
    assert noktasiz.bmr_kcal == noktali.bmr_kcal


def test_tdee_aktivite_carpani_ile_olculur():
    profil = _profil(aktivite_duzeyi="orta")

    sonuc = hesapla_metabolik_hedef(profil)

    assert sonuc.tdee_kcal == pytest.approx(1780.0 * AKTIVITE_CARPANLARI["orta"])


def test_bes_aktivite_kademesi_standart_carpanlari_tasir():
    assert AKTIVITE_CARPANLARI == {
        "hareketsiz": 1.2,
        "hafif": 1.375,
        "orta": 1.55,
        "aktif": 1.725,
        "cok_aktif": 1.9,
    }


def test_ayni_girdi_ayni_sayiyi_uretir():
    """Determinism is the whole reason this is not an LLM call."""
    ilk = hesapla_metabolik_hedef(_profil())
    ikinci = hesapla_metabolik_hedef(_profil())

    assert ilk == ikinci
    assert ilk.formul_versiyonu == FORMUL_VERSIYONU


# --------------------------------------------------------------------------
# Goal -> calorie adjustment
# --------------------------------------------------------------------------


def test_yag_yakimi_tdee_uzerinden_acik_uygular():
    sonuc = hesapla_metabolik_hedef(_profil(hedef="Yağ Yakımı"))

    assert sonuc.hedef_kcal == pytest.approx(sonuc.tdee_kcal * 0.80, abs=0.05)
    assert sonuc.hedef_kcal < sonuc.tdee_kcal


def test_kas_kazanimi_tdee_uzerine_fazla_ekler():
    sonuc = hesapla_metabolik_hedef(_profil(hedef="Kas Kazanımı"))

    assert sonuc.hedef_kcal == pytest.approx(sonuc.tdee_kcal * 1.10, abs=0.05)


def test_genel_hedef_tdee_yi_degistirmez():
    sonuc = hesapla_metabolik_hedef(_profil(hedef="Sağlıklı Yaşam"))

    assert sonuc.hedef_kcal == pytest.approx(sonuc.tdee_kcal)


def test_kalori_hedefi_asla_bmr_altina_inmez():
    """A deficit below basal metabolic rate is a starvation prescription.

    A sedentary user asking for fat loss produces TDEE*0.80 = BMR*0.96, which is
    below basal need. The clamp is what stops the engine from printing it.
    """
    profil = _profil(aktivite_duzeyi="hareketsiz", hedef="Yağ Yakımı")

    sonuc = hesapla_metabolik_hedef(profil)

    assert sonuc.tdee_kcal * 0.80 < sonuc.bmr_kcal, "senaryo artık taban altına inmiyor"
    assert sonuc.hedef_kcal == pytest.approx(sonuc.bmr_kcal)


# --------------------------------------------------------------------------
# Macro split
# --------------------------------------------------------------------------


def test_makrolar_hedef_kaloriyi_tuketir():
    """4/4/9 kcal per gram must add back up to the calorie target."""
    sonuc = hesapla_metabolik_hedef(_profil())

    toplam = sonuc.protein_g * 4 + sonuc.karbonhidrat_g * 4 + sonuc.yag_g * 9

    assert toplam == pytest.approx(sonuc.hedef_kcal, rel=0.01)


def test_kas_kazaniminda_protein_payi_artar():
    genel = hesapla_metabolik_hedef(_profil(hedef="Sağlıklı Yaşam"))
    kas = hesapla_metabolik_hedef(_profil(hedef="Kas Kazanımı"))

    genel_pay = genel.protein_g * 4 / genel.hedef_kcal
    kas_pay = kas.protein_g * 4 / kas.hedef_kcal

    assert kas_pay > genel_pay


def test_pcos_hedef_degil_girdi_kisitidir_ve_karbonhidrati_dusurur():
    """PCOS is a declared diagnosis in `hastaliklar`, never a selectable goal.

    Putting it in a goal dropdown would let a user diagnose themselves, which is
    exactly what the diagnosis shield exists to prevent. Here it only reshapes the
    macro split toward a lower glycemic load.
    """
    kontrol = hesapla_metabolik_hedef(_profil(hastaliklar=[]))
    pcos = hesapla_metabolik_hedef(_profil(hastaliklar=["PCOS"]))

    assert pcos.hesaplanabilir is True
    kontrol_karb = kontrol.karbonhidrat_g * 4 / kontrol.hedef_kcal
    pcos_karb = pcos.karbonhidrat_g * 4 / pcos.hedef_kcal
    assert pcos_karb < kontrol_karb


def test_diyabet_beyani_da_karbonhidrat_payini_dusurur():
    kontrol = hesapla_metabolik_hedef(_profil(hastaliklar=[]))
    diyabet = hesapla_metabolik_hedef(_profil(hastaliklar=["Tip 2 Diyabet"]))

    kontrol_karb = kontrol.karbonhidrat_g * 4 / kontrol.hedef_kcal
    diyabet_karb = diyabet.karbonhidrat_g * 4 / diyabet.hedef_kcal
    assert diyabet_karb < kontrol_karb


# --------------------------------------------------------------------------
# Fail-closed clinical gate
# --------------------------------------------------------------------------


def _engel_bekle(profil: dict, beklenen_engel: str):
    """Every blocker has the same shape: no numbers, one named reason."""
    sonuc = hesapla_metabolik_hedef(profil)

    assert sonuc.hesaplanabilir is False, "engel bekleniyordu, sayı üretildi"
    assert beklenen_engel in sonuc.engel_nedenleri
    assert sonuc.bmr_kcal is None
    assert sonuc.tdee_kcal is None
    assert sonuc.hedef_kcal is None
    assert sonuc.protein_g is None
    assert sonuc.karbonhidrat_g is None
    assert sonuc.yag_g is None
    return sonuc


def test_resit_olmayan_profil_icin_sayi_uretilmez():
    """Mifflin-St Jeor is not validated in paediatrics and caloric restriction harms growth."""
    _engel_bekle(_profil(yas=17), ENGEL_PEDIATRIK_YAS)


def test_on_sekiz_yas_sinirdir_ve_gecer():
    sonuc = hesapla_metabolik_hedef(_profil(yas=18))

    assert sonuc.hesaplanabilir is True


@pytest.mark.parametrize("beyan", ["Gebelik", "hamilelik", "Emzirme dönemi"])
def test_gebelik_veya_emzirme_beyani_hesabi_kapatir(beyan):
    """Energy requirement in pregnancy and lactation is outside the formula's scope."""
    _engel_bekle(_profil(hastaliklar=[beyan]), ENGEL_GEBELIK_EMZIRME)


@pytest.mark.parametrize("beyan", ["Kronik Böbrek Yetmezliği", "KBY evre 3", "böbrek yetmezliği"])
def test_bobrek_yetmezliginde_protein_hedefi_hic_uretilmez(beyan):
    """A protein target can be actively harmful in chronic kidney disease.

    The engine does not lower the number, it refuses to produce one -- the dose
    belongs to a nephrologist, not to a nutrition app.
    """
    sonuc = _engel_bekle(_profil(hastaliklar=[beyan]), ENGEL_BOBREK_YETMEZLIGI)

    assert sonuc.protein_g is None


def test_bobrek_kelimesi_tek_basina_engel_degildir():
    """`böbrek taşı` is not renal failure; a substring match would over-block."""
    sonuc = hesapla_metabolik_hedef(_profil(hastaliklar=["Böbrek taşı"]))

    assert sonuc.hesaplanabilir is True


def test_aktivite_duzeyi_beyan_edilmemisse_hesap_yapilmaz():
    """Biometrics carry model defaults (boy=170, kilo=70) that nobody typed.

    `aktivite_duzeyi` is a Faz 2 field with no default, so its presence is the only
    deterministic proof that the user actually confirmed their own biometrics. Absent
    it, the engine would be computing a calorie target from placeholder data.
    """
    profil = _profil()
    profil.pop("aktivite_duzeyi")

    _engel_bekle(profil, ENGEL_BIYOMETRI_ONAYSIZ)


@pytest.mark.parametrize("deger", [None, "", "cok_hareketli", "extreme"])
def test_taninmayan_aktivite_duzeyi_varsayilana_dusmez(deger):
    """An unknown level must block, not silently become `orta`."""
    _engel_bekle(_profil(aktivite_duzeyi=deger), ENGEL_BIYOMETRI_ONAYSIZ)


@pytest.mark.parametrize(
    ("boy", "kilo"),
    [
        (180, 50.0),   # BMI 15.4 -- severe underweight
        (160, 120.0),  # BMI 46.9 -- above the validated range
    ],
)
def test_bmi_valide_araligin_disindaysa_hesap_yapilmaz(boy, kilo):
    _engel_bekle(_profil(boy=boy, kilo=kilo), ENGEL_BMI_ARALIK_DISI)


def test_engeller_kisa_devre_yapmadan_toplanir():
    """An audit record needs every reason, not just the first one hit."""
    profil = _profil(yas=15, boy=180, kilo=48.0, hastaliklar=["Gebelik"])

    sonuc = hesapla_metabolik_hedef(profil)

    assert sonuc.hesaplanabilir is False
    assert ENGEL_PEDIATRIK_YAS in sonuc.engel_nedenleri
    assert ENGEL_BMI_ARALIK_DISI in sonuc.engel_nedenleri
    assert ENGEL_GEBELIK_EMZIRME in sonuc.engel_nedenleri


def test_engel_nedenleri_deterministik_siradadir():
    """The reason tuple is persisted as JSON; an unstable order churns the row."""
    profil = _profil(yas=15, boy=180, kilo=48.0, hastaliklar=["Gebelik"])

    ilk = hesapla_metabolik_hedef(profil)
    ikinci = hesapla_metabolik_hedef(dict(profil))

    assert ilk.engel_nedenleri == ikinci.engel_nedenleri
    assert list(ilk.engel_nedenleri) == sorted(ilk.engel_nedenleri)


def test_sonuc_degistirilemez():
    """The result is an audit record; callers must not be able to edit it in place."""
    import dataclasses

    sonuc = hesapla_metabolik_hedef(_profil())

    with pytest.raises(dataclasses.FrozenInstanceError):
        sonuc.hedef_kcal = 9999  # type: ignore[misc]


def test_sonuc_hicbir_phi_tasimaz():
    """Only derived scalars leave the engine -- no name, no disease, no free text.

    Whatever this dataclass holds is one step away from being logged or persisted,
    so the declared-disease list must not survive the boundary.
    """
    import dataclasses

    sonuc = hesapla_metabolik_hedef(_profil(ad="Ayşe Yılmaz", hastaliklar=["PCOS"]))
    alanlar = dataclasses.asdict(sonuc)

    duz = str(alanlar).casefold()
    assert "ayşe" not in duz
    assert "pcos" not in duz
    assert "hastaliklar" not in alanlar
    assert "ad" not in alanlar
