"""Görev 41: Hüsna Gökçel (diyetisyen) 2026-10-30 formundan işlenen kurallar (M3, M4, M5).

Her kural `onaylayan` taşır; Samet'in terim eşleştirmesi (sosis, jambon, pastırma) ayrı etiketlidir.
"""
import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _hibrit_kapali(monkeypatch):
    """Görev 74: bu dosya KAPALI (bugünkü) davranışı kilitler; hibrit açık davranışı tests/test_hibrit_74.py'dedir."""
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)


from src.quality.besin_karari import DIKKAT, KACIN, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.rules.registry import load_food_constraint_registry

HUSNA = "Hüsna Gökçel (diyetisyen), 2026-10-30, form madde "
YOL = Path(__file__).resolve().parents[1] / "src" / "rules" / "food_constraints.json"


def _ham_kural(rule_id: str) -> dict:
    ham = json.loads(YOL.read_text(encoding="utf-8"))
    return next(r for r in ham["profile_rules"] if r["rule_id"] == rule_id)


def _karar(profil: dict, besin: str):
    return besin_karari(resolve_food_constraints(profil), profil.get("ilaclar", []), profil.get("hastaliklar", []), besin)


@pytest.mark.parametrize("rule_id,madde", [
    ("disease-hypertension-processed-pickle:v1", "3"),
    ("disease-gout-offal:v1", "4"),
    ("allergy-nut-cross-contact:v1", "5"),
])
def test_kural_onaylayan_taşır(rule_id, madde):
    kural = _ham_kural(rule_id)
    assert kural["onaylayan"] == HUSNA + madde and kural["onay_kaynagi"] == "husna_2026-10-30"
    assert kural["durum"] == "diyetisyen_onayli" and kural["onay_notu"]


# --- M3: hipertansiyon + işlenmiş et / turşu = Dikkat ------------------------------------------------
@pytest.mark.parametrize("besin", ["sucuk", "salam", "turşu", "işlenmiş et", "sosis", "jambon", "pastırma", "sucuklu yumurta"])
def test_hipertansiyon_islenmis_et_tursu_dikkat(besin):
    assert _karar({"hastaliklar": ["hipertansiyon"]}, besin).karar == DIKKAT


def test_hipertansiyon_siradan_besin_dikkat_degil():
    assert _karar({"hastaliklar": ["hipertansiyon"]}, "zeytinyağlı taze fasulye").karar != DIKKAT


def test_hipertansiyon_olmadan_sucuk_dikkat_degil():
    assert _karar({"hastaliklar": []}, "sucuk").karar != DIKKAT


def test_m3_terim_provenansi_husna_ve_kurucu_ayri():
    onaylar = load_food_constraint_registry()  # doğrulayıcı alan taşımaz; ham JSON okunur
    assert onaylar["ingredient_groups"]["hypertension_processed_pickle"]["aliases"]
    terimler = json.loads(YOL.read_text(encoding="utf-8"))["ingredient_groups"]["hypertension_processed_pickle"]["terim_onaylari"]
    for t in ("işlenmiş et", "sucuk", "salam", "turşu"):
        assert terimler[t] == HUSNA + "3"
    for t in ("sosis", "jambon", "pastırma"):
        assert terimler[t].startswith("Samet (kurucu)") and "terim eşleştirmesi" in terimler[t]


# --- M4: gut + sakatat = Kaçın -----------------------------------------------------------------------
@pytest.mark.parametrize("besin", ["ciğer", "dana ciğeri", "kuzu böbrek", "işkembe"])
def test_gut_sakatat_kacin(besin):
    assert _karar({"hastaliklar": ["gut"]}, besin).karar == KACIN


def test_gut_olmadan_sakatat_kacin_degil():
    assert _karar({"hastaliklar": []}, "ciğer").karar != KACIN


# --- M5: kuruyemiş alerjisinde diğer kuruyemişler = Dikkat; alerjenin kendisi Kaçın ---------------------
def test_findik_alerjisi_antep_fistigi_dikkat_findik_kacin():
    profil = {"alerjiler": ["fındık alerjisi"]}
    assert _karar(profil, "antep fıstığı").karar == DIKKAT
    assert _karar(profil, "fındık").karar == KACIN


def test_alerjenin_kendisi_dikkat_listesinde_degil():
    fc = resolve_food_constraints({"alerjiler": ["fındık alerjisi"]})
    kesin = {t.casefold() for t in fc.hard_avoid_ingredients}
    assert not kesin & {t.casefold() for t in fc.caution_ingredients}


def test_kuruyemis_alerjisi_yokken_antep_fistigi_dikkat_degil():
    assert _karar({"alerjiler": []}, "antep fıstığı").karar != DIKKAT


# --- M10: ilaç dipnotları (Hüsna form madde 10), metin AYNEN -----------------------------------------
LEVOTIROKSIN = ("Sabah aç karnına, kahvaltı ve kahve tüketiminden 30–60 dakika önce alınmalıdır. "
                "Demir ve kalsiyum takviyeleriyle en az 4 saat ara bırakılmalıdır.")
METFORMIN = "Genellikle yemekle birlikte veya yemekten hemen sonra alınması önerilir."
WARFARIN = ("K vitamini içeren besinlerin tüketimi mümkün olduğunca tutarlı olmalı, "
            "beslenmede ani değişikliklerden kaçınılmalıdır.")
STATIN = ("Greyfurt etkileşimi statinin türüne göre değerlendirilmelidir; "
          "özellikle simvastatinle birlikte greyfurttan kaçınılmalıdır.")
DEMIR = "Aç karnına alınmalı,çay,kahve ve kalsiyum kaynakları ile arasına en az 2 saat konulmalıdır."


@pytest.mark.parametrize("ilac,metin", [
    ("levotiroksin", LEVOTIROKSIN), ("metformin", METFORMIN), ("varfarin", WARFARIN),
    ("atorvastatin", STATIN), ("demir", DEMIR),
])
def test_ilac_dipnotu_husna_metni_aynen(ilac, metin):
    kart = _karar({"ilaclar": [ilac]}, "pirinç")
    if ilac == "levotiroksin":  # Görev 44: ikinci dipnot (soya/lif) eklendi; ilki aynen ve önce gelir
        assert kart.ilac_dipnotlari[0] == metin and len(kart.ilac_dipnotlari) == 2
        return
    assert kart.ilac_dipnotlari == (metin,)
    assert kart.sozluk()["ilac_dipnotlari"] == [metin]


def test_dipnot_karari_degistirmez_ve_ilacsiz_bos():
    assert _karar({"ilaclar": []}, "pirinç").ilac_dipnotlari == ()
    assert _karar({"ilaclar": ["metformin"]}, "pirinç").karar == _karar({"ilaclar": []}, "pirinç").karar


def test_dipnot_dosyasi_provenansli_ve_kaynak_xlsx_ile_ayni():
    veri = json.loads((YOL.parents[2] / "data" / "ilac_dipnotlari.json").read_text(encoding="utf-8"))
    assert veri["onaylayan"] == HUSNA + "10" and veri["kaynak"] == "husna_2026-10-30"
    # Görev 44: levotiroksin soya/lif dipnotu (2026-11-08) ayrı kayıt olarak eklendi; 2026-10-30 metinleri aynen.
    eski = [d for d in veri["dipnotlar"] if d.get("kaynak") is None]
    assert {d["metin"] for d in eski} == {LEVOTIROKSIN, METFORMIN, WARFARIN, STATIN, DEMIR}
    yeni = [d for d in veri["dipnotlar"] if d.get("kaynak") == "husna_toplu_2026-11-08"]
    assert [d["id"] for d in yeni] == ["levotiroksin_soya_lif"]


# --- M6: diyabet + eklenmiş şekerli tatlı = Emin değilim (yeni "unknown" çıktısı) -----------------------
from src.quality.besin_karari import EMIN_DEGIL  # noqa: E402

M6_KURUCU = ("kazandibi", "muhallebi", "revani", "şekerpare", "tulumba", "lokma", "helva", "baklava", "künefe")


def test_m6_kural_ve_terim_provenansi():
    kural = _ham_kural("disease-diabetes-sugary-dessert:v1")
    assert kural["onaylayan"] == HUSNA + "6" and kural["outcome"] == "unknown"
    grup = json.loads(YOL.read_text(encoding="utf-8"))["ingredient_groups"]["diabetes_sugary_dessert"]
    assert grup["aliases"] == ["sütlaç", *M6_KURUCU]  # liste dışı ekleme YOK
    assert grup["terim_onaylari"]["sütlaç"] == HUSNA + "6"
    for t in M6_KURUCU:
        assert grup["terim_onaylari"][t].startswith("Samet (kurucu)") and "terim eşleştirmesi" in grup["terim_onaylari"][t]


@pytest.mark.parametrize("besin", ["sütlaç", *M6_KURUCU])
def test_diyabet_sekerli_tatli_emin_degilim(besin):
    kart = _karar({"hastaliklar": ["tip 2 diyabet"]}, besin)
    assert kart.karar == EMIN_DEGIL and "disease-diabetes-sugary-dessert:v1" in kart.kural_kimlikleri
    assert any("porsiyona" in g for g in kart.gerekce)


def test_diyabet_olmadan_sutlac_emin_degilim_degil():
    assert _karar({"hastaliklar": []}, "sütlaç").karar != EMIN_DEGIL


def test_diyabet_siradan_besin_emin_degilim_degil():
    assert _karar({"hastaliklar": ["tip 2 diyabet"]}, "zeytinyağlı taze fasulye").karar != EMIN_DEGIL


def test_belirsiz_terimler_caution_listesinde_de_uretici_tuketiciler_degismez():
    fc = resolve_food_constraints({"hastaliklar": ["diyabet"]})
    assert "sütlaç" in fc.belirsiz_ingredients and "sütlaç" in fc.caution_ingredients
    assert not resolve_food_constraints({"hastaliklar": []}).belirsiz_ingredients


def test_kacin_emin_degilimden_once_gelir():
    # Süt alerjisi + diyabet + sütlaç: alerji (Kaçın) kazanır; belirsiz liste Kaçın terimini içermez.
    profil = {"hastaliklar": ["diyabet"], "alerjiler": ["süt alerjisi"]}
    assert _karar(profil, "sütlaç").karar == KACIN


def test_hastalik_etiketi_belirsiz_listeye_sizmaz():
    fc = resolve_food_constraints({"hastaliklar": ["diyabet"]})
    assert "diyabet" not in {t.casefold() for t in fc.belirsiz_ingredients}


# --- Bağımsız inceleme bulguları (düşük): terim onayı yükleyicide zorunlu, madde no kesin eşleşir ----------
def test_terim_onayi_olmayan_terim_yuklemeyi_durdurur(monkeypatch, tmp_path):
    from src.rules import registry as reg
    from src.rules.registry import RuleRegistryError

    ham = json.loads(YOL.read_text(encoding="utf-8"))
    ham["ingredient_groups"]["diabetes_sugary_dessert"]["aliases"].append("çiğ köfte")  # onaysız ek
    yol = tmp_path / "food_constraints.json"
    yol.write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(reg, "FOOD_CONSTRAINT_RULE_PATH", yol)
    reg.load_food_constraint_registry.cache_clear()
    try:
        with pytest.raises(RuleRegistryError, match="terim_onaylari"):
            reg.load_food_constraint_registry()
    finally:
        monkeypatch.undo()
        reg.load_food_constraint_registry.cache_clear()


def test_form_madde_1_madde_12_metnine_uymaz(monkeypatch):
    import copy
    from src.medical_knowledge import provenance

    kayit = copy.deepcopy(provenance.load_evidence_registry())
    kural = kayit["rules"]["warfarin-fish-oil:v1"]
    kural["uzman_formu"]["madde"] = 1  # onaylayan "form madde 12" diyor
    monkeypatch.setattr(provenance, "load_evidence_registry", lambda: kayit)
    monkeypatch.setattr(provenance, "load_rule_provenance", lambda: {
        "rules": dict(kayit["rules"]), "last_source_check": kayit["last_source_check"],
        "clinical_review_required": True, "sources": kayit["sources"]})
    assert any("must name 'form madde 1'" in s for s in provenance.validate_rule_provenance())


def test_kural_onaylayan_ile_form_blogu_tutarsizsa_reddedilir(monkeypatch):
    import copy
    from src.medical_knowledge import provenance

    kayit = copy.deepcopy(provenance.load_evidence_registry())
    kayit["rules"]["warfarin-fish-oil:v1"]["onaylayan"] = "başka biri, form madde 12"
    monkeypatch.setattr(provenance, "load_evidence_registry", lambda: kayit)
    monkeypatch.setattr(provenance, "load_rule_provenance", lambda: {
        "rules": dict(kayit["rules"]), "last_source_check": kayit["last_source_check"],
        "clinical_review_required": True, "sources": kayit["sources"]})
    assert any("differs from rule" in s for s in provenance.validate_rule_provenance())


# --- M2 (karar b, 30 Eki 2026): ilaç kuralı YAZILMADI; gevşeme kilidi -----------------------------------
from src.medical_knowledge.provenance import get_rule_provenance, load_evidence_registry  # noqa: E402


@pytest.mark.parametrize("ilac,besin,beklenen", [
    ("ramipril", "muz", EMIN_DEGIL),              # gevşeme tablosu satır 1 (önce Emin değilim, bir ara Dikkat'e inmişti)
    ("ramipril", "kuru kayısı", EMIN_DEGIL),      # satır 2
    ("spironolakton", "kuru kayısı", EMIN_DEGIL),  # satır 3
    ("spironolakton", "muz", KACIN),              # Görev 44: Hüsna form madde 2 (2026-11-08) Dikkat→Kaçın, kapsam yalnız muz/tuz ikamesi/K takviyesi
    ("ramipril", "pirinç", EMIN_DEGIL),
    ("spironolakton", "pirinç", EMIN_DEGIL),
])
def test_m2_gevseme_kilidi_boyreksiz_kullanici(ilac, besin, beklenen):
    assert _karar({"ilaclar": [ilac]}, besin).karar == beklenen


@pytest.mark.parametrize("ilac,besin,beklenen", [
    ("ramipril", "muz", EMIN_DEGIL), ("ramipril", "kuru kayısı", EMIN_DEGIL), ("ramipril", "pirinç", EMIN_DEGIL),
    ("spironolakton", "kuru kayısı", EMIN_DEGIL), ("spironolakton", "pirinç", EMIN_DEGIL),
    ("spironolakton", "muz", KACIN),  # Görev 44: eşleşen Kaçın kuralı böbrek "Emin değilim"in önüne geçer (kurucu kararı, Hüsna'ya soruldu)
])
def test_m2_boyrek_profilinde_emin_degilim_kalir(ilac, besin, beklenen):
    profil = {"ilaclar": [ilac], "hastaliklar": ["kronik böbrek hastalığı"]}
    assert _karar(profil, besin).karar == beklenen


def test_m2_ilac_kurallari_g44te_onaylandi_eczaci_bayragi_acik():
    for kural in ("ramipril-potassium-salt-substitute:v1", "spironolactone-potassium-rich-foods:v1"):
        kayit = get_rule_provenance(kural)
        assert kayit["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08, form madde")
        assert kayit["eczaci_onayi_bekliyor"] is True
    for yazilmayan in ("ramipril-potassium-rich-foods:v1", "spironolactone-potassium-rich-foods-husna:v1"):
        assert get_rule_provenance(yazilmayan) is None
    bekleyen = load_evidence_registry()["uzman_cevaplari_bekleyen"]["husna_2026-10-30_madde_2"]
    assert bekleyen["cevap"] == "dikkat" and bekleyen["durum"] == "kapandi_g44"
    assert "yalnız böbrek hastalığı" in bekleyen["kapsam"] and "6-Açık sorular" in bekleyen["kapsam"]
