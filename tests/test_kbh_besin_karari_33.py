"""Görev 33: böbrek hastalığı (KBH/yetmezlik/diyaliz/nakil) profilinde hiçbir yolda "Kayıtlı kısıt bulunmadı" çıkmaz."""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from src.chat_guvenlik import kart_olayi
from src.messages import KBH_BESIN_DEGERLENDIR
from src.quality.besin_karari import (
    EMIN_DEGIL, KACIN, KBH_KURAL_KIMLIGI, KISIT_YOK, _sozluk, besin_karari, karar_kartlari,
)
from src.quality.food_constraints import resolve_food_constraints

KOK = Path(__file__).resolve().parent.parent
BOBREK_YAZIMLARI = [
    "Kronik böbrek hastalığı", "Kronik böbrek hastalığı evre 3", "KBH", "kbh", "CKD", "Böbrek yetmezliği",
    "Kronik böbrek yetmezliği", "Diyaliz", "Hemodiyaliz", "Periton diyalizi", "Böbrek nakli",
]
SABIT_BESINLER = ["elma", "muz", "patates", "domates", "pirinç pilavı", "tavuk göğsü", "mercimek çorbası", "ekmek"]


def _rastgele_20() -> list[str]:
    adlar = sorted(g.ad for g, _ in _sozluk())
    return SABIT_BESINLER + random.Random(33).sample(adlar, 12)  # sabit tohum: kararlı, ama sözlükten gelir


def _kartlar(hastaliklar, ilaclar=(), adlar=None):
    fc = resolve_food_constraints({"hastaliklar": list(hastaliklar), "alerjiler": [], "ilaclar": list(ilaclar)})
    return karar_kartlari(fc, list(ilaclar), list(hastaliklar), adlar or _rastgele_20())


@pytest.mark.parametrize("yazim", BOBREK_YAZIMLARI)
def test_bobrek_profilinde_hicbir_besin_kisit_yok_olmaz(yazim):
    kartlar = _kartlar([yazim])
    assert len(kartlar) >= 20
    assert not [k.yemek for k in kartlar if k.karar == KISIT_YOK]
    assert all(k.kural_kimlikleri for k in kartlar)  # değişmez 4: provenans


def test_genel_bobrek_karti_bilgilendirici_metin_ve_kural_kimligi_tasir():
    kart = besin_karari(resolve_food_constraints({"hastaliklar": ["KBH"]}), [], ["KBH"], "elma")
    assert kart.karar == EMIN_DEGIL
    assert kart.gerekce == (KBH_BESIN_DEGERLENDIR,) and kart.kural_kimlikleri == (KBH_KURAL_KIMLIGI,)


def test_nakil_ilacsiz_da_kisit_yok_vermez():  # teşhis: önce bu profil KISIT_YOK veriyordu
    assert {k.karar for k in _kartlar(["Böbrek nakli"], adlar=["elma", "muz"])} == {EMIN_DEGIL}


def test_bobrek_olmayan_profil_degismedi():
    assert {k.karar for k in _kartlar([], adlar=["elma"])} == {KISIT_YOK}
    assert {k.karar for k in _kartlar(["Tip 2 diyabet"], adlar=["elma"])} == {KISIT_YOK}
    assert {k.karar for k in _kartlar(["Böbrek taşı"], adlar=["elma"])} == {KISIT_YOK}  # taş ≠ KBH (alias yok)


@pytest.mark.parametrize("ad", ["tuz ikamesi", "potasyumlu tuz", "potasyum klorür"])
def test_potasyumlu_tuz_ikamesi_dikkat_ve_gerekce(ad):
    (kart,) = _kartlar(["KBH"], adlar=[ad])
    assert kart.karar == EMIN_DEGIL
    assert "Potasyum içerebilir; böbrek hastalığında hekimine danışmadan kullanma." in kart.gerekce
    assert KBH_BESIN_DEGERLENDIR in kart.gerekce
    assert "disease-kidney-potassium-salt-substitute:v1" in kart.kural_kimlikleri


@pytest.mark.parametrize("ad", ["yumurta sarısı", "sosis", "kola gazozu", "coca cola"])
def test_fosfat_katkili_islenmis_dikkat(ad):
    (kart,) = _kartlar(["Diyaliz"], adlar=[ad])
    assert kart.karar == EMIN_DEGIL and "disease-kidney-phosphate-additive:v1" in kart.kural_kimlikleri
    assert KBH_BESIN_DEGERLENDIR in kart.gerekce and len(kart.gerekce) >= 2  # özel gerekçe kaybolmaz


def test_bobrek_profilinde_hicbir_besin_dikkat_ya_da_kisit_yok_almaz():
    adlar = ["elma", "muz", "tuz ikamesi", "yumurta sarısı", "sosis", "salam", "kola gazozu", "ekmek", "pirinç", "süt"]
    for profil in (["KBH"], ["Diyaliz"], ["Böbrek nakli"]):
        for kart in _kartlar(profil, adlar=adlar):
            assert kart.karar in (EMIN_DEGIL, KACIN), (profil, kart.yemek, kart.karar)


def test_bobrek_ozel_kurallari_onayli_ve_kacin_degil():
    """Görev 44: Hüsna Gökçel 2026-11-08 formuyla onayladı; seviye Dikkat AYNEN (gevşeme/sıkılaşma yok)."""
    kurallar = {r["rule_id"]: r for r in json.loads((KOK / "src/rules/food_constraints.json").read_text("utf-8"))["profile_rules"]
                if r["rule_id"].startswith("disease-kidney-")}
    for kimlik in ("disease-kidney-potassium-salt-substitute:v1", "disease-kidney-phosphate-additive:v1"):
        assert kurallar[kimlik]["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08")
        assert kurallar[kimlik]["outcome"] == "caution"
    assert "kbh" in kurallar[KBH_KURAL_KIMLIGI]["profile_aliases"]
    assert all(k.karar != KACIN for k in _kartlar(["KBH"]))


def test_bobrek_kurallarinin_kaniti_kayitli_ve_kaynak_dosyasi_dogrulanir():
    import hashlib

    kayit = json.loads((KOK / "data/clinical_evidence_registry.json").read_text("utf-8"))
    kurallar = {r["rule_id"] for r in json.loads((KOK / "src/rules/food_constraints.json").read_text("utf-8"))["profile_rules"]}
    for kimlik, k in kayit["hastalik_kurallari"].items():
        kaynak = kayit["sources"][k["source_id"]]
        assert kimlik in kurallar and k["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08")
        assert set(k["pages"]) <= set(kaynak["included_pages"])
        pdf = KOK / "data/rag_candidates/official" / kaynak["filename"]
        if pdf.exists():  # data/rag_candidates git'te değil; yerelde varsa sha256 tutmalı
            assert hashlib.sha256(pdf.read_bytes()).hexdigest().upper() == kaynak["sha256"]


def test_uc_bobrek_kuralinin_profil_yazimlari_ayni():
    kurallar = json.loads((KOK / "src/rules/food_constraints.json").read_text("utf-8"))["profile_rules"]
    kumeler = [set(r["profile_aliases"]) for r in kurallar if r["rule_id"].startswith("disease-kidney-")]
    assert len(kumeler) == 3 and all(k == kumeler[0] for k in kumeler)


@pytest.mark.parametrize("yazim", ["diyalize giriyorum", "diyalizden çıktım", "böbrek yetmezliğim var", "böbrek nakilli",
                                   "diyabetik nefropati", "KBH evre 3", "kbh'li"])
def test_bobrek_serbest_yazimlari_kisit_yok_vermez(yazim):
    assert {k.karar for k in _kartlar([yazim], adlar=["elma"])} == {EMIN_DEGIL}


def test_kolay_makarna_fosfat_kuralini_tetiklemez_kola_gazozu_tetikler():
    assert _kartlar(["KBH"], adlar=["kolay makarna"])[0].karar == EMIN_DEGIL
    kart = _kartlar(["KBH"], adlar=["kola gazozu"])[0]
    assert kart.karar == EMIN_DEGIL and "disease-kidney-phosphate-additive:v1" in kart.kural_kimlikleri


def test_bobrek_ve_alerji_birlikte_alerji_kacin_kazanir():
    fc = resolve_food_constraints({"hastaliklar": ["KBH"], "alerjiler": ["fıstık"]})
    assert besin_karari(fc, [], ["KBH"], "fıstık ezmesi").karar == KACIN


def test_v2_araci_bobrek_profilinde_kisit_yok_onayi_vermez():
    from types import SimpleNamespace
    from src.curebot_v2.araclar import besin_karar

    snap = SimpleNamespace(diseases=["KBH"], allergies=[], medications=[], intolerances=[], preferences=[])
    s = besin_karar.calistir(SimpleNamespace(snapshot=snap, ilaclar=[]), besin_karar.Girdi(adlar=["elma", "muz"]))
    assert s["veri"]["onay_degil"] == [] and {k["karar"] for k in s["veri"]["kartlar"]} == {EMIN_DEGIL}


def test_kart_olayi_genel_kbh_kartlarini_tek_satirda_gruplar_diger_kartlari_bozmaz():
    kartlar = _kartlar(["KBH"], adlar=["elma", "muz", "tuz ikamesi"])
    olay = kart_olayi(kartlar)["kartlar"]
    genel = [k for k in olay if k["karar"] == EMIN_DEGIL and k["yemek"] != "tuz ikamesi"]
    assert len(genel) == 1 and genel[0]["yemek"] == "elma, muz"
    assert [k["yemek"] for k in olay if k["karar"] == EMIN_DEGIL and k["yemek"] == "tuz ikamesi"] == ["tuz ikamesi"]  # özel gerekçeli kart ayrı kalır
    assert len(kartlar) == 3  # gruplama yalnız gösterimdir; kartlar (çelişki denetimi) aynen kalır


def test_kart_olayi_diger_emin_degilim_nedenlerini_gruplamaz():
    fc = resolve_food_constraints({"hastaliklar": [], "alerjiler": ["xyzbilinmeyen"]})
    kartlar = karar_kartlari(fc, [], [], ["elma", "muz"])
    assert [k["yemek"] for k in kart_olayi(kartlar)["kartlar"]] == ["elma", "muz"]


def test_ozel_gerekceli_bobrek_karti_cikis_denetimine_girer_genel_kart_girmez():
    from src.quality.besin_karari import celiskili_sunumlar, uyari_karti_mi

    kartlar = _kartlar(["KBH"], adlar=["tuz ikamesi", "sosis", "elma"])
    assert [uyari_karti_mi(k) for k in kartlar] == [True, True, False]
    assert celiskili_sunumlar("KCl tuz ikamesi harika, rahatça kullan.", kartlar)
    assert not celiskili_sunumlar("Elma harika bir ara öğün.", kartlar)


def test_ozel_kimlikli_bobrek_kartlari_gruplanmaz():
    olay = kart_olayi(_kartlar(["KBH"], adlar=["tuz ikamesi", "sosis", "elma", "muz"]))["kartlar"]
    assert sorted(k["yemek"] for k in olay) == ["elma, muz", "sosis", "tuz ikamesi"]
