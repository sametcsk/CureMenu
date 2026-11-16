"""Görev 74 A1 madde 1: Türkçe ilaç yazımı → katalog, yapısal harf çevirisiyle ÖNERİ (otomatik kabul yok)."""
import pytest

from src.hibrit import kimlik

TURKCE = {
    "Amlodipin": "amlodipine", "amlodipine": None,  # birebir katalogda: öneri değil, kimliği belli
    "Levotiroksin": None,  # kurallı ilaç: bugünkü yol, öneri üretilmez
    "Varfarin": None,
}


def test_amlodipin_onerilir():
    assert kimlik.oneriler("Amlodipin") == ["amlodipine"]


def test_birebir_ve_kurali_olan_oneri_uretmez():
    assert kimlik.oneriler("amlodipine") == []
    assert kimlik.oneriler("Levotiroksin") == []
    assert kimlik.oneriler("Varfarin") == []


@pytest.mark.parametrize("yazim,beklenen", [("Atorvastatin", None), ("Nifedipin", "nifedipine"), ("Omeprazol", "omeprazole")])
def test_baska_turkce_yazimlar(yazim, beklenen):
    sonuc = kimlik.oneriler(yazim)
    assert (sonuc[:1] == [beklenen]) if beklenen else sonuc == []


def test_oneri_otomatik_kabul_degil():
    """Öneri yalnız liste döndürür; kimliği belli sayılmaz (kayıt teyitle değişir)."""
    assert kimlik.kimligi_belli("Amlodipin") is False


def _turkce_yaz(s):
    """Bağımsız yüzey çevirisi (modüldeki anahtardan farklı yazılmış)."""
    import re
    s = re.sub(r"c(?=[eiy])", "s", s.lower())
    for a, b in (("ph", "f"), ("th", "t"), ("x", "ks"), ("w", "v"), ("y", "i"), ("c", "k"), ("q", "k")):
        s = s.replace(a, b)
    return re.sub(r"(?<=[^aeiou])e$", "", s)


def test_yanlis_eslesme_yok_rastgele_katalog():
    """200 rastgele etken madde: öneri varsa İLK öneri doğru ad olmalı (yanlış eşleşme 0)."""
    import random
    adlar = sorted({ad.lower() for ad in kimlik._tek_etkenli_adlar() if ad.isalpha() and len(ad) >= 5})
    random.seed(74)
    dogru = 0
    for ad in random.sample(adlar, 200):
        sonuc = kimlik.oneriler(_turkce_yaz(ad))
        if sonuc and kimlik.kimligi_belli(ad) is not None:
            assert sonuc[0] == ad, (ad, sonuc)
            dogru += 1
    assert dogru >= 120  # eşleşmeme serbest (yakın yazım öneri/soru yoluna düşer); yanlış eşleşme 0
