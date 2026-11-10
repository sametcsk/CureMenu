"""Görev 39: profil çözümü Türkçe çekimleri tanır (sınırlı ek zinciri, sağ-açık DEĞİL); yanlış atama yok."""
import pytest

from src.medical_knowledge.normalizer import canonical_medication_name
from src.quality.food_constraints import resolve_food_constraints


def _alerji(deger: str):
    return resolve_food_constraints({"alerjiler": [deger]})


def _kurallar(fc) -> set[str]:
    # Görev 41: çapraz bulaş Dikkat kuralı (form madde 5) engelleyici kural çözümünü ölçen bu testlerin konusu değil.
    return {e["rule_id"] for e in fc.evidence if e.get("rule_id")} - {"allergy-nut-cross-contact:v1", "allergy-pistachio-cashew-cross-reaction:v1"}


CEKIM_CIFTLERI = [
    ("süt", "sütler"), ("süt", "sütüm"), ("süt", "süte"),
    ("yumurta", "yumurtalar"), ("yumurta", "yumurtaya"),
    ("gluten", "glutenler"), ("gluten", "glütene"),
    ("soya", "soyaya"), ("susam", "susamlar"), ("karides", "karidesler"),
    ("balık", "balıklar"), ("buğday", "buğdaya"), ("laktoz", "laktoza"),
    ("fıstık", "fıstıklar"), ("fıstık", "fıstığa"), ("fıstık", "fıstığım"),
    ("ceviz", "cevizler"), ("fındık", "fındığa"), ("kuruyemiş", "kuruyemişler"),
    ("deniz ürünleri", "deniz ürünlerine"),
]


@pytest.mark.parametrize("temel,cekimli", CEKIM_CIFTLERI)
def test_cekimli_alerji_temel_biciminin_tum_kisitlarini_alir(temel, cekimli):
    a, b = _alerji(temel), _alerji(cekimli)
    assert b.unresolved_profile_items == ()
    assert set(b.hard_avoid_ingredients) == set(a.hard_avoid_ingredients)
    assert _kurallar(b) == _kurallar(a)


@pytest.mark.parametrize("yazim", ["sütun", "armut", "glütensiz", "lakto", "elma tadında"])
def test_yanlis_atama_yok(yazim):
    fc = _alerji(yazim)
    assert "allergy-cow-milk:v1" not in _kurallar(fc)


def test_sutun_sut_alerjisi_atanmaz_ve_cozumsuz_kalir():
    fc = _alerji("sütun")
    assert fc.unresolved_profile_items == ("sütun",) and fc.hard_avoid_ingredients == ()


@pytest.mark.parametrize("deger,beklenen", [
    ("yer fıstığı", {"allergy-peanut:v1"}),
    ("antep fıstığı", {"allergy-pistachio:v1"}),
    ("çam fıstığı", {"allergy-pine_nut:v1"}),
])
def test_nitelenmis_fistik_baska_fistik_kuralina_cekimle_sizmaz(deger, beklenen):
    assert _kurallar(_alerji(deger)) == beklenen


def test_yalin_fistik_uc_gruba_cozulur_bilinen_belirsizlik():
    assert _kurallar(_alerji("fıstıklar")) == {"allergy-peanut:v1", "allergy-pistachio:v1", "allergy-pine_nut:v1"}


@pytest.mark.parametrize("hastalik", ["çölyaklar", "diyabetim"])
def test_cekimli_hastalik_taninir(hastalik):
    assert resolve_food_constraints({"hastaliklar": [hastalik]}).unresolved_profile_items == ()


@pytest.mark.parametrize("yazim,kanonik", [
    ("metforminim", "metformin"), ("metformini", "metformin"), ("varfarinim", "warfarin"),
    ("levotiroksinim", "levothyroxine"), ("atorvastatini", "atorvastatin"),
])
def test_cekimli_ilac_taninir(yazim, kanonik):
    assert canonical_medication_name(yazim) == kanonik


@pytest.mark.parametrize("yazim", ["statinler", "insüliner", "aspirini", "metforminsiz"])
def test_tanimayan_ilac_tanimsiz_kalir(yazim):
    assert canonical_medication_name(yazim) is None


def test_iki_ilac_kombinasyonu_tek_ilaca_eslenmez():
    assert canonical_medication_name("metforminim varfarinim") is None


def test_karsi_baskilama_yalniz_daha_uzun_baska_kural_alias_icin():
    from src.quality.rule_engine import _contains_profile_alias

    yer, antep, yalin = ["yer fıstığı"], ["antep fıstığı", "fıstık"], ["fıstık"]
    assert _contains_profile_alias("yer fıstığı", yer, (antep,))
    assert not _contains_profile_alias("yer fıstığı", antep, (yer,))
    # eşit uzunlukta aynı span: iki kural da eşleşir (baskılama yok)
    assert _contains_profile_alias("fıstık", yalin, (list(yalin),))


def test_ilac_kombinasyonu_cekimle_de_tek_ilaca_eslenmez():
    assert canonical_medication_name("metformin warfarin") is None
    assert canonical_medication_name("metformin ve warfarin") is None


def test_hindistan_cevizi_alerjisi_ceviz_kuralina_cekimle_atanmaz():
    assert "allergy-walnut:v1" not in _kurallar(_alerji("hindistan cevizi alerjisi"))
    assert "allergy-walnut:v1" in _kurallar(_alerji("cevizler"))
