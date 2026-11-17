"""Görev 26-3b: ilaç-besin eşleşmesi Türkçe çekim eklerini tanır (kök + ek zinciri + ünsüz yumuşaması).

Teşhis (düzeltmeden önce, onaylı kurallı ilaçlar): 51 çekimli yazımın 33'ü "safe / Kayıtlı kısıt bulunmadı" dönüyordu
(.tmp/reports/g26_3b_teshis_once.md). Bu dosya açığın geri gelmesini yapısal olarak engeller.
"""
import pytest


@pytest.fixture(autouse=True)
def _hibrit_kapali(monkeypatch):
    """Görev 74: bu dosya KAPALI (bugünkü) davranışı kilitler; hibrit açık davranışı tests/test_hibrit_74.py'dedir."""
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)

from test_menu_guvenli_liste import _snapshot, _tara

from src.medical_knowledge.medication_rules import load_high_risk_medication_rules, match_rules
from src.medical_knowledge.normalizer import normalize_text
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.besin_karari import KACIN, besin_karari
from src.quality.food_constraints import resolve_food_constraints

AVOID_GREYFURT = ["kolşisin", "simvastatin", "takrolimus", "siklosporin"]


@pytest.mark.parametrize(
    "ilac,yazim,seviye",
    [
        ("atorvastatin", "greyfurtu", "caution"), ("atorvastatin", "greyfurttan", "caution"), ("atorvastatin", "greyfurta", "caution"),
        ("atorvastatin", "greyfurt suyunu", "caution"), ("atorvastatin", "greyfurtlarından", "caution"),
        ("varfarin", "ıspanağı", "caution"), ("varfarin", "ıspanaktan", "caution"), ("varfarin", "brokoliyi", "caution"),
        ("varfarin", "lahanayı", "caution"), ("varfarin", "maydanozu", "caution"),
        ("metformin", "şarabı", "caution"), ("metformin", "rakıyı", "caution"), ("metformin", "birayı", "caution"),
        ("metformin", "alkolü", "caution"), ("levotiroksin", "sütü", "caution"), ("levotiroksin", "yoğurdu", "caution"),
        ("levotiroksin", "peyniri", "caution"), ("levotiroksin", "sütlaç", "caution"), ("levotiroksin", "süttozu", "caution"),
        ("siprofloksasin", "sütlaçlarından", "caution"), ("siprofloksasin", "ayranı", "caution"),
        ("linezolid", "sucuğu", "avoid"), ("linezolid", "birayı", "avoid"), ("linezolid", "şarabı", "avoid"),
        ("linezolid", "soya sosunu", "avoid"), ("losartan", "tuz ikamesini", "caution"),
        ("takrolimus", "greyfurtu", "avoid"), ("kolşisin", "greyfurt suyunu", "avoid"),
    ],
)
def test_cekimli_yazim_kuralin_seviyesini_dondurur(ilac, yazim, seviye):
    sonuc = check_medication_food_safety([ilac], yazim)
    assert sonuc["severity"] == seviye, (ilac, yazim, sonuc["severity"])
    assert "Kayıtlı kısıt" not in sonuc["explanation"]


@pytest.mark.parametrize("ilac,yazim", [("metformin", "birazdan"), ("metformin", "biraz"), ("metformin", "bırakmayın"),
                                        ("varfarin", "salamura"), ("levotiroksin", "sütun"), ("atorvastatin", "greyfurt benzeri")])
def test_yanlis_pozitif_koku_benzeyen_baska_kelime_eslesmez(ilac, yazim):
    """Kök + ek zinciri: ek olmayan kalıntı ('biraz'+'dan', 'salam'+'ura') kuralı tetiklemez."""
    if yazim == "greyfurt benzeri":  # kelime sınırı: greyfurt ayrı kelime olarak vardır, bu bir yanlış-pozitif DEĞİL
        assert match_rules(["atorvastatin"], yazim)
        return
    assert not match_rules([ilac if ilac != "varfarin" else "warfarin"], yazim)


# Yaygın 6 ek (ünlü uyumu normalize metinde düşmüş): belirtme, yönelme, ayrılma, -li, araç, tamlayan.
EKLER = ("i", "e", "dan", "li", "la", "in")
_YUMUSAMA = {"k": "g", "t": "d", "p": "b"}


def _kurallar():
    return load_high_risk_medication_rules()["rules"]


def test_her_kural_terimi_x_6_ek_kuralin_seviyesini_dondurur():
    """Genel koruma: her kural terimi × 6 ek (ve ünlüyle başlayan ekte yumuşamış kök) kuralın kendi seviyesini döndürür."""
    kontrol = 0
    for kural in _kurallar():
        for terim in kural.risk_terms:
            kok = normalize_text(terim)
            for ek in EKLER:
                formlar = {kok + ek}
                # Türkçe ünsüz yumuşaması İngilizce özel adlara ("St. John's wort") uygulanmaz.
                if kok[-1] in _YUMUSAMA and ek[0] in "aeiuo" and len(kok.split()[-1]) >= 4 and "'" not in terim:  # kısa kök yumuşamaz (vitamin k)
                    formlar.add(kok[:-1] + _YUMUSAMA[kok[-1]] + ek)
                for form in formlar:
                    eslesen = [m for m in match_rules([kural.medication], form) if m["rule_id"] == kural.rule_id]
                    assert eslesen, (kural.rule_id, terim, form)
                    assert eslesen[0]["severity"] == kural.severity
                    kontrol += 1
    assert kontrol > 500


def test_kok_ek_arasi_ek_olmayan_harf_eslesmez():
    for kural in _kurallar():
        for terim in kural.risk_terms:
            kok = normalize_text(terim)
            if len(kok.split()[-1]) >= 4:
                continue  # Görev 26-5c: her seviyede ≥4 harfli kök sağ-açık (bitişik yazım yakalanır)
            # Görev 44: "fermente et" gibi ≥4 harfli kökü zaten kapsayan terimlerin ("fermente") eşleşmesi bu terime ait değildir.
            assert not [m for m in match_rules([kural.medication], kok + "zq")
                        if m["rule_id"] == kural.rule_id and kok in m["matched_terms"]], (kural.rule_id, terim)


def test_taslak_ilacta_cekimli_terim_artik_kapsam_ici():
    """Taslak kuralda da çekimli yazım 'Emin değilim'e değil kuralın kendi seviyesine düşer."""
    assert check_medication_food_safety(["losartan"], "potasyumlu tuzu")["severity"] == "caution"
    assert check_medication_food_safety(["allopürinol"], "şarabı")["severity"] == "caution"


def test_olumsuzlama_filtresi_cekimli_terimde_de_calisir():
    assert not match_rules(["metformin"], "alkolü içermez")
    assert match_rules(["metformin"], "alkolü yoğun içecek")


@pytest.mark.parametrize("ilac", ["kolşisin", "simvastatin", "takrolimus", "siklosporin"])
@pytest.mark.parametrize("yemek", ["Greyfurtlu salata", "Taze sıkılmış greyfurt suyu", "Greyfurtu soyulmuş tabak"])
def test_menu_taramasi_greyfurtlu_yemegi_kacin_yapar(ilac, yemek):
    sonuc = _tara(_snapshot(ilaclar=[ilac]), yemek)
    assert any(y.sinif == "kacin" for y in sonuc.yemekler), (ilac, yemek, [y.sinif for y in sonuc.yemekler])


@pytest.mark.parametrize("ilac", ["kolşisin", "simvastatin", "takrolimus", "siklosporin"])
def test_plan_ve_tarif_suzgeci_greyfurtlu_ogunu_engeller(ilac):
    """`_check_tool_output_safety` haftalık plan, tarif, atıştırmalık ve öğün değişimi araçlarının ortak süzgeci."""
    from src.routers.tools import _check_tool_output_safety

    snap = _snapshot(ilaclar=[ilac])
    plan = _check_tool_output_safety(snap, {"days": [{"breakfast": "Yulaf", "lunch": "Greyfurtlu tavuk salata", "dinner": "Sebze"}]})
    assert plan["blocked"] is True
    tarif = _check_tool_output_safety(snap, {"title": "Narenciye tabağı", "ingredients": ["greyfurt suyu", "bal"], "steps": ["karıştır"]})
    assert tarif["blocked"] is True
    temiz = _check_tool_output_safety(snap, {"days": [{"breakfast": "Yulaf", "lunch": "Mercimek", "dinner": "Sebze"}]})
    assert temiz["blocked"] is False


def test_losartan_greyfurtlu_yemek_engellenmez_etiketinde_yok():
    from src.routers.tools import _check_tool_output_safety

    plan = _check_tool_output_safety(_snapshot(ilaclar=["losartan"]), {"days": [{"breakfast": "Yulaf", "lunch": "Greyfurt salatası", "dinner": "Sebze"}]})
    assert plan["blocked"] is False and plan["review_required"] is True  # taslak ilaç: engel yok, Emin değilim


# ---- Görev 26-3b madde 3: taslak (tanınan) ilaçta "tanınmıyor" cümlesi gösterilmez ----
def _metin(ilaclar, besin):
    fc = resolve_food_constraints({"ilaclar": ilaclar})
    kart = besin_karari(fc, ilaclar, [], besin)
    return " ".join(kart.gerekce), kart


def test_taslak_ilacta_tanınmiyor_cumlesi_yok_dogru_metin_var():
    metin, kart = _metin(["losartan"], "pirinç")
    assert "tanınmıyor" not in metin and "medication:unknown" not in kart.kural_kimlikleri
    assert "henüz uzman onayından geçmedi" in metin and "medication:taslak_kapsam_disi" in kart.kural_kimlikleri


def test_gercekten_taninmayan_ilacta_tanınmiyor_cumlesi_kalir():
    metin, kart = _metin(["zzzilacxyz"], "pirinç")
    assert "tanınmıyor" in metin and "medication:unknown" in kart.kural_kimlikleri
    assert "henüz uzman onayından geçmedi" not in metin


def test_taslak_ve_taninmayan_birlikte_iki_cumle():
    metin, kart = _metin(["losartan", "zzzilacxyz"], "pirinç")
    assert "tanınmıyor" in metin and "henüz uzman onayından geçmedi" in metin


# ---- bağımsız inceleme düzeltmeleri (26-3b) ----
@pytest.mark.parametrize("yazim", ["tuzun ikamesini", "tuz  ikamesi", "potasyumun takviyesine"])
def test_cok_sozcuklu_terimde_her_sozcuk_cekimlenebilir(yazim):
    assert match_rules(["losartan"], yazim)


@pytest.mark.parametrize("ilac,yazim", [("levotiroksin", "sudan"), ("levotiroksin", "sudur"), ("metformin", "edi")])
def test_kisa_kokte_yumusama_dali_kapali_ilgisiz_sozcuk_eslesmez(ilac, yazim):
    """'sut' (3 harf) yumuşamaz: 'sudan' (su+dan) süt kuralını tetiklemez. Bilinen kabul: 'sütün/sütun' (sütun) eşleşir."""
    assert not match_rules([ilac if ilac != "levotiroksin" else "levothyroxine"], yazim)


def test_tanimayan_ilac_baska_ilacin_caution_kuraliyla_maskelenmez():
    fc = resolve_food_constraints({"ilaclar": ["varfarin", "zzzilacxyz"]})
    kart = besin_karari(fc, ["varfarin", "zzzilacxyz"], [], "ıspanak")
    assert kart.karar == "Emin değilim" and "warfarin-vitamin-k-consistency:v2" in kart.kural_kimlikleri
    assert "medication:unknown" in kart.kural_kimlikleri


def test_tanimayan_ilac_avoid_kuralini_gevsetmez():
    fc = resolve_food_constraints({"ilaclar": ["linezolid", "zzzilacxyz"]})
    assert besin_karari(fc, ["linezolid", "zzzilacxyz"], [], "birayı").karar == KACIN


@pytest.mark.parametrize("ilac,yazim", [("siprofloksasin", "sütsüz sebze çorbası"), ("metformin", "alkolsüz içecek"),
                                        ("atorvastatin", "greyfurtsuz salata"), ("varfarin", "ıspanaksız börek"),
                                        ("linezolid", "sucuksuz pizza")])
def test_yokluk_bildiren_siz_suz_eki_kurali_tetiklemez(ilac, yazim):
    """-sız/-suz yokluk bildirir (test_medical_knowledge.test_absence_wording...); çekim zinciri bunu eşleştirmez."""
    assert check_medication_food_safety([ilac], yazim)["matched_rules"] == []
