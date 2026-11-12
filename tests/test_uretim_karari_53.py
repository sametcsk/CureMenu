"""Görev 53: plan/tarif/araç üretim yolları kartla AYNI sıkılıkta (kademeli model).

Kaçın + Emin değilim(kapsam/tür belirsiz) = engel; diğer "Emin değilim" = kart gerekçeli açık uyarı. Yeni liste yok."""
from __future__ import annotations

from pathlib import Path

import pytest

import src.menu_agent as ma
from src.models import AileUyesi, Cinsiyet, KullaniciProfili, RecipeRecommendation
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import uretim_karari
from src.routers.tools import _check_tool_output_safety

KOK = Path(__file__).resolve().parents[1] / "src"


def _snap(**alanlar):
    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, **alanlar)
    return resolve_profile_snapshot_from_profile("acct53", KullaniciProfili(ana_kullanici=uye), "kendim")


def _karar(adlar, **alanlar):
    snap = _snap(**alanlar)
    fc = ma._profil_kisitlari(snap)
    return uretim_karari(fc, [*snap.medications, *fc.medication_food_constraints], snap.diseases, adlar)


def _tarif(*malzemeler):
    return RecipeRecommendation(name="Deneme", ingredients=list(malzemeler), preparation="Karıştırın.", portion="1")


# ---------------- ortak fonksiyon ----------------
@pytest.mark.parametrize("profil", [{"ilaclar": ["linezolid"]}, {"hastaliklar": ["gut"]}])
def test_islenmis_gida_kacin_kurali_olan_profilde_engel(profil):
    k = _karar(["pizza"], **profil)
    assert k.engel, "kapsam bilinmiyor: engel olmalı"


@pytest.mark.parametrize("profil", [{"ilaclar": ["linezolid"]}, {"hastaliklar": ["gut"]}])
def test_temel_gida_engel_degil(profil):
    assert not _karar(["tavuk", "soğan", "su"], **profil).engel


def test_alerji_icerik_bilinmiyor_engel_degil_uyari():
    k = _karar(["nutella"], alerjiler=["fındık"])
    assert k.engel or k.uyari  # fındık kuralı engeli ya da içerik-bilinmiyor uyarısı; sessiz geçmez


def test_bos_girdi_sessiz():
    k = _karar([], hastaliklar=["gut"])
    assert not k.engel and not k.uyari and not k.kartlar


# ---------------- üretim çıkışı ----------------
def test_arac_cikisi_islenmis_gida_linezolidde_bloklanir():
    s = _check_tool_output_safety(_snap(ilaclar=["linezolid"]), _tarif("pizza"))
    assert s["blocked"] and s["reasons"]


def test_arac_cikisi_temiz_tarif_gutte_bloklanmaz():
    s = _check_tool_output_safety(_snap(hastaliklar=["gut"]), _tarif("tavuk", "soğan", "su"))
    assert not s["blocked"]


def test_arac_cikisi_taslak_ilacta_uyari_review():
    # ilaç kuralı eşleşmeyen besinde taslak/tanınmayan ilaç "Emin değilim" → engel değil, açık uyarı
    snap = _snap(ilaclar=["bilinmeyen_ilac_xyz"])
    s = _check_tool_output_safety(snap, _tarif("tavuk"))
    assert not s["blocked"] and s["review_required"]


# ---------------- statik: yeni üretim yolu ortak kapıyı unutmasın ----------------
def test_uretken_dosyalar_karti_kullanir():
    """`generate_with_safety_repair*` çağıran her `src/` dosyası denetimini karttan (ya da kartı kullanan ortak
    denetimden) almalı; `suz_tarifleri`/`malzeme_kisit_*` ortak kapıyı çağırmalı."""
    kart_izleri = ("_check_tool_output_safety", "uretim_karari(", "besin_karari(", "karar_kartlari(", "cikisi_denetle(")
    cagiranlar = []
    for dosya in KOK.rglob("*.py"):
        metin = dosya.read_text(encoding="utf-8")
        govde = metin.replace("def generate_with_safety_repair", "")
        if "generate_with_safety_repair(" in govde or "generate_with_safety_repair_sync(" in govde:
            if dosya.name == "food_constraints.py":
                continue  # tanım dosyası
            cagiranlar.append(dosya)
            assert any(iz in metin for iz in kart_izleri), f"{dosya.relative_to(KOK)} kart kapısını kullanmıyor"
    assert len(cagiranlar) >= 5, [str(d.relative_to(KOK)) for d in cagiranlar]
    assert "uretim_karari(" in (KOK / "verified_recipes.py").read_text(encoding="utf-8")
    assert (KOK / "nodes.py").read_text(encoding="utf-8").count("uretim_karari(") >= 3
    assert "uretim_karari(" in (KOK / "routers/tools.py").read_text(encoding="utf-8")


# ---------------- sonda tablosu regresyonu (Görev 53 ADIM A: sahte LLM, DB yok) ----------------
from src.models import AlternativeMealsPayload, MealReplacement  # noqa: E402

_YEMEKLER = {
    "pizza": ("Pizza", ["hamur", "domates", "parmesan", "pepperoni"]),
    "ciger": ("Ciğer sote", ["ciğer", "soğan", "biber"]),
    "krep": ("Nutellalı krep", ["krep", "nutella", "süt"]),
}
_ENGELLI_PROFILLER = {
    "linezolid": {"ilaclar": ["linezolid"]},
    "mao": {"ilaclar": ["mao inhibitörü"]},
    "gut": {"hastaliklar": ["gut"]},
}


def _yapi(ad, ing):
    return AlternativeMealsPayload(degisen_ogunler=[MealReplacement(eski="Eski öğün", yeni=ad, ingredients=ing)])


@pytest.mark.parametrize("profil", sorted(_ENGELLI_PROFILLER))
@pytest.mark.parametrize("yemek", sorted(_YEMEKLER))
@pytest.mark.parametrize("bicim", ["yapilandirilmis", "metin"])
def test_sonda_tablosu_kacin_kurallı_profilde_islenmis_yemek_bloklanir(profil, yemek, bicim):
    ad, ing = _YEMEKLER[yemek]
    cikti = _yapi(ad, ing) if bicim == "yapilandirilmis" else f"{ad}: {', '.join(ing)}"
    assert _check_tool_output_safety(_snap(**_ENGELLI_PROFILLER[profil]), cikti)["blocked"]


@pytest.mark.parametrize("yemek", sorted(_YEMEKLER))
def test_sonda_tablosu_varfarinde_islenmis_yemek_bloklanmaz_ama_incelenir(yemek):
    ad, ing = _YEMEKLER[yemek]
    s = _check_tool_output_safety(_snap(ilaclar=["varfarin"]), _yapi(ad, ing))
    assert not s["blocked"] and s["review_required"]  # varfarin: sarı kantaron dalı açmaz, davranış değişmedi


@pytest.mark.parametrize("yemek", sorted(_YEMEKLER))
def test_sonda_tablosu_findikta_icerik_bilinmiyor_uyari_olur_engel_degil(yemek):
    ad, ing = _YEMEKLER[yemek]
    s = _check_tool_output_safety(_snap(alerjiler=["fındık"]), _yapi(ad, ing))
    assert not s["blocked"] and s["review_required"]  # kademeli model: engel yalnız Kaçın + kapsam/tür belirsiz


def test_ad_bulunamazsa_yemek_adi_karttan_gecer_alerjili_profilde_uyari():
    """İnceleme ORTA-1: serbest metinde besin adı çıkmazsa kart yine çalışır (ad tanınmadı → uyarı), sessiz geçmez."""
    s = _check_tool_output_safety(_snap(alerjiler=["fındık"]), "Annemin sırrı zımbırtı yemeği")
    assert s["review_required"]


def test_ilac_avoid_havuzu_bosaltir():
    """İnceleme ORTA-2: 422 yerine havuz düşmesi doğrudan iddia edilir (`suz_tarifleri` kartı kullanır)."""
    from src.verified_recipes import malzeme_kisit_degerlendirmesi

    riskler, _ = malzeme_kisit_degerlendirmesi(_snap(ilaclar=["linezolid"]), ["hamur", "pizza"])
    assert riskler
