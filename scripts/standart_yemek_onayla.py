"""Standart yemeği ETKİNLEŞTİRİR (taslak -> onayli); yalnız data/standart_yemekler.json'u günceller (git ile izlenir). Görev 24b.

    python scripts/standart_yemek_onayla.py --id simit --onaylayan "Dyt. Ad Soyad"
    python scripts/standart_yemek_onayla.py --id simit --onaylayan "Dyt. Ad Soyad" --tarih 2026-10-09 --dosya data/standart_yemekler.json

Onay, yemeğin O ANKİ gramajlarını/tuzunu onaylar; sonradan malzeme değişirse yemek yeniden onaylanmalıdır
(`standart_yemek_excel_oku.py` değişen yemeği otomatik 'taslak'a döndürür). Onaylanmış yemek yeniden onaylanamaz.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.standart_yemek import VERI_YOLU, StandartYemekHatasi, dogrula  # noqa: E402


def yaz(dosya: Path, veri: dict) -> None:
    dogrula(veri)  # geçersiz veri DOSYAYA YAZILMAZ
    dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def onayla(dosya: Path, yemek_id: str, onaylayan: str, tarih: str | None = None, kod: str | None = None) -> dict:
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    yemek = next((y for y in veri["yemekler"] if y["id"] == yemek_id), None)
    if yemek is None:
        raise StandartYemekHatasi(f"yemek yok: {yemek_id!r}")
    if yemek["durum"] != "taslak":
        raise StandartYemekHatasi(f"{yemek_id!r} durumu {yemek['durum']!r}: yalnız 'taslak' onaylanabilir")
    if not onaylayan.strip():
        raise StandartYemekHatasi("onaylayan boş olamaz")
    if kod is not None:  # Excel'deki 'Sürüm kodu': incelenen içerik ile şimdiki içerik aynı mı
        from scripts.standart_yemek_excel import surum_kodu

        if kod != surum_kodu(yemek):
            raise StandartYemekHatasi(f"{yemek_id!r}: sürüm kodu uyuşmuyor (incelenen içerik değişmiş); onay REDDEDİLDİ")
    yemek.update(durum="onayli", onaylayan=onaylayan.strip(), onay_tarihi=tarih or date.today().isoformat(),
                 kaynak="standart ev tarifi; diyetisyen onaylı")
    yaz(dosya, veri)
    return yemek


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--onaylayan", required=True)
    ap.add_argument("--tarih", help="YYYY-MM-DD (varsayılan: bugün)")
    ap.add_argument("--dosya", default=str(VERI_YOLU))
    ap.add_argument("--kod", help="Excel'deki 'Sürüm kodu' (verilirse içerik değişmişse onay reddedilir; ÖNERİLİR)")
    a = ap.parse_args(argv)
    try:
        y = onayla(Path(a.dosya), a.id, a.onaylayan, a.tarih, a.kod)
    except (StandartYemekHatasi, ValueError) as e:
        print("HATA:", e, file=sys.stderr)
        return 1
    print(f"{y['id']}: onaylandı ({y['onaylayan']}, {y['onay_tarihi']}). Değişiklik git ile izlenir; commit etmeyi unutmayın.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
