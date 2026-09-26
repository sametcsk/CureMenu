"""Kurucu kararı 27.09 B3: hazırlanışta servis edilen süt ürünü malzeme listesine eklenir.

İki doğrulanmış tarif hazırlanışında süt ürünüyle servis eder ama malzeme listesinde bu ürün yoktur;
tarif yolu yalnız malzeme listesine baktığı için süt/krema profilleri bu tarifleri engellemiyordu.
Kısıtlama yönünde düzeltme (tur=tarif_veri_duzeltmesi, yon=kisitlama, onaylayan=kurucu,
gerekli_uzman=diyetisyen).

Idempotent: malzeme zaten varsa satıra dokunmaz. Hazırlanış beklenen servis ifadesini içermiyorsa
(yanlış/değişmiş tarif) o satırı atlar ve raporlar. Varsayılan dry-run; --apply önce yedek alır.

    python scripts/fix_recipe_servis_malzemeleri.py                    # dry-run, DB'ye yazmaz
    python scripts/fix_recipe_servis_malzemeleri.py --apply [--db-path P]

Canlı veri: bu script kurucu onayıyla elle çalıştırılır. Ardından fikstür
(`python -m tests.safety_gate.update_baseline --refresh-fixture --reason "kurucu kararı 27.09 B3"`)
ve provenans kaydı güncellenir.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

DUZELTMELER = (
    {"recipe_id": "tiktok_7592690760227605767", "ad": "Fit Tiramisu Topları",
     "hazirlanis_ifadesi": "krema ile birlikte servis edin",
     "malzeme": {"ad": "krema (servis)", "ham_ad": "krema (servis)", "miktar": "servis için"}},
    {"recipe_id": "tiktok_7674295502740933906", "ad": "Ev Yapımı Coco Pops",
     "hazirlanis_ifadesi": "süt veya yoğurt ile servis yapın",
     "malzeme": {"ad": "süt veya yoğurt (servis)", "ham_ad": "süt veya yoğurt (servis)", "miktar": "servis için"}},
)

PROVENANS_KAYDI = {
    "tur": "tarif_veri_duzeltmesi", "yon": "kisitlama", "onaylayan": "kurucu", "onay_turu": "gecici_kisitlama",
    "uzman_onayi": "bekliyor", "gerekli_uzman": "diyetisyen", "yetki_alani": "TR",
    "gerekce": "kurucu kararı 27.09 B3: hazırlanışta servis edilen süt ürünü malzeme listesinde yoktu",
}


def _varsayilan_db() -> str:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.config import settings

    return settings.CUREMENU_DB_PATH


def planla(conn: sqlite3.Connection) -> list[dict]:
    """Her düzeltme için durum: 'eklenecek' | 'zaten_var' | 'tarif_yok' | 'hazirlanis_uyusmuyor'."""
    plan = []
    for d in DUZELTMELER:
        satir = conn.execute("SELECT malzemeler_json, hazirlanis FROM verified_recipes WHERE recipe_id = ?",
                             (d["recipe_id"],)).fetchone()
        if satir is None:
            plan.append({**d, "durum": "tarif_yok"})
            continue
        malzemeler = json.loads(satir[0] or "[]")
        if any(isinstance(m, dict) and m.get("ham_ad") == d["malzeme"]["ham_ad"] for m in malzemeler):
            plan.append({**d, "durum": "zaten_var"})
        elif d["hazirlanis_ifadesi"].casefold() not in (satir[1] or "").casefold():
            plan.append({**d, "durum": "hazirlanis_uyusmuyor"})
        else:
            plan.append({**d, "durum": "eklenecek", "yeni_json": json.dumps([*malzemeler, d["malzeme"]],
                                                                            ensure_ascii=False)})
    return plan


def uygula(db_yolu: str, *, apply: bool = False, yedek_dizini: str | None = None) -> dict:
    conn = sqlite3.connect(db_yolu)
    try:
        plan = planla(conn)
        eklenecek = [p for p in plan if p["durum"] == "eklenecek"]
        yedek = None
        if apply and eklenecek:
            yedek_dizini = yedek_dizini or os.path.join(".tmp", "backups")
            os.makedirs(yedek_dizini, exist_ok=True)
            yedek = os.path.join(yedek_dizini, "backup_servis_malzemeleri_"
                                 f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.db")
            with sqlite3.connect(yedek) as hedef:
                conn.backup(hedef)
            with conn:
                conn.executemany("UPDATE verified_recipes SET malzemeler_json = ? WHERE recipe_id = ?",
                                 [(p["yeni_json"], p["recipe_id"]) for p in eklenecek])
    finally:
        conn.close()
    return {"apply": apply, "yedek": yedek, "plan": [{k: p[k] for k in ("recipe_id", "ad", "durum")} for p in plan],
            "guncellenen": len(eklenecek) if apply else 0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Kurucu kararı 27.09 B3: servis süt ürünü malzeme düzeltmesi")
    ap.add_argument("--apply", action="store_true", help="DB'ye yazar (önce yedek alır); varsayılan dry-run")
    ap.add_argument("--db-path", default=None)
    args = ap.parse_args(argv)
    sonuc = uygula(args.db_path or _varsayilan_db(), apply=args.apply)
    for p in sonuc["plan"]:
        print(f"{p['recipe_id']} {p['ad']}: {p['durum']}")
    print(f"{'APPLY' if args.apply else 'DRY-RUN'}: güncellenen {sonuc['guncellenen']}"
          + (f", yedek {sonuc['yedek']}" if sonuc["yedek"] else ""))
    return 0 if all(p["durum"] in ("eklenecek", "zaten_var") for p in sonuc["plan"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
