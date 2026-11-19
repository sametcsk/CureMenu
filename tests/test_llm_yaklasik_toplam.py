"""llm_estimate + USDA karışık toplamlar (gün, kalan plan, hafta) "yaklaşık" işaretli çıkar.

Gerçek kayıtta `llm_estimate` `besin_kaynagi` alanındadır (`icerik_kaynagi` TikTok adresidir).
"""
from __future__ import annotations

from src.budget.durum import gunluk_durum, ogun_degerleri, yaklasik_mi
from src.budget.haftalik import haftalik_ozet
from tests.test_budget_engine import _durum, _slot
from tests.test_budget_engine import SINIRLAR, _uye
from src.budget.hedef import gunluk_hedef

_URL = "TikTok (@dyt.eminolcekci) - https://www.tiktok.com/@dyt.eminolcekci/video/1"


def _hedef() -> dict:
    return gunluk_hedef(_uye(), SINIRLAR)


def test_yaklasik_mi_gercek_kayit_bicimiyle_llm_estimate_yi_taniyor() -> None:
    llm = {"recipe_id": "a", "kalori": 300.0, "besin_kaynagi": "llm_estimate", "icerik_kaynagi": _URL}
    usda = {"recipe_id": "b", "kalori": 300.0, "besin_kaynagi": "usda_sr_legacy_v1", "icerik_kaynagi": _URL}
    assert yaklasik_mi(llm) is True
    assert yaklasik_mi(usda) is False


def test_ogun_degerleri_llm_yuvasini_yaklasik_isaretler() -> None:
    yuvalar = [{"gun": 0, "ogun": "kahvaltı", "ad": "A"}, {"gun": 0, "ogun": "öğle", "ad": "B"}]
    tarifler = {
        "A": {"recipe_id": "a", "kalori": 300.0, "sodyum_mg": 100.0, "besin_kaynagi": "llm_estimate", "icerik_kaynagi": _URL},
        "B": {"recipe_id": "b", "kalori": 400.0, "sodyum_mg": 100.0, "besin_kaynagi": "usda_sr_legacy_v1", "icerik_kaynagi": _URL},
    }
    s = ogun_degerleri(yuvalar, 0, {}, {}, tarifler.get)
    assert [o["yaklasik"] for o in s] == [True, False]


def test_gun_toplami_karisik_yedimde_yaklasik() -> None:
    llm = {**_slot("kahvaltı", 300.0, 100.0, durum="yedim"), "yaklasik": True}
    usda = _slot("öğle", 400.0, 100.0, durum="yedim")
    assert _durum(_hedef(), [llm, usda])["tuketilen"]["yaklasik"] is True
    assert _durum(_hedef(), [usda])["tuketilen"]["yaklasik"] is False


def test_planlanan_kalan_toplami_yaklasik_bayragi_tasir() -> None:
    llm = {**_slot("kahvaltı", 300.0, 100.0), "yaklasik": True}
    usda = _slot("öğle", 400.0, 100.0)
    assert _durum(_hedef(), [llm, usda])["planlanan_kalan"]["yaklasik"] is True
    assert _durum(_hedef(), [usda])["planlanan_kalan"]["yaklasik"] is False


def test_haftalik_ozet_yaklasik_gunu_isaretler() -> None:
    llm = {**_slot("kahvaltı", 300.0, 100.0, durum="yedim"), "yaklasik": True}
    usda = _slot("öğle", 400.0, 100.0, durum="yedim")
    g_llm = _durum(_hedef(), [llm])
    g_usda = _durum(_hedef(), [usda])
    ozet = haftalik_ozet([g_llm, g_usda, g_usda])
    assert ozet["yaklasik"] is True
    assert [g["yaklasik"] for g in ozet["gunler"]] == [True, False, False]
    assert haftalik_ozet([g_usda, g_usda, g_usda])["yaklasik"] is False
