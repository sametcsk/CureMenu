"""Görev 40-0: nitelenmiş fıstık çoğulları ve "süt ürünleri" (Samet onaylı terim alias'ları)."""
import pytest

from src.quality.food_constraints import resolve_food_constraints


def _kurallar(deger):
    fc = resolve_food_constraints({"alerjiler": [deger]})
    # Görev 41: çapraz bulaş Dikkat kuralı (form madde 5) engelleyici kural çözümünü ölçen bu testlerin konusu değil.
    return fc, {e["rule_id"] for e in fc.evidence if e.get("rule_id")} - {"allergy-nut-cross-contact:v1", "allergy-pistachio-cashew-cross-reaction:v1"}


@pytest.mark.parametrize("deger,beklenen", [
    ("yer fıstıkları", {"allergy-peanut:v1"}),
    ("antep fıstıkları", {"allergy-pistachio:v1"}),
    ("çam fıstıkları", {"allergy-pine_nut:v1"}),
])
def test_nitelenmis_fistik_cogulu_tek_kurala(deger, beklenen):
    fc, kurallar = _kurallar(deger)
    assert fc.unresolved_profile_items == () and kurallar == beklenen


def test_sut_urunleri_sut_grubuna_cozulur():
    fc, kurallar = _kurallar("süt ürünleri")
    assert fc.unresolved_profile_items == ()
    assert kurallar == {"allergy-cow-milk:v1"}
    assert set(fc.hard_avoid_ingredients) == set(resolve_food_constraints({"alerjiler": ["süt"]}).hard_avoid_ingredients)
