"""Doğrulanmış tariflerin sodyum/potasyum/fosfor değerini deterministik motorla yeniden hesaplar (Görev 23a-2).

Varsayılan KURU ÇALIŞTIRMADIR: hiçbir şey yazmaz; özet ekrana, tam liste CSV'ye gider. `--apply` yalnız kurucu
onayından sonra kullanılır (önce yedek!).

Kurallar
- Sayıları LLM üretmez. `llm_estimate` kaynaklı tariflerin eski kalori/makro/sodyum sayıları OKUNMAZ ve DEĞİŞTİRİLMEZ;
  yalnız malzeme listesinden motorun TAM çözebildiği tariflerin K/P/Na'sı yazılır (sodyum yalnız boşsa).
- Tam çözülmeyen (yaklaşık/kısmi) tarifte K/P/Na YAZILMAZ: bilinmiyor kalır (0 değil, alt sınır da değil).
- Aykırı değer (porsiyon başı Na > 2000 mg, K > 2000 mg, P > 1000 mg ya da 0 < değer < 1) ve katalog eşleme farkı
  (`ad` ≠ `ham_ad`: yanlış malzemeden hesap riski) YAZILMAZ; incelemeye listelenir.
- `besin_kaynagi` (kalori/makro kaynağı) DEĞİŞMEZ; K/P/Na kaynağı ayrı `mineral_kaynagi` kolonuna yazılır (kurucu kararı A).

Kullanım:
    python scripts/backfill_recipe_minerals.py --db .tmp/kopya.db --rapor .tmp/reports/gorev23a2_backfill_kuru.csv
    python scripts/backfill_recipe_minerals.py --db healmenu.db --apply        # onay + yedek sonrası
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
import unicodedata
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.quality.nutrition import calculate_recipe_nutrition  # noqa: E402

USDA_KAYNAGI = "usda_sr_legacy_v1"
MINERAL_KAYNAGI = "usda_sr_legacy_v1"  # K/P/Na kaynağı; `besin_kaynagi` (kalori/makro) bu betikte DEĞİŞMEZ
ESIKLER = {"sodyum_mg": 2000.0, "potasyum_mg": 2000.0, "fosfor_mg": 1000.0}  # porsiyon başı


class MineralBackfillHatasi(RuntimeError):
    """DB beklenen şemada değil (0017 uygulanmamış)."""


def _katla(metin: str) -> str:
    return unicodedata.normalize("NFKD", (metin or "").casefold()).encode("ascii", "ignore").decode()


def _katalog_farklari(malzemeler: list) -> list[str]:
    """`ham_ad` hiç yoksa motor kataloğun GENEL adına (`ad`) düşer: eşleme doğrulanamaz -> yazılmaz.

    `ad` ≠ `ham_ad` TEK BAŞINA sorun DEĞİLDİR (Görev 24a kök neden): motor `ham_ad`'ı kullanır ve kendi USDA kaydına çözer
    ya da çözemez (bilinmiyor); katalog adına inmez (src/quality/nutrition.py `_extract_ingredient_and_amount`)."""
    farklar = []
    for m in malzemeler:
        if not isinstance(m, dict) or not m.get("ham_ad"):
            farklar.append(f"{m.get('ad') if isinstance(m, dict) else m}: ham_ad yok")
    return farklar


def _aykiri_mi(deger: float | None, esik: float, sifir_supheli: bool = False) -> bool:
    """Eşik üstü, (0, 1) arası; K/P için tam 0 da şüpheli (gerçek bir yemekte K/P sıfır olmaz)."""
    return deger is not None and (deger > esik or 0 < deger < 1 or (sifir_supheli and deger == 0))


def hesapla(conn: sqlite3.Connection) -> list[dict]:
    """Her aktif tarif için motor sonucu + karar. DB'ye YAZMAZ."""
    kolonlar = {r[1] for r in conn.execute("PRAGMA table_info(verified_recipes)")}
    if not {"potasyum_mg", "fosfor_mg", "mineral_kaynagi"} <= kolonlar:
        raise MineralBackfillHatasi("verified_recipes.potasyum_mg/fosfor_mg/mineral_kaynagi yok: önce alembic 0017")
    onbellek: dict = {}
    sonuc = []
    # LLM tariflerinin sayısal kolonları BİLEREK seçilmez: yalnız kimlik, malzeme ve kaynak okunur.
    for r in conn.execute(
        "SELECT recipe_id, ad, malzemeler_json, porsiyon, besin_kaynagi, mineral_kaynagi FROM verified_recipes WHERE aktif = 1 ORDER BY recipe_id"
    ).fetchall():
        usda = r["besin_kaynagi"] == USDA_KAYNAGI
        try:
            malzemeler = json.loads(r["malzemeler_json"] or "[]")
        except (TypeError, ValueError):
            malzemeler = []
        motor = calculate_recipe_nutrition(malzemeler, r["porsiyon"], conn=conn, core_foods_cache=onbellek)
        durum = "tam" if motor.tam_hesaplandi else ("yaklasik" if motor.yaklasik else "cozulemedi")
        farklar = _katalog_farklari(malzemeler)
        degerler = {"sodyum_mg": motor.sodyum_mg, "potasyum_mg": motor.potasyum_mg, "fosfor_mg": motor.fosfor_mg}
        aykirilar = [k for k, e in ESIKLER.items() if _aykiri_mi(degerler[k], e, sifir_supheli=k != "sodyum_mg")]
        # ESKİ değerler yalnız MOTOR kaynaklı satırlarda okunur (usda tarif ya da önceki backfill'in yazdığı mineral kolonları);
        # LLM tahminli kalori/makro/sodyum asla okunmaz.
        onceki_motor = usda or r["mineral_kaynagi"] is not None
        eski = {"kalori": None, "sodyum_mg": None, "potasyum_mg": None, "fosfor_mg": None}
        if onceki_motor:
            # Motor kaynaklı (usda) satırda kalori/sodyum okunur; LLM tarifinde SODYUM/KALORİ OKUNMAZ (LLM tahmini olabilir),
            # yalnız K/P (LLM'in hiç yazmadığı kolonlar) okunur.
            kolon = "kalori, sodyum_mg, potasyum_mg, fosfor_mg" if usda else "NULL, NULL, potasyum_mg, fosfor_mg"
            satir = conn.execute(f"SELECT {kolon} FROM verified_recipes WHERE recipe_id = ?", (r["recipe_id"],)).fetchone()
            eski = dict(zip(("kalori", "sodyum_mg", "potasyum_mg", "fosfor_mg"), satir))
        eski_na = eski["sodyum_mg"]
        yazilir = durum == "tam" and not aykirilar and not farklar
        # SIKILAŞMA her zaman yazılır: motor sodyumu artık bilinmiyor sayıyor ama kayıtta eski (daha düşük/yanlış) sodyum var.
        # usda: kayıttaki sodyum motorun eski hesabıdır, okunur. LLM satırı: sodyum okunmaz; motor "bilinmiyor" diyorsa NULL'lanır.
        # `durum` ne olursa olsun (kısmi/yaklaşık/çözülemez dahil) motor sodyumu bilinmiyorsa eski değer temizlenir.
        sodyum_temizle = onceki_motor and motor.sodyum_mg is None and (eski_na is not None if usda else True)
        sonuc.append({
            "recipe_id": r["recipe_id"], "ad": r["ad"], "kaynak": r["besin_kaynagi"] if usda else "llm_estimate/diger",
            "durum": durum, "yazilir": yazilir, "aykirilar": aykirilar, "katalog_farki": farklar, "eski_sodyum_mg": eski_na,
            "onceki_motor": onceki_motor, "sodyum_temizle": sodyum_temizle,
            "eski_kalori": eski["kalori"], "eski_potasyum_mg": eski["potasyum_mg"], "eski_fosfor_mg": eski["fosfor_mg"],
            "yeni_kalori": motor.kalori,
            **degerler, "detay": motor.besin_detay_json,
            "kapsama": motor.kapsama_orani,
        })
    return sonuc


def uygula(conn: sqlite3.Connection, sonuclar: list[dict]) -> int:
    """Tek işlemde yazar: LLM tariflerinde yalnız K/P ve BOŞ sodyum; motor kaynaklılarda ayrıca besin_detay_json."""
    yazilan = 0
    with conn:
        for s in sonuclar:
            if s["sodyum_temizle"] and not s["yazilir"]:
                # Aykırı/ham_ad'sız olsa da sıkılaşma yazılır: eski sodyum motorun artık "bilinmiyor" saydığı değerdir.
                # Tam çözülmeyen satırda önceki K/P de bayattır: bilinmiyor'a çekilir.
                conn.execute(
                    "UPDATE verified_recipes SET sodyum_mg = NULL, potasyum_mg = CASE WHEN ? THEN potasyum_mg ELSE NULL END, "
                    "fosfor_mg = CASE WHEN ? THEN fosfor_mg ELSE NULL END WHERE recipe_id = ?",
                    (s["durum"] == "tam", s["durum"] == "tam", s["recipe_id"]),
                )
                yazilan += 1
                continue
            if not s["yazilir"]:
                continue
            if s["kaynak"] == USDA_KAYNAGI:
                # Motor kaynaklı: sodyum motorun değeridir (bilinmiyorsa NULL); eski değer motorun eski (gevşek) hesabıdır.
                conn.execute(
                    "UPDATE verified_recipes SET sodyum_mg = ?, potasyum_mg = ?, fosfor_mg = ?, besin_detay_json = ?, mineral_kaynagi = ? WHERE recipe_id = ?",
                    (s["sodyum_mg"], s["potasyum_mg"], s["fosfor_mg"], json.dumps(s["detay"], ensure_ascii=False), MINERAL_KAYNAGI, s["recipe_id"]),
                )
            elif s["onceki_motor"]:  # önceki backfill'in yazdığı satır: motor değeriyle eşitlenir (bilinmiyorsa NULL)
                conn.execute(
                    "UPDATE verified_recipes SET sodyum_mg = ?, potasyum_mg = ?, fosfor_mg = ?, mineral_kaynagi = ? WHERE recipe_id = ?",
                    (s["sodyum_mg"], s["potasyum_mg"], s["fosfor_mg"], MINERAL_KAYNAGI, s["recipe_id"]),
                )
            else:
                conn.execute(
                    "UPDATE verified_recipes SET sodyum_mg = COALESCE(sodyum_mg, ?), potasyum_mg = ?, fosfor_mg = ?, mineral_kaynagi = ? WHERE recipe_id = ?",
                    (s["sodyum_mg"], s["potasyum_mg"], s["fosfor_mg"], MINERAL_KAYNAGI, s["recipe_id"]),
                )
            yazilan += 1
    return yazilan


def ozet(sonuclar: list[dict]) -> dict:
    sayac = Counter()
    for s in sonuclar:
        k = "usda" if s["kaynak"] == USDA_KAYNAGI else "llm"
        sayac[f"{k}_toplam"] += 1
        sayac[f"{k}_{s['durum']}"] += 1
        if s["yazilir"]:
            sayac[f"{k}_yazilacak"] += 1
        if s["aykirilar"]:
            sayac[f"{k}_aykiri"] += 1
        if s["katalog_farki"]:
            sayac[f"{k}_katalog_farki"] += 1
        if k == "usda" and s["eski_sodyum_mg"] is not None and s["sodyum_mg"] is not None and abs(s["eski_sodyum_mg"] - s["sodyum_mg"]) > 1:
            sayac["usda_sodyum_degisen"] += 1
    return dict(sorted(sayac.items()))


def rapor_yaz(sonuclar: list[dict], yol: str) -> None:
    os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
    alanlar = ["recipe_id", "ad", "kaynak", "durum", "yazilir", "sodyum_temizle", "kapsama", "eski_kalori", "yeni_kalori",
               "eski_sodyum_mg", "sodyum_mg", "eski_potasyum_mg", "potasyum_mg", "eski_fosfor_mg", "fosfor_mg",
               "aykirilar", "katalog_farki"]
    with open(yol, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=alanlar, extrasaction="ignore")
        w.writeheader()
        for s in sonuclar:
            w.writerow({**s, "aykirilar": ";".join(s["aykirilar"]), "katalog_farki": ";".join(s["katalog_farki"])})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--rapor", default=".tmp/reports/gorev23a2_backfill_kuru.csv")
    ap.add_argument("--apply", action="store_true", help="yaz (varsayılan: kuru çalıştırma)")
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        sonuclar = hesapla(conn)
        rapor_yaz(sonuclar, args.rapor)
        print(json.dumps(ozet(sonuclar), ensure_ascii=False, indent=1))
        if args.apply:
            print("yazilan:", uygula(conn, sonuclar))
        else:
            print("KURU ÇALIŞTIRMA: hiçbir şey yazılmadı. Rapor:", args.rapor)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
