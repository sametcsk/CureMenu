"""Görev 83 kapsam kilidi: KBH profilinde `uretim_karari` her besini engeller, ama `besin_karari` KARTININ kullanıcıya
gösterilen seviyesi ve nedeni DEĞİŞMEZ (sohbet kartı: "Emin değilim" + genel böbrek gerekçesi, yalnız KBH kimliği)."""
from __future__ import annotations

import pytest

from src.messages import KBH_BESIN_DEGERLENDIR
from src.quality.besin_karari import EMIN_DEGIL, KBH_KURAL_KIMLIGI, besin_karari, uretim_karari
from src.quality.food_constraints import resolve_food_constraints

KBH = ["kronik böbrek hastalığı"]
KBH_DM_HT = ["kronik böbrek hastalığı", "diyabet", "hipertansiyon"]


@pytest.mark.parametrize("hastaliklar", [KBH, KBH_DM_HT])
@pytest.mark.parametrize("ad", ["elma", "su", "ıspanak"])
def test_kbh_kart_seviyesi_ve_nedeni_ayni(hastaliklar, ad):
    fc = resolve_food_constraints({"hastaliklar": hastaliklar})
    kart = besin_karari(fc, [], hastaliklar, ad)
    print(f"KART {hastaliklar} {ad}: karar={kart.karar!r} kimlikler={kart.kural_kimlikleri} gerekce={kart.gerekce}")
    assert kart.karar == EMIN_DEGIL
    assert list(kart.kural_kimlikleri) == [KBH_KURAL_KIMLIGI]
    assert list(kart.gerekce) == [KBH_BESIN_DEGERLENDIR]
    # Aynı besin üretim kapısında ise engel (evre bilinmeden plan/tarif/atıştırmalık durur).
    assert uretim_karari(fc, [], hastaliklar, [ad]).engel
