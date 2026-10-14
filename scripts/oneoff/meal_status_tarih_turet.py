"""Görev 23c: tarihsiz (eski_kayit) meal_status ve budget_portions satırlarına tarih türetir. Varsayılan KURU çalıştırma.

Kural (çalışma zamanının eski `yedim_bu_tarih_icin_mi` eşlemesinin kalıcı hâli): işaret, `updated_at`
gününden en çok 6 gün önceki, plan günü (`gun_indeksi`) satırın `gun`üne eşit TEK tarihe aittir.
Belirsizlikte tarih YAZILMAZ (NULL + eski_kayit kalır):
- plan_yok: satırın plan_ref'ine ait kayıtlı plan yok (gün adları bilinmiyor);
- damga_okunamadi: updated_at ISO değil;
- eslesme_yok: 7 günlük pencerede bu güne düşen tarih yok/birden çok;
- saat_dilimi_belirsiz: damga yerel saat ve UTC olarak okununca farklı tarih çıkıyor;
- cakisma: aynı (plan_ref, tarih, öğün) için zaten satır var.
Besin kopyası YAZILMAZ (işaret anındaki değer bilinmiyor); bütçe aynı plandaysa canlı değeri kullanır.

    python scripts/oneoff/meal_status_tarih_turet.py --db healmenu.db           # kuru
    python scripts/oneoff/meal_status_tarih_turet.py --db healmenu.db --apply   # yazar

Ekrana yalnız sayılar; satır ayrıntısı (id + neden, kişi verisi yok) --rapor dosyasına.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.budget.durum import gun_indeksi  # noqa: E402
from src.db.meal_status import plan_ref  # noqa: E402

_TZ = ZoneInfo("Europe/Istanbul")


def _pencere_tarihi(plan: dict, gun: int, damga_gunu: date) -> date | None:
    adaylar = [t for t in (damga_gunu - timedelta(days=i) for i in range(7)) if gun_indeksi(plan, t) == gun]
    return adaylar[0] if len(adaylar) == 1 else None


def tarih_turet(plan: dict | None, gun: int, updated_at: str | None) -> tuple[str | None, str]:
    """(tarih ISO | None, neden). Neden 'turetilen' ise tarih doludur."""
    if plan is None:
        return None, "plan_yok"
    try:
        an = datetime.fromisoformat(updated_at or "")
    except ValueError:
        return None, "damga_okunamadi"
    if an.tzinfo is not None:
        an = an.astimezone(_TZ).replace(tzinfo=None)
        yorumlar = {an.date()}
    else:
        # Naive damga: yerel (İstanbul) mi UTC mi bilinmiyor; iki okuma aynı tarihi vermeli.
        yorumlar = {an.date(), an.replace(tzinfo=timezone.utc).astimezone(_TZ).date()}
    sonuclar = {_pencere_tarihi(plan, gun, g) for g in yorumlar}
    if None in sonuclar:
        return None, "eslesme_yok"
    if len(sonuclar) > 1:
        return None, "saat_dilimi_belirsiz"
    return sonuclar.pop().isoformat(), "turetilen"


def _planlar(conn: sqlite3.Connection) -> dict[tuple[str, str, str], dict]:
    planlar = {}
    for account_id, target_key, data_json in conn.execute(
        "SELECT account_id, target_key, data_json FROM saved_artifacts WHERE artifact_type = 'weekly_plan'"
    ):
        try:
            plan = json.loads(data_json)["plan"]
        except (TypeError, ValueError, KeyError):
            continue
        if isinstance(plan, dict):
            planlar[(account_id, target_key, plan_ref(plan))] = plan
    return planlar


# Tablo -> satır kimliği kolonu, gereken göç. Aynı kural iki tabloya: öğün işareti ve onaylı porsiyon oranı.
_TABLOLAR = {"meal_status": ("id", "20261014_0018"), "budget_portions": ("rowid", "20261014_0019")}


def _kararlar(conn: sqlite3.Connection, tablo: str, kimlik: str, planlar: dict) -> list[tuple[int, str | None, str]]:
    satirlar = conn.execute(
        f"SELECT {kimlik}, account_id, target_key, plan_ref, gun, ogun, updated_at FROM {tablo} "
        f"WHERE tarih IS NULL AND tarih_kaynagi = 'eski_kayit' ORDER BY {kimlik}"
    ).fetchall()
    dolu = {tuple(r) for r in conn.execute(
        f"SELECT account_id, target_key, plan_ref, tarih, ogun FROM {tablo} WHERE tarih IS NOT NULL")}
    kararlar = []
    for id_, account_id, target_key, ref, gun, ogun, updated_at in satirlar:
        tarih, neden = tarih_turet(planlar.get((account_id, target_key, ref)), gun, updated_at)
        if tarih is not None and (account_id, target_key, ref, tarih, ogun) in dolu:
            tarih, neden = None, "cakisma"
        if tarih is not None:
            dolu.add((account_id, target_key, ref, tarih, ogun))
        kararlar.append((id_, tarih, neden))
    return kararlar


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--rapor", default=".tmp/reports/gorev23c/meal_status_tarih_turet.txt")
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    for tablo, (_, goc) in _TABLOLAR.items():
        if "tarih" not in {r[1] for r in conn.execute(f"PRAGMA table_info({tablo})")}:
            print(f"HATA: {tablo}.tarih yok; önce alembic upgrade {goc}")
            return 2
    planlar = _planlar(conn)
    sonuc = {tablo: _kararlar(conn, tablo, kimlik, planlar) for tablo, (kimlik, _) in _TABLOLAR.items()}

    rapor_satirlari = []
    for tablo, kararlar in sonuc.items():
        sayac = Counter(n for _, _, n in kararlar)
        print(f"{tablo} eski_kayit satir: {len(kararlar)}")
        print(f"  turetilen: {sayac.get('turetilen', 0)}")
        print(f"  NULL kalan: {len(kararlar) - sayac.get('turetilen', 0)} " + json.dumps(
            {k: v for k, v in sorted(sayac.items()) if k != 'turetilen'}, ensure_ascii=False))
        rapor_satirlari += ["\t".join((tablo, str(i), t or "-", n)) + "\n" for i, t, n in kararlar]
    rapor = Path(args.rapor)
    rapor.parent.mkdir(parents=True, exist_ok=True)
    rapor.write_text("".join(rapor_satirlari), encoding="utf-8")
    print(f"rapor: {rapor}")

    if not args.apply:
        print("KURU CALISTIRMA: hicbir sey yazilmadi")
        return 0
    with conn:
        for tablo, kararlar in sonuc.items():
            kimlik = _TABLOLAR[tablo][0]
            for id_, tarih, _ in kararlar:
                if tarih is not None:
                    conn.execute(
                        f"UPDATE {tablo} SET tarih = ?, tarih_kaynagi = 'turetilen' "
                        f"WHERE {kimlik} = ? AND tarih IS NULL AND tarih_kaynagi = 'eski_kayit'",
                        (tarih, id_),
                    )
    print("YAZILDI: " + ", ".join(f"{t} {sum(1 for _, x, _ in k if x)}" for t, k in sonuc.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
