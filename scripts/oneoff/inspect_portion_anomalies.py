"""Tam ve kesin porsiyon uyumsuzluğu analizini detaylandıran script."""
from __future__ import annotations

import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.quality.nutrition import calculate_recipe_nutrition


def main():
    conn = sqlite3.connect("healmenu.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    rows = cursor.execute(
        "SELECT recipe_id, ad, kategori, malzemeler_json, porsiyon, kalori, "
        "protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg, besin_kaynagi "
        "FROM verified_recipes ORDER BY recipe_id ASC"
    ).fetchall()

    all_list = []

    # Batch keywords
    batch_kw = ["kurabiye", "top", "toplar", "topları", "nugget", "lavaş", "muffin", "pancake", "krep", "köfte", "bar", "truf", "poğaça", "lokma", "bisküvi", "waffle", "cips"]

    batch_serving_anomalies = []

    for r in rows:
        rid = r["recipe_id"]
        ad = r["ad"]
        porsiyon = r["porsiyon"]
        old_k = r["kalori"]
        m_json = r["malzemeler_json"]
        try:
            malzemeler = json.loads(m_json) if m_json else []
        except Exception:
            malzemeler = []

        res = calculate_recipe_nutrition(malzemeler=malzemeler, porsiyon_sayisi=porsiyon, conn=conn)
        calc_k = res.kalori if res.kalori is not None else res.besin_detay_json.get("kismi_toplam", {}).get("kalori")

        diff_pct = None
        if old_k and res.kalori and old_k > 0:
            diff_pct = abs(res.kalori - old_k) / old_k * 100.0

        all_list.append({
            "id": rid,
            "ad": ad,
            "porsiyon": porsiyon,
            "old_k": old_k,
            "new_k": res.kalori,
            "diff_pct": diff_pct,
            "tam": res.tam_hesaplandi,
            "eksikler": res.eksik_malzemeler,
            "kismi_k": res.besin_detay_json.get("kismi_toplam", {}).get("kalori")
        })

        # Tespit Mantığı:
        # Malzeme listesi tüm bir tepsi/parti (batch) ölçüsündeyken porsiyonun '1 adet' / '1' / '1 porsiyon' yazıldığı ve diyetisyen kalorisinin tek adet kalorisi olduğu durumlar
        p_str = str(porsiyon).strip().lower() if porsiyon else ""
        is_single_p = p_str in ["1", "1 porsiyon", "1 adet", "1 kişilik", "1 porsıyon", "none", ""]

        # Oran hesapla (Batch / Diyetisyen tek adet)
        ratio = (calc_k / old_k) if (old_k and calc_k and old_k > 0) else None

        # 1. Açık Kurabiye/Top/Parti Anomalisı: İsimde parti ürünü var, porsiyon 1 adet/porsiyon, hesaplanan parti kalorisi >= 250 ve oran >= 2.0x
        if is_single_p and ratio and ratio >= 2.0 and any(k in ad.lower() for k in batch_kw):
            batch_serving_anomalies.append({
                "type": "Parti Malzemesi vs Tek Adet Porsiyon (Oran >= 2x)",
                "id": rid,
                "ad": ad,
                "porsiyon": porsiyon,
                "old_k": old_k,
                "calc_k": round(calc_k, 1) if calc_k else None,
                "ratio": round(ratio, 1) if ratio else None,
                "tam": res.tam_hesaplandi,
                "malzeme_sayisi": len(malzemeler)
            })
        elif is_single_p and ratio and ratio >= 3.0:
            # İsimde anahtar kelime olmasa bile hesaplanan kalori diyetisyen kalorisinin 3 katından fazla olan devasa malzeme porsiyonu uyumsuzlukları
            batch_serving_anomalies.append({
                "type": "Büyük Malzeme Listesi vs Tek Porsiyon (Oran >= 3x)",
                "id": rid,
                "ad": ad,
                "porsiyon": porsiyon,
                "old_k": old_k,
                "calc_k": round(calc_k, 1) if calc_k else None,
                "ratio": round(ratio, 1) if ratio else None,
                "tam": res.tam_hesaplandi,
                "malzeme_sayisi": len(malzemeler)
            })
        elif ratio and ratio <= 0.4 and old_k >= 300:
            # Ters anomali: Diyetisyen tüm tepsi kalorisini vermiş ama malzeme eksik/az girilmiş veya porsiyon bölünmüş
            batch_serving_anomalies.append({
                "type": "Ters Anomali (Diyetisyen Tepsi Kalorisi Vermiş Olabilir, Oran <= 0.4x)",
                "id": rid,
                "ad": ad,
                "porsiyon": porsiyon,
                "old_k": old_k,
                "calc_k": round(calc_k, 1) if calc_k else None,
                "ratio": round(ratio, 1) if ratio else None,
                "tam": res.tam_hesaplandi,
                "malzeme_sayisi": len(malzemeler)
            })

    print(f"BATCH_ANOMALIES_COUNT: {len(batch_serving_anomalies)}")
    print(json.dumps(batch_serving_anomalies, ensure_ascii=False, indent=2))

    # Kapsam boşluğu raporu: USDA haritasında eşleşmeyen / ölçülemeyen malzemeler
    eksik_olanlar = [a for a in all_list if a["eksikler"]]
    print(f"\n\nCOVERAGE_GAP_RECIPES: {len(eksik_olanlar)} / {len(all_list)}")
    print(f"FULLY_CALCULATED: {sum(1 for a in all_list if a['tam'])} / {len(all_list)}")

    print("\n--- TARIF BAZINDA EKSIK MALZEMELER ---")
    for a in eksik_olanlar:
        print(f"\n[{a['id']}] {a['ad']}  (porsiyon: {a['porsiyon']})")
        for e in a["eksikler"]:
            print(f"    - {e}")

    # Tüm tarifler genelinde en sık rastlanan eksik ifadeler
    sayac: dict[str, int] = {}
    for a in eksik_olanlar:
        for e in a["eksikler"]:
            sayac[e] = sayac.get(e, 0) + 1

    print("\n--- EN SIK EKSIK IFADELER (frekansa gore) ---")
    for ifade, adet in sorted(sayac.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {adet:>3} x  {ifade}")


if __name__ == "__main__":
    main()
