"""Görev 44: Hüsna Gökçel toplu formu (2026-11-08) — her değişiklik için birim test."""
import copy
import json
import re
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _hibrit_kapali(monkeypatch):
    """Görev 74: bu dosya KAPALI (bugünkü) davranışı kilitler; hibrit açık davranışı tests/test_hibrit_74.py'dedir."""
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)


from src.medical_knowledge.medication_rules import (
    eczaci_onayi_bekliyor_mu, kapsam_onayli_mi, kural_taslak_mi, match_rules, taslak_ilac_mi,
)
from src.medical_knowledge.provenance import get_rule_provenance, load_evidence_registry, validate_rule_provenance
from tests.kaynak_pdf_yardimci import mevcut_kaynaklari_dogrula, tum_kaynaklar_yerelde
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KACIN, KISIT_YOK, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.quality.hastalik_kombinasyon import kombinasyon_notlari
from src.rules.registry import RuleRegistryError, load_medications_unified, parse_intolerance_options

KOK = Path(__file__).resolve().parents[1]
SHA = "7587E1F87A77D567FA90CE7C2F6DDEA9A09BF1BEE7C57E15FA44CE97419C3C13"


def _karar(profil: dict, besin: str):
    fc = resolve_food_constraints(profil)
    return besin_karari(fc, profil.get("ilaclar", []), profil.get("hastaliklar", []), besin)


# --- Kanıt kaydı ----------------------------------------------------------------------------------------
def test_kayit_dogrulamasi_temiz_ve_form_sha_kayitli():
    # Gitignore'daki resmi PDF'ler CI'da yok: var olanlar tam doğrulanır, yalnız eksik dosya bulgusu ayıklanır.
    assert mevcut_kaynaklari_dogrula() == []
    kayit = load_evidence_registry()["uzman_onaylari"]["husna_toplu_2026-11-08"]
    assert kayit["sha256"].upper() == SHA and kayit["madde_sayisi"] == 15


@pytest.mark.skipif(not tum_kaynaklar_yerelde(), reason="resmi kaynak PDF'leri yalnız yerelde (data/rag_candidates/ gitignore)")
def test_kayit_tum_kaynak_dosyalariyla_temiz():
    assert validate_rule_provenance(verify_files=True) == []


def test_yazili_mesajlar_ayri_kanit_turu():
    mesajlar = load_evidence_registry()["uzman_yazili_mesajlar"]["husna_whatsapp_2026-11-08"]
    assert mesajlar  # birebir kayıt; ham metin docs/klinik/gorev30_girdileri.md içinde de durur


# --- G1: eczacı bayrağı kapsamı açmaz -------------------------------------------------------------------
@pytest.mark.parametrize("ilac,kural", [
    ("losartan", "losartan-potassium-salt-substitute:v1"),
    ("ramipril", "ramipril-potassium-salt-substitute:v1"),
    ("lityum", "lithium-sodium-intake-consistency:v1"),
])
def test_g1_eczaci_bayrakli_kural_onayli_ama_kapsam_kapali(ilac, kural):
    assert not kural_taslak_mi(kural) and eczaci_onayi_bekliyor_mu(kural) and not kapsam_onayli_mi(kural)
    assert taslak_ilac_mi(ilac)
    assert _karar({"ilaclar": [ilac]}, "pirinç").karar == EMIN_DEGIL  # eşleşmeyen besin: Emin değilim (nötr)


def test_g1_bayrak_kalkarsa_kapsam_acilir(monkeypatch):
    from src.medical_knowledge import medication_rules

    gercek = get_rule_provenance
    monkeypatch.setattr(medication_rules, "get_rule_provenance",
                        lambda rid: {k: v for k, v in gercek(rid).items() if k != "eczaci_onayi_bekliyor"}
                        if rid == "losartan-potassium-salt-substitute:v1" else gercek(rid))
    assert kapsam_onayli_mi("losartan-potassium-salt-substitute:v1") and not taslak_ilac_mi("losartan")


def test_linezolid_eczaci_bayragi_tasimaz_ve_simvastatin_taslak():
    assert not eczaci_onayi_bekliyor_mu("linezolid-high-tyramine:v2")
    assert kural_taslak_mi("simvastatin-grapefruit-juice:v1")


# --- İlaç kuralları -------------------------------------------------------------------------------------
@pytest.mark.parametrize("besin", ["muz", "tuz ikamesi", "potasyum takviyesi"])
def test_spironolakton_kacin_yalniz_kapsam_icinde(besin):
    assert _karar({"ilaclar": ["spironolakton"]}, besin).karar == KACIN


def test_spironolakton_kapsam_disi_potasyumlu_besin_kacin_olmaz():
    assert _karar({"ilaclar": ["spironolakton"]}, "kuru kayısı").karar == EMIN_DEGIL


def test_spironolakton_kacin_boyrek_emin_degilimin_onune_gecer():
    profil = {"ilaclar": ["spironolakton"], "hastaliklar": ["kronik böbrek hastalığı"]}
    assert _karar(profil, "muz").karar == KACIN


@pytest.mark.parametrize("besin", ["kahve", "enerji içeceği", "siyah çay", "bitter çikolata"])
def test_lityum_kafein_dikkat(besin):
    assert _karar({"ilaclar": ["lityum"]}, besin).karar == DIKKAT
    assert "lithium-caffeine-intake:v1" in {m["rule_id"] for m in match_rules(["lithium"], besin)}


@pytest.mark.parametrize("besin", ["pamuk tohumu küspesi", "yüksek lifli besinler"])
def test_levotiroksin_lif_dikkat(besin):
    assert _karar({"ilaclar": ["levotiroksin"]}, besin).karar == DIKKAT


@pytest.mark.parametrize("besin", ["olgunlaştırılmış peynir", "fermente et", "kurutulmuş et", "lahana turşusu"])
def test_linezolid_yeni_terimler_sikilastirir(besin):
    assert _karar({"ilaclar": ["linezolid"]}, besin).karar in (DIKKAT, KACIN)


def test_linezolid_eski_terimler_silinmedi():
    ilac = next(m for m in load_medications_unified()["medications"] if m["id"] == "linezolid")
    terimler = {t.casefold() for i in ilac["interactions"] for t in i["ingredients"]}
    assert {"olgunlaştırılmış peynir", "fermente et"} <= terimler and {"bira", "eski peynir"} <= terimler


def test_ilac_kural_surumu_v9():
    assert load_medications_unified()["version"] == "medication_rules:v9"


# --- Böbrek ---------------------------------------------------------------------------------------------
def test_sucuk_kbh_fosfat_kuralinda():
    kart = _karar({"hastaliklar": ["kronik böbrek hastalığı"]}, "sucuk")
    # sosis ile aynı davranış: fosfat kuralı eşleşir; genel böbrek kartı (Emin değilim) en sıkı olarak kazanır, Kaçın değil.
    assert "disease-kidney-phosphate-additive:v1" in kart.kural_kimlikleri
    assert kart.karar == _karar({"hastaliklar": ["kronik böbrek hastalığı"]}, "sosis").karar != KACIN


def test_kbh_kurallari_diyetisyen_onayli():
    ham = json.loads((KOK / "src/rules/food_constraints.json").read_text("utf-8"))["profile_rules"]
    for kural in ham:
        if kural["rule_id"].startswith("disease-kidney-"):
            assert kural["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08")


def test_kbh_evre_bilgi_yapisi_ve_motor_okumaz():
    veri = json.loads((KOK / "src/rules/kbh_evre_bilgi.json").read_text("utf-8"))
    assert veri["motor_kullanimi"] is False and len(veri["evreler"]) == 9
    gizli = {(e["id"], a) for e in veri["evreler"] for a, h in e["alanlar"].items() if not h["gosterim"]}
    assert gizli == {("hemodiyaliz", "protein"), ("hemodiyaliz", "uzman_notu"),
                     ("periton_diyalizi", "protein"), ("bobrek_nakli", "sodyum")}
    assert all(h.get("gerekce") for e in veri["evreler"] for h in e["alanlar"].values() if not h["gosterim"])
    for yol in (KOK / "src").rglob("*.py"):
        assert "kbh_evre_bilgi" not in yol.read_text("utf-8"), yol


# --- Alerji ---------------------------------------------------------------------------------------------
def test_hindistan_cevizi_agac_yemisi_alerjisinde_dikkat():
    kart = _karar({"alerjiler": ["ağaç yemişi"]}, "hindistan cevizi")
    assert kart.karar == DIKKAT


def test_hindistan_cevizi_ceviz_alerjisinde_kacin_kalir():
    assert _karar({"alerjiler": ["ceviz"]}, "hindistan cevizi").karar == KACIN


def test_hindistan_cevizi_alerjisiz_kisit_yok():
    assert _karar({"alerjiler": []}, "hindistan cevizi").karar != KACIN


def test_agac_yemisi_diger_yemisler_kacin_kalir():
    assert _karar({"alerjiler": ["ağaç yemişi"]}, "ceviz").karar == KACIN


def test_antep_fistigi_alerjisinde_kaju_kacin_uyarili():
    kart = _karar({"alerjiler": ["antep fıstığı"]}, "kaju")
    assert kart.karar == KACIN
    assert "allergy-pistachio-cashew-cross-reaction:v1" in kart.kural_kimlikleri


def test_yalin_fistik_tur_sorusu_istenir_ve_belirtilmisse_istenmez():
    assert _karar({"alerjiler": ["fıstık"]}, "yer fıstığı").tur_sorulmali is True
    assert _karar({"alerjiler": ["yer fıstığı"]}, "yer fıstığı").tur_sorulmali is False
    assert _karar({"alerjiler": []}, "pirinç").tur_sorulmali is False


# --- Intolerans seviye şeması ----------------------------------------------------------------------------
def _secenek(**ek):
    taban = {"id": "x", "etiket": "X", "ingredient_groups": ["fructose"]}
    return {"schema_version": 1, "options": [{**taban, **ek}]}


def _gruplar():
    return {"fructose": {}}


def test_sema_varsayilan_eski_davranis():
    secenek = parse_intolerance_options(_secenek(), _gruplar())["x"]
    assert (secenek["seviye"], secenek["liste_disi"], secenek["tur_sorulmali"]) == ("dikkat", "kisit_yok", False)


@pytest.mark.parametrize("ek", [{"seviye": "kacin"}, {"liste_disi": "emin_degilim"}, {"tur_sorulmali": True}])
def test_sema_varsayilandan_farkli_davranis_onaylayan_ister(ek):
    with pytest.raises(RuleRegistryError):
        parse_intolerance_options(_secenek(**ek), _gruplar())
    parse_intolerance_options(_secenek(onaylayan="Test", **ek), _gruplar())


@pytest.mark.parametrize("ek", [{"seviye": "yasak"}, {"liste_disi": "belki"}, {"tur_sorulmali": "evet"}])
def test_sema_gecersiz_deger_reddedilir(ek):
    with pytest.raises(RuleRegistryError):
        parse_intolerance_options(_secenek(onaylayan="Test", **ek), _gruplar())


# --- Intolerans davranışı (G3) ---------------------------------------------------------------------------
def test_fruktoz_kalitsal_listedeki_kacin_listedisi_emin_degilim():
    profil = {"intoleranslar": ["fruktoz_kalitsal"]}
    assert _karar(profil, "bal").karar == KACIN
    assert _karar(profil, "sofra şekeri").karar == EMIN_DEGIL


def test_fruktoz_emilim_listedeki_dikkat_listedisi_kisit_yok():
    profil = {"intoleranslar": ["fruktoz_emilim"]}
    kart = _karar(profil, "bal")
    assert kart.karar == DIKKAT and "porsiyon" in " ".join(kart.gerekce)
    assert _karar(profil, "ekmek").karar == KISIT_YOK


def test_genel_fruktoz_en_siki_ve_tur_sorulur():
    profil = {"intoleranslar": ["fruktoz"]}
    assert _karar(profil, "bal").karar == KACIN and _karar(profil, "bal").tur_sorulmali is True
    assert _karar(profil, "ekmek").karar == EMIN_DEGIL


@pytest.mark.parametrize("intolerans,listede,disinda", [
    ("histamin", "fermente peynir", "ekmek"), ("fodmap", "sarımsak", "ekmek"), ("kafein", "kahve", "ekmek"),
])
def test_yeni_intoleranslar_dikkat_ve_liste_disi_kisit_yok(intolerans, listede, disinda):
    profil = {"intoleranslar": [intolerans]}
    assert _karar(profil, listede).karar in (DIKKAT, KACIN)
    assert _karar(profil, disinda).karar == KISIT_YOK  # kayıtlı beklenen gevşeme G3 (kurucu onaylı)


def test_eski_laktoz_intoleransi_degismedi():
    assert _karar({"intoleranslar": ["laktoz"]}, "süt").karar == DIKKAT


def test_intolerans_secenekleri_kapali_liste_ve_onayli():
    ham = json.loads((KOK / "src/rules/intolerance_options.json").read_text("utf-8"))["options"]
    ids = {o["id"] for o in ham}
    assert {"fruktoz_kalitsal", "fruktoz_emilim", "fruktoz", "histamin", "fodmap", "kafein"} <= ids
    for o in ham:
        if o["id"] in {"fruktoz_kalitsal", "fruktoz_emilim", "fruktoz", "histamin", "fodmap", "kafein"}:
            assert o["onaylayan"]


# --- Hastalık kombinasyonları ----------------------------------------------------------------------------
KOMBINASYONLAR = [
    (["kbh", "hipertansiyon"], 1), (["diyabet", "hipertansiyon"], 1), (["gut", "diyabet"], 1), (["çölyak", "diyabet"], 1),
    (["kbh", "diyabet"], 1), (["kbh", "kalp yetmezliği"], 1), (["gut", "kbh"], 1),
]


@pytest.mark.parametrize("hastaliklar,en_az", KOMBINASYONLAR)
def test_kombinasyon_notu_gelir_ve_sayisizdir(hastaliklar, en_az):
    notlar = kombinasyon_notlari(hastaliklar)
    assert len(notlar) >= en_az
    assert not any(re.search(r"\d", n) for n in notlar)


def test_tek_hastalik_kombinasyon_notu_yok():
    assert kombinasyon_notlari(["diyabet"]) == ()


def test_uclu_kombinasyonda_yonlendirme_once_motor_notlari_altta():
    ham = json.loads((KOK / "src/rules/hastalik_kombinasyonlari.json").read_text("utf-8"))["kombinasyonlar"]
    yonlendir = {k["metin"] for k in ham if k["tur"] == "yonlendir"}
    motor = {k["metin"] for k in ham if k["tur"] == "motor_notu"}
    notlar = kombinasyon_notlari(["kbh", "hipertansiyon", "diyabet"])
    turler = [("y" if n in yonlendir else "m") for n in notlar]
    assert "y" in turler and "m" in turler and turler == sorted(turler, key=lambda t: t != "y")
    assert set(notlar) <= yonlendir | motor


def test_kombinasyon_karar_seviyesini_degistirmez():
    profil = {"hastaliklar": ["kbh", "hipertansiyon", "diyabet"]}
    kart = _karar(profil, "elma")
    assert kart.kombinasyon_notlari
    assert _karar({"hastaliklar": ["kbh"]}, "elma").karar == kart.karar


def test_kombinasyon_tablosu_ic_kanit_tasir():
    ham = json.loads((KOK / "src/rules/hastalik_kombinasyonlari.json").read_text("utf-8"))["kombinasyonlar"]
    assert len(ham) == 8 and all(k.get("ic_kanit") for k in ham)


def test_tablo_bozuksa_fail_closed(monkeypatch, tmp_path):
    from src.quality import hastalik_kombinasyon as mod

    bozuk = tmp_path / "bozuk.json"
    bozuk.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(mod, "_YOL", bozuk)
    mod._tablo.cache_clear()
    try:
        with pytest.raises(mod.KombinasyonKaydiHatasi):
            mod.kombinasyon_notlari(["kbh", "diyabet"])
    finally:
        mod._tablo.cache_clear()


# --- Dipnot -----------------------------------------------------------------------------------------------
def test_levotiroksin_soya_lif_dipnotu_hasna_metni():
    kart = _karar({"ilaclar": ["levotiroksin"]}, "pirinç")
    assert any("Soya ve yüksek lif" in d and "4 saat" in d for d in kart.ilac_dipnotlari)


def test_kayit_defteri_kopyasi_bozulursa_dogrulama_yakalar(monkeypatch):
    from src.medical_knowledge import provenance

    kayit = copy.deepcopy(load_evidence_registry())
    kayit["rules"]["spironolactone-potassium-rich-foods:v1"]["onaylayan"] = "başka biri, form madde 2"
    monkeypatch.setattr(provenance, "load_evidence_registry", lambda: kayit)
    monkeypatch.setattr(provenance, "load_rule_provenance", lambda: {
        "rules": dict(kayit["rules"]), "last_source_check": kayit["last_source_check"],
        "clinical_review_required": True, "sources": kayit["sources"]})
    assert provenance.validate_rule_provenance()


@pytest.mark.parametrize("deger,beklenen", [(True, True), ("true", True), (1, True), (False, False), (None, False)])
def test_eczaci_bayragi_fail_closed_tip_toleransi(monkeypatch, deger, beklenen):
    from src.medical_knowledge import medication_rules

    monkeypatch.setattr(medication_rules, "get_rule_provenance", lambda _rid: {"onaylayan": "x", "eczaci_onayi_bekliyor": deger})
    assert eczaci_onayi_bekliyor_mu("herhangi") is beklenen


# --- İnceleme turu 1 düzeltmeleri (9 Kasım 2026) ---------------------------------------------------------
@pytest.mark.parametrize("besin", ["hindistan cevizli kurabiye", "hindistan cevizi sütü", "hindistan cevizi unu",
                                   "hindistan cevizi yağı", "hindistan cevizi"])
@pytest.mark.parametrize("alerji", ["ağaç yemişi", "kuruyemiş", "sert kabuklu yemiş"])
def test_hindistan_cevizi_bicimleri_agac_yemisinde_dikkat(alerji, besin):
    assert _karar({"alerjiler": [alerji]}, besin).karar == DIKKAT


@pytest.mark.parametrize("besin", ["hindistan cevizli kurabiye", "hindistan cevizi sütü", "hindistan cevizi yağı"])
def test_hindistan_cevizi_bicimleri_ceviz_alerjisinde_kacin(besin):
    assert _karar({"alerjiler": ["ceviz"]}, besin).karar == KACIN


def test_karisik_icerik_kacin_kalir():
    assert _karar({"alerjiler": ["ağaç yemişi"]}, "hindistan cevizli ve cevizli kek").karar == KACIN


def test_eczaci_notu_sayisiz_ve_seviyeyi_degistirmez():
    from src.messages import ECZACI_INCELEMESI_NOTU

    assert ECZACI_INCELEMESI_NOTU == "Bu ilaç-besin bilgisi diyetisyen onaylıdır; klinik eczacı incelemesi sürmektedir."
    assert not re.search(r"\d", ECZACI_INCELEMESI_NOTU)
    kart = _karar({"ilaclar": ["takrolimus"]}, "greyfurt")
    assert kart.karar == KACIN and ECZACI_INCELEMESI_NOTU in kart.gerekce
    kart = _karar({"ilaclar": ["spironolakton"]}, "muz")
    assert kart.karar == KACIN and ECZACI_INCELEMESI_NOTU in kart.gerekce


def test_eczaci_notu_kural_metninde_ve_taslakta_olmaz():
    from src.medical_knowledge.medication_rules import kural_metni
    from src.messages import ECZACI_INCELEMESI_NOTU

    kural = match_rules(["tacrolimus"], "greyfurt")[0]
    assert ECZACI_INCELEMESI_NOTU in kural_metni(kural)
    onayli = match_rules(["levothyroxine"], "süt")[0]  # zamanlama kuralı eczacı bayrağı taşımaz
    assert ECZACI_INCELEMESI_NOTU not in kural_metni(onayli)


def test_eczaci_bekleyen_ilacta_metin_uzman_onaysiz_demez():
    """Görev 44 (D2): kuralları diyetisyen onaylı, eczacı onayı bekleyen ilaçta kapsam dışı metni ECZACI_INCELEMESI_NOTU
    kullanır; "henüz uzman onaylı değil" denmez. Seviye değişmez (Emin değilim = unknown)."""
    from src.medical_knowledge.safety_checker import check_medication_food_safety
    from src.messages import ECZACI_INCELEMESI_NOTU

    sonuc = check_medication_food_safety(["ramipril"], "kuru kayısı")
    assert sonuc["severity"] == "unknown"
    assert ECZACI_INCELEMESI_NOTU in sonuc["explanation"]
    assert "henüz uzman onaylı değil" not in sonuc["explanation"]


# --- D1 (10 Kasım 2026, Samet Coşkun): bitişik yazım ve çekimli biçimler coconut grubuna VERİ terimi -------------
BITISIK = ["hindistancevizi", "hindistancevizli kurabiye", "hindistancevizi sütü", "hindistancevizi unu", "hindistancevizi yağı"]


@pytest.mark.parametrize("besin", BITISIK)
def test_hindistancevizi_bitisik_ceviz_alerjisinde_kacin(besin):
    assert _karar({"alerjiler": ["ceviz"]}, besin).karar == KACIN


@pytest.mark.parametrize("besin", BITISIK)
@pytest.mark.parametrize("alerji", ["ağaç yemişi", "kuruyemiş"])
def test_hindistancevizi_bitisik_agac_yemisinde_dikkat(alerji, besin):
    assert _karar({"alerjiler": [alerji]}, besin).karar == DIKKAT


@pytest.mark.parametrize("besin", [b for b in BITISIK if "sütü" not in b])
def test_hindistancevizi_bitisik_levotiroksinde_kisit_yok(besin):
    """Levotiroksin kuralı cevizle ilgili; bitişik yazımda kısıt yok (doğru). Boşluklu "hindistan cevizi"nin ceviz
    kuralını tetiklemesi kabul edilmiş fail-closed FP'dir (Görev 37-4), eşleştirici/ilaç kuralı değişmedi.
    "sütü" biçiminde Dikkat, ayrı süt kuralından gelir ve bu testin dışındadır."""
    # Görev 74: levotiroksin taslak sayılınca eşleşmeyen besin "Emin değilim" olur; kilit artık ceviz KURALININ tetiklenmemesidir.
    kart = _karar({"ilaclar": ["levotiroksin"]}, besin)
    assert kart.karar not in {KACIN, DIKKAT} and "levothyroxine-walnut-absorption:v1" not in kart.kural_kimlikleri
