"""Güvenlik çekirdeği 2d (kurucu talimatı 27.09): AB 1169/2011 Ek II'deki 14 alerjenin her biri kurala bağlı.

"X alerjim var" profili 422 değil, bir kurala çözülür; bileşik gıdalar (humus, baklava, midye dolma…)
deterministik denetimde yakalanır. Fazla engelleme kabul, eksik engelleme kabul edilmez.
"""
import pytest

from src.quality.food_constraints import resolve_food_constraints
from src.quality.rule_engine import RuleEngine

ALERJENLER = {
    "gluten": "disease-celiac-gluten:v1", "kabuklu deniz ürünleri": "allergy-shellfish:v1",
    "yumurta": "allergy-egg:v1", "balık": "allergy-fish:v1", "yer fıstığı": "allergy-peanut:v1",
    "soya": "allergy-soy:v1", "süt": "allergy-cow-milk:v1", "sert kabuklu yemiş": "allergy-tree_nut:v1",
    "kereviz": "allergy-celery:v1", "hardal": "allergy-mustard:v1", "susam": "allergy-sesame:v1",
    "sülfit": "allergy-sulphite:v1", "acı bakla": "allergy-lupin:v1", "yumuşakça": "allergy-mollusc:v1",
}


def _kurallar(alerji: str) -> tuple[set[str], tuple[str, ...]]:
    fc = resolve_food_constraints({"alerjiler": [alerji], "hastaliklar": []})
    return {e["rule_id"] for e in fc.evidence if e.get("rule_id")}, fc.unresolved_profile_items


@pytest.mark.parametrize("alerjen,kural", sorted(ALERJENLER.items()))
def test_her_alerjen_profili_kurala_baglanir(alerjen, kural):
    kurallar, cozulemeyen = _kurallar(f"{alerjen} alerjim var")
    assert kural in kurallar and cozulemeyen == ()


@pytest.mark.parametrize("profil,kurallar", [
    ("fıstık alerjisi", {"allergy-peanut:v1", "allergy-pistachio:v1", "allergy-pine_nut:v1"}),
    ("kuruyemiş alerjisi", {"allergy-tree_nut:v1"}), ("tree nut", {"allergy-tree_nut:v1"}),
    ("kaju alerjisi", {"allergy-pistachio:v1"}), ("pekan alerjisi", {"allergy-walnut:v1"}),
    ("hardal tohumu alerjisi", {"allergy-mustard:v1"}), ("soya lesitini alerjisi", {"allergy-soy:v1"}),
    ("termiye", {"allergy-lupin:v1"}), ("kükürt dioksit", {"allergy-sulphite:v1"}), ("ahtapot", {"allergy-mollusc:v1"}),
])
def test_yazim_ve_capraz_reaksiyon_profilleri(profil, kurallar):
    bulunan, cozulemeyen = _kurallar(profil)
    assert kurallar <= bulunan and cozulemeyen == ()


def _engellenir(alerji: str, malzeme: str) -> bool:
    sonuc = RuleEngine().check_rules({"alerjiler": [alerji], "hastaliklar": []}, "", [malzeme],
                                     structured_ingredients=True)
    return bool(sonuc["found_risks"])


@pytest.mark.parametrize("alerji,malzeme", [
    ("gluten", "panko"), ("gluten", "yulaf ezmesi"), ("gluten", "granola"), ("gluten", "proteinli pancake tozu"),
    ("süt", "mozzarella"), ("süt", "pesto"), ("süt", "bitter çikolata"), ("süt", "whey protein tozu"),
    ("yumurta", "pancake tozu"), ("soya", "teriyaki sos"), ("soya", "shoyu"), ("susam", "zahter"),
    ("yer fıstığı", "şekersiz fıstık ezmesi"), ("Antep fıstığı", "kaju"), ("kaju", "Antep fıstığı"),
    ("ceviz", "pekan"), ("sert kabuklu yemiş", "baklava"), ("sert kabuklu yemiş", "pralin"),
    ("sert kabuklu yemiş", "badem unu"), ("sert kabuklu yemiş", "cevizli sucuk"), ("sert kabuklu yemiş", "makadamya"),
    ("yumuşakça", "midye dolma"), ("yumuşakça", "kalamar tava"), ("yumuşakça", "sübye"),
    ("acı bakla", "termiye"), ("acı bakla", "lupin unu"),
    ("sülfit", "kuru kayısı"), ("sülfit", "nar ekşisi"), ("sülfit", "üzüm sirkesi"),
])
def test_bilesik_gida_engellenir(alerji, malzeme):
    assert _engellenir(alerji, malzeme)


@pytest.mark.parametrize("alerji,malzeme", [
    ("gluten", "glutensiz yulaf"), ("gluten", "sertifikalı glutensiz yulaf"),
    ("fındık", "ceviz"),  # tek yemiş profili otomatik genişlemez (kurucu talimatı 2c)
    ("süt", "bitkisel protein tozu"),
])
def test_bilinen_muafiyetler_ve_genislememe(alerji, malzeme):
    assert not _engellenir(alerji, malzeme)


@pytest.mark.parametrize("alerji,malzeme", [
    # İnceleme 2b/2c ORTA-1: malzeme adı öneki yalnız temel terimi (süt, un) muaf tutar.
    ("süt", "yulaf bisküvi"), ("süt", "badem pesto"), ("süt", "soya çikolata"), ("süt", "bitkisel krema"),
    ("çölyak", "pirinç bisküvi"), ("çölyak", "mısır ekmeği"),
    # ORTA-2: tek yemiş profili kendi ürünlerini ve İngilizce adını engeller.
    ("fındık", "pralin"), ("fındık", "hazelnut"), ("badem", "marzipan"), ("badem", "almond"),
    ("ceviz", "cevizli baklava"),
    # ORTA-3: kabuklu / yumuşakça tutarlılığı.
    ("kabuklu deniz ürünleri", "ahtapot salatası"), ("karides", "ıstakoz"), ("deniz ürünleri", "midye"),
])
def test_inceleme_eksik_engellemeleri_kapandi(alerji, malzeme):
    alan = "hastaliklar" if alerji == "çölyak" else "alerjiler"
    profil = {"alerjiler": [], "hastaliklar": [], alan: [alerji]}
    sonuc = RuleEngine().check_rules(profil, "", [malzeme], structured_ingredients=True)
    assert sonuc["found_risks"], (alerji, malzeme)


@pytest.mark.parametrize("alerji,malzeme", [
    ("süt", "badem sütü"), ("süt", "yulaf sütü"), ("çölyak", "mısır unu"), ("çölyak", "glutensiz ekmek"),
    ("fındık", "badem"),  # tek yemiş başka yemişe genişlemez
])
def test_temel_terim_muafiyeti_ve_genislememe_korunur(alerji, malzeme):
    alan = "hastaliklar" if alerji == "çölyak" else "alerjiler"
    profil = {"alerjiler": [], "hastaliklar": [], alan: [alerji]}
    assert not RuleEngine().check_rules(profil, "", [malzeme], structured_ingredients=True)["found_risks"]


def test_hard_avoid_metin_eslesmesi_unsuz_yumusamasini_tanir():
    """İnceleme 2b/2c tur 2 ORTA: 'beyaz ekmeği' / 'mısır ekmeği' metin yolunda eşleşmiyordu."""
    from src.quality.food_constraints import avoided_ingredients_in_text

    fc = resolve_food_constraints({"alerjiler": [], "hastaliklar": ["çölyak"]})
    for metin in ("beyaz ekmeği", "mısır ekmeği", "ekmekli çorba"):
        assert avoided_ingredients_in_text(metin, fc.hard_avoid_ingredients, fc.etiket_onekleri), metin
    assert not avoided_ingredients_in_text("glutensiz ekmeği", fc.hard_avoid_ingredients, fc.etiket_onekleri)
    sut = resolve_food_constraints({"alerjiler": ["süt"], "hastaliklar": []})
    assert not avoided_ingredients_in_text("suda haşlanmış brokoli", sut.hard_avoid_ingredients)
