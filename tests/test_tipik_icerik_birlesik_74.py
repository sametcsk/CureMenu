"""Görev 74 Aşama 1 adım 4 (KIRMIZI, tasarım kilidi): alerjen denetimi ve hastalık kuralları alternatif DEĞİL.

İkisi de her zaman çalışır, kartta ikisi de görünür, seviye en ağırıdır: Kaçın > Teyit (Emin değilim) > Dikkat > kısıt yok.
Arayüz önerisi: `src.hibrit.tipik_icerik.birlesik_kart(hastalik_karti, alerjen_sonucu, grup) -> KararKarti`
(alerjen_sonucu = `alerjen_karari` çıktısı: "kacin" | "teyit").
"""
from dataclasses import replace

import pytest

from src.quality import besin_karari as bk
from src.quality.food_constraints import resolve_food_constraints

PROFIL = {"hastaliklar": ["Tip 2 diyabet"], "alerjiler": ["Fındık alerjisi"]}
SIRA = {bk.KISIT_YOK: 0, bk.DIKKAT: 1, bk.EMIN_DEGIL: 2, bk.KACIN: 3}


def _hastalik_karti(seviye):
    kart = bk.besin_karari(resolve_food_constraints(PROFIL), [], PROFIL["hastaliklar"], "baklava")
    return replace(kart, karar=seviye)


def _birlesik(kart, sonuc):
    from src.hibrit.tipik_icerik import birlesik_kart

    return birlesik_kart(kart, sonuc, "fındık/kuruyemiş")


@pytest.mark.parametrize("hastalik", [bk.DIKKAT, bk.EMIN_DEGIL, bk.KACIN])
@pytest.mark.parametrize("alerjen,seviye", [("kacin", bk.KACIN), ("teyit", bk.EMIN_DEGIL)])
def test_seviye_en_agiri_ve_iki_karar_kartta_gorunur(hastalik, alerjen, seviye) -> None:
    kart = _hastalik_karti(hastalik)
    sonuc = _birlesik(kart, alerjen)
    assert SIRA[sonuc.karar] == max(SIRA[hastalik], SIRA[seviye])
    metin = " ".join(sonuc.gerekce)
    assert all(g in sonuc.gerekce for g in kart.gerekce), "hastalık gerekçesi kartta kalır"
    assert len(sonuc.gerekce) > len(kart.gerekce), "alerjen kararı da kartta görünür"
    assert "kısıt yok" not in metin.lower() and bk.KISIT_YOK != sonuc.karar


def test_hastalik_karti_kisit_yok_olsa_bile_alerjen_teyidi_kalir() -> None:
    sonuc = _birlesik(_hastalik_karti(bk.KISIT_YOK), "teyit")
    assert sonuc.karar == bk.EMIN_DEGIL
