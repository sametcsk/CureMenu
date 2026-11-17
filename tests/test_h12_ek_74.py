"""Görev 74 A1, H12 ek onayı (kurucu kararı, Samet, 17 Kas 2026): zeytinyağı, tarçın, karabiber, kimyon, süzme yoğurt, bal.

su/tuz: `besin_adlarini_cikar` tek ad olarak tanımıyor ([]) → koşul sağlanmıyor, EKLENMEZ.
yulaf unu (Hüsna'nın çölyak+yulaf cevabı bekleniyor), kakao, tam buğday lavaş, tahin: onaysız.
"""
import pytest

from src.config import settings
from src.hibrit import tipik_icerik
from src.quality import besin_karari as bk
from src.quality.food_constraints import resolve_food_constraints

ONAYLI = ["zeytinyağı", "tarçın", "karabiber", "kimyon", "süzme yoğurt", "bal"]
ONAYSIZ = ["su", "tuz", "yulaf unu", "kakao", "tam buğday lavaş", "tahin"]
ALERJILER = ["Süt alerjisi", "Yumurta alerjisi", "Fıstık alerjisi", "Fındık alerjisi", "Susam alerjisi", "Gluten alerjisi",
             "Soya alerjisi", "Kereviz alerjisi", "Hardal alerjisi", "Balık alerjisi", "Laktoz intoleransı"]


@pytest.mark.parametrize("ad", ONAYLI)
def test_ek_adlar_h12_onayli(ad):
    assert tipik_icerik.h12_onayli(ad)


@pytest.mark.parametrize("ad", ONAYSIZ)
def test_onaysiz_adlar_h12_degil(ad):
    assert not tipik_icerik.h12_onayli(ad)


def test_h12_sayisi_123_arti_6():
    veri = tipik_icerik._h12 and tipik_icerik._h12()
    assert len(veri) == 129


@pytest.mark.parametrize("ad", ONAYLI)
def test_alerjen_aliasi_olan_adda_kacin_kalir(ad, monkeypatch):
    """Her alerji için: H12 kapalıyken Kaçın olan kart H12 açıkken de Kaçın (gevşeme yok); süzme yoğurt + süt = Kaçın."""
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    for alerji in ALERJILER:
        fc = resolve_food_constraints({"alerjiler": [alerji]})
        with monkeypatch.context() as m:
            m.setattr(tipik_icerik, "h12_onayli", lambda a: False)
            once = bk.besin_karari(fc, [], [], ad).karar
        sonra = bk.besin_karari(fc, [], [], ad).karar
        if once == bk.KACIN:
            assert sonra == bk.KACIN, (ad, alerji, once, sonra)
    sut = resolve_food_constraints({"alerjiler": ["Süt alerjisi"]})
    assert bk.besin_karari(sut, [], [], "süzme yoğurt").karar == bk.KACIN
