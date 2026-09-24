"""Tarif veri bütünlüğü ölçüm script'i (SALT OKUNUR).

`verified_recipes` tablosundaki her tarifi deterministik USDA besin motoruyla
(`src.quality.nutrition.calculate_recipe_nutrition`) yeniden hesaplar ve besin
motorunun malzeme adı üzerinde yaptığı **sessiz değiştirmeleri** ölçer.

Bu script veritabanına ASLA yazmaz: bağlantı `mode=ro` URI ile açılır.

Raporlar:
  A) Özet          — toplam tarif, tam hesaplanan, kısmi, toplam bloker geçişi.
  B) Ad fallback   — `ham_ad` katalogda yok, LLM'in sadeleştirdiği `ad` var;
                     motor sessizce `ad`'a düşüyor (farklı bir gıdaya).
  C) Ayıklama      — `ham_ad`'ın sıfat/parantez ayıklanmış hali katalogda var;
                     motor ayıklanmış adı kullanıyor.
  D) Etkilenen tam tarifler — tam hesaplanan tariflerden B veya C içerenler.
  E) Oran kontrolü — tam hesaplanan ve DB'de `kalori` dolu olan tariflerde
                     USDA porsiyon kcal / DB kalori; 0.6 dışı veya 1.6 üstü
                     oranlar "<<" ile işaretlenir.

Kullanım:
    python scripts/oneoff/measure_recipe_integrity.py
    python scripts/oneoff/measure_recipe_integrity.py --db-path .tmp/backups/x.db
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from typing import Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.quality.measurements import MeasurementConverter  # noqa: E402
from src.quality.nutrition import (  # noqa: E402
    _clean_and_resolve_ingredient_name,
    _extract_ingredient_and_amount,
    calculate_recipe_nutrition,
)

ORAN_ALT_SINIR = 0.6
ORAN_UST_SINIR = 1.6


def _open_readonly(db_path: str) -> sqlite3.Connection:
    """Veritabanını salt okunur URI ile açar; yazma denemesi hata verir."""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Veritabanı bulunamadı: {db_path}")
    uri = f"file:{db_path.replace(os.sep, '/')}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _classify_substitutions(
    malzemeler: list[Any], converter: MeasurementConverter
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Bir tarifin malzemelerinde ad-fallback (B) ve ayıklama (C) olaylarını ayırır.

    Sınıflandırma **motorun kendi çıkarımına** (`_extract_ingredient_and_amount`)
    dayanır; script ayrı bir kopya mantık yürütmez. Motor ham_ad'dan farklı bir ad
    kullanıyorsa:
      - ayıklanmış ham_ad ile aynıysa  -> C (sıfat/parantez ayıklaması),
      - değilse                        -> B (LLM'in `ad` alanına düşüş).

    Döner: (fallback_ciftleri, ayiklama_ciftleri) — her biri (ham_ad, kullanilan_ad).
    """
    fallbacks: list[tuple[str, str]] = []
    ayiklamalar: list[tuple[str, str]] = []

    for item in malzemeler:
        if not isinstance(item, dict):
            continue
        ham_ad = str(item.get("ham_ad") or "").strip()
        if not ham_ad:
            continue

        kullanilan, _ = _extract_ingredient_and_amount(item, converter)
        ham_kanonik = converter.resolve_ingredient_name(ham_ad)
        if kullanilan in ("", ham_ad, ham_kanonik):
            continue

        ham_ayiklanmis = _clean_and_resolve_ingredient_name(ham_ad, converter)
        if kullanilan == ham_ayiklanmis:
            ayiklamalar.append((ham_ad, kullanilan))
        else:
            fallbacks.append((ham_ad, kullanilan))

    return fallbacks, ayiklamalar


def analyze(db_path: str) -> dict[str, Any]:
    """Tüm tarifleri hesaplar ve A-E raporları için ham veriyi toplar."""
    converter = MeasurementConverter()
    core_cache: dict[str, dict[str, Any]] = {}

    conn = _open_readonly(db_path)
    rows = conn.execute(
        "SELECT recipe_id, ad, porsiyon, kalori, malzemeler_json, besin_kaynagi "
        "FROM verified_recipes ORDER BY ad"
    ).fetchall()

    toplam = 0
    tam = 0
    kismi = 0
    bloker_gecisi = 0
    fallback_sayaci: Counter[tuple[str, str]] = Counter()
    ayiklama_sayaci: Counter[tuple[str, str]] = Counter()
    unmatched_sayaci: Counter[str] = Counter()
    etkilenen_tam: list[dict[str, Any]] = []
    oranlar: list[dict[str, Any]] = []
    satirlar: list[dict[str, Any]] = []

    for row in rows:
        toplam += 1
        try:
            malzemeler = json.loads(row["malzemeler_json"] or "[]")
        except (TypeError, ValueError):
            malzemeler = []
        if not isinstance(malzemeler, list):
            malzemeler = []

        sonuc = calculate_recipe_nutrition(
            malzemeler,
            porsiyon_sayisi=row["porsiyon"],
            conn=conn,
            converter=converter,
            core_foods_cache=core_cache,
        )

        fallbacks, ayiklamalar = _classify_substitutions(malzemeler, converter)
        fallback_sayaci.update(fallbacks)
        ayiklama_sayaci.update(ayiklamalar)

        bloker_gecisi += len(sonuc.eksik_malzemeler)
        for dokum in sonuc.malzeme_dokumu:
            if dokum.status in ("unknown_ingredient", "unmatched_food", "no_usda_equivalent"):
                unmatched_sayaci[dokum.malzeme] += 1

        db_kalori = row["kalori"]
        oran: float | None = None
        if sonuc.tam_hesaplandi:
            tam += 1
            if fallbacks or ayiklamalar:
                etkilenen_tam.append(
                    {
                        "ad": row["ad"],
                        "porsiyon_kcal": sonuc.kalori,
                        "fallbacks": fallbacks,
                        "ayiklamalar": ayiklamalar,
                    }
                )
            if db_kalori:
                oran = round((sonuc.kalori or 0.0) / float(db_kalori), 3)
                oranlar.append(
                    {
                        "ad": row["ad"],
                        "usda_kcal": sonuc.kalori,
                        "db_kcal": float(db_kalori),
                        "oran": oran,
                        "aykiri": oran < ORAN_ALT_SINIR or oran > ORAN_UST_SINIR,
                    }
                )
        else:
            kismi += 1

        satirlar.append(
            {
                "recipe_id": row["recipe_id"],
                "ad": row["ad"],
                "porsiyon": row["porsiyon"],
                "tam_hesaplandi": sonuc.tam_hesaplandi,
                "usda_porsiyon_kcal": sonuc.kalori if sonuc.kalori is not None else "",
                "db_kalori": db_kalori if db_kalori is not None else "",
                "oran": oran if oran is not None else "",
                "bloker_sayisi": len(sonuc.eksik_malzemeler),
                "ad_fallback_sayisi": len(fallbacks),
                "ayiklama_sayisi": len(ayiklamalar),
                "ad_fallbacklar": "; ".join(f"{h} -> {k}" for h, k in fallbacks),
                "ayiklamalar": "; ".join(f"{h} -> {k}" for h, k in ayiklamalar),
                "eksik_malzemeler": " | ".join(sonuc.eksik_malzemeler),
            }
        )

    conn.close()

    return {
        "toplam": toplam,
        "tam": tam,
        "kismi": kismi,
        "bloker_gecisi": bloker_gecisi,
        "fallback_sayaci": fallback_sayaci,
        "ayiklama_sayaci": ayiklama_sayaci,
        "unmatched_sayaci": unmatched_sayaci,
        "etkilenen_tam": etkilenen_tam,
        "oranlar": oranlar,
        "satirlar": satirlar,
    }


def _yaz_csv(satirlar: list[dict[str, Any]]) -> str:
    """Tarif başına ayrıntıyı .tmp/reports altına CSV olarak yazar."""
    rapor_dizini = os.path.join(".tmp", "reports")
    os.makedirs(rapor_dizini, exist_ok=True)
    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    yol = os.path.join(rapor_dizini, f"recipe_integrity_{zaman}.csv")
    alanlar = [
        "recipe_id",
        "ad",
        "porsiyon",
        "tam_hesaplandi",
        "usda_porsiyon_kcal",
        "db_kalori",
        "oran",
        "bloker_sayisi",
        "ad_fallback_sayisi",
        "ayiklama_sayisi",
        "ad_fallbacklar",
        "ayiklamalar",
        "eksik_malzemeler",
    ]
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=alanlar)
        writer.writeheader()
        writer.writerows(satirlar)
    return yol


def rapor_yaz(sonuc: dict[str, Any]) -> None:
    """A-E raporlarını terminale düz tablo olarak basar."""
    print("=" * 96)
    print("A) ÖZET")
    print("=" * 96)
    print(f"Toplam tarif                  : {sonuc['toplam']}")
    print(f"Tam hesaplanan (tam_hesaplandi): {sonuc['tam']}")
    print(f"Kısmi kalan                   : {sonuc['kismi']}")
    print(f"Toplam bloker geçişi          : {sonuc['bloker_gecisi']}")

    fb = sonuc["fallback_sayaci"]
    print()
    print("=" * 96)
    print(f"B) AD FALLBACK — ham_ad katalogda yok, LLM'in 'ad'ına düşülüyor "
          f"(toplam {sum(fb.values())} geçiş, {len(fb)} ayrık çift)")
    print("=" * 96)
    print(f"{'ham_ad':<42} | {'kullanılan ad':<32} | frek")
    print("-" * 96)
    for (ham, kullanilan), adet in fb.most_common():
        print(f"{ham[:42]:<42} | {kullanilan[:32]:<32} | {adet}")

    ay = sonuc["ayiklama_sayaci"]
    print()
    print("=" * 96)
    print(f"C) SIFAT / PARANTEZ AYIKLAMA (toplam {sum(ay.values())} geçiş, "
          f"{len(ay)} ayrık çift)")
    print("=" * 96)
    print(f"{'ham_ad':<42} | {'çözülen ad':<32} | frek")
    print("-" * 96)
    for (ham, cozulen), adet in ay.most_common():
        print(f"{ham[:42]:<42} | {cozulen[:32]:<32} | {adet}")

    print()
    print("=" * 96)
    print(f"D) TAM HESAPLANAN VE DEĞİŞTİRME İÇEREN TARİFLER "
          f"({len(sonuc['etkilenen_tam'])} tarif)")
    print("=" * 96)
    for kayit in sonuc["etkilenen_tam"]:
        print(f"- {kayit['ad']}  |  porsiyon başı {kayit['porsiyon_kcal']} kcal")
        for ham, kullanilan in kayit["fallbacks"]:
            print(f"    [B fallback ] {ham} -> {kullanilan}")
        for ham, cozulen in kayit["ayiklamalar"]:
            print(f"    [C ayıklama ] {ham} -> {cozulen}")

    oranlar = sonuc["oranlar"]
    aykiri = [o for o in oranlar if o["aykiri"]]
    print()
    print("=" * 96)
    print(f"E) ORAN KONTROLÜ — USDA porsiyon kcal / DB kalori "
          f"({len(oranlar)} karşılaştırılabilir tarif, {len(aykiri)} aykırı)")
    print("=" * 96)
    print(f"{'tarif':<48} | {'USDA':>9} | {'DB':>9} | {'oran':>7} |")
    print("-" * 96)
    for o in sorted(oranlar, key=lambda x: x["oran"]):
        isaret = " <<" if o["aykiri"] else ""
        print(
            f"{o['ad'][:48]:<48} | {o['usda_kcal']:>9} | {o['db_kcal']:>9} | "
            f"{o['oran']:>7} |{isaret}"
        )

    un = sonuc["unmatched_sayaci"]
    print()
    print("=" * 96)
    print(f"EK) ÇÖZÜLEMEYEN MALZEMELER (frekansa göre, {len(un)} ayrık ad)")
    print("=" * 96)
    for ad, adet in un.most_common():
        print(f"{adet:>4}  {ad}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tarif veri bütünlüğü ölçümü (salt okunur)."
    )
    parser.add_argument(
        "--db-path",
        default="healmenu.db",
        help="Veritabanı dosya yolu (varsayılan: healmenu.db)",
    )
    args = parser.parse_args()

    sonuc = analyze(args.db_path)
    rapor_yaz(sonuc)
    yol = _yaz_csv(sonuc["satirlar"])
    print()
    print(f"[CSV] {yol}")


if __name__ == "__main__":
    main()
