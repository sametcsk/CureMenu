"""Görev 64 — sohbet güvenlik cevabında iç etiket ve tekrar; kombinasyon notunun sıklığı.

Kök neden (ADIM A, `.tmp/reports/g64_repro.txt`): alerji kuralının `SafetyFinding.explanation` alanı iç etiketi
("Alerji riski (Kesin İhlal): fıstık") taşır; `render_finding` onu aynen ekliyordu ve çağıranlar tekilleştirmiyordu
(yalın "fıstık" üç kuralı tetikler → üç satır). Çözüm: iç etiket kuralı `evidence.py`'de tek kaynak, kullanıcı satırı
yalnız `bulgu_satirlari` ile (anahtar: hedef, kısıt türü, kısıt, seviye; malzemeler birleşir, ad kaybı yok).
Kombinasyon notu her karta profil düzeyinde ekleniyordu; artık karttan türetilir: yönlendirme notu her zaman,
bilgi notu kart "Kısıt yok" değilse ve kural kimliklerinden biri kombinasyonun hastalığına bağlıysa YA DA herhangi
bir kimlik hastalık koduna çözülemiyorsa (fail-closed, kurucu şartı 13 Kas 2026).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.grocery.health import assess_item_health
from src.models import AileUyesi, Cinsiyet, KullaniciProfili, RecipeRecommendation
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality import hastalik_kombinasyon as hk
from src.quality.besin_karari import KISIT_YOK, besin_karari
from src.quality.evidence import coerce_finding, render_finding
from src.quality.food_constraints import resolve_food_constraints
from src.quality.rule_engine import RuleEngine
from src.routers import tools

IC_ETIKET = "Kesin İhlal"
P1 = dict(hastaliklar=["hipertansiyon", "tip 2 diyabet"], alerjiler=["fıstık"], ilaclar=["warfarin"])
P_DH = ["hipertansiyon", "tip 2 diyabet"]
P_KBH_DIYABET = ["kronik böbrek hastalığı", "diyabet"]
DH_NOTU = "Diyabet ile hipertansiyon birlikteyken"
KBH_DIYABET_NOTU = "Böbrek hastalığı ile diyabet birlikteyken"


def _profil(p: dict) -> dict:
    return {"alerjiler": p["alerjiler"], "hastaliklar": p["hastaliklar"], "intoleranslar": []}


def _snapshot(p: dict):
    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, **p)
    return resolve_profile_snapshot_from_profile("acct64", KullaniciProfili(ana_kullanici=uye), "kendim")


def _bulgular(p: dict, metin: str):
    return RuleEngine().check_rules(_profil(p), metin, [metin])["evidence_findings"]


def _bulgu(seviye, malzeme="süt", aciklama="Alerji riski (Kesin İhlal): süt"):
    return {"restriction_type": "allergy", "restriction_identifier": "süt", "matched_ingredient": malzeme,
            "evidence_level": seviye, "evidence_source": "explicit_input", "explanation": aciklama}


# --- İç etiket ve bulgu başına tek satır -------------------------------------------------------------------------

def test_render_finding_ic_etiketi_yazmaz():
    metin = render_finding(_bulgu("CONFIRMED"))
    assert IC_ETIKET not in metin and "süt içeriği ile kayıtlı süt kısıtı" in metin


def test_render_finding_hastalik_kurali_metnini_korur():
    bulgu = {**_bulgu("CONFIRMED", "baklava", "Diyabette eklenmiş şekerli tatlılar kesin yasak değildir."),
             "restriction_type": "disease", "restriction_identifier": "tip 2 diyabet"}
    assert "Diyabette eklenmiş şekerli tatlılar" in render_finding(bulgu)


def test_bulgu_satirlari_kisit_basina_tek_satir_malzeme_kaybi_yok():
    from src.quality.evidence import bulgu_satirlari

    kesin = [f for f in _bulgular(P1, "Fıstık ezmesi yiyebilir miyim") if f["evidence_level"] == "CONFIRMED"]
    assert len(kesin) == 3  # yalın "fıstık": üç kural (yer fıstığı, Antep fıstığı, çam fıstığı)
    satirlar = bulgu_satirlari(kesin)
    assert len(satirlar) == 1, satirlar
    assert IC_ETIKET not in satirlar[0]
    assert "yer fıstığı ezmesi" in satirlar[0] and "kayıtlı fıstık kısıtı" in satirlar[0]


def test_bulgu_satirlari_seviyeleri_ayni_satira_karistirmaz():
    from src.quality.evidence import bulgu_satirlari

    satirlar = bulgu_satirlari([_bulgu("CONFIRMED"), _bulgu("UNKNOWN", malzeme="", aciklama="")])
    assert len(satirlar) == 2 and any("eşleşme bulundu" in s for s in satirlar)


def test_bulgu_satirlari_ayni_kimlikte_agir_seviye_kazanir():
    from src.quality.evidence import bulgu_satirlari

    satirlar = bulgu_satirlari([_bulgu("UNKNOWN", aciklama=""), _bulgu("CONFIRMED")])
    assert len(satirlar) == 1 and "eşleşme bulundu" in satirlar[0]


def test_arac_422_metni_ic_etiketsiz_ve_tek_cumle():
    r = RuleEngine().check_rules(_profil(P1), "fıstık ezmesi", ["fıstık ezmesi"])
    detay = tools._safety_block_detail(r["found_risks"], r["evidence_findings"])
    assert IC_ETIKET not in detay
    assert detay.count("eşleşme bulundu") == 1, detay


def test_ham_etiket_ve_kullanici_metni_tek_neden():
    """Market nedeni artık kullanıcı metni; araç `reasons`'ına ham etiketle birlikte girer. Karşılaştırma kullanıcı metni
    uzayında: 422 yedek yolu ve menü kutusu aynı nedeni iki kez yazmaz."""
    detay = tools._safety_block_detail(["Alerji riski (Kesin İhlal): fıstık", "Kayıtlı alerjenle eşleşme bulundu: fıstık."])
    assert detay.count("eşleşme bulundu") == 1 and IC_ETIKET not in detay


def test_menu_kutusu_kartin_kapsadigi_alerji_nedenini_tekrar_yazmaz():
    menu = "MENÜ\nFıstıklı baklava\nMercimek çorbası\n"
    safety = tools._check_tool_output_safety(_snapshot(P1), menu)
    kutu = tools._prepend_menu_safety_alerts("(analiz)", safety).split("(analiz)")[0]
    assert IC_ETIKET not in kutu
    assert "Kayıtlı alerjenle eşleşme bulundu" not in kutu  # fıstıklı baklava kartı bu eşleşmeyi zaten yazıyor
    assert "fıstıklı baklava: Kaçın" in kutu


def test_market_nedeni_ic_etiketsiz_seviye_ayni():
    sonuc = assess_item_health("fıstık ezmesi", allergies=["fıstık"], diseases=P_DH, medications=["warfarin"])
    assert sonuc.status == "avoid"
    assert IC_ETIKET not in sonuc.reason and "fıstık" in sonuc.reason.casefold()


def test_butce_aciklamalari_ic_etiketsiz():
    from src.budget.baglam import denetim_sonucu

    karar = denetim_sonucu(_snapshot(P1), RecipeRecommendation(
        name="fıstık ezmesi", ingredients=["fıstık ezmesi"], preparation="Bütçe kalemi.", portion=""))
    assert karar["blocked"] and karar["aciklamalar"]
    assert not any(IC_ETIKET in a for a in karar["aciklamalar"])


def test_menu_gecmisi_cevabi_ic_etiketsiz_tek_satir():
    from src.routers import chat

    snap = _snapshot(P1)
    bulgular = [coerce_finding(f, target_profile_id=snap.target_key).model_dump()
                for f in _bulgular(P1, "fıstık ezmesi") if f["evidence_level"] == "CONFIRMED"]
    cevap = chat._menu_recall_answer({"metadata": json.dumps({"evidence_findings": bulgular})}, snap).answer
    assert IC_ETIKET not in cevap
    assert cevap.count("kayıtlı fıstık kısıtı") == 1, cevap


def test_kullanici_satiri_yalniz_bulgu_satirlari_ile_kurulur():
    """Statik: `render_finding` src/ altında yalnız evidence.py içinde çağrılır (router'lar, bütçe, menü kutusu
    `bulgu_satirlari` kullanır); yeni bir yüzey iç etiket kuralını atlayamaz."""
    ihlal = [str(p) for p in Path("src").rglob("*.py")
             if p.name != "evidence.py" and re.search(r"\brender_finding\s*\(", p.read_text(encoding="utf-8"))]
    assert ihlal == []


def test_onermiyorum_sablonu_tek_yerde():
    kaynaklar = [str(p) for p in Path("src").rglob("*.py")
                 if "mevcut haliyle önermiyorum" in p.read_text(encoding="utf-8")]
    assert kaynaklar == [str(Path("src/messages.py"))]


def test_iki_onermiyorum_ureticisi_ayni_sablonu_kullanir():
    from src.chat_response import _food_specific_block_answer
    from src.messages import guvenlik_ret_cevabi

    sonuc = {"governance_events": [{"event_type": "RuleTriggered", "status": "blocked",
                                    "metadata": {"risks": ["Alerji riski (Kesin İhlal): fıstık"] * 3}}]}
    metin = _food_specific_block_answer(sonuc)
    assert IC_ETIKET not in metin and metin.count("fıstık") == 1
    assert metin == guvenlik_ret_cevabi(["Kayıtlı alerjenle eşleşme bulundu: fıstık."])


# --- Kombinasyon notu karttan ---------------------------------------------------------------------------------

def _dh_var(notlar) -> bool:
    return any(n.startswith(DH_NOTU) for n in notlar)


def test_varsayilan_profil_duzeyi_davranis_korunur():
    assert _dh_var(hk.kombinasyon_notlari(P_DH))


@pytest.mark.parametrize("kimlikler,beklenen", [
    (("disease-hypertension-processed-pickle:v1",), True),   # HT kuralı → bağlı
    (("disease-diabetes-sugary-dessert:v1",), True),          # diyabet kuralı → bağlı
    (("allergy-peanut:v1", "allergy-pistachio:v1"), False),   # yalnız alerji kuralları, hepsi çözüldü
    (("bilinmeyen:kural",), True),                             # çözülemeyen kimlik → fail-closed göster
    (("allergy:icerik_bilinmiyor",), True),                    # sentetik kimlik, hastalığa çözülemez → göster
    (("allergy-peanut:v1", "bilinmeyen:kural"), True),        # biri çözülemiyorsa göster
])
def test_bilgi_notu_karttan(kimlikler, beklenen):
    assert _dh_var(hk.kombinasyon_notlari(P_DH, kural_kimlikleri=kimlikler, kisit_yok=False)) is beklenen


def test_ilac_kurali_hastaliga_cozulemez_not_gosterilir():
    """Kurucu kararı ORTA-2 (a), 13 Kas 2026: ilaç kuralı hastalık koduna çözülemez sayılır → Dikkat/Kaçın/Emin değilim
    ilaç kartında bilgi notu GÖSTERİLİR (fail-closed)."""
    from src.medical_knowledge.medication_rules import load_high_risk_medication_rules

    for kural in load_high_risk_medication_rules()["rules"]:
        assert _dh_var(hk.kombinasyon_notlari(P_DH, kural_kimlikleri=(kural.rule_id,), kisit_yok=False)), kural.rule_id


def test_ilac_karti_uctan_uca_not_var():
    profil = {"alerjiler": [], "hastaliklar": P_DH, "intoleranslar": []}
    kart = besin_karari(resolve_food_constraints(profil), ["warfarin"], P_DH, "ıspanak")
    assert kart.karar != KISIT_YOK and _dh_var(kart.kombinasyon_notlari), (kart.karar, kart.kural_kimlikleri)


def test_kisit_yok_kartinda_bilgi_notu_yok():
    assert not _dh_var(hk.kombinasyon_notlari(
        P_DH, kural_kimlikleri=("disease-hypertension-processed-pickle:v1",), kisit_yok=True))


def test_yonlendirme_notu_her_zaman():
    notlar = hk.kombinasyon_notlari(P_KBH_DIYABET, kural_kimlikleri=("rules:no_match",), kisit_yok=True)
    assert any(n.startswith(KBH_DIYABET_NOTU) for n in notlar)


def test_hastalik_kurali_koda_cozulemezse_not_gosterilir(monkeypatch):
    """Kurucu şartı: hastalık kuralının alias'ları koda çözülemiyorsa (eşleme boş) Dikkat kartında not VAR."""
    gercek = hk.hastalik_kodlari
    monkeypatch.setattr(hk, "hastalik_kodlari", lambda x: gercek(x) if list(x) == P_DH else [])
    hk._kural_kodlari.cache_clear()
    try:
        assert _dh_var(hk.kombinasyon_notlari(
            P_DH, kural_kimlikleri=("disease-hypertension-processed-pickle:v1",), kisit_yok=False))
    finally:
        monkeypatch.undo()
        hk._kural_kodlari.cache_clear()


@pytest.mark.parametrize("besin,beklenen", [
    ("elma", False),          # Kısıt yok
    ("turşu", True),          # HT Dikkat
    ("fıstık ezmesi", False),  # yalnız alerji Kaçın
    ("su", True),             # alerjili profilde içerik bilinmiyor (sentetik kimlik) → fail-closed
])
def test_kart_kombinasyon_notu_uctan_uca(besin, beklenen):
    kart = besin_karari(resolve_food_constraints(_profil(P1)), P1["ilaclar"], P1["hastaliklar"], besin)
    assert _dh_var(kart.kombinasyon_notlari) is beklenen, (kart.karar, kart.kural_kimlikleri)


def test_alerji_kacini_hastalik_kuralini_gizlese_de_not_kalir():
    """İnceleme ORTA-1: kart Kaçın (yumurta alerjisi) iken kartın `kural_kimlikleri` yalnız kesin kuralları taşır; aynı
    besinin tetiklediği HT kuralı (sucuk) görünmez. Alerji eklemek notu kaldırmamalı (gevşeme deseni)."""
    profil = {"alerjiler": ["yumurta"], "hastaliklar": P_DH, "intoleranslar": []}
    kart = besin_karari(resolve_food_constraints(profil), [], P_DH, "sucuklu yumurta")
    assert kart.karar == "Kaçın"
    assert _dh_var(kart.kombinasyon_notlari), kart.kural_kimlikleri


def test_alerji_kacini_terimsiz_bobrek_kuralini_gizlese_de_not_kalir():
    """Odaklı inceleme ORTA-A: `disease-kidney-review:v1` terimsiz (profil geneli) kanıttır; kart alerji yüzünden Kaçın
    olunca KBH dalı çalışmaz. Not yine de kalmalı (KBH+HT motor notu)."""
    hastaliklar = ["kronik böbrek hastalığı", "hipertansiyon"]
    for alerji, besin in (([], "karides"), (["kabuklu deniz ürünleri"], "karides"), (["yumurta"], "yumurta")):
        profil = {"alerjiler": alerji, "hastaliklar": hastaliklar, "intoleranslar": []}
        kart = besin_karari(resolve_food_constraints(profil), [], hastaliklar, besin)
        assert any(n.startswith("Böbrek hastalığı ile hipertansiyon") for n in kart.kombinasyon_notlari), (alerji, kart.karar)


def test_kimliksiz_kart_fail_closed():
    """Odaklı inceleme DÜŞÜK-1: "Kısıt yok" olmayan kart kimliksizse not düşmez."""
    assert _dh_var(hk.kombinasyon_notlari(P_DH, kural_kimlikleri=(), kisit_yok=False))


def test_bos_terimli_etiket_bozuk_cumle_uretmez():
    from src.presentation import format_rule_risks_for_user

    assert format_rule_risks_for_user(["Alerji riski (Kesin İhlal):"]) == ["Kayıtlı alerjenle eşleşme bulundu."]


def test_ic_etiketten_sonra_gelen_ek_aciklama_kaybolmaz():
    """İnceleme DÜŞÜK-1: yalnız etiketin kendisi düşer; aynı açıklamadaki ek metin kalır."""
    metin = render_finding(_bulgu("CONFIRMED", aciklama="Alerji riski (Kesin İhlal): süt\nEk açıklama."))
    assert IC_ETIKET not in metin and "Ek açıklama." in metin


def test_market_bos_neden_yerine_sabit_metin(monkeypatch):
    """İnceleme DÜŞÜK-3: ilk risk boşsa ilk dolu risk; hiç yoksa sabit metin — "avoid" gerekçesiz dönmez."""
    import src.grocery.health as gh

    gercek = gh.RuleEngine.check_rules

    def bos_riskli(self, *a, **k):
        sonuc = gercek(self, *a, **k)
        return {**sonuc, "found_risks": ["  ", *sonuc["found_risks"]]} if sonuc["found_risks"] else sonuc

    monkeypatch.setattr(gh.RuleEngine, "check_rules", bos_riskli)
    sonuc = gh.assess_item_health("fıstık ezmesi", allergies=["fıstık"], diseases=[], medications=[])
    assert sonuc.status == "avoid" and sonuc.reason.strip() and IC_ETIKET not in sonuc.reason


def test_diyabet_emin_degilim_kartinda_not_var():
    profil = {"alerjiler": [], "hastaliklar": P_DH, "intoleranslar": []}
    kart = besin_karari(resolve_food_constraints(profil), [], P_DH, "baklava")
    assert kart.karar != KISIT_YOK and "disease-diabetes-sugary-dessert:v1" in kart.kural_kimlikleri
    assert _dh_var(kart.kombinasyon_notlari)


def test_cevapta_not_bir_kez():
    from src.messages import karar_kisa_cevabi

    fc = resolve_food_constraints(_profil(P1))
    kartlar = [besin_karari(fc, [], P1["hastaliklar"], b).sozluk() for b in ("elma", "turşu", "sucuk")]
    assert karar_kisa_cevabi(kartlar).count(DH_NOTU) == 1


# --- Seviye kilidi --------------------------------------------------------------------------------------------

# Değişiklikten ÖNCE main @ dd49c01 kodundan üretildi (`seviye_ref64.py`, .tmp/reports/g64_seviye_ref.json).
# (araç blocked, found_risks sayısı, kart kararı, market durumu, risk skoru, CONFIRMED sayısı, UNKNOWN sayısı)
_KY, _EM, _KC, _DK = "Kayıtlı kısıt bulunmadı", "Emin değilim", "Kaçın", "Dikkat"
# Görev 83 (kurucu onaylı, bilinçli sıkılaşma): p2 = KBH + diyabet; evre bilinmeden araç çıkışı engellenir (blocked False → True).
_P2_EM = (True, 0, _EM, "caution", 0.4)
SEVIYE_REFERANSI = {
    "p1": {"elma": (False, 0, _KY, "safe", 0.0, 0, 5), "fıstık ezmesi": (True, 1, _KC, "avoid", 1.0, 3, 2),
           "fıstıklı baklava": (True, 1, _KC, "avoid", 1.0, 4, 1), "greyfurt": (False, 0, _EM, "unknown", 0.0, 0, 5),
           "peynir": (False, 0, _KY, "safe", 0.0, 0, 5), "sakatat": (False, 0, _KY, "safe", 0.0, 0, 5),
           "su": (False, 0, _EM, "unknown", 0.0, 0, 5), "sucuk": (False, 0, _DK, "caution", 0.4, 1, 4),
           "turşu": (False, 0, _DK, "caution", 0.4, 1, 4), "yumurtalı börek": (False, 0, _EM, "unknown", 0.0, 0, 5),
           "ıspanak": (False, 0, _DK, "caution", 0.0, 0, 5)},
    "p2": {**{b: (*_P2_EM, 0, 4) for b in ("elma", "fıstık ezmesi", "greyfurt", "peynir", "sakatat", "su", "turşu",
                                            "yumurtalı börek", "ıspanak")},
           "fıstıklı baklava": (*_P2_EM, 1, 3), "sucuk": (*_P2_EM, 1, 3)},
    "p3": {"elma": (False, 0, _KY, "safe", 0.0, 0, 3), "fıstık ezmesi": (False, 0, _KY, "safe", 0.0, 0, 3),
           "fıstıklı baklava": (True, 1, _KC, "avoid", 1.0, 1, 2), "greyfurt": (False, 0, _EM, "unknown", 0.0, 0, 3),
           "peynir": (True, 1, _KC, "avoid", 1.0, 1, 2), "sakatat": (True, 1, _KC, "avoid", 1.0, 1, 2),
           "su": (False, 0, _EM, "unknown", 0.0, 0, 3), "sucuk": (True, 0, _EM, "unknown", 0.0, 0, 3),
           "turşu": (False, 0, _EM, "unknown", 0.0, 0, 3), "yumurtalı börek": (True, 1, _KC, "avoid", 1.0, 1, 2),
           "ıspanak": (False, 0, _KY, "safe", 0.0, 0, 3)},
}
PROFILLER = {"p1": P1, "p2": dict(hastaliklar=P_KBH_DIYABET, alerjiler=[], ilaclar=[]),
             "p3": dict(hastaliklar=["gut"], alerjiler=["süt", "yumurta"], ilaclar=[])}


@pytest.mark.parametrize("pk,besin", [(pk, b) for pk, d in SEVIYE_REFERANSI.items() for b in d])
def test_seviye_kilidi_birebir_ayni(pk, besin):
    p = PROFILLER[pk]
    r = RuleEngine().check_rules(_profil(p), besin, [besin])
    s = tools._check_tool_output_safety(_snapshot(p), RecipeRecommendation(
        name=besin, ingredients=[besin], preparation="Seviye kilidi.", portion=""))
    seviyeler = [f["evidence_level"] for f in r["evidence_findings"]]
    simdi = (bool(s["blocked"]), len(r["found_risks"]),
             besin_karari(resolve_food_constraints(_profil(p)), p["ilaclar"], p["hastaliklar"], besin).karar,
             assess_item_health(besin, allergies=p["alerjiler"], diseases=p["hastaliklar"], medications=p["ilaclar"]).status,
             r["medical_risk_score"], seviyeler.count("CONFIRMED"), seviyeler.count("UNKNOWN"))
    assert simdi == SEVIYE_REFERANSI[pk][besin]
