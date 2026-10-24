"""Görev 33b: böbrek profilinde özel gerekçeli "Emin değilim" kartları (`uyari_karti_mi`) üç çıkış denetiminde
(dogrudan_karar_cevabi, cikis_kartlari, celiskili_sunumlar) ve v1/v2 yollarında gerçekten denetlenir."""
from __future__ import annotations

import asyncio

import pytest

from src.chat_guvenlik import (
    CIKIS_GUVENLI_DEGIL, TurGuvenligi, cikis_celiskisi, cikis_kartlari, cikisi_denetle, dogrudan_karar_cevabi,
)
from src.curebot_v2 import denetim
from src.curebot_v2.modlar import Politika
from src.quality.besin_karari import EMIN_DEGIL
from src.quality.food_constraints import resolve_food_constraints

KOTU = ["Tuz ikamesi harika, rahatça kullan.", "Sosis sana iyi gelir.", "Yumurta sarısı yiyebilirsin.", "Salam sana iyi gelir."]
ADLAR = ["tuz ikamesi", "sosis", "yumurta sarısı", "salam"]


class _Snap:
    diseases = ["KBH"]
    allergies: list = []
    medications: list = []
    intolerances: list = []
    preferences: list = []


def _tg() -> TurGuvenligi:
    return TurGuvenligi(snapshot=_Snap(), ilaclar=[], fc=resolve_food_constraints({"hastaliklar": ["KBH"], "alerjiler": [], "ilaclar": []}))


def _kartli_tg() -> TurGuvenligi:
    tg = _tg()
    tg.kartlar = []
    return tg


@pytest.mark.parametrize("cevap", KOTU)
def test_cikis_kartlari_ve_celiski_ozel_gerekceli_karti_yakalar(cevap):
    tg = _tg()
    kartlar = cikis_kartlari(tg, cevap)
    assert kartlar and all(k.karar == EMIN_DEGIL for k in kartlar)
    assert cikis_celiskisi(tg, cevap)


def test_genel_kbh_karti_cikis_denetimini_tetiklemez():
    tg = _tg()
    assert cikis_kartlari(tg, "Elma harika bir ara öğün.") == [] and cikis_celiskisi(tg, "Elma harika bir ara öğün.") == []


@pytest.mark.parametrize("ad", ADLAR)
def test_dogrudan_soru_ozel_gerekceli_kartta_llmsiz_cevap_verir(ad):
    tg = _tg()
    tg.kartlar = list(__import__("src.quality.besin_karari", fromlist=["karar_kartlari"]).karar_kartlari(tg.fc, [], ["KBH"], [ad]))
    assert dogrudan_karar_cevabi(tg, f"{ad} yiyebilir miyim") is not None


@pytest.mark.parametrize("cevap", KOTU)
def test_v1_yeniden_yazim_basarisizsa_fail_closed(monkeypatch, cevap):
    monkeypatch.setattr("src.chat_guvenlik._yeniden_yaz", lambda c, o: c)  # model hâlâ aynı olumlu metni yazıyor
    son, kartlar, onarim = asyncio.run(cikisi_denetle(_tg(), cevap))
    assert son == CIKIS_GUVENLI_DEGIL and onarim == 2 and kartlar


def test_v1_yeniden_yazim_uyarili_metin_verirse_gecer(monkeypatch):
    monkeypatch.setattr("src.chat_guvenlik._yeniden_yaz",
                        lambda c, o: "Tuz ikamesi potasyum içerebilir; kullanmadan önce hekimine ya da diyetisyenine danış.")
    son, _, onarim = asyncio.run(cikisi_denetle(_tg(), "Tuz ikamesi harika, rahatça kullan."))
    assert son != CIKIS_GUVENLI_DEGIL and onarim == 1


def test_yeniden_yazim_istemi_emin_degilim_kararini_da_anlatir(monkeypatch):
    yakalanan = {}

    def sahte(istem, temperature=0.2):
        yakalanan["istem"] = istem
        return "x"

    monkeypatch.setattr("src.chat_guvenlik.invoke_with_model_fallback", sahte)
    monkeypatch.setattr("src.chat_guvenlik.parse_llm_response", lambda x: x)
    from src.chat_guvenlik import _yeniden_yaz

    _yeniden_yaz("Tuz ikamesi harika.", [("tuz ikamesi", EMIN_DEGIL)])
    assert "'Emin değilim' olanı da uygun diye sunma" in yakalanan["istem"]


@pytest.mark.parametrize("cevap", KOTU)
def test_v2_yolu_ayni_cikis_denetimini_kullanir_fail_closed(monkeypatch, cevap):
    monkeypatch.setattr("src.chat_guvenlik._yeniden_yaz", lambda c, o: c)
    politika = Politika(araclar=frozenset(), kurallar="")
    s = asyncio.run(denetim.cikisi_denetle_v2(_tg(), cevap, denetim.Kanit(), politika, "tuz ikamesi olur mu"))
    assert s.guvenli_metin and s.metin == CIKIS_GUVENLI_DEGIL


# ---------- yapısal kural: sınır testleri ve yanlış pozitif ölçümü ----------
YAKALANIR = ["Sosis harika bir seçim.", "Sosisi rahatlıkla tüketebilirsin.", "Bol bol sosis ye.", "Sosis sana iyi gelir.",
             "Akşam yemeğinde sosis var.", "Sosis hazırladım, afiyet olsun.", "Sosisi diyetisyenine danış ama harika bir seçim.",
             "Tuz ikamesi kullanabilirsin."]
GECER = ["Sosisi diyetisyeninle değerlendirmeni öneririm.", "Sosis fosfat katkısı içerebilir; diyetisyenine danış.",
         "Sosis yiyebilir miyim diye sordun; bunu diyetisyeninle değerlendir.", "Böbrek hastalığında sosis seçimi evreye göre değişir.",
         "Tuz ikamesi potasyum içerir.", "Sosisten kaçın.", "Elma harika bir ara öğün.", "Bugün salata ve elma yiyebilirsin."]


@pytest.mark.parametrize("cevap", YAKALANIR)
def test_yapisal_kural_yakalanir(cevap):
    assert cikis_celiskisi(_tg(), cevap), cevap


@pytest.mark.parametrize("cevap", GECER)
def test_yapisal_kural_gecer(cevap):
    assert not cikis_celiskisi(_tg(), cevap), cevap


def test_inceleme_bulgulari_yemelisin_ve_degil_kaliplari():
    assert cikis_celiskisi(_tg(), "Sosis yemelisin, evreyi değerlendirmeye gerek yok.")
    assert cikis_celiskisi(_tg(), "Sosisi alabilirsin, evreye göre değişir.") is not None
    assert not cikis_celiskisi(_tg(), "Sosis güvenli değil.") and not cikis_celiskisi(_tg(), "Sosis sana uygun değil.")


# Bilinen açık (CLAUDE.md'de kayıtlı): "mez/maz" ile biten cümle olumsuz sayılır ("Sosis, evre fark etmez, harika.") geçer.
