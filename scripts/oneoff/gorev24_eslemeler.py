"""Görev 24 (P0) girdisi: katalog çözümlemesinin `ad` ≠ `ham_ad` eşlemelerini dökümler. KATALOĞA DOKUNMAZ, DB'ye YAZMAZ.

Çıktı: .tmp/reports/gorev24_eslemeler.csv
  ham_ad, cozulen_ad, usda_kaydi (motorun fiilen kullandığı), etkilenen_tarif_sayisi, Na/kcal (100 g),
  aday_usda_kaydi (elle seçilmiş OLASI gerçek karşılık; KARAR DEĞİL), aday Na/kcal, fark, yon.

`yon = SODYUM_DUSUK_GOSTERIR` -> motor gerçek ürüne göre daha DÜŞÜK sodyum hesaplar (kural gevşemesi sayılır).
Aday eşlemesi yalnız en sık/riskli ürünler içindir; 'aday yok' satırları Görev 24'te elle incelenecek.

Kullanım: python scripts/oneoff/gorev24_eslemeler.py --db healmenu.db
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import unicodedata
from collections import defaultdict

# katlanmış ham_ad -> USDA name_en içinde TÜM parçaların geçmesi gereken aday (öncelik sırasıyla)
ADAYLAR: dict[str, list[tuple[str, ...]]] = {
    "domates salcasi": [("tomato products", "paste", "with salt"), ("tomato products", "paste")],
    "domates sosu": [("tomato products", "sauce", "with salt"), ("tomato products", "sauce")],
    "elma suyu konsantresi": [("apple juice", "frozen concentrate", "unsweetened", "undiluted")],
    "yumurta beyazi": [("egg, white, raw, fresh",)],
    "yumurta agi": [("egg, white, raw, fresh",)],
    "yar im yagli sut": [("milk, reduced fat, fluid, 2%",)],
    "yarim yagli sut": [("milk, reduced fat, fluid, 2%",)],
    "suzme yogurt": [("yogurt, greek, plain, nonfat",), ("yogurt, greek, plain",)],
    "yarim yagli yogurt": [("yogurt, plain, low fat",)],
    "kasar peyniri": [("cheese, provolone",), ("cheese, cheddar",)],
    "cheddar peyniri": [("cheese, cheddar",)],
    "light cheddar peyniri": [("cheese, cheddar", "reduced fat")],
    "beyaz peynir": [("cheese, feta",)],
    "lor peyniri": [("cheese, cottage", "lowfat")],
    "hindistan cevizi": [("nuts, coconut meat, raw",)],
    "hindistan cevizi rendesi": [("nuts, coconut meat, dried",)],
    "hindistan cevizi yagi": [("oil, coconut",)],
    "tam bugday lavas": [("bread, pita, whole-wheat",)],
    "tam bugday unu": [("wheat flour, whole-grain",)],
    "tam bugday ekmegi": [("bread, whole-wheat, commercially prepared",)],
    "yulaf unu": [("oat flour",)],
    "tavuk gogsu": [("chicken, broilers or fryers, breast, meat only, raw",)],
    "fistik ezmesi": [("peanut butter, smooth style, with salt",)],
    "sekersiz fistik ezmesi": [("peanut butter, smooth style, without salt",)],
    "sade kefir": [("yogurt, plain, low fat",)],
    "hindi fume": [("turkey, all classes, breast, meat only, cooked",)],
    "pirinc yufkasi": [],
}


def katla(metin: str) -> str:
    return unicodedata.normalize("NFKD", (metin or "").casefold().replace("ı", "i")).encode("ascii", "ignore").decode().strip()


def _bul(conn: sqlite3.Connection, desenler: list[tuple[str, ...]]):
    for parcalar in desenler:
        kosul = " AND ".join("LOWER(name_en) LIKE ?" for _ in parcalar)
        satir = conn.execute(
            f"SELECT food_id, name_en, sodyum_100g, kalori_100g FROM core_foods WHERE {kosul} ORDER BY LENGTH(name_en) LIMIT 1",
            tuple(f"%{p}%" for p in parcalar),
        ).fetchone()
        if satir:
            return satir
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--esleme", default="data/ingredient_nutrition_map.json")
    ap.add_argument("--cikti", default=".tmp/reports/gorev24_eslemeler.csv")
    args = ap.parse_args(argv)

    harita = json.load(open(args.esleme, encoding="utf-8"))
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    tarifler: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in conn.execute("SELECT recipe_id, malzemeler_json FROM verified_recipes WHERE aktif = 1"):
        for m in json.loads(r["malzemeler_json"] or "[]"):
            if isinstance(m, dict) and m.get("ham_ad") and katla(str(m["ad"])) != katla(str(m["ham_ad"])):
                tarifler[(str(m["ham_ad"]).strip(), str(m["ad"]).strip())].add(r["recipe_id"])

    satirlar = []
    for (ham, cozulen), idler in sorted(tarifler.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        giris = harita.get(cozulen) or {}
        fid = giris.get("food_id")
        cf = conn.execute("SELECT food_id, name_en, sodyum_100g, kalori_100g FROM core_foods WHERE food_id = ?", (fid,)).fetchone() if fid else None
        aday = _bul(conn, ADAYLAR.get(katla(ham), []))
        fark_na = fark_kcal = yon = ""
        if cf and aday and cf["sodyum_100g"] is not None and aday["sodyum_100g"] is not None:
            fark_na = round(aday["sodyum_100g"] - cf["sodyum_100g"], 1)
            fark_kcal = round((aday["kalori_100g"] or 0) - (cf["kalori_100g"] or 0), 1)
            if fark_na > 20 and aday["sodyum_100g"] > 1.2 * (cf["sodyum_100g"] or 0):
                yon = "SODYUM_DUSUK_GOSTERIR"
            elif fark_na < -20:
                yon = "sodyum_yuksek_gosterir"
            else:
                yon = "sodyum_benzer"
        elif not aday:
            yon = "aday_yok_elle_incele"
        satirlar.append({
            "ham_ad": ham, "cozulen_ad": cozulen,
            "usda_kaydi": f"{cf['food_id']} {cf['name_en']}" if cf else "",
            "etkilenen_tarif_sayisi": len(idler),
            "cozulen_na_100g": cf["sodyum_100g"] if cf else "", "cozulen_kcal_100g": cf["kalori_100g"] if cf else "",
            "aday_usda_kaydi": f"{aday['food_id']} {aday['name_en']}" if aday else "",
            "aday_na_100g": aday["sodyum_100g"] if aday else "", "aday_kcal_100g": aday["kalori_100g"] if aday else "",
            "fark_na_100g": fark_na, "fark_kcal_100g": fark_kcal, "yon": yon,
        })
    os.makedirs(os.path.dirname(args.cikti) or ".", exist_ok=True)
    with open(args.cikti, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(satirlar[0]))
        w.writeheader()
        w.writerows(satirlar)
    print(len(satirlar), "eşleme;", sum(1 for s in satirlar if s["yon"] == "SODYUM_DUSUK_GOSTERIR"), "sodyumu DÜŞÜK gösteren;",
          sum(1 for s in satirlar if s["yon"] == "aday_yok_elle_incele"), "adaysız")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
