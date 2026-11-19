"""Görev 79: `tarif_disa_aktar.py` çıktısını sunucu veritabanındaki `verified_recipes` tablosuna aktarır.

Varsayılan KURU çalışma (yazmaz); `--apply` ile yazar. `INSERT OR IGNORE`: tekrar çalıştırmak çift kayıt üretmez,
var olan satırı DEĞİŞTİRMEZ. Girdi yalnız `verified_recipes` olabilir; hedefte olmayan sütun ya da zorunlu sütun
eksikliği varsa HİÇBİR ŞEY yazılmaz. `icerik_kaynagi` olduğu gibi korunur.
Kullanım: python scripts/tarif_ice_aktar.py --db-path <db> --girdi tarif_aktarim.json [--apply]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

TABLO = "verified_recipes"


def _hata(mesaj: str) -> int:
    print(f"HATA: {mesaj}", file=sys.stderr)
    return 2


def ice_aktar(db_yolu: Path, girdi: Path, uygula: bool) -> int:
    veri = json.loads(girdi.read_text(encoding="utf-8"))
    if veri.get("tablo") != TABLO:
        return _hata(f"girdi tablosu {TABLO} değil")
    kolonlar = list(veri.get("kolonlar") or [])
    satirlar = list(veri.get("satirlar") or [])

    baglanti = sqlite3.connect(db_yolu)
    try:
        hedef = {s[1]: s for s in baglanti.execute(f"PRAGMA table_info({TABLO})")}
        if not hedef:
            return _hata(f"hedefte {TABLO} tablosu yok (önce alembic upgrade head)")
        bilinmeyen = sorted(set(kolonlar) - set(hedef))
        if bilinmeyen:
            return _hata("hedefte olmayan sütun: " + ", ".join(bilinmeyen))
        zorunlu = {ad for ad, s in hedef.items() if s[3] and s[4] is None and not s[5]}
        eksik = sorted(zorunlu - set(kolonlar))
        if eksik:
            return _hata("girdide zorunlu sütun yok: " + ", ".join(eksik))
        for satir in satirlar:
            if set(satir) != set(kolonlar):
                return _hata("satır sütunları 'kolonlar' ile uyuşmuyor")

        once = baglanti.execute(f"SELECT COUNT(*) FROM {TABLO}").fetchone()[0]
        if uygula:
            sorgu = f"INSERT OR IGNORE INTO {TABLO} ({', '.join(kolonlar)}) VALUES ({', '.join('?' * len(kolonlar))})"
            with baglanti:
                baglanti.executemany(sorgu, [tuple(s[k] for k in kolonlar) for s in satirlar])
            sonra = baglanti.execute(f"SELECT COUNT(*) FROM {TABLO}").fetchone()[0]
            print(f"girdi {len(satirlar)}, eklenen {sonra - once}, zaten vardı {len(satirlar) - (sonra - once)}, toplam {sonra}")
        else:
            var = {r[0] for r in baglanti.execute(f"SELECT recipe_id FROM {TABLO}")}
            yeni = sum(1 for s in satirlar if s["recipe_id"] not in var)
            print(f"KURU ÇALIŞMA: girdi {len(satirlar)}, eklenecek {yeni}, zaten var {len(satirlar) - yeni}; yazmak için --apply")
    finally:
        baglanti.close()
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ayri = argparse.ArgumentParser(description=__doc__)
    ayri.add_argument("--db-path", type=Path, required=True)
    ayri.add_argument("--girdi", type=Path, required=True)
    ayri.add_argument("--apply", action="store_true")
    args = ayri.parse_args()
    return ice_aktar(args.db_path, args.girdi, args.apply)


if __name__ == "__main__":
    sys.exit(main())
