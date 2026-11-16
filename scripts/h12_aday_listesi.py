"""Görev 74 H12 aday listesi: tek bileşenli temel gıda ADAYLARI (kategori yalnız aday üretir, etkinleştirmez).

Üç koşul (mimari §6.3): (1) ingredient_nutrition_map'te USDA eşli ad, (2) besin_adlarini_cikar adı tek ad olarak tanır,
(3) USDA kategorisi aday kategori listesinde. Çıktı: .tmp/reports/h12_aday_listesi.md (+ .csv). Kurucu ad bazında onaylar.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from src.quality.besin_karari import besin_adlarini_cikar  # noqa: E402

ADAY_KATEGORILER = {
    "Vegetables and Vegetable Products", "Fruits and Fruit Juices", "Legumes and Legume Products", "Nut and Seed Products",
    "Cereal Grains and Pasta", "Spices and Herbs", "Fats and Oils", "Beverages", "Finfish and Shellfish Products",
    "Beef Products", "Poultry Products", "Lamb, Veal, and Game Products", "Pork Products", "Dairy and Egg Products",
}
BILESIK_IZI = ("with ", " and ", "mixed", "prepared", "sauce", "dressing", "mayonnaise", "margarine", "spread", "canned",
               "frozen", "ready-to", "imitation", "substitute", "mix", "snack", "bar,", "pudding", "cake", "bread", "cookie")


def neden(name_en: str, kategori: str) -> tuple[str, str]:
    kucuk = name_en.lower()
    if any(iz in kucuk for iz in BILESIK_IZI):
        return "ŞÜPHELİ", f"USDA adında bileşik/işlenmiş izi var ({name_en})"
    if ", raw" in kucuk or kucuk.endswith("raw") or "fresh" in kucuk:
        return "güçlü", f"USDA ham/işlenmemiş tek ürün ({kategori})"
    return "orta", f"USDA tek ürün adı, işlem durumu belirsiz ({kategori})"


def main() -> None:
    harita = json.loads((KOK / "data" / "ingredient_nutrition_map.json").read_text(encoding="utf-8"))
    with open(KOK / "data" / "core_foods_usda_sr_legacy.csv", encoding="utf-8", newline="") as f:
        usda = {r["food_id"]: r for r in csv.DictReader(f)}
    satirlar, elenen = [], {"usda_esli_degil": 0, "tek_ad_degil": 0, "kategori_disi": 0, "usda_kaydi_yok": 0}
    for ad, kayit in sorted(harita.items()):
        if kayit.get("status") != "mapped" or not kayit.get("food_id"):
            elenen["usda_esli_degil"] += 1
            continue
        if besin_adlarini_cikar(ad) != [ad]:
            elenen["tek_ad_degil"] += 1
            continue
        u = usda.get(str(kayit["food_id"]))
        if not u:
            elenen["usda_kaydi_yok"] += 1
            continue
        if u["kategori"] not in ADAY_KATEGORILER:
            elenen["kategori_disi"] += 1
            continue
        guc, gerekce = neden(kayit.get("food_name_en") or u["name_en"], u["kategori"])
        satirlar.append((ad, kayit.get("food_name_en") or u["name_en"], u["kategori"], guc, gerekce))
    cikti = KOK / ".tmp" / "reports"
    cikti.mkdir(parents=True, exist_ok=True)
    with open(cikti / "h12_aday_listesi.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ad", "usda_adi", "kategori", "guc", "neden_tek_bilesen", "onay"])
        w.writerows([(*s, "") for s in satirlar])
    md = ["# H12 aday listesi (kurucu ad bazında onaylar)", "",
          f"Harita {len(harita)} ad · aday {len(satirlar)} · elenen: {elenen}",
          "Kategori yalnız aday üretir; ŞÜPHELİ satırlar varsayılan olarak onaylanmaz. Onay sütunu boş = etkin değil.", "",
          "| Ad | USDA adı | Kategori | Güç | Neden tek bileşen |", "|---|---|---|---|---|"]
    md += [f"| {a} | {u} | {k} | {g} | {n} |" for a, u, k, g, n in sorted(satirlar, key=lambda s: (s[3] != "ŞÜPHELİ", s[2], s[0]))]
    (cikti / "h12_aday_listesi.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    sayac = {g: sum(1 for s in satirlar if s[3] == g) for g in ("güçlü", "orta", "ŞÜPHELİ")}
    print(f"harita {len(harita)} · aday {len(satirlar)} {sayac} · elenen {elenen}")


if __name__ == "__main__":
    main()
