"""Görev 74 A1: menü tavanı H12'den bağımsızdır (kurucu kararı, 17 Kas 2026).

Alerji alanı dolu profilde restoran yemeği en iyi "teyit" olur: H12 yalnız MALZEME çözümünü (kart) etkiler, menü tavanını
kaldırmaz. Tavan önceden zeytinyağı/limon kartının "Emin değilim" vermesinin yan etkisiydi; H12 bunu "kısıt yok" yapınca
açık modda tavan sessizce düşüyordu (kırmızı: bu dosya H12 açıkken düzeltmeden önce başarısız).
"""
from types import SimpleNamespace

import pytest

from src import menu_agent as ma
from src.models import MenuAnalizi, MenuYemegi, MufettisKarari


def _menu(snap, ad, malzemeler, ham):
    analiz = MenuAnalizi(yemekler=[MenuYemegi(ad=ad, malzemeler=malzemeler, malzeme_kaynagi="menude_yazan", sinif="uygun")])
    eski = ma._yapisal_cagri
    ma._yapisal_cagri = lambda prompt, sema: analiz if sema is MenuAnalizi else MufettisKarari()
    try:
        return ma.menu_yapisal_analiz(ham, snap).yemekler[0].sinif
    finally:
        ma._yapisal_cagri = eski


@pytest.mark.parametrize("hibrit", [False, True])
@pytest.mark.parametrize("alerjiler", [["süt"], ["çölyak"], ["fıstık"]])
def test_alerjili_profilde_menu_yemegi_en_iyi_teyit(monkeypatch, hibrit, alerjiler):
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", hibrit)
    snap = SimpleNamespace(diseases=(), allergies=tuple(alerjiler), medications=(), intolerances=())
    sinif = _menu(snap, "Izgara Somon", ["somon", "zeytinyağı", "limon"], "Menü\nIzgara Somon (somon, zeytinyağı, limon)\n")
    assert sinif in {"teyit", "dogrulanamadi", "kacin"}, (hibrit, alerjiler, sinif)


@pytest.mark.parametrize("hibrit", [False, True])
def test_alerjisiz_profilde_tavan_yok(monkeypatch, hibrit):
    """Tavan yalnız alerji alanı doluyken; alerjisiz profilde temiz yemek "uygun" kalır (gevşeme/sıkılaşma yok)."""
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", hibrit)
    snap = SimpleNamespace(diseases=(), allergies=(), medications=(), intolerances=())
    assert _menu(snap, "Izgara Somon", ["somon", "zeytinyağı", "limon"], "Menü\nIzgara Somon (somon, zeytinyağı, limon)\n") == "uygun"
