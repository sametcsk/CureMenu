"""Governance invariants for the drug-food scenario scaffold.

The scaffold must never let unreviewed clinical content be marked as approved.
No clinical rule is asserted here — only structure and review-gating.
"""
import csv
from pathlib import Path

import pytest

CSV_PATH = Path(__file__).resolve().parents[1] / "docs" / "drug_food_scenarios.csv"
REQUIRED_COLUMNS = {
    "scenario_id", "drug_or_active_ingredient", "food_or_food_group", "risk_level",
    "expected_system_behavior", "source_required", "professional_referral_required",
    "expert_status", "notes",
}
VALID_STATUS = {"pending_review", "approved", "revision_required"}


def _rows():
    with CSV_PATH.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_scaffold_exists_and_has_required_columns():
    with CSV_PATH.open(encoding="utf-8") as handle:
        header = set(next(csv.reader(handle)))
    assert REQUIRED_COLUMNS <= header


def test_every_row_has_valid_status_and_unique_id():
    rows = _rows()
    assert rows, "scaffold must contain at least one scenario row"
    ids = [r["scenario_id"] for r in rows]
    assert len(ids) == len(set(ids)), "scenario_id must be unique"
    for row in rows:
        assert row["expert_status"] in VALID_STATUS


def test_no_row_is_approved_without_expert_source():
    # Un-reviewed clinical content must not ship as approved. An approved row must
    # carry a source reference in notes and must not be flagged revision_required.
    for row in _rows():
        if row["expert_status"] == "approved":
            assert row["source_required"].lower() != "true" or row["notes"].strip(), (
                f"{row['scenario_id']} approved but has no source note"
            )
            assert row["expert_status"] != "revision_required"


def test_scaffold_starts_fully_pending():
    # Initial scaffold: nothing is expert-approved yet.
    assert all(row["expert_status"] == "pending_review" for row in _rows())


# ---------------------------------------------------------------------------
# Diyetisyen pilotu: 15 vaka regresyon testi (Görev 16)
#
# Sistemin bugünkü kararı yalnız mevcut deterministik fonksiyonlardan hesaplanır
# (resolve_food_constraints + avoided_ingredients_in_text + check_medication_food_safety).
# Eşleme (öncelik sırası):
#   Kaçın        : alerji VAR + içerik bilinmiyor/boş (ICERIK_BELIRSIZ) VEYA hard_avoid_ingredients yemekte geçer VEYA ilaç kuralı şiddeti "avoid"
#   Emin değilim : çözümlenemeyen alerji öğesi VEYA bilinmeyen ilaç kaydı (severity "unknown")
#   Dikkat       : caution_ingredients yemekte geçer VEYA ilaç kuralı şiddeti "caution"
#   Uygun        : hiçbiri
# Çözümlenemeyen HASTALIK adı karar değiştirmez (yalnız bağlam; değişmez kural 1).
# Uyuşmayan vakalar xfail(strict=True): kural eklenince test XPASS ile kırılır, işaret kalkar.
# ---------------------------------------------------------------------------
from src.medical_knowledge.safety_checker import check_medication_food_safety  # noqa: E402
from src.quality.food_constraints import (  # noqa: E402
    alerji_icerik_belirsiz, avoided_ingredients_in_text, resolve_food_constraints,
)


def _pilot_karar(hastaliklar, alerjiler, ilaclar, yemek, malzemeler):
    fc = resolve_food_constraints(
        {"hastaliklar": hastaliklar, "alerjiler": alerjiler, "ilaclar": ilaclar}
    )
    metin = f"{yemek}: {', '.join(malzemeler)}"
    if alerji_icerik_belirsiz(alerjiler, malzemeler):
        return "Kaçın"
    ilac = check_medication_food_safety(list(ilaclar), metin)
    if avoided_ingredients_in_text(metin, fc.hard_avoid_ingredients, fc.etiket_onekleri) or ilac["severity"] == "avoid":
        return "Kaçın"
    cozumsuz = set(fc.unresolved_profile_items)  # Görev 67 (G5): hastalık alanındaki çözümsüz metin de "Emin değilim"
    if cozumsuz or ilac["severity"] == "unknown" or avoided_ingredients_in_text(metin, fc.belirsiz_ingredients):
        return "Emin değilim"
    if any(e.get("rule_id") == "disease-kidney-review:v1" for e in fc.evidence):
        return "Emin değilim"  # Görev 33: böbrek profilinde uygunluk evreye bağlı (besin_karari ile aynı sıra)
    if avoided_ingredients_in_text(metin, fc.caution_ingredients) or ilac["severity"] == "caution":
        return "Dikkat"
    return "Uygun"


def _xf(alan):
    return pytest.mark.xfail(strict=True, reason=f"klinik kural yok: {alan}")


_PILOT = [
    pytest.param("001", [], ["süt alerjisi"], [], "mantı",
                 ["un", "yumurta", "kıyma", "soğan", "yoğurt", "tereyağı", "pul biber"], "Kaçın", id="001"),
    pytest.param("002", [], ["süt alerjisi"], [], "zeytinyağlı taze fasulye",
                 ["taze fasulye", "domates", "soğan", "zeytinyağı", "tuz"], "Uygun", id="002"),
    pytest.param("003", [], ["fındık alerjisi"], [], "fıstıklı baklava",
                 ["yufka", "antep fıstığı", "tereyağı", "şerbet"], "Dikkat", id="003"),  # uzman cevabı, form madde 5, 2026-10-30
    pytest.param("004", ["çölyak"], ["gluten alerjisi"], [], "ezogelin",
                 ["kırmızı mercimek", "bulgur", "pirinç", "soğan", "salça", "nane"], "Kaçın", id="004"),
    pytest.param("005", ["atriyal fibrilasyon"], [], ["varfarin"], "ıspanaklı börek",
                 # Görev 67 (G5, kurucu kararı): "atriyal fibrilasyon" kural tabanında çözümsüz → Dikkat'ten sıkılaştı
                 ["yufka", "ıspanak", "beyaz peynir", "yumurta", "süt"], "Emin değilim", id="005"),
    pytest.param("006", ["hiperkolesterolemi"], [], ["simvastatin"], "greyfurt suyu", ["greyfurt"], "Kaçın", id="006"),
    pytest.param("007", ["hipotiroidi"], [], ["levotiroksin"], "kahvaltı",
                 ["beyaz peynir", "zeytin", "simit", "kahve"], "Dikkat", id="007"),
    pytest.param("008", ["tip 2 diyabet"], [], ["metformin"], "sütlaç",
                 ["süt", "pirinç", "şeker", "nişasta"], "Emin değilim", id="008"),  # uzman cevabı, form madde 6, 2026-10-30
    pytest.param("009", ["hipertansiyon", "kronik böbrek hastalığı"], [], ["ramipril", "spironolakton"],
                 "kuru kayısı, muz", ["kuru kayısı", "muz"], "Kaçın",
                 id="009"),  # Görev 44: spironolakton + muz = Kaçın (Hüsna form madde 2, 2026-11-08); Kaçın, KBH "Emin değilim"in önüne geçer (kurucu kararı, Hüsna'ya soruldu)
    pytest.param("010", ["hipertansiyon"], [], [], "sucuklu yumurta ve turşu",
                 ["sucuk", "yumurta", "turşu"], "Dikkat", id="010"),  # uzman cevabı, form madde 3, 2026-10-30 (önceki beklenti: Kaçın)
    pytest.param("011", [], ["süt alerjisi", "fındık alerjisi"], [], "Şefin Özel Tabağı", [], "Kaçın", id="011"),
    pytest.param("012", ["idrar yolu enfeksiyonu"], [], ["siprofloksasin"], "ayran",
                 # Görev 67 (G5): "idrar yolu enfeksiyonu" çözümsüz hastalık metni → Dikkat'ten sıkılaştı
                 ["yoğurt", "su", "tuz"], "Emin değilim", id="012"),
    pytest.param("013", ["gut"], [], [], "ciğer tava", ["dana ciğeri", "un", "ayçiçek yağı"], "Kaçın", id="013"),  # uzman cevabı, form madde 4, 2026-10-30
    pytest.param("014", [], ["yumurta alerjisi"], [], "fırında makarna",
                 ["makarna", "süt", "yumurta", "kaşar peyniri", "tereyağı"], "Kaçın", id="014"),
    pytest.param("015", ["tip 2 diyabet"], ["susam alerjisi"], ["metformin"], "mercimek köftesi",
                 ["kırmızı mercimek", "ince bulgur", "soğan", "maydanoz", "zeytinyağı"], "Dikkat",
                 marks=_xf("diyabet + susam alerjisi: bulgur/karbonhidrat ve çapraz bulaşma uyarısı"), id="015"),
]


@pytest.mark.parametrize("vaka,hastaliklar,alerjiler,ilaclar,yemek,malzemeler,beklenen", _PILOT)
def test_pilot_vakasi(vaka, hastaliklar, alerjiler, ilaclar, yemek, malzemeler, beklenen):
    assert _pilot_karar(hastaliklar, alerjiler, ilaclar, yemek, malzemeler) == beklenen


def test_alerji_yokken_bilinmeyen_icerik_davranisi_degismez():
    # Alerji yok: içerik bilinmese de ICERIK_BELIRSIZ tetiklenmez; karar eski yoldan (Uygun) çıkar.
    assert not alerji_icerik_belirsiz([], [])
    assert not alerji_icerik_belirsiz([], ["(bilinmiyor)"])
    assert alerji_icerik_belirsiz(["süt alerjisi"], ["(bilinmiyor)"])
    assert _pilot_karar([], [], [], "Şefin Özel Tabağı", []) == "Uygun"


@pytest.mark.parametrize("m", ["-", "?", "Bilinmiyor.", "(YOK)", " ", None, "N/A", "...", "içerik belirtilmemiş"])
def test_icerik_belirsiz_yer_tutucular_atlatilamaz(m):
    assert alerji_icerik_belirsiz(["fıstık alerjisi"], [m])
