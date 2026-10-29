"""Görev 38b: 'ağaç yemişi' ve eş yazımları mevcut tree_nut grubuna bağlanır (yalnız sıkılaştırma)."""
import pytest

from src.quality.food_constraints import avoided_ingredients_in_text, resolve_food_constraints

YAZIMLAR = ["ağaç yemişi", "Ağaç yemişleri", "kabuklu yemiş", "kabuklu yemişler", "sert kabuklu meyve", "sert kabuklu yemiş"]


@pytest.mark.parametrize("yazim", YAZIMLAR)
def test_yazim_tree_nut_grubuna_cozulur(yazim):
    fc = resolve_food_constraints({"alerjiler": [yazim]})
    assert fc.unresolved_profile_items == ()
    for besin in ("ceviz", "badem", "fındık", "kaju"):
        assert avoided_ingredients_in_text(besin, fc.hard_avoid_ingredients, fc.etiket_onekleri), besin


@pytest.mark.parametrize("yazim", YAZIMLAR)
def test_normal_besin_etkilenmez(yazim):
    fc = resolve_food_constraints({"alerjiler": [yazim]})
    assert not avoided_ingredients_in_text("elma", fc.hard_avoid_ingredients, fc.etiket_onekleri)


def test_baska_alerji_gruplari_degismedi():
    fc = resolve_food_constraints({"alerjiler": ["süt"]})
    assert not avoided_ingredients_in_text("ceviz", fc.hard_avoid_ingredients, fc.etiket_onekleri)
