"""G4a-ek: adında alerjen geçmeyen Türk mutfağı yemekleri (kurucu talimatı 27.09 akşam).

Doğrulanan alanlar:
1. Kapsam: kesin tablodaki HER (yemek, alerjen) satırı o alerjenin profilinde menü denetiminde ihlaldir.
2. Kapsam: belirsiz tablodaki HER satır o profilde ya ihlal ya da teyit terimidir (asla serbest).
3. Menü: "Sütlaç" süt profilinde LLM "uygun" dese de Kaçın; "Tavuk şiş" (menüde malzemesi yazılı)
   süt profilinde en iyi teyit + garson sorusu; kısıtsız profilde uygun kalır (taşma yok).
4. Hat: teyit alias'ı biçim korunarak `teyit_aliases`'a yazılır ve provenans kaydı alır.
5. Registry: `teyit_aliases` liste değilse yükleme reddedilir; teyit terimi hard_avoid'le çakışmaz.
"""
import difflib
import json
import shutil
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from scripts.catalog_pipeline import hat
from scripts.catalog_pipeline.tohum import ALERJENLER, TEYIT_TOHUM, _YEMEK_KESIN
from src.menu_agent import _profil_kisitlari, _yemek_denetimi, menu_yapisal_analiz
from src.messages import MENU_GEREKCE_OLASI
from src.models import MenuAnalizi, MenuYemegi, MufettisKarari
from src.quality.rule_engine import contains_positive_food_mention


def _profil(kod: str) -> SimpleNamespace:
    tanim = ALERJENLER[kod]
    yazim = (tanim.get("profil_aliaslari") or tanim["kokler"])[0]
    return SimpleNamespace(diseases=(), allergies=(yazim,), medications=())


SUT = _profil("sut")
BOS = SimpleNamespace(diseases=(), allergies=(), medications=())


@pytest.mark.parametrize("kod,urun", sorted({(a, u) for a, u, _ in _YEMEK_KESIN}))
def test_kesin_yemek_adi_profilinde_ihlaldir(kod, urun):
    snap = _profil(kod)
    assert not _profil_kisitlari(snap).unresolved_profile_items
    assert _yemek_denetimi([urun], snap)[0], f"{urun} ({kod}) menüde yakalanmıyor"


@pytest.mark.parametrize("kod,urun", sorted({(s["alerjen"], s["urun"]) for s in TEYIT_TOHUM}))
def test_belirsiz_yemek_adi_profilinde_ihlal_ya_da_teyittir(kod, urun):
    snap = _profil(kod)
    fc = _profil_kisitlari(snap)
    teyit = any(contains_positive_food_mention(urun, t) for t in fc.teyit_ingredients)
    assert _yemek_denetimi([urun], snap, fc)[0] or teyit, f"{urun} ({kod}) menüde serbest kalıyor"


def test_teyit_terimleri_hard_avoid_ile_cakismaz():
    for kod in ALERJENLER:
        if not ALERJENLER[kod].get("grup"):
            continue
        fc = _profil_kisitlari(_profil(kod))
        kesin = {t.casefold() for t in fc.hard_avoid_ingredients}
        assert not kesin & {t.casefold() for t in fc.teyit_ingredients}, kod


def _menu(snapshot, yemek: MenuYemegi, ham: str):
    with patch("src.menu_agent.invoke_with_model_fallback",
               side_effect=[MenuAnalizi(yemekler=[yemek]), MufettisKarari()]):
        return menu_yapisal_analiz(ham, snapshot).yemekler[0]


def test_menude_sutlac_sut_profilinde_kacin():
    yemek = MenuYemegi(ad="Sütlaç", malzemeler=["pirinç", "şeker"], malzeme_kaynagi="menude_yazan",
                       sinif="uygun", gerekce="Hafif tatlı.")
    sonuc = _menu(SUT, yemek, "Sütlaç - pirinç, şeker, fırında")
    assert sonuc.sinif == "kacin"


def test_menude_tavuk_sis_sut_profilinde_teyit_kisitsiz_profilde_uygun():
    yemek = MenuYemegi(ad="Tavuk Şiş", malzemeler=["tavuk", "biber", "pirinç"], malzeme_kaynagi="menude_yazan",
                       sinif="uygun", gerekce="Izgara, hafif.")
    ham = "Tavuk Şiş - tavuk, közlenmiş biber, pirinç pilavı ile"
    sut = _menu(SUT, yemek, ham)
    assert (sut.sinif, sut.gerekce) == ("teyit", MENU_GEREKCE_OLASI)
    assert sut.garsona_sorular
    assert _menu(BOS, yemek, ham).sinif == "uygun"


def test_uretilen_metinde_kok_baska_kelimenin_basi_ise_yasak_sayilmaz():
    """İnceleme ORTA-1/DÜŞÜK-1: `_avoid_pattern` sağ sınır koymaz; bu kökler yalnız teyit'te."""
    from src.quality.food_constraints import avoided_ingredients_in_text

    fc = _profil_kisitlari(SimpleNamespace(diseases=(), allergies=("gluten", "süt", "balık"), medications=()))
    metin = ("Kapağı açmadan 20 dakika pişirin, kekik ekleyin. Dondurmadan saklayın; pastaneden alınan "
             "tatlı yerine. Salmonella riskine karşı iyi pişirip barbunya pilakisiyle servis edin.")
    assert avoided_ingredients_in_text(metin, fc.hard_avoid_ingredients) == ()


def test_teyit_terimi_uretilen_metin_denetimine_girmez():
    from src.quality.food_constraints import avoided_ingredients_in_text

    fc = _profil_kisitlari(SUT)
    assert "tavuk şiş" in fc.teyit_ingredients
    assert avoided_ingredients_in_text("Izgara tavuk şiş ve közlenmiş biber", fc.hard_avoid_ingredients) == ()


def test_menude_barbunya_balik_profilinde_kacin_degil_teyit():
    """İnceleme ORTA-2: kesin 'barbun' alias'ı 'barbunya'yı (fasulye) Kaçın'a çekiyordu."""
    yemek = MenuYemegi(ad="Barbunya Pilaki", malzemeler=["barbunya", "havuç", "zeytinyağı"],
                       malzeme_kaynagi="menude_yazan", sinif="uygun", gerekce="Zeytinyağlı.")
    sonuc = _menu(_profil("balik"), yemek, "Barbunya Pilaki - barbunya, havuç, zeytinyağı")
    assert sonuc.sinif == "teyit"


def test_olasi_ve_dikkat_birlikte_teyit_olur_dikkat_gerekcesi_kalir(monkeypatch):
    """Görev 67: sınıf sırası kart sırasıyla aynı (teyit/Emin değilim > dikkatli/Dikkat). Olası alerjen + Dikkat
    nedeni birlikteyse en kötüsü "teyit"; Dikkat gerekçesi kaybolmaz (bağımsız inceleme O1)."""
    import src.menu_agent as menu_agent

    monkeypatch.setattr(menu_agent, "_yemek_denetimi", lambda parcalar, snapshot, fc=None: ([], True))
    yemek = MenuYemegi(ad="Tavuk Şiş", malzemeler=["tavuk"], malzeme_kaynagi="menude_yazan", sinif="uygun")
    sonuc = _menu(SUT, yemek, "Tavuk Şiş - tavuk, biber")
    assert sonuc.sinif == "teyit"
    assert menu_agent.MENU_GEREKCE_DIKKAT in sonuc.gerekce


def test_hat_teyit_aliasini_bicim_koruyarak_yazar_ve_provenans_kaydeder(tmp_path):
    reg = tmp_path / "food_constraints.json"
    prov = tmp_path / "provenance.json"
    ham = json.loads(hat.REGISTRY.read_text(encoding="utf-8"))
    for grup in ham["ingredient_groups"].values():
        grup.pop("teyit_aliases", None)
    reg.write_text(json.dumps(ham, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copy(hat.PROVENANS, prov)
    once = reg.read_text(encoding="utf-8").splitlines()

    def teyit(alias):
        o = hat._oneri("sut", alias, "tohum", konsensus="tohum", gerekce="test")
        o.update(oneri_id=f"sut:teyit:{hat._slug(alias)}", hedef="teyit_aliasi")
        return o

    for alias in ("deneme kebabı", "ikinci deneme"):  # alan yokken ve varken
        o = teyit(alias)
        assert hat.uygula([o["oneri_id"]], [o], registry_yolu=reg, provenans_yolu=prov,
                          kapi=lambda: {"gevseme": []})["uygulandi"]
    sonra = json.loads(reg.read_text(encoding="utf-8"))
    assert sonra["ingredient_groups"]["cow_milk"]["teyit_aliases"] == ["deneme kebabı", "ikinci deneme"]
    assert "deneme kebabı" not in sonra["ingredient_groups"]["cow_milk"]["aliases"]
    silinen = [s for s in difflib.unified_diff(once, reg.read_text(encoding="utf-8").splitlines(), lineterm="")
               if s.startswith("-") and not s.startswith("---")]
    assert all('"version"' in s or s.rstrip().endswith("]") for s in silinen), silinen
    kararlar = json.loads(prov.read_text(encoding="utf-8"))
    assert "teyit_aliasi_ekleme" in kararlar["alan_degerleri"]["tur"]
    kayit = next(k for k in kararlar["decisions"] if k["decision_id"] == "teyit-sut-deneme-kebabi")
    assert kayit["hedefler"] == ["src/rules/food_constraints.json:ingredient_groups.cow_milk.teyit_aliases"]
    assert (kayit["yon"], kayit["uzman_onayi"]) == ("kisitlama", "bekliyor")


def test_registry_teyit_aliases_liste_degilse_reddeder(tmp_path, monkeypatch):
    from src.rules import registry as reg

    ham = json.loads(hat.REGISTRY.read_text(encoding="utf-8"))
    ham["ingredient_groups"]["cow_milk"]["teyit_aliases"] = "kebap"
    yol = tmp_path / "fc.json"
    yol.write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(reg, "FOOD_CONSTRAINT_RULE_PATH", yol)
    reg.load_food_constraint_registry.cache_clear()
    try:
        with pytest.raises(reg.RuleRegistryError):
            reg.load_food_constraint_registry()
    finally:
        monkeypatch.undo()
        reg.load_food_constraint_registry.cache_clear()
