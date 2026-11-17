"""İlaç-besin karar davranışı için anlık görüntü testi (Görev 18).

Fixture (`tests/fixtures/medication_rules_snapshot.json`) kural kaynakları birleştirilmeden ÖNCE
mevcut kodla üretildi ve yeniden üretilmez. Yalnız sentetik ilaç yazımları ve yemek metinleri.

Yol A: `check_medication_food_safety` (karar seviyesi + kural kimliği = mesaj anahtarı).
Yol B: `profile_matches_medication` (profil ilaç adı eşlemesi).
"""

from src.medical_knowledge.normalizer import canonical_medication_name
import json
from pathlib import Path

from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.rules.registry import profile_matches_medication

FIXTURE = Path(__file__).parent / "fixtures" / "medication_rules_snapshot.json"

ILAC_YAZIMLARI = [
    "warfarin", "coumadin", "kumadin", "varfarin", "jantoven", "Varfarin Sodyum",
    "metformin", "glucophage", "glifor",
    "atorvastatin", "lipitor", "statin", "simvastatin", "rosuvastatin",
    "levothyroxine", "levotiroksin", "euthyrox", "tefor", "levotiron", "Levotiroksin Sodyum",
    "ciprofloxacin", "cipro", "siprofloksasin", "ciproxin",
    "linezolid", "zyvox", "zyvoxid", "maoi", "mao inhibitor", "MAO inhibitörü",
    "mao inhibitörleri", "monoamin oksidaz inhibitörü", "monoamine oxidase inhibitor", "fenelzin",
    "ramipril", "spironolakton", "aspirin",
]

YEMEK_METINLERI = [
    "alkol", "bira", "sarap", "şarap", "raki", "rakı", "viski", "greyfurt", "grapefruit",
    "ispanak", "brokoli", "karalahana", "lahana", "maydanoz", "k vitamini", "vitamin k",
    "soya", "kalsiyum", "demir", "sut", "süt", "yoğurt", "peynir", "ayran", "tiramin",
    "eski peynir", "fermente", "sucuk", "salam", "soya sosu", "alkol içermez", "pilav",
]

# Yol B'de üretimin sorduğu ad (levothyroxine, warfarin) + kapsam için diğerleri.
PROFIL_SORGULARI = [
    "warfarin", "levothyroxine", "levotiroksin", "metformin", "atorvastatin",
    "ciprofloxacin", "linezolid",
]

# Görev 18 kararı: yalnız YENİ eşleşme olabilir. Birleşik kaynakta eklenen takma adlar ve
# yaml'da bulunmayan ilaçların (siprofloksasin, linezolid) kendi adlarıyla sorgulanması.
# Görev 18 kararı: yalnız YENİ eşleşme olabilir. Birleşik kaynakta eklenen takma ad (jantoven) ve
# yaml'da bulunmayan ilaçların (siprofloksasin, linezolid) kendi adlarıyla sorgulanması.
BEKLENEN_EKLEMELER = {
    ("jantoven", "warfarin"),
    ("cipro", "ciprofloxacin"),
    ("siprofloksasin", "ciprofloxacin"),
    ("zyvox", "linezolid"),
    ("maoi", "linezolid"),
    ("mao inhibitor", "linezolid"),
    ("MAO inhibitörü", "linezolid"),
    ("monoamin oksidaz inhibitörü", "linezolid"),
    ("monoamine oxidase inhibitor", "linezolid"),
    # Görev 26-2: normalizer artık JSON names'ten türer; JSON'a taşınan eski normalizer takma adları.
    ("ciproxin", "ciprofloxacin"),
    ("zyvoxid", "linezolid"),
    ("fenelzin", "linezolid"),
    ("mao inhibitörleri", "linezolid"),
}

# Görev 26-2: bu iki yazım artık TANINIYOR (ramipril, spironolakton taslak kuralları); eski "bilinmeyen"
# anlık görüntüsü onlar için geçerli değildir. Yeni davranış tests/test_ilac_katalogu_26.py'de.
YENI_TANINAN = {"ramipril", "spironolakton"}

# Görev 26-3 parti 2: "simvastatin" yazımı artık TANINIYOR (taslak greyfurt kuralı); eski "bilinmeyen" anlık görüntüsü
# onun için geçerli değildir. Kural mesajı da yenidir. Yeni davranış tests/test_ilac_katalogu_26_3.py'de.
YENI_TANINAN = YENI_TANINAN | {"simvastatin"}
YENI_KURAL_MESAJLARI = {"simvastatin-grapefruit-juice:v1"}

# Mevcut hiçbir eşleşme kaybolamaz ("statin" takma adı atorvastatin'e bağlı kalır).
BEKLENEN_KAYIPLAR: set[tuple[str, str]] = set()


def uret_a() -> dict:
    kararlar: dict[str, dict] = {}
    aciklamalar: dict[str, str] = {}
    for ilac in ILAC_YAZIMLARI:
        for yemek in YEMEK_METINLERI:
            sonuc = check_medication_food_safety([ilac], yemek)
            if sonuc["severity"] == "safe":
                continue
            kurallar = sorted({(r["rule_id"], r["severity"]) for r in sonuc["matched_rules"]})
            kararlar.setdefault(ilac, {})[yemek] = [sonuc["severity"], [list(k) for k in kurallar]]
            for r in sonuc["matched_rules"]:
                aciklamalar[r["rule_id"]] = r["explanation"]
    return {"kararlar": kararlar, "mesajlar": dict(sorted(aciklamalar.items()))}


def uret_b() -> list[list[str]]:
    return sorted(
        [ilac, sorgu]
        for ilac in ILAC_YAZIMLARI
        for sorgu in PROFIL_SORGULARI
        if profile_matches_medication([ilac], sorgu)
    )


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


# Görev 36: levotiroksine kural bazlı TASLAK kurallar eklendi. Donmuş referans yeniden üretilmez; fark yalnız
# levotiroksin yazımlarında, yalnız bu kurallarla ve yalnız SIKILAŞMA olabilir (eski kural ve seviyesi korunur).
G36_KURALLAR = {"levothyroxine-soy-absorption:v1", "levothyroxine-walnut-absorption:v1",
                "levothyroxine-grapefruit-absorption:v1"}
LEVOTIROKSIN_YAZIMLARI = {"levothyroxine", "levotiroksin", "euthyrox", "tefor", "levotiron", "Levotiroksin Sodyum"}
SIKILIK = {"safe": 0, "unknown": 1, "caution": 2, "avoid": 3}


def test_karar_yolu_birebir_ayni():
    beklenen = _fixture()["A"]
    simdiki = uret_a()
    suz = lambda k: {a: b for a, b in k.items() if a not in YENI_TANINAN}  # noqa: E731
    yeni_kararlar, eski_kararlar = suz(simdiki["kararlar"]), suz(beklenen["kararlar"])
    assert set(eski_kararlar) <= set(yeni_kararlar)
    for ilac, yemekler in yeni_kararlar.items():
        for yemek, (seviye, kurallar) in yemekler.items():
            eski = eski_kararlar.get(ilac, {}).get(yemek)
            if eski is None:
                eski_seviye, eski_kurallar = "safe", []
            else:
                eski_seviye, eski_kurallar = eski
            if [seviye, kurallar] == [eski_seviye, eski_kurallar]:
                continue
            # Görev 74: anahtarsız 3 kural taslak sayıldı → warfarin/levotiroksin/siprofloksasin yazımlarında eşleşmeyen besin
            # "safe" → "unknown" (yalnız SIKILAŞMA; aşağıdaki gevşeme denetimi aynen). Onay kaydı uydurulmadı.
            assert (ilac in LEVOTIROKSIN_YAZIMLARI
                    or canonical_medication_name(ilac) in {"warfarin", "levothyroxine", "ciprofloxacin"}), (ilac, yemek, "fark yok")
            yeni_kimlikler = {k for k, _ in kurallar}
            assert {tuple(k) for k in eski_kurallar} <= {tuple(k) for k in kurallar}, (ilac, yemek, "eski kural kaybolamaz")
            assert yeni_kimlikler - {k for k, _ in eski_kurallar} <= G36_KURALLAR, (ilac, yemek)
            assert SIKILIK[seviye] >= SIKILIK[eski_seviye], (ilac, yemek, "gevşeme")
    for ilac, yemekler in eski_kararlar.items():
        assert set(yemekler) <= set(yeni_kararlar.get(ilac, {})), (ilac, "eski eşleşme kaybolamaz")
    assert {k: v for k, v in simdiki["mesajlar"].items()
            if k not in YENI_KURAL_MESAJLARI | G36_KURALLAR} == beklenen["mesajlar"]


def test_profil_eslemesi_yalniz_beklenen_eklemelerle_genisler():
    eski = {tuple(x) for x in _fixture()["B"]}
    yeni = {tuple(x) for x in uret_b()}
    assert eski - yeni == BEKLENEN_KAYIPLAR
    assert yeni - eski == BEKLENEN_EKLEMELER
