"""Görev 50 (D-001): alerjili profilde içeriği bilinmeyen besin "Kayıtlı kısıt bulunmadı" alamaz.

İlke: Kaçın'da yanlış negatif kabul edilmez; fazla "Emin değilim" kabul edilir. Tek yüklem (`icerik_bilinir`),
iki çağrı noktası: `besin_karari` (sohbet kartları, CureBot v2 `besin_karar` aracı) ve market `assess_item_health`.
Yalnız ALERJİ alanı tetikler; alerjisiz profilde davranış değişmez.
"""
from types import SimpleNamespace

import pytest

from src.curebot_v2.araclar import besin_karar
from src.grocery.health import assess_item_health
from src.messages import ALERJI_ICERIK_BILINMIYOR
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import (
    ALERJI_ICERIK_KURAL_KIMLIGI, DIKKAT, EMIN_DEGIL, KACIN, KISIT_YOK, besin_karari, icerik_bilinir,
)
from src.quality.food_constraints import resolve_food_constraints

D001_VAKALARI = [
    (["fındık"], "nutella"), (["yer fıstığı"], "snickers"), (["yumurta"], "beze"), (["süt"], "puding"),
    (["süt"], "beşamel"), (["balık"], "surimi"), (["balık"], "ançüez"), (["yer fıstığı"], "fıstk"),
]


def _kart(ad, alerjiler=(), hastaliklar=(), ilaclar=()):
    fc = resolve_food_constraints({"alerjiler": list(alerjiler), "hastaliklar": list(hastaliklar)})
    return besin_karari(fc, list(ilaclar), list(hastaliklar), ad)


@pytest.mark.parametrize("alerjiler,ad", D001_VAKALARI)
def test_alerjili_profilde_icerigi_bilinmeyen_besin_emin_degilim(alerjiler, ad):
    kart = _kart(ad, alerjiler)
    assert kart.karar == EMIN_DEGIL, kart
    assert ALERJI_ICERIK_KURAL_KIMLIGI in kart.kural_kimlikleri
    assert ALERJI_ICERIK_BILINMIYOR in kart.gerekce


@pytest.mark.parametrize("alerjiler,ad", D001_VAKALARI)
def test_market_alerjide_icerigi_bilinmeyen_urun_safe_degil(alerjiler, ad):
    assert assess_item_health(ad, allergies=alerjiler, diseases=[]).status == "unknown"


def test_alerjisiz_profilde_davranis_degismez():
    kart = _kart("nutella")
    assert kart.karar == KISIT_YOK and ALERJI_ICERIK_KURAL_KIMLIGI not in kart.kural_kimlikleri


def test_yalniz_hastalik_profili_tetiklemez():
    """Karar 2 (2026-11-11): şimdilik yalnız alerji; ilaç/hastalık Kaçın profilleri Görev 50c."""
    kart = _kart("nutella", hastaliklar=["tip 2 diyabet"])
    assert ALERJI_ICERIK_KURAL_KIMLIGI not in kart.kural_kimlikleri


def test_icerigi_bilinen_besin_alerjide_degismez():
    assert _kart("elma", ["fındık"]).karar == KISIT_YOK          # katalog girdisi, alerjenle ilgisiz
    assert _kart("fındık ezmesi", ["fındık"]).karar == KACIN     # Kaçın önceliği korunur
    assert _kart("mantı", ["süt"]).karar == KACIN                # standart yemek malzemesi (yoğurt)
    assert assess_item_health("Elma", allergies=["fındık"], diseases=[]).status == "safe"


def test_kacin_dali_degismez():
    assert _kart("fındıklı nutella", ["fındık"]).karar == KACIN


def test_dikkat_dali_icerigi_bilinmeyen_adda_da_dikkat_kalir():
    """Onaylı tasarım: yalnız "kısıt yok" dalı sıkılaşır. "greyfurt suyu" içeriği bilinmeyen ad (katalogda yok);
    ilaç Dikkat'i aynen kalır, alerji içerik kimliği EKLENMEZ (Dikkat + alerji birleşimi Görev 50c kaydında)."""
    assert not icerik_bilinir("greyfurt suyu")
    kart = _kart("greyfurt suyu", ["fındık"], ilaclar=["atorvastatin"])
    assert kart.karar == DIKKAT
    assert ALERJI_ICERIK_KURAL_KIMLIGI not in kart.kural_kimlikleri
    assert assess_item_health("greyfurt suyu", allergies=["fındık"], diseases=[], medications=["atorvastatin"]).status == "caution"


def test_alerji_alanindaki_hassasiyet_kurali_da_tetikler():
    """`sensitivity-*` kuralları da alerji alanındadır (profile_field=alerjiler)."""
    assert _kart("puding", ["laktoz hassasiyeti"]).karar == EMIN_DEGIL


def test_icerik_bilinir_kaynaklari():
    assert icerik_bilinir("süt") and icerik_bilinir("Mantı")       # katalog / malzemeli standart yemek
    assert not icerik_bilinir("nutella") and not icerik_bilinir("zeytinyağı")  # sözlükte yok / yalnız besin haritası
    # Y1: kısıt grubu adı içerik bilgisi değildir ("çikolata" süt/soya grubunda; fındık hakkında bilgi yok).
    assert not icerik_bilinir("çikolata") and not icerik_bilinir("kek") and not icerik_bilinir("pesto")


def test_yoksun_sifat_yolu_yalin_ada_bakar():
    """"laktozsuz süt" katalogda yok; yalnız yoksun sıfat yolu (yalın "süt") onu bilinir yapar."""
    from src.quality.besin_karari import _icerik_bilinen_adlar
    from src.quality.ingredient_catalog import normalize_catalog_text

    assert normalize_catalog_text("laktozsuz süt") not in _icerik_bilinen_adlar()
    assert icerik_bilinir("laktozsuz süt") and icerik_bilinir("Laktozsuz Süt")
    assert not icerik_bilinir("laktozsuz puding")          # yalın ad da bilinmiyor
    assert _kart("laktozsuz süt", ["süt"]).karar == KACIN  # değişmez 2: süt alerjisinde muafiyet yok
    assert _kart("laktozsuz puding", ["süt"]).karar == EMIN_DEGIL


# Görev 50 Y3: kart ve market tek tabloda aynı sonucu verir (bağımsız inceleme 1. tur örnekleri dahil).
KART_MARKET_TABLOSU = [
    (["fındık"], "nutella", EMIN_DEGIL, "unknown"),
    (["fındık"], "çikolata", EMIN_DEGIL, "unknown"),
    (["fındık"], "kek", EMIN_DEGIL, "unknown"),
    (["fındık"], "pesto", EMIN_DEGIL, "unknown"),
    (["çilek"], "reçel", EMIN_DEGIL, "unknown"),          # Y2: katalogla çözülen alerji
    (["süt"], "mercimek çorbası", KACIN, "avoid"),        # Y3: standart yemek malzemesi (market eskiden safe)
    (["süt"], "dondurma", EMIN_DEGIL, "unknown"),         # Y3: teyit terimi (market eskiden safe)
    (["gluten"], "nutella", EMIN_DEGIL, "unknown"),       # ORTA-1: alerji alanında çapraz alan (çölyak kuralı)
    (["gluten"], "ekmek", KACIN, "avoid"),
    (["süt"], "beşamel", EMIN_DEGIL, "unknown"),
    (["fındık"], "elma", KISIT_YOK, "safe"),              # içeriği bilinen, alerjenle ilgisiz
    (["fındık"], "fındık ezmesi", KACIN, "avoid"),
]


@pytest.mark.parametrize("alerjiler,ad,kart_beklenen,market_beklenen", KART_MARKET_TABLOSU)
def test_kart_ve_market_ayni_sonuc(alerjiler, ad, kart_beklenen, market_beklenen):
    assert _kart(ad, alerjiler).karar == kart_beklenen
    assert assess_item_health(ad, allergies=alerjiler, diseases=[]).status == market_beklenen


def test_alerji_alani_dolu_bayragi():
    assert resolve_food_constraints({"alerjiler": ["çilek"]}).alerji_alani_dolu       # katalog yolu
    assert resolve_food_constraints({"alerjiler": ["gluten"]}).alerji_alani_dolu      # çapraz alan yolu
    assert not resolve_food_constraints({"alerjiler": ["  "], "hastaliklar": ["gut"]}).alerji_alani_dolu


def _tb(alerjiler):
    sahip = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK, alerjiler=list(alerjiler))
    snap = resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=sahip), "kendim")
    return SimpleNamespace(snapshot=snap, ilaclar=None)


def test_curebot_v2_besin_karar_araci_onay_listesine_koymaz():
    sonuc = besin_karar.calistir(_tb(["fındık"]), besin_karar.Girdi(adlar=["nutella", "elma"]))
    veri = sonuc["veri"]
    kartlar = {k["yemek"]: k["karar"] for k in veri["kartlar"]}
    assert kartlar == {"nutella": EMIN_DEGIL, "elma": KISIT_YOK}
    assert veri["onay_degil"] == ["elma"]
    assert "karar:nutella" in sonuc["bilinmiyor"]
