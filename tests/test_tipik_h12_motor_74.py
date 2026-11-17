"""Görev 74 Aşama 1 adım 4: motor bağlantısı — tohum içeriği (model yalnız ekler) ve H12 (ad bazında onaylı tek bileşen)."""
import json
from pathlib import Path

import pytest

from src.config import settings
from src.hibrit import depo, tipik_icerik
from src.messages import TIPIK_ETIKETI
from src.quality import besin_karari as bk
from src.quality.food_constraints import resolve_food_constraints

H12 = json.loads(Path("data/hibrit_varsayilanlari.json").read_text(encoding="utf-8"))["tek_bilesen_h12"]
BILESIK_IZI = ("with", "sauce", "canned", "mix", "prepared", "mayonnaise", "margarine", "spread")
YEMEK = "ayşe hanım çorbası"  # katalogda/standart yemekte olmayan uydurma ad


@pytest.fixture(autouse=True)
def _acik(monkeypatch):
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)


def _kart(profil, ad):
    return bk.besin_karari(resolve_food_constraints(profil), profil.get("ilaclar", []), profil.get("hastaliklar", []), ad)


def _tohum(monkeypatch, tipik, sorgu=None):
    icerik = {"tipik": tipik, "sorgu": sorgu}
    monkeypatch.setattr(depo, "onbellek_oku", lambda tur, anahtar, surum: {"icerik": icerik, "durum": "tohum", "model": "x", "olusturma": ""})


SUT = {"alerjiler": ["Süt alerjisi"]}


def test_onay_kaydi_ve_kapsam() -> None:
    assert H12["durum"] == "onayli" and H12["onaylayan"] == "Samet (kurucu)" and H12["onay_tarihi"] == "2026-11-16"
    assert len(H12["onayli_adlar"]) == 129 and len(set(H12["onayli_adlar"])) == 129  # 123 + 6 ek onay (17 Kas 2026, test_h12_ek_74.py)
    assert H12["bilesik_izi_ile_elenen_sayisi"] == 0


def test_tohum_temel_rolde_alerjen_kacin_etiketli(monkeypatch) -> None:
    _tohum(monkeypatch, {"temel": ["süt", "un"], "sik": [], "bazen": []})
    kart = _kart(SUT, YEMEK)
    assert kart.karar == bk.KACIN and TIPIK_ETIKETI in kart.gerekce


def test_tohum_yalniz_bazen_teyit_kisit_yok_degil(monkeypatch) -> None:
    _tohum(monkeypatch, {"temel": ["un"], "sik": [], "bazen": ["süt"]})
    kart = _kart(SUT, YEMEK)
    assert kart.karar == bk.EMIN_DEGIL and "tipik:teyit" in kart.kural_kimlikleri and TIPIK_ETIKETI in kart.gerekce


def test_sorguda_evet_kacin_olabilir_teyit(monkeypatch) -> None:
    tipik = {"temel": ["un"], "sik": [], "bazen": []}
    sorgu = {g: "hayır" for g in tipik_icerik.GRUPLAR}
    _tohum(monkeypatch, tipik, {**sorgu, "süt": "evet"})
    assert _kart(SUT, YEMEK).karar == bk.KACIN
    _tohum(monkeypatch, tipik, {**sorgu, "süt": "olabilir"})
    assert _kart(SUT, YEMEK).karar == bk.EMIN_DEGIL


@pytest.mark.parametrize("icerik", [None, {"tipik": None, "sorgu": None}, {"tipik": {"temel": "bozuk"}, "sorgu": {"süt": "belki"}}])
def test_tohum_yok_bozuk_ya_da_cevapsiz_alerjik_profilde_kisit_yok_degil(monkeypatch, icerik) -> None:
    monkeypatch.setattr(depo, "onbellek_oku", lambda *a: None if icerik is None else {"icerik": icerik, "durum": "tohum", "model": None, "olusturma": ""})
    monkeypatch.setattr(tipik_icerik, "_tohum_dosyasi", lambda: {})
    assert _kart(SUT, YEMEK).karar == bk.EMIN_DEGIL


def test_alerji_ve_hastalik_birlikte_en_agir_kacin_iki_gerekce(monkeypatch) -> None:
    from src.rules.registry import load_food_constraint_registry

    profil = {"alerjiler": ["Süt alerjisi"], "hastaliklar": ["Tip 2 diyabet"]}
    fc = resolve_food_constraints(profil)
    temkin = next(iter(fc.caution_ingredients), None)
    if not temkin:
        pytest.skip("profilde Dikkat terimi yok")
    _tohum(monkeypatch, {"temel": ["süt", temkin], "sik": [], "bazen": []})
    kart = _kart(profil, YEMEK)
    assert kart.karar == bk.KACIN and len(kart.gerekce) >= 3


def test_hibrit_kapaliyken_tohum_kullanilmaz(monkeypatch) -> None:
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    _tohum(monkeypatch, {"temel": ["süt"], "sik": [], "bazen": []})
    assert TIPIK_ETIKETI not in _kart(SUT, YEMEK).gerekce


ALERJI_METNI = {"gluten": "Gluten alerjisi", "süt": "Süt alerjisi", "yumurta": "Yumurta alerjisi", "susam": "Susam alerjisi",
                "balık": "Balık alerjisi", "soya": "Soya alerjisi", "kabuklu": "Karides alerjisi", "fındık/kuruyemiş": "Kaju alerjisi"}


@pytest.mark.parametrize("ad", [a for a in H12["onayli_adlar"] if any(tipik_icerik.grup_var(g, [a]) for g in tipik_icerik.GRUPLAR)])
def test_alerjen_aliasli_h12_adinda_kacin_aynen_kalir(ad) -> None:
    grup = next(g for g in tipik_icerik.GRUPLAR if tipik_icerik.grup_var(g, [ad]))
    metin = "Yer fıstığı alerjisi" if "yer fıstığı" in ad else "Antep fıstığı alerjisi" if "antep" in ad else ALERJI_METNI[grup]
    kart = _kart({"alerjiler": [metin]}, ad)
    assert kart.karar in (bk.KACIN, bk.EMIN_DEGIL) and kart.karar != bk.KISIT_YOK, (ad, metin, kart.karar)
    if ad.startswith(("yumurta", "somon", "kaju")):
        assert kart.karar == bk.KACIN


def test_onaysiz_ad_h12_degil_ve_alerjili_profilde_emin_degilim() -> None:
    # zeytinyağı 17 Kas 2026'da onaylandı (test_h12_ek_74.py); onaysız örnek: yulaf unu (Hüsna cevabı bekleniyor)
    assert not tipik_icerik.h12_onayli("mayonez") and not tipik_icerik.h12_onayli("yulaf unu")
    assert _kart(SUT, "yulaf unu").karar != bk.KISIT_YOK or tipik_icerik.h12_onayli("yulaf unu")


# ── Kanıt: kullanıcının alerjisi H12 adının kendisiyse ────────────────────────

@pytest.mark.parametrize("alerji,ad", [("Havuç alerjisi", "havuç"), ("Yumurta alerjisi", "yumurta"), ("Fındık alerjisi", "fındık"),
                                       ("Kereviz alerjisi", "kereviz"), ("Yumurta alerjisi", "yumurta akı")])
def test_katalogdaki_alerji_h12_adinin_kendisiyse_kacin(alerji, ad) -> None:
    assert _kart({"alerjiler": [alerji]}, ad).karar == bk.KACIN


@pytest.mark.parametrize("hibrit", [False, True])
@pytest.mark.parametrize("alerji,ad", [("Limon alerjisi", "limon"), ("Soğan alerjisi", "soğan")])
def test_katalogda_olmayan_alerji_besin_adiysa_kapali_emin_degilim_acik_kacin(monkeypatch, hibrit, alerji, ad) -> None:
    """Kapalı: çözümsüz alerji (değişmez 5) "Emin değilim", H12 gevşetmez. Açık (Görev 74 A1 madde 3, kurucu kararı): alerji metni
    besin haritasında bir besin adıysa o besinin kimliği kullanılır → Kaçın (gevşeme değil, sıkılaşma)."""
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", hibrit)
    assert _kart({"alerjiler": [alerji]}, ad).karar == (bk.KACIN if hibrit else bk.EMIN_DEGIL)


def test_market_ve_kart_ayni_cevap_tohumla_da(monkeypatch) -> None:
    from src.grocery.health import assess_item_health

    _tohum(monkeypatch, {"temel": ["süt", "krema"], "sik": [], "bazen": []})
    assert _kart(SUT, "dondurma").karar == bk.KACIN
    assert assess_item_health("dondurma", allergies=SUT["alerjiler"], diseases=[]).status == "avoid"
