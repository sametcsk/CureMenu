"""Görev 20: intolerans her karar yolunda Dikkat; alerji aynı yolda Kaçın. Yalnız sentetik profiller."""
import pytest

from src.grocery.basket import build_basket_summary
from src.grocery.health import assess_item_health
from src.grocery.price_provider import EstimatedCatalogPriceProvider
from src.grocery.profile import grocery_profile_facts
from src.messages import INTOLERANS_MESAJI
from src.models import AileUyesi, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.food_constraints import resolve_food_constraints_from_snapshot
from src.quality.llm_constraints import llm_kisit_ozeti
from src.quality.rule_engine import RuleEngine
from src.routers.tools import _check_tool_output_safety


def _snap(**alan):
    uye = AileUyesi(ad="Test", yas=30, cinsiyet="kadın", **alan)
    return resolve_profile_snapshot_from_profile("acc", KullaniciProfili(ana_kullanici=uye), "kendim")


INTOLERANS = {"intoleranslar": ["laktoz"]}
ALERJI = {"alerjiler": ["süt alerjisi"]}
UYARI = INTOLERANS_MESAJI.format(malzeme="laktoz")


def test_snapshot_cozucu_intoleransi_gecirir():
    fc = resolve_food_constraints_from_snapshot(_snap(**INTOLERANS))
    assert fc.hard_avoid_ingredients == ()
    assert "süt" in {t.casefold() for t in fc.caution_ingredients}
    fa = resolve_food_constraints_from_snapshot(_snap(**ALERJI, **INTOLERANS))
    assert "süt" in {t.casefold() for t in fa.hard_avoid_ingredients}
    assert "süt" not in {t.casefold() for t in fa.caution_ingredients}


def test_alisveris_sagligi_dikkat_ve_kacin():
    assert assess_item_health("süt", allergies=[], diseases=[], intolerances=["laktoz"]).status == "caution"
    assert assess_item_health("süt", allergies=["süt alerjisi"], diseases=[], intolerances=["laktoz"]).status == "avoid"
    assert assess_item_health("pirinç", allergies=[], diseases=[], intolerances=["laktoz"]).status == "safe"


def test_alisveris_cozulemeyen_intolerans_guvenli_sayilmaz():
    sonuc = assess_item_health("pirinç", allergies=[], diseases=[], intolerances=["fruktoz"])
    assert sonuc.status == "unknown"


def test_sepet_ozeti_dikkat_ve_kacin():
    ürün = [{"name": "süt", "category": "temel_gida"}]

    fiyat = EstimatedCatalogPriceProvider()
    sepet = build_basket_summary(ürün, price_provider=fiyat, allergies=[], diseases=[], intolerances=["laktoz"])
    assert sepet["caution_items"] == 1 and not sepet["excluded_items"]
    sepet = build_basket_summary(ürün, price_provider=fiyat, allergies=["süt alerjisi"], diseases=[], intolerances=["laktoz"])
    assert sepet["avoid_items"] == 1 and sepet["excluded_items"]


def test_arac_cikti_guvenligi_dikkat_ve_kacin():
    metin = "Sütlaç\nMalzemeler: süt, pirinç, şeker"
    dikkat = _check_tool_output_safety(_snap(**INTOLERANS), metin)
    assert not dikkat["blocked"] and dikkat["review_required"]
    assert UYARI in dikkat["findings"]
    kacin = _check_tool_output_safety(_snap(**ALERJI, **INTOLERANS), metin)
    assert kacin["blocked"]


def test_dogrulanmis_tarif_filtresi_profili_intolerans_tasir():
    facts = grocery_profile_facts(_snap(**INTOLERANS))
    assert facts.quality_profile()["intoleranslar"] == ["laktoz"]
    sonuc = RuleEngine().check_rules(facts.quality_profile(), "", ["süt", "pirinç"], structured_ingredients=True)
    assert sonuc["found_risks"] == [] and UYARI in sonuc["found_warnings"]


def test_llm_kisit_ozeti_intoleransi_yalniz_bilgi_olarak_tasir():
    ozet = llm_kisit_ozeti(_snap(**INTOLERANS))
    assert "süt" in {t.casefold() for t in ozet.caution}
    assert ozet.hard_avoid == ()
    kesin = llm_kisit_ozeti(_snap(**ALERJI, **INTOLERANS))
    assert "süt" in {t.casefold() for t in kesin.hard_avoid}
    assert "süt" not in {t.casefold() for t in kesin.caution}


def test_chat_yolu_kalite_profili_intolerans_dikkat_alerji_kacin():
    # chat.py: RuleEngine().check_rules(context.snapshot.quality_profile(), ...)
    dikkat = RuleEngine().check_rules(_snap(**INTOLERANS).quality_profile(), "Sütlaç yiyebilir miyim", ["süt"])
    assert dikkat["found_risks"] == [] and UYARI in dikkat["found_warnings"]
    kacin = RuleEngine().check_rules(_snap(**ALERJI, **INTOLERANS).quality_profile(), "Sütlaç", ["süt"])
    assert kacin["found_risks"]


def test_aile_uyesi_intoleransi_ana_kullaniciyla_karismaz():
    ana = AileUyesi(ad="Ana", yas=40, cinsiyet="kadın")
    cocuk = AileUyesi(ad="Cocuk", yas=8, cinsiyet="erkek", intoleranslar=["laktoz"])
    profil = KullaniciProfili(ana_kullanici=ana, aile_uyeleri=[cocuk])
    kendim = resolve_profile_snapshot_from_profile("acc", profil, "kendim")
    assert kendim.intolerances == ()
    assert resolve_food_constraints_from_snapshot(kendim).caution_ingredients == ()
