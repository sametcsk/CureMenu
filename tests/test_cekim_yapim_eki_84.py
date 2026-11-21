"""Görev 84 A1-4 (düzeltme): çekim eki ile yapım eki ayrımı `turkce_eslestirici`den gelir (chat_guvenlik'te ek listesi yok).

`_EKLER` bölünmeden ÖNCEKİ içerikle birebir aynıdır (aynı elemanlar, aynı sıra): mevcut eşleşme davranışı değişmez."""
from __future__ import annotations

import pytest

from src.chat_guvenlik import _tekillestir
from src.quality import turkce_eslestirici as te
from src.quality.besin_karari import KACIN, KararKarti

# Bölmeden önceki `_EKLER` (git: 128b7f3 / 110f4ae'deki literal), sırasıyla.
ESKI_EKLER = (
    "ler", "lar", "leri", "lari", "li", "lu", "lik", "luk", "ci", "cu", "ki",
    "si", "su", "i", "u", "e", "a", "ye", "ya", "yi", "yu", "ni", "nu", "ne", "na",
    "de", "da", "te", "ta", "den", "dan", "ten", "tan", "nde", "nda", "nden", "ndan",
    "s",
    "in", "un", "nin", "nun", "le", "la", "yle", "yla", "ile", "im", "um", "imiz", "umuz", "iniz", "unuz", "miz", "niz",
)


def test_ekler_bolmeden_onceki_icerikle_birebir_ayni():
    assert te._EKLER == ESKI_EKLER  # aynı elemanlar, aynı sıra


def test_cekim_ve_yapim_ekleri_ayrik_ve_eksiksiz():
    assert set(te._YAPIM_EKLERI) == {"li", "lu", "lik", "luk", "ci", "cu", "ki"}
    assert not set(te._YAPIM_EKLERI) & set(te._CEKIM_EKLERI)
    assert [e for e in te._EKLER if e in te._CEKIM_EKLERI or e in te._YAPIM_EKLERI] == list(te._EKLER)
    assert len(te._CEKIM_EKLERI) + len(te._YAPIM_EKLERI) == len(te._EKLER)


@pytest.mark.parametrize("a,b", [
    ("ekmek", "ekmeği"), ("kuzu ciğer", "kuzu ciğeri"), ("tam buğday ekmek", "tam buğday ekmeği"),
    ("süt", "sütü"), ("tuz", "tuzu"), ("et", "eti"), ("süt", "süt"),
])
def test_cekim_farki_birlesir(a, b):
    assert te.cekim_farki_mi(a, b) and te.cekim_farki_mi(b, a)


@pytest.mark.parametrize("a,b", [
    ("süt", "sütlü"), ("et", "etli"), ("tuz", "tuzlu"), ("süt", "sütlaç"),
    ("ekmek", "ekmek kadayıfı"), ("kuzu ciğer", "tavuk ciğeri"), ("ekmek", "ekmekçi"),
])
def test_yapim_eki_veya_bilesik_ayri_kalir(a, b):
    assert not te.cekim_farki_mi(a, b) and not te.cekim_farki_mi(b, a)


def _k(ad):
    return KararKarti(yemek=ad, karar=KACIN)


@pytest.mark.parametrize("a,b,beklenen", [
    ("süt", "sütlü", 2), ("et", "etli", 2), ("tuz", "tuzlu", 2), ("süt", "sütlaç", 2),
    ("ekmek", "ekmeği", 1), ("kuzu ciğer", "kuzu ciğeri", 1),
])
def test_kart_tekillestirme_cekim_yapim(a, b, beklenen):
    assert len(_tekillestir([_k(a), _k(b)])) == beklenen
    assert len(_tekillestir([_k(b), _k(a)])) == beklenen


def test_chat_guvenlik_kendi_ek_listesini_tasimaz():
    import inspect

    import src.chat_guvenlik as cg

    kaynak = inspect.getsource(cg)
    assert "_TURETME_EKLERI" not in kaynak and "commonprefix" not in kaynak
