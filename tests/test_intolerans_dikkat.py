"""Görev 19: intolerans -> Dikkat; alerji önceliği (Kaçın) korunur. Yalnız sentetik profiller."""
from src.messages import INTOLERANS_MESAJI
from src.quality.food_constraints import resolve_food_constraints
from src.quality.rule_engine import RuleEngine

SUTLAC = ["süt", "pirinç", "şeker"]


def _kontrol(profil: dict, malzemeler=SUTLAC, ad: str = "Sütlaç") -> dict:
    return RuleEngine().check_rules(profil, ad, malzemeler)


def test_laktoz_intoleransi_sutlac_dikkat():
    sonuc = _kontrol({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["laktoz"]})
    assert sonuc["found_risks"] == []
    assert sonuc["found_warnings"] == [INTOLERANS_MESAJI.format(malzeme="laktoz")]
    assert 0 < sonuc["medical_risk_score"] < 1


def test_sut_alerjisi_sutlac_kacin_degismedi():
    sonuc = _kontrol({"alerjiler": ["süt alerjisi"], "hastaliklar": []})
    assert sonuc["found_risks"]
    assert sonuc["medical_risk_score"] == 1.0


def test_alerji_ve_intolerans_birlikte_kacin():
    sonuc = _kontrol({"alerjiler": ["süt alerjisi"], "hastaliklar": [], "intoleranslar": ["laktoz"]})
    assert sonuc["found_risks"]
    assert sonuc["medical_risk_score"] == 1.0


def test_ayni_malzeme_hem_alerji_hem_intolerans_alerji_kazanir():
    sonuc = _kontrol({"alerjiler": ["laktoz"], "hastaliklar": [], "intoleranslar": ["laktoz"]})
    assert sonuc["found_risks"]
    assert not any("İntoleransınız" in w for w in sonuc["found_warnings"])


def test_intolerans_bos_oncekiyle_ayni():
    onceki = _kontrol({"alerjiler": ["fındık"], "hastaliklar": ["çölyak"]})
    bos = _kontrol({"alerjiler": ["fındık"], "hastaliklar": ["çölyak"], "intoleranslar": []})
    yok = _kontrol({"alerjiler": ["fındık"], "hastaliklar": ["çölyak"], "intoleranslar": None})
    assert onceki == bos == yok


def test_intolerans_icermeyen_yemekte_uyari_yok():
    sonuc = _kontrol({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["laktoz"]}, ["pirinç", "su"], ad="Pirinç Lapası")  # 26-5c: "Sütlaç" adı artık bileşik alias ile süt sayılır
    assert sonuc["found_warnings"] == [] and sonuc["found_risks"] == []


def test_celiac_hastaligi_block_gluten_intoleransi_yerine_gecmez():
    celiac = RuleEngine().check_rules({"alerjiler": [], "hastaliklar": ["çölyak"]}, "Ekmek", ["buğday unu"])
    assert celiac["found_risks"]
    intolerans = RuleEngine().check_rules(
        {"alerjiler": [], "hastaliklar": [], "intoleranslar": ["gluten"]}, "Ekmek", ["buğday unu"]
    )
    assert intolerans["found_risks"] == []


def test_kisit_cozucu_intolerans_dikkat_listesine_alerji_hard_avoid_a():
    fc = resolve_food_constraints({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["laktoz"]})
    assert fc.hard_avoid_ingredients == ()
    assert fc.caution_ingredients
    fc2 = resolve_food_constraints({"alerjiler": ["süt alerjisi"], "hastaliklar": [], "intoleranslar": ["laktoz"]})
    assert fc2.hard_avoid_ingredients
    assert not {t.casefold() for t in fc2.caution_ingredients} & {t.casefold() for t in fc2.hard_avoid_ingredients}


def test_cozulemeyen_intolerans_sessizce_dusmez():
    fc = resolve_food_constraints({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["ksenon"]})
    assert "ksenon" in fc.unresolved_profile_items


def test_snapshot_payload_intoleransi_kalite_profiline_tasir():
    from src.models import AileUyesi, KullaniciProfili
    from src.nodes import _quality_profile_from_snapshot
    from src.profile_context import resolve_profile_snapshot_from_profile

    def _snap(**alan):
        uye = AileUyesi(ad="Test", yas=30, cinsiyet="kadın", **alan)
        return resolve_profile_snapshot_from_profile("acc", KullaniciProfili(ana_kullanici=uye), "kendim")

    dolu = _snap(intoleranslar=["laktoz"])
    assert _quality_profile_from_snapshot(dolu.state_payload())["intoleranslar"] == ["laktoz"]
    assert "intolerances" not in _snap().state_payload()
