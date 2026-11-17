"""Görev 74 A1 madde 3: alerji metni katalogda olmayan ama besin haritasında bulunan bir besin adıysa (limon) o besin
ve onu içeren yemekler Kaçın; profil çözümsüz sayılmaz. Yapısal: besin haritası anahtarı, kelime listesi yok."""
import pytest

from src.config import settings
from src.quality import besin_karari as bk
from src.quality.food_constraints import resolve_food_constraints


@pytest.fixture(autouse=True)
def _acik(monkeypatch):
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)


def _kart(alerji, ad):
    fc = resolve_food_constraints({"alerjiler": alerji})
    return fc, bk.besin_karari(fc, [], [], ad)


def test_limon_alerjisi_cozumlu_ve_kacin():
    fc, kart = _kart(["limon"], "limon")
    assert "limon" in [t.casefold() for t in fc.hard_avoid_ingredients]
    assert not fc.unresolved_allergy_items and not fc.unresolved_profile_items
    assert kart.karar == bk.KACIN


@pytest.mark.parametrize("ad", ["limonlu kek", "limon suyu"])
def test_limonu_iceren_yemek_kacin(ad):
    assert _kart(["limon alerjisi"], ad)[1].karar == bk.KACIN


def test_limon_alerjisi_baska_besini_kacin_yapmaz():
    assert _kart(["limon"], "pirinç")[1].karar != bk.KACIN


def test_besin_adi_olmayan_serbest_metin_cozumsuz_kalir():
    """Değişmez 2/5: besin haritasında olmayan metin yasak malzemeye çevrilmez, çözümsüz toplanır."""
    fc, _ = _kart(["zzyxqv alerjisi"], "pirinç")
    assert fc.unresolved_allergy_items and not fc.hard_avoid_ingredients
