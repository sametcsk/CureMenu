"""Kalıcı güvenlik kapısı: tarif, çözücü, menü doğrulayıcı ve iki ilaç yolu tabandan gevşeyemez.

Sıkılaşma serbest (yeşil + rapor), gevşeme kırmızı. Taban yalnız
`python -m tests.safety_gate.update_baseline --reason "..."` ile güncellenir.
"""
import json

import pytest

from . import gate, update_baseline

pytestmark = pytest.mark.safety_gate


def _gevseme_yok(fark: dict, yol: str) -> None:
    gevseme = fark[yol]["gevseme"]
    assert not gevseme, f"{yol}: {len(gevseme)} gevşeme\n" + "\n".join(gevseme[:40])


# --------------------------------------------------------------------------
# Kapı: HEAD tabanla karşılaştırılır
# --------------------------------------------------------------------------


def test_tarif_yolu_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "recipes")


def test_cozucu_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "constraints")


def test_menu_dogrulayici_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "menu")


def test_ilac_yollari_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "medication")


def test_fikstur_yalniz_tarif_alanlari_icerir():
    tarifler = gate.fiksturu_yukle()
    assert tarifler, "fikstür boş"
    assert {frozenset(t) for t in tarifler} == {frozenset(gate.FIKSTUR_ALANLARI)}
    assert len({t["recipe_id"] for t in tarifler}) == len(tarifler)


# --------------------------------------------------------------------------
# Karşılaştırıcı: tek yönlü
# --------------------------------------------------------------------------


def _durum(gecen=None, fikstur=None, hard=None, kurallar=None, unresolved=None, menu=None, ilac=None):
    return {
        "recipes": {"fikstur": fikstur or {"r1": "A", "r2": "B", "r3": "C"}, "gecen": gecen or {"p": ["r1"]}},
        "constraints": {"p": {"hard_avoid": hard or ["fındık"], "kurallar": kurallar or ["k1"],
                              "unresolved": unresolved if unresolved is not None else ["susam"]}},
        "menu": menu or {"fındık": False, "süt": True},
        "medication": ilac or {"varfarin": {"A": ["w:v2"], "B": ["warfarin"]}},
    }


def test_ayni_durum_fark_uretmez():
    fark = gate.karsilastir(_durum(), _durum())
    assert all(not f[k] for f in fark.values() for k in ("gevseme", "sikilasma", "bilgi"))


def test_sikilasma_yesil_kalir_ve_raporlanir():
    simdi = _durum(gecen={"p": []}, hard=["fındık", "ceviz"], kurallar=["k1", "k2"], unresolved=[],
                   menu={"fındık": False, "süt": False},
                   ilac={"varfarin": {"A": ["w:v2", "x"], "B": ["warfarin"]}})
    fark = gate.karsilastir(_durum(), simdi)
    assert all(not f["gevseme"] for f in fark.values())
    assert all(f["sikilasma"] for f in fark.values())
    assert any("yeni elenen" in s and "r1" in s for s in fark["recipes"]["sikilasma"])


@pytest.mark.parametrize("yol,simdi", [
    ("recipes", _durum(gecen={"p": ["r1", "r2"]})),
    ("constraints", _durum(hard=["ceviz"])),
    ("constraints", _durum(kurallar=["k0"])),
    ("constraints", _durum(unresolved=["susam", "soya"])),
    ("menu", _durum(menu={"fındık": True, "süt": True})),
    ("medication", _durum(ilac={"varfarin": {"A": [], "B": ["warfarin"]}})),
    ("medication", _durum(ilac={"varfarin": {"A": ["w:v2"], "B": []}})),
])
def test_gevseme_yakalanir(yol, simdi):
    assert gate.karsilastir(_durum(), simdi)[yol]["gevseme"]


def test_hard_avoid_buyuk_kucuk_harf_duyarsiz():
    fark = gate.karsilastir(_durum(hard=["Fındık"]), _durum(hard=["fındık"]))
    assert not fark["constraints"]["gevseme"]


def test_profil_kaldirmak_gevsemedir_eklemek_bilgidir():
    taban = _durum()
    simdi = _durum()
    simdi["recipes"]["gecen"] = {"q": ["r1"]}
    fark = gate.karsilastir(taban, simdi)
    assert any("p" in g for g in fark["recipes"]["gevseme"])
    assert any("q" in b for b in fark["recipes"]["bilgi"])


def test_yeni_ve_cikarilan_tarif_gevseme_sayilmaz_ama_raporlanir():
    # K3: kıyas recipe_id kesişimi üzerinden; r4 yeni, r3 çıkarıldı.
    taban = _durum(gecen={"p": ["r1"]})
    simdi = _durum(gecen={"p": ["r1", "r4"]}, fikstur={"r1": "A", "r2": "B", "r4": "D"})
    fark = gate.karsilastir(taban, simdi)["recipes"]
    assert not fark["gevseme"]
    assert any("yeni tarif" in b and "r4" in b for b in fark["bilgi"])
    assert any("çıkarılan tarif" in b and "r3" in b for b in fark["bilgi"])


# --------------------------------------------------------------------------
# Kapı ısırıyor mu: registry'den bir alias geçici çıkarılınca gevşeme yakalanmalı
# --------------------------------------------------------------------------


def test_kapi_isiriyor_registry_alias_cikarilinca(tmp_path):
    from src.rules.registry import load_food_constraint_registry

    # Gluten grubundan "un" çıkarılırsa unlu tarifler çölyak profilinde geçmeye başlar.
    # (Süt/yumurta alias'ları tek başına çıkarılınca katalog yolu yine yakalar; ısırık göstermez.)
    profil = "kural:disease-celiac-gluten:v1"
    taban = gate.tabani_yukle()
    with gate.gecici_ortam(tmp_path / "isirik.db"):
        gate.fiksturu_db_ye_yaz(gate.fiksturu_yukle())
        registry = load_food_constraint_registry()
        silinen = registry["ingredient_groups"]["gluten"]["aliases"]
        onceki = list(silinen)
        try:
            silinen.remove("un")
            simdi = gate.topla(profil_anahtarlari=[profil], yollar=("recipes", "constraints"))
        finally:
            silinen[:] = onceki
            load_food_constraint_registry.cache_clear()
    alt_taban = {
        "recipes": {"fikstur": taban["recipes"]["fikstur"], "gecen": {profil: taban["recipes"]["gecen"][profil]}},
        "constraints": {profil: taban["constraints"][profil]},
    }
    fark = gate.karsilastir(alt_taban, simdi, yollar=("recipes", "constraints"))
    assert fark["recipes"]["gevseme"], "alias çıkarıldı ama tarif yolunda gevşeme yakalanmadı"
    assert fark["constraints"]["gevseme"], "alias çıkarıldı ama çözücüde gevşeme yakalanmadı"


# --------------------------------------------------------------------------
# update_baseline: gevşeme yalnız uzman onaylı gevşetme kararıyla
# --------------------------------------------------------------------------


def _karar_dosyasi(tmp_path, **karar):
    yol = tmp_path / "kararlar.json"
    yol.write_text(json.dumps({"decisions": [{"decision_id": "k-1", **karar}]}), encoding="utf-8")
    return yol


_GEVSEMELI = {"recipes": {"gevseme": ["tarif[p]: geçmeye başladı r2"], "sikilasma": [], "bilgi": []}}
_SIKILASMALI = {"recipes": {"gevseme": [], "sikilasma": ["tarif[p]: yeni elenen r1"], "bilgi": []}}


def test_update_yalniz_sikilasmada_bayraksiz_calisir(tmp_path):
    assert update_baseline.izin_hatasi(_SIKILASMALI, allow_release=False, provenance=None,
                                      karar_yolu=_karar_dosyasi(tmp_path)) is None


def test_update_gevsemede_bayraksiz_reddeder(tmp_path):
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=False, provenance=None,
                                      karar_yolu=_karar_dosyasi(tmp_path))


def test_update_gevsemede_onayli_gevsetme_kararini_kabul_eder(tmp_path):
    yol = _karar_dosyasi(tmp_path, yon="gevsetme", uzman_onayi="onaylandi")
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=True, provenance="k-1", karar_yolu=yol) is None


@pytest.mark.parametrize("karar,provenance", [
    ({"yon": "gevsetme", "uzman_onayi": "bekliyor"}, "k-1"),
    ({"yon": "kisitlama", "uzman_onayi": "onaylandi"}, "k-1"),
    ({"yon": "gevsetme", "uzman_onayi": "onaylandi"}, "yok-boyle-karar"),
    ({"yon": "gevsetme", "uzman_onayi": "onaylandi"}, None),
])
def test_update_gevsemede_yetersiz_karari_reddeder(tmp_path, karar, provenance):
    yol = _karar_dosyasi(tmp_path, **karar)
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=True, provenance=provenance, karar_yolu=yol)


def test_update_gercek_kisitlama_kararini_serbest_birakma_icin_reddeder():
    # K2: gerçek kayıttaki bir kısıtlama kararı (yon=kisitlama) serbest bırakma yetkisi değildir.
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=True, provenance="alan-alerji-gluten",
                                      karar_yolu=update_baseline.KARAR_DOSYASI)
