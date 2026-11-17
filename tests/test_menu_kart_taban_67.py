"""Görev 67 (G6): menü sınıfının tabanı karar kartıdır; LLM (model/müfettiş) yalnız yükseltir.

Keşif 66: ANNE (varfarin) için greyfurt sohbette "Emin değilim", menüde "Muhtemelen Uygun"; aynı kutuda 🟢 başlık ile
"Emin değilim" maddesi. Kök: `_kart_tavani` yalnız iki kural kimlikli "Emin değilim"i tavan sayıyordu (50d istisnası,
kurucu kararıyla KALKTI) ve "teyit" başlığı "Muhtemelen Uygun" idi. Sınıf sırası kart sırasıyla aynı:
Kaçın > Emin değilim (teyit) > Dikkat (dikkatli) > kısıt yok (uygun)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.menu_agent import SINIF_SIRASI, _kart_tavani, _profil_kisitlari
from src.messages import MENU_BOLUM_BASLIKLARI
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KACIN, besin_karari

KOK = Path(__file__).resolve().parents[1]

PROFILLER = {
    "anne_varfarin_fistik": SimpleNamespace(diseases=(), allergies=("yer fıstığı",), medications=("varfarin",), intolerances=()),
    "alerji_sut": SimpleNamespace(diseases=(), allergies=("süt",), medications=(), intolerances=()),
    "simvastatin": SimpleNamespace(diseases=(), allergies=(), medications=("simvastatin",), intolerances=()),
    "bos": SimpleNamespace(diseases=(), allergies=(), medications=(), intolerances=()),
}
BESINLER = ("greyfurt", "zeytinyağı", "limon", "sucuk", "çay", "ıspanak", "yoğurt", "ekmek", "elma")
KART_TABANI = {KACIN: "kacin", EMIN_DEGIL: "teyit", DIKKAT: "dikkatli"}


def _sira(sinif: str) -> int:
    return SINIF_SIRASI.index(sinif)


def test_sinif_sirasi_kart_sirasiyla_ayni():
    assert _sira("uygun") < _sira("dikkatli") < _sira("teyit") < _sira("kacin")


@pytest.mark.parametrize("profil", sorted(PROFILLER))
@pytest.mark.parametrize("besin", BESINLER)
def test_menu_tavani_karttan_gevsek_olamaz(profil, besin):
    snap = PROFILLER[profil]
    fc = _profil_kisitlari(snap)
    kart = besin_karari(fc, list(snap.medications), [], besin)
    taban = KART_TABANI.get(kart.karar, "uygun")
    assert _sira(_kart_tavani(snap, fc, besin, [besin])) >= _sira(taban), (profil, besin, kart.karar)


def test_g6_anne_greyfurt_muhtemelen_uygun_olamaz():
    snap = PROFILLER["anne_varfarin_fistik"]
    fc = _profil_kisitlari(snap)
    assert _kart_tavani(snap, fc, "Greyfurt suyu", ["greyfurt"]) != "uygun"


def test_50d_istisnasi_kalkti_zeytinyagi_alerjili_profilde_uygun_degil(monkeypatch):
    """Kurucu kararı (Görev 67): alerji içerik-bilinmiyor kartı da tabandır (zeytinyağı/limon yanlış pozitifi kabul).
    Görev 74 A1: Aşama 0 (hibrit KAPALI) beklentisi; H12 açıkken limon onaylı tek bileşendir (test_tipik_h12_motor_74)."""
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    snap = PROFILLER["alerji_sut"]
    fc = _profil_kisitlari(snap)
    for besin in ("zeytinyağı", "limon"):
        assert _kart_tavani(snap, fc, besin, [besin]) == "teyit"


def test_74_a1_acik_mod_limon_h12_ve_limon_alerjisi(monkeypatch):
    """Görev 74 A1 (hibrit AÇIK): süt alerjisi + limon ve zeytinyağı (H12 onaylı tek bileşen; zeytinyağı 17 Kas 2026 ek onayı)
    = uygun (kısıt yok); onaysız ürün (sumak) → teyit; limon alerjisi + limon = Kaçın (besin adı alerjisi artık çözülür, madde 3).
    Menü yemeği tavanı ayrıdır: tests/test_menu_alerji_tavani_74.py."""
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    snap = PROFILLER["alerji_sut"]
    fc = _profil_kisitlari(snap)
    assert _kart_tavani(snap, fc, "limon", ["limon"]) == "uygun"
    assert _kart_tavani(snap, fc, "zeytinyağı", ["zeytinyağı"]) == "uygun"
    assert _kart_tavani(snap, fc, "sumak", ["sumak"]) == "teyit"
    limon = SimpleNamespace(diseases=(), allergies=("limon",), medications=(), intolerances=())
    assert _kart_tavani(limon, _profil_kisitlari(limon), "limon", ["limon"]) == "kacin"


def test_ad_karti_kacin_malzemesiz_en_az_teyit():
    """Malzeme yoksa ad kartı standart tarifi varsayar: Kaçın'ı "kacin" yapmaz ama "uygun" da bırakmaz."""
    snap = PROFILLER["alerji_sut"]
    fc = _profil_kisitlari(snap)
    assert _kart_tavani(snap, fc, "Mantı", []) in {"teyit", "dikkatli", "dogrulanamadi", "kacin"}
    assert _sira(_kart_tavani(snap, fc, "Mantı", [])) >= _sira("teyit")


def test_o1_dikkat_ve_tahmin_birlikte_teyit_olur(monkeypatch):
    """Bağımsız inceleme O1: dikkat terimi + malzeme tahmini → "dikkatli"ye inmez, "teyit" (sıra: teyit > dikkatli)."""
    from src import menu_agent
    from src.models import MenuAnalizi, MufettisKarari

    snap = SimpleNamespace(diseases=(), allergies=(), medications=("varfarin",), intolerances=())
    analiz = MenuAnalizi.model_validate({"yemekler": [{"ad": "Ispanak Yemeği", "malzemeler": ["ıspanak"],
                                                       "sinif": "uygun", "gerekce": "", "malzeme_kaynagi": "tahmin"}]})
    monkeypatch.setattr(menu_agent, "_yapisal_cagri",
                        lambda _p, sema: analiz if sema is MenuAnalizi else MufettisKarari(indirmeler=[]))
    sonuc = menu_agent.menu_yapisal_analiz("Menü\nIspanak Yemeği\n", snap)
    assert sonuc.yemekler[0].sinif == "teyit"
    # 2. tur O1: Dikkat nedeni teyit gerekçesinde kaybolmaz.
    assert menu_agent.MENU_GEREKCE_DIKKAT in sonuc.yemekler[0].gerekce


def test_teyit_basligi_emin_degilim_der_muhtemelen_uygun_demez():
    baslik = MENU_BOLUM_BASLIKLARI["teyit"]
    assert "Muhtemelen Uygun" not in baslik and "Emin değilim" in baslik


def test_legacy_on_yuz_yeni_basligi_taniyor():
    """menu-scanner.js başlığı ayrıştırır: yeni "Emin değilim" başlığı 'confirm' bölümüne düşmeli, eski metin kalmamalı."""
    js = (KOK / "frontend" / "modules" / "menu-scanner.js").read_text(encoding="utf-8")
    assert "Muhtemelen Uygun" not in js
    assert "emin değilim" in js.casefold()
