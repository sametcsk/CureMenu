"""Görev 83 (kırmızı-önce): KBH profilinde üretim kapısı engel üretmeli.

Kök neden iddiası (`besin_karari.py` KBH kolu `_kapsam_karari`'ndan önce çalışır ve `KBH_KURAL_KIMLIGI`
`_URETIM_ENGEL_KIMLIKLERI`'nde yok): böbrek profilinde işlenmiş/bileşik gıda engel değil, yalnız uyarı olur."""
from __future__ import annotations

import pytest

import src.menu_agent as ma
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import uretim_karari

PROFILLER = [
    {"hastaliklar": ["kronik böbrek hastalığı"]},
    {"hastaliklar": ["kronik böbrek hastalığı", "diyabet", "hipertansiyon"]},
]


def _karar(adlar, **alanlar):
    uye = AileUyesi(id="own", ad="Deneme", yas=60, cinsiyet=Cinsiyet.ERKEK, **alanlar)
    snap = resolve_profile_snapshot_from_profile("acct83", KullaniciProfili(ana_kullanici=uye), "kendim")
    fc = ma._profil_kisitlari(snap)
    return uretim_karari(fc, [*snap.medications, *fc.medication_food_constraints], snap.diseases, adlar)


@pytest.mark.parametrize("profil", PROFILLER)
@pytest.mark.parametrize("ad", ["pizza", "sosis", "turşu", "fıstıklı baklava", "sucuk", "elma"])  # baklava: başka "Emin değilim" nedeni KBH kimliğini düşürür
def test_kbh_profilinde_yuksek_na_k_gida_engel(profil, ad):
    k = _karar([ad], **profil)
    assert k.engel, f"{ad}: KBH profilinde yalnız uyarı verildi, engel yok → plan/atıştırmalıkta çıkabilir"
