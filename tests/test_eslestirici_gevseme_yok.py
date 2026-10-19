"""Görev 26-5c: eşleştirici GEVŞEME YOK kapısı (kalıcı).

Sabit korpus (tests/fixtures/eslestirici_korpus.json) üzerinde, dondurulmuş eski eşleştiricinin
(tests/eslestirici_referans.py, Görev 26-5 öncesi sağ-açık M2) yakaladığı her (metin, kural alanı) çifti
yenisinde, o alanın SEVİYESİNE uygun gerçek yolda da yakalanmalıdır. "Alan" = bir kuralın terim kümesi
(alerji/hastalık grubu, intolerans grubu, teyit kümesi, ilaç kuralının risk terimleri); kapsama bileşik alias'larla
(food_constraints.json `bilesik_aliaslar`) da gelebilir. Gevşeme = kırmızı.

Yalnız `ACIK_ISTISNALAR` sayılanlar hariç; her biri eski eşleştiricinin YANLIŞ POZİTİFİDİR (gerekçesiyle).
"""
import json
from pathlib import Path

import pytest

from src.medical_knowledge.medication_rules import load_high_risk_medication_rules, match_rules
from src.quality.food_constraints import avoided_ingredients_in_text
from src.rules.registry import load_food_constraint_registry
from tests.eslestirici_referans import avoided_ingredients_in_text as eski

KORPUS = json.loads((Path(__file__).parent / "fixtures" / "eslestirici_korpus.json").read_text(encoding="utf-8"))

# (alan öneki, metin) -> eski eşleştiricinin yanlış pozitifi olduğu için bilerek yakalanmayan çift.
_INGILIZCE_UN = {
    "apricots, dried, sulfured, uncooked", "beverages, almond milk, unsweetened, shelf stable",
    "cheese, cottage, nonfat, uncreamed, dry, large or small curd", "cocoa, dry powder, unsweetened", "cup, unthawed",
    "eggplant, unpeeled (approx 1-1/4 lb)", "figs, dried, uncooked", "gelatins, dry powder, unsweetened",
    "gram_per_unit", "pasta, dry, unenriched", "plums, dried (prunes), uncooked", "quinoa, uncooked",
    "raspberries, frozen, red, unsweetened", "rice flour, white, unenriched",
    "rice, white, long-grain, regular, raw, unenriched", "semolina, unenriched",
    "soymilk, original and vanilla, unfortified", "unit (yield from 1 lb ready-to-cook chicken)",
    "unresolvable_reason", "wheat flour, white, all-purpose, unenriched", "unsweetened",
}
# Eski eşleştiricinin YANLIŞ POZİTİFLERİ (gerekçeli): hiçbir alanda yakalanması beklenmez.
EVRENSEL_YANLIS_POZITIF = _INGILIZCE_UN | {
    # "egg" (3 harf) sağ-açıkken "eggplant" (patlıcan) yumurta sanılıyordu.
    "eggplant, peeled (yield from 1-1/4 lb)", "eggplant, raw", "eggplant", "cup (4.86 large eggs)",
    # "süt mısır" (tatlı mısır) süt ürünü değildir; "sütun" başlığı da değil.
    "süt mısır", "sütmısır", "sütun başlığı",
    # Sağ-açık köklerin başka sözcük başı olduğu açık `_SAG_ACIK_ISTISNA` kayıtları.
    "mantık", "bırakın", "birazdan", "salamura", "dolmamış", "şirket", "soyadı", "arpacık soğan", "maltodekstrin",
    # Teyit kökü "kek"/"pişi" eski eşleştiricide kekik/kekiği ve (noktalı İ normalizasyonuyla) "pişmiş" sözcüklerini yakalıyordu.
    "kekik", "dağ kekiği",
}
# "antep/çam fıstığı", yer fıstığı alerjisinde mevcut diyetisyen kararıyla serbesttir (çapraz reaktivite varsayılmaz).
ACIK_ISTISNALAR: dict[str, set[str]] = {"allergy-peanut": {"antep fıstığı", "antep fıstığı içi", "çam fıstığı"}}


def _alanlar():
    """(anahtar, terimler, sag_acik, grup) listesi; anahtar kural/intolerans/teyit/ilaç kimliği."""
    kayit = load_food_constraint_registry()
    gruplar = kayit["ingredient_groups"]
    sonuc = []
    for kural in kayit["profile_rules"]:
        grup = kural.get("ingredient_group")
        if not grup:
            continue
        sonuc.append((kural["rule_id"].split(":")[0], list(gruplar[grup]["aliases"]), kural["outcome"] == "block", grup))
    secenekler = json.loads((Path(__file__).resolve().parents[1] / "src" / "rules" / "intolerance_options.json").read_text(encoding="utf-8"))
    for secenek in secenekler["options"]:
        for grup in secenek["ingredient_groups"]:
            sonuc.append((f"intolerans-{secenek['id']}", list(gruplar[grup]["aliases"]), False, grup))
    for ad, grup in gruplar.items():
        if grup.get("teyit_aliases"):
            sonuc.append((f"teyit-{ad}", list(grup["teyit_aliases"]), False, ad))
    return sonuc


ALANLAR = _alanlar()


def _istisna(anahtar: str, metin: str) -> bool:
    if metin.startswith("tarifin pi") and "toplam gram" in metin:
        return True  # teyit "pişi" kökü, noktalı-i normalizasyonlu "pişmiş" sözcüğünü yanlış yakalıyordu
    return metin in EVRENSEL_YANLIS_POZITIF or metin in ACIK_ISTISNALAR.get(anahtar.split(":")[0], ())


@pytest.mark.parametrize("anahtar,terimler,sag,grup", ALANLAR, ids=[a[0] for a in ALANLAR])
def test_eski_eslestiricinin_yakaladigi_her_metin_yenide_de_yakalanir_grup(anahtar, terimler, sag, grup):
    gevseme = []
    for metin in KORPUS:
        if not eski(metin, terimler) or _istisna(anahtar, metin):
            continue
        if not avoided_ingredients_in_text(metin, terimler, sag_acik=sag):
            gevseme.append(metin)
    assert not gevseme, f"{anahtar}: {len(gevseme)} gevşeme, ilk 10: {gevseme[:10]}"


def _ilac_kurallari():
    return list(load_high_risk_medication_rules()["rules"])


@pytest.mark.parametrize("kural", _ilac_kurallari(), ids=lambda k: k.rule_id)
def test_eski_eslestiricinin_yakaladigi_her_metin_ilac_kuralinda_da_yakalanir(kural):
    gevseme = []
    for metin in KORPUS:
        if not eski(metin, list(kural.risk_terms)):
            continue
        if metin in EVRENSEL_YANLIS_POZITIF:
            continue
        if not [m for m in match_rules([kural.medication], metin) if m["rule_id"] == kural.rule_id]:
            gevseme.append(metin)
    assert not gevseme, f"{kural.rule_id} ({kural.severity}): {len(gevseme)} gevşeme, ilk 10: {gevseme[:10]}"
