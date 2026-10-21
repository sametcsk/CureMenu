"""Görev 30-0b: miktar ayrıştırıcı sayı KELİMESİNİ yalnız kelime sınırında bölünür; besin adı bölünmez."""
import pytest

from src.quality.recommendation_contract import parse_canonical_ingredient
from src.medical_knowledge.safety_checker import check_medication_food_safety


@pytest.mark.parametrize("metin", ["bira", "birayı", "bira mayası", "biber", "ikindi çayı", "üçgen peynir", "beşamel", "dörtlü", "çeyrekçi"])
def test_sayi_kelimesiyle_baslayan_ad_bolunmez(metin):
    p = parse_canonical_ingredient(metin)
    assert p is not None and p.quantity == "", (metin, p)
    assert p.canonical_name.startswith(metin.split()[0][:3]) or p.catalog_resolved


@pytest.mark.parametrize("metin,miktar,ad", [
    ("bir elma", "bir", "elma"), ("iki yumurta", "iki", "yumurta"), ("üç yumurta", "üç", "yumurta"),
    ("yarım elma", "yarım", "elma"), ("2 bira", "2", "bira"), ("bir bira", "bir", "bira"), ("2adet bira", "2", "bira"),
])
def test_gercek_miktar_ayrilir(metin, miktar, ad):
    p = parse_canonical_ingredient(metin)
    assert (p.quantity, p.canonical_name) == (miktar, ad)


def test_bir_bucuk_ve_yarim_yagli():
    p = parse_canonical_ingredient("bir buçuk su bardağı süt")
    assert (p.quantity, p.unit, p.canonical_name) == ("bir", "su bardağı", "süt")
    assert parse_canonical_ingredient("yarım yağlı süt").quantity == ""  # süt türü, miktar değil


@pytest.mark.parametrize("metin", ["birayı", "bira mayası", "2 bira", "bir bira", "bira"])
def test_linezolid_bira_yazimlari_yakalanir(metin):
    from src.models import RecipeRecommendation
    from src.quality.recommendation_contract import extract_recommendation_safety_input

    girdi = extract_recommendation_safety_input(RecipeRecommendation(
        name="Test Tarif", ingredients=[metin], preparation="Adım 1.", portion="1 porsiyon"))
    r = check_medication_food_safety(["linezolid"], "\n".join(girdi.ingredients))
    assert any(m.get("severity") == "avoid" for m in r["matched_rules"]), (metin, list(girdi.ingredients))
