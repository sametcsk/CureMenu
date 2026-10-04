"""Görev 20: serbest metin intoleransları seçim listesi id'sine göçürür.

- Listedeki id veya etikete (büyük/küçük harf duyarsız) birebir eşleşen -> id'ye çevrilir.
- Eşleşmeyen -> SİLİNMEZ; `notlar` alanının sonuna "Önceki intolerans girişi: <metin>" eklenir.
- Varsayılan KURU ÇALIŞMA: hiçbir şey yazmaz. `--apply` yazar ve önce geri alma dosyasını üretir.
- `--revert <dosya>` geri alma dosyasındaki özgün profil_data değerlerini geri yazar.
- Geri alma dosyası tam profil verisi (PHI) içerir: `.tmp/` altına yazın, paylaşmayın, işi bitince silin.
- Rapora yalnız sayılar ve eşleşmeyen metinler yazılır; hesap kimliği yazılmaz.

Kullanım:
  python -m scripts.intolerans_goc --db <kopya.db>                   # kuru çalıştırma
  python -m scripts.intolerans_goc --db <db> --apply --geri-alma <dosya.json>
  python -m scripts.intolerans_goc --db <db> --revert <dosya.json>
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from src.rules.registry import load_intolerance_options

ONEK = "Önceki intolerans girişi: "
TMP_DIZINI = (Path(__file__).resolve().parents[1] / ".tmp").resolve()  # .gitignore'da (*.tmp)


def _arama_tablosu() -> dict[str, str]:
    tablo: dict[str, str] = {}
    for secenek in load_intolerance_options().values():
        tablo[secenek["id"].casefold()] = secenek["id"]
        tablo[secenek["etiket"].casefold()] = secenek["id"]
    return tablo


def _uye_goc(uye: dict, tablo: dict[str, str], istatistik: dict, eslesmeyenler: list[str]) -> bool:
    mevcut = uye.get("intoleranslar")
    if not mevcut:
        return False
    istatistik["intoleransli_uye"] += 1
    yeni: list[str] = []
    tasinan: list[str] = []
    for deger in mevcut:
        metin = str(deger).strip()
        if not metin:
            continue
        secenek_id = tablo.get(metin.casefold())
        if secenek_id:
            if secenek_id not in yeni:
                yeni.append(secenek_id)
            istatistik["eslesen"] += 1
        else:
            tasinan.append(metin)
            eslesmeyenler.append(metin)
            istatistik["eslesmeyen"] += 1
    if yeni == mevcut and not tasinan:
        return False
    uye["intoleranslar"] = yeni
    if tasinan:
        notlar = (uye.get("notlar") or "").rstrip()
        ek = " ".join(f"{ONEK}{metin}" for metin in tasinan)
        uye["notlar"] = f"{notlar} {ek}".strip() if notlar else ek
    return True


def goc(conn: sqlite3.Connection, *, apply: bool, geri_alma: Path | None) -> dict:
    tablo = _arama_tablosu()
    istatistik = {"profil": 0, "degisen_profil": 0, "eslesen": 0, "eslesmeyen": 0, "bozuk_json": 0, "intoleransli_uye": 0}
    eslesmeyenler: list[str] = []
    guncellemeler: list[tuple[str, str, str]] = []  # (account_id, eski, yeni)
    for account_id, ham in conn.execute("SELECT account_id, profil_data FROM profiles").fetchall():
        istatistik["profil"] += 1
        try:
            veri = json.loads(ham or "{}")
        except json.JSONDecodeError:
            istatistik["bozuk_json"] += 1
            continue
        degisti = False
        uyeler = [veri.get("ana_kullanici"), *(veri.get("aile_uyeleri") or [])]
        for uye in uyeler:
            if isinstance(uye, dict) and _uye_goc(uye, tablo, istatistik, eslesmeyenler):
                degisti = True
        if degisti:
            istatistik["degisen_profil"] += 1
            guncellemeler.append((account_id, ham, json.dumps(veri, ensure_ascii=False)))
    if apply and guncellemeler:
        if geri_alma is None:
            raise SystemExit("--apply için --geri-alma dosya yolu zorunlu")
        if TMP_DIZINI not in geri_alma.resolve().parents:
            raise SystemExit(f"geri alma dosyası PHI içerir; yalnız {TMP_DIZINI} altına yazılabilir")
        geri_alma.parent.mkdir(parents=True, exist_ok=True)
        geri_alma.write_text(
            json.dumps({hesap: eski for hesap, eski, _ in guncellemeler}, ensure_ascii=False), encoding="utf-8"
        )
        with conn:
            for hesap, _, yeni in guncellemeler:
                conn.execute("UPDATE profiles SET profil_data = ? WHERE account_id = ?", (yeni, hesap))
    istatistik["eslesmeyen_metinler"] = sorted(set(eslesmeyenler), key=str.casefold)
    return istatistik


def geri_al(conn: sqlite3.Connection, geri_alma: Path) -> int:
    eskiler = json.loads(geri_alma.read_text(encoding="utf-8"))
    with conn:
        for hesap, eski in eskiler.items():
            conn.execute("UPDATE profiles SET profil_data = ? WHERE account_id = ?", (eski, hesap))
    return len(eskiler)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="SQLite dosyası (kuru çalıştırma için KOPYA kullanın)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--geri-alma", type=Path)
    ap.add_argument("--revert", type=Path)
    args = ap.parse_args()
    conn = sqlite3.connect(args.db)
    try:
        if args.revert:
            print(f"geri_alinan_profil={geri_al(conn, args.revert)}")
            return
        sonuc = goc(conn, apply=args.apply, geri_alma=args.geri_alma)
    finally:
        conn.close()
    print(f"mod={'UYGULANDI' if args.apply else 'KURU_CALISMA'}")
    for anahtar in ("profil", "intoleransli_uye", "degisen_profil", "eslesen", "eslesmeyen", "bozuk_json"):
        print(f"{anahtar}={sonuc[anahtar]}")
    print("eslesmeyen_metinler=" + json.dumps(sonuc["eslesmeyen_metinler"], ensure_ascii=False))


if __name__ == "__main__":
    main()
