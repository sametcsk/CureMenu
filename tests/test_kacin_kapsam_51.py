"""Görev 51: Kaçın düzeyi kuralı olan profilde bileşik / içeriği bilinmeyen besin "kısıt yok" olamaz (K-1, K-2, K-3, K-5).

Dal YALNIZ terimlerinden en az biri besin verisinde geçen Kaçın kuralıyla tetiklenir (varfarin sarı kantaronu tetiklemez);
Kaçın kuralı ONAY DURUMUNDAN BAĞIMSIZ sayılır (onay simülasyonu K-5 kilidi). Yeni yemek/kelime listesi yok: bütün ölçüt
mevcut veriden (standart yemek malzemeleri, besin haritası, kısıt grubu alias'ları) türer.
"""
from __future__ import annotations

import pytest

import src.menu_agent as ma
from src.grocery.health import assess_item_health
from src.models import AileUyesi, Cinsiyet, KullaniciProfili, MenuAnalizi, MenuYemegi, MufettisKarari
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality import besin_karari as bk
from src.quality.besin_karari import (
    AD_TANINMADI_KURAL_KIMLIGI, EMIN_DEGIL, KACIN, KAPSAM_KURAL_KIMLIGI, KISIT_YOK, TUR_BELIRSIZ_KURAL_KIMLIGI,
    besin_karari, cikista_engelleyici_mi,
)

ISLENMIS = ["pizza", "lazanya", "hamburger", "tost", "sandviç", "börek", "kek", "çikolata", "meyve suyu"]
TEMEL = ["tavuk", "soğan", "su", "limon", "yumurta", "mantı", "menemen", "mercimek çorbası", "elma"]


def _snap(**alanlar):
    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, **alanlar)
    return resolve_profile_snapshot_from_profile("acct51", KullaniciProfili(ana_kullanici=uye), "kendim")


def _kart(ad, **alanlar):
    snap = _snap(**alanlar)
    return besin_karari(ma._profil_kisitlari(snap), list(snap.medications), list(snap.diseases), ad)


# ---------------- K-1 / K-3: kart ----------------
@pytest.mark.parametrize("profil", [{"ilaclar": ["linezolid"]}, {"ilaclar": ["mao inhibitörü"]}, {"hastaliklar": ["gut"]}])
@pytest.mark.parametrize("ad", ISLENMIS)
def test_kacin_kurallı_profilde_islenmis_gida_emin_degilim(profil, ad):
    k = _kart(ad, **profil)
    assert k.karar == EMIN_DEGIL and KAPSAM_KURAL_KIMLIGI in k.kural_kimlikleri
    assert cikista_engelleyici_mi(k)  # "pizza yiyebilirsin" taslağı sohbet ikinci hattında engellenir


@pytest.mark.parametrize("ad", ["çorba", "günün yemeği"])
def test_gut_belirsiz_yemek_emin_degilim(ad):
    assert _kart(ad, hastaliklar=["gut"]).karar == EMIN_DEGIL


@pytest.mark.parametrize("profil", [{"ilaclar": ["linezolid"]}, {"hastaliklar": ["gut"]}])
@pytest.mark.parametrize("ad", TEMEL)
def test_yanlis_alarm_kilidi_temel_gida_ve_standart_yemek_kisit_yok(profil, ad):
    assert _kart(ad, **profil).karar == KISIT_YOK


# ---------------- Karar 1: varfarin daraltması (veriden) ----------------
def test_terim_besin_verisinde_gecerse_dal_tetiklenir_takviye_terimi_tetiklemez():
    snap = _snap(ilaclar=["varfarin"])
    fc = ma._profil_kisitlari(snap)
    ilac = {"normalized_medications": [{"normalized_name": "warfarin"}]}
    gruplar = bk._kacin_terim_gruplari(fc, ilac)
    assert gruplar and not any(bk._terim_besin_verisinde(t) for g in gruplar for t in g)  # sarı kantaron besin verisinde yok
    snap2 = _snap(ilaclar=["linezolid"])
    gruplar2 = bk._kacin_terim_gruplari(ma._profil_kisitlari(snap2), {"normalized_medications": [{"normalized_name": "linezolid"}]})
    assert any(bk._terim_besin_verisinde(t) for g in gruplar2 for t in g)
    gut = bk._kacin_terim_gruplari(ma._profil_kisitlari(_snap(hastaliklar=["gut"])), {})
    assert any(bk._terim_besin_verisinde(t) for g in gut for t in g)


@pytest.mark.parametrize("ad", ISLENMIS)
def test_varfarinde_islenmis_gida_dal_tetiklenmez_davranis_ayni(ad):
    assert _kart(ad, ilaclar=["varfarin"]).karar == KISIT_YOK


def test_alerji_kokenli_block_bu_dali_tetiklemez():
    assert _kart("tavuk", alerjiler=["fındık"]).karar == KISIT_YOK  # alerji yolunu Görev 50 dalı yönetir


# ---------------- Karar 4: üst ad "peynir" geçici Emin değilim ----------------
@pytest.mark.parametrize("ad", ["peynir", "kaşar peyniri", "beyaz peynir", "parmesan", "cheddar", "poğaça (peynirli)"])
def test_linezolid_peynir_ailesi_tur_belirsiz(ad):
    k = _kart(ad, ilaclar=["linezolid"])
    assert k.karar == EMIN_DEGIL and TUR_BELIRSIZ_KURAL_KIMLIGI in k.kural_kimlikleri


def test_linezolid_salam_sucuk_hala_kacin_ve_gutte_peynir_serbest():
    assert _kart("salam", ilaclar=["linezolid"]).karar == KACIN
    assert _kart("sucuk", ilaclar=["linezolid"]).karar == KACIN
    assert _kart("peynir", hastaliklar=["gut"]).karar == KISIT_YOK


# ---------------- Karar 5 / K-5: onay durumundan bağımsız ----------------
@pytest.mark.parametrize("ilac", ["kolşisin", "takrolimus", "siklosporin", "spironolakton"])
def test_k5_onay_simulasyonunda_karisik_icecek_kisit_yok_olmaz(monkeypatch, ilac):
    # Bugün: taslak / eczacı bekleyen ilaç → eşleşmeyen her besin Emin değilim (taslak_kapsam_disi).
    assert _kart("meyve suyu", ilaclar=[ilac]).karar == EMIN_DEGIL
    # Onay simülasyonu: taslak bayrağı düşer; koruma yine de kalır (Kaçın kuralı onay durumuna bakmaz).
    monkeypatch.setattr("src.medical_knowledge.safety_checker.taslak_ilac_mi", lambda _ad: False)
    for ad in ("meyve suyu", "smoothie", "pizza"):
        k = _kart(ad, ilaclar=[ilac])
        assert k.karar == EMIN_DEGIL and (KAPSAM_KURAL_KIMLIGI in k.kural_kimlikleri or AD_TANINMADI_KURAL_KIMLIGI in k.kural_kimlikleri)
    assert _kart("tavuk", ilaclar=[ilac]).karar == KISIT_YOK  # yanlış alarm yok


# ---------------- Market ----------------
def test_market_kacin_kurali_olan_alerjisiz_profilde_kartla_tutarli():
    assert assess_item_health("pizza", allergies=[], diseases=["gut"]).status == "unknown"
    assert assess_item_health("çorba", allergies=[], diseases=["gut"]).status == "unknown"
    assert assess_item_health("pizza", allergies=[], diseases=[], medications=["linezolid"]).status == "unknown"
    assert assess_item_health("tavuk", allergies=[], diseases=["gut"]).status == "safe"


def test_market_varfarin_degismedi():
    assert assess_item_health("pizza", allergies=[], diseases=[], medications=["varfarin"]).status == "safe"


# ---------------- Menü (K-2, O-4): sınıf yalnız yükselir ----------------
def _menu(snap, ad, malzemeler, ham, sinif="uygun"):
    analiz = MenuAnalizi(yemekler=[MenuYemegi(ad=ad, malzemeler=malzemeler, malzeme_kaynagi="menude_yazan", sinif=sinif)])
    eski = ma._yapisal_cagri
    ma._yapisal_cagri = lambda prompt, sema: analiz if sema is MenuAnalizi else MufettisKarari()  # LLM en kötü durum
    try:
        return ma.menu_yapisal_analiz(ham, snap).yemekler[0].sinif
    finally:
        ma._yapisal_cagri = eski


def test_menu_linezolid_parmesan_pepperoni_yazili_uygun_olamaz():
    snap = _snap(ilaclar=["linezolid"])
    ham = "Menü\nPizza (hamur, domates, parmesan, pepperoni)\n"
    assert _menu(snap, "Pizza", ["hamur", "domates", "parmesan", "pepperoni"], ham) in {"teyit", "dikkatli", "dogrulanamadi", "kacin"}


def test_menu_gut_bilesik_yemek_teyit():
    assert _menu(_snap(hastaliklar=["gut"]), "Pizza", ["pizza"], "Menü\nPizza (pizza)\n") != "uygun"


def test_menu_alerji_icerik_bilinmiyor_tavan_koymaz_50d_k2_acik():
    """Bilinçli sınır: alerji içerik-bilinmiyor kimliği menüde tavan değildir (zeytinyağı, limon → her alerjili menü teyit
    olurdu, 50d yanlış pozitif sınıfı). K2/O-4 (fındık + krep + nutella) açık kalır: docs/klinik/bilinen_sorunlar.md."""
    snap = _snap(alerjiler=["çölyak"])
    assert _menu(snap, "Izgara Somon", ["somon", "zeytinyağı", "limon"], "Menü\nIzgara Somon (somon, zeytinyağı, limon)\n") == "uygun"


def test_menu_ad_karti_standart_tarifi_varsayip_kacin_vermez():
    """Mercimek çorbası standart tarifinde tereyağı var; menüde yazan malzemede yok → Kaçın değil teyit (restoran tarifi)."""
    snap = _snap(alerjiler=["süt"])
    sinif = _menu(snap, "Mercimek çorbası", ["kırmızı mercimek", "soğan", "havuç"], "Menü\nMercimek çorbası\n")
    assert sinif in {"teyit", "dikkatli"}


def test_menu_temel_yemek_kacin_kuralinda_uygun_kalir():
    snap = _snap(ilaclar=["linezolid"])
    assert _menu(snap, "Menemen", ["yumurta", "domates", "sivri biber"], "Menü\nMenemen (yumurta, domates, sivri biber)\n") == "uygun"


def test_menu_varfarin_degismedi():
    snap = _snap(ilaclar=["varfarin"])
    assert _menu(snap, "Pizza", ["pizza"], "Menü\nPizza (pizza)\n") == "uygun"


# ---------------- Sohbet ikinci hattı (50b) ----------------
@pytest.mark.parametrize("profil,ad", [({"ilaclar": ["linezolid"]}, "pizza"), ({"hastaliklar": ["gut"]}, "börek"),
                                       ({"ilaclar": ["linezolid"]}, "parmesan")])
def test_sohbet_taslagi_bilesik_gida_onerisi_engellenir(monkeypatch, profil, ad):
    import asyncio

    import src.llm as llm
    from src import chat_guvenlik as cg
    from src import sohbet_ayristirici as sa
    from src.messages import CIKIS_GUVENLI_DEGIL
    from tests.sahte_ayristirici import oge, tablo_ayristirici

    taslak = f"Akşam {ad} yiyebilirsin."
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", tablo_ayristirici(
        {taslak: sa.Ayristirma(niyet="oneri", besinler=[oge(ad, (), "oneriliyor")])}))
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)  # onarım düzeltmez
    snap = _snap(**profil)
    tg = cg.tur_baslat(snap, "akşam ne yesem", list(snap.medications))
    try:
        son, _, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    finally:
        llm._ISTEK_SON_TARIHI.set(None)
    assert son == CIKIS_GUVENLI_DEGIL


# ---------------- ORTA-1: sıra Kaçın > Emin değilim > Dikkat ----------------
def test_orta1_baska_kuralla_dikkat_alan_bilesik_gida_yine_emin_degilim():
    k = _kart("ıspanaklı börek", ilaclar=["linezolid", "varfarin"])  # varfarin K vitamini = Dikkat, linezolid Kaçın kuralı
    assert k.karar == EMIN_DEGIL and KAPSAM_KURAL_KIMLIGI in k.kural_kimlikleri
    assert any("warfarin-vitamin-k" in kid for kid in k.kural_kimlikleri)  # Dikkat gerekçesi kaybolmaz
    assert len(k.gerekce) >= 2


def test_orta1_yalniz_dikkat_profili_degismedi_ve_kacin_hala_kazanir():
    assert _kart("ıspanak", ilaclar=["varfarin"]).karar == "Dikkat"  # varfarin tek başına dalı açmaz
    assert _kart("sucuk", ilaclar=["linezolid", "varfarin"]).karar == KACIN


# ---------------- ORTA-2: menü tavanı ilaç kaynağı ----------------
def test_orta2_aile_profilinde_menu_tavani_uye_ilacini_gorur():
    a = AileUyesi(id="own", ad="A", yas=40, cinsiyet=Cinsiyet.ERKEK, ilaclar=["linezolid"])
    b = AileUyesi(id="b", ad="B", yas=38, cinsiyet=Cinsiyet.KADIN, hastaliklar=["gut"])
    snap = resolve_profile_snapshot_from_profile("acct51", KullaniciProfili(ana_kullanici=a, aile_uyeleri=[b]), "aile")
    assert "linezolid" in snap.medications
    assert _menu(snap, "Pizza", ["pizza"], "Menü\nPizza (pizza)\n") != "uygun"


def test_orta2_snapshot_ve_fc_ilaclari_ayrisirsa_birlesim_kullanilir():
    from types import SimpleNamespace

    fc = ma._profil_kisitlari(_snap(ilaclar=["linezolid"]))
    bos = SimpleNamespace(medications=[], diseases=[])  # snapshot ilaçları göstermiyor, fc gösteriyor
    assert ma._kart_tavani(bos, fc, "Pizza", ["pizza"]) == "teyit"
    fc_bos = ma._profil_kisitlari(_snap())
    tek = SimpleNamespace(medications=["linezolid"], diseases=[])  # tersi: snapshot gösteriyor, fc göstermiyor
    assert ma._kart_tavani(tek, fc_bos, "Pizza", ["pizza"]) == "teyit"


# ---------------- DÜŞÜK-1: katalog girdisi olmak tek bileşenli olmak değildir ----------------
@pytest.mark.parametrize("ad", ["soya peyniri", "tofu", "kuskus", "sardalya"])  # haritasız katalog girdileri
def test_dusuk1_bilesik_katalog_adi_kapsam_sorusuna_girer(ad):
    k = _kart(ad, ilaclar=["linezolid"])
    assert k.karar == EMIN_DEGIL and {KAPSAM_KURAL_KIMLIGI, TUR_BELIRSIZ_KURAL_KIMLIGI} & set(k.kural_kimlikleri)


@pytest.mark.parametrize("ad", ["tavuk eti", "salatalık", "tavuk", "somon", "yumurta"])
def test_dusuk1_usda_esli_katalog_girdisi_muaf_kalir(ad):
    assert _kart(ad, ilaclar=["linezolid"]).karar == KISIT_YOK


def test_alerjili_profil_ve_linezolid_birlikte_bilesik_gida_kapsam_kimligi_ve_engel():
    """İnceleme 2. tur: alerji dalıyla sıra etkileşimi — kapsam kimliği yumuşak muameleyi (yalnız alerji içeriği) almaz."""
    k = _kart("pizza", alerjiler=["yumurta"], ilaclar=["linezolid"])
    assert k.karar == EMIN_DEGIL and KAPSAM_KURAL_KIMLIGI in k.kural_kimlikleri
    assert cikista_engelleyici_mi(k)


def test_yoksun_siftli_katalog_adi_yalin_adiyla_aranir_celiakta_glutensiz_makarna_kapsam_sorusu_acmaz():
    assert _kart("glutensiz makarna", hastaliklar=["çölyak"]).karar == KISIT_YOK
    assert _kart("glutensiz makarna", ilaclar=["linezolid"]).karar == KISIT_YOK
