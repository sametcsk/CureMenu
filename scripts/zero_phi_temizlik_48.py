"""Görev 48: `decision_events.metadata` geçmiş kayıtlarını sıfır-PHI izin listesinden (`kalici_metadata`) geçirir.

Varsayılan KURU koşudur (hiçbir şey yazmaz, yalnız sayı basar). Yazmak için `--apply` + `--yedek-dizin` zorunludur.
`--apply` tek bağlantıda `BEGIN IMMEDIATE` yazma kilidini alır; kilit altında yedek alınır ve doğrulanır, satırlar
yine kilit altında okunup yazılır (yedek ile yazma arasında başka yazım giremez). Yedek doğrulanmazsa ya da
"bekleyen klinik inceleme" KPI sayısı değişecekse HİÇBİR satır değişmez (geri alma).

Kullanım (ayrıntı: docs/operasyon/zero_phi_temizlik_48.md):
    python -m scripts.zero_phi_temizlik_48                                  # kuru koşu, CUREMENU_DB_PATH
    python -m scripts.zero_phi_temizlik_48 --db healmenu.db                 # kuru koşu, belirli dosya
    python -m scripts.zero_phi_temizlik_48 --db healmenu.db --apply --yedek-dizin backups
Çıktı yalnız sayı ve alan ADI basar; metadata içeriği asla basılmaz.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from src.governance.events import kalici_metadata
from src.governance.kpi import _contains_pending_clinical_review


def _plan(conn: sqlite3.Connection) -> tuple[list[tuple[int, str]], dict]:
    """Değişecek satırlar [(rowid, yeni_json)] ve özet (sayılar + düşecek alan ADLARI + KPI önce/sonra)."""
    degisen, tur, alan = [], Counter(), Counter()
    bekleyen_once = bekleyen_sonra = toplam = 0
    for rowid, olay_turu, ham in conn.execute("SELECT rowid, event_type, metadata FROM decision_events"):
        toplam += 1
        try:
            eski = json.loads(ham or "{}")
        except json.JSONDecodeError:
            eski = None
        if not isinstance(eski, dict):
            # Çözülemeyen/biçimsiz metadata içerik taşıyabilir: fail-closed, sayaçla değiştirilir.
            yeni, dusen = {"dropped_field_count": 1}, ["<cozulemeyen_metadata>"]
            eski = {}
        else:
            yeni = kalici_metadata(eski)
            dusen = sorted(k for k in eski if k not in yeni)
        bekleyen_once += _contains_pending_clinical_review(eski)
        bekleyen_sonra += _contains_pending_clinical_review(yeni)
        if not dusen and all(eski.get(k) == v for k, v in yeni.items() if k != "dropped_field_count"):
            continue  # zaten temiz: yalnız sayaç alanı eklemek için satır yeniden yazılmaz
        degisen.append((rowid, json.dumps(yeni, ensure_ascii=False)))
        tur[olay_turu] += 1
        alan.update(dusen)
    ozet = {"toplam_satir": toplam, "degisecek_satir": len(degisen),
            "olay_turune_gore": dict(sorted(tur.items())), "dusecek_alan_adlari": dict(sorted(alan.items())),
            "bekleyen_klinik_inceleme_once": bekleyen_once, "bekleyen_klinik_inceleme_sonra": bekleyen_sonra}
    return degisen, ozet


def _yedekle(conn: sqlite3.Connection, yedek_dizin: Path) -> Path:
    """Kilit altındaki bağlantıdan tutarlı kopya + bütünlük/satır denetimi. Her hatada yarım kopya silinir."""
    yedek_dizin.mkdir(parents=True, exist_ok=True)
    hedef = yedek_dizin / f"healmenu-oncesi-gorev48-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.db"
    if hedef.exists():
        raise RuntimeError("yedek dosyası zaten var; üzerine yazılmaz")
    try:
        # Aynı bağlantıdan backup, kendi IMMEDIATE kilidinde sonsuz BUSY döngüsüne giriyordu (Görev 48 kök neden).
        # Kilidi `conn` tutar; henüz yazım yok, ayrı okuyucunun anlık görüntüsü kilitli durumla aynıdır.
        db_yolu = conn.execute("PRAGMA database_list").fetchone()[2]
        okuyucu = sqlite3.connect(f"file:{Path(db_yolu).as_posix()}?mode=ro", uri=True, timeout=30)
        try:
            kopya = sqlite3.connect(str(hedef))
            try:
                okuyucu.backup(kopya)
                sonuc = kopya.execute("PRAGMA integrity_check").fetchone()[0]
                satir = kopya.execute("SELECT COUNT(*) FROM decision_events").fetchone()[0]
            finally:
                kopya.close()  # unlink'ten önce kapanır (Windows açık tanıtıcı)
        finally:
            okuyucu.close()
        asil = conn.execute("SELECT COUNT(*) FROM decision_events").fetchone()[0]
        if sonuc != "ok" or satir != asil:
            raise RuntimeError("yedek doğrulanamadı (bütünlük/satır sayısı); temizlik yapılmadı")
    except BaseException:
        hedef.unlink(missing_ok=True)
        raise
    return hedef


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", help="SQLite dosyası (varsayılan: CUREMENU_DB_PATH)")
    p.add_argument("--apply", action="store_true", help="yaz (yedek zorunlu)")
    p.add_argument("--yedek-dizin", help="--apply için zorunlu: temizlik öncesi kopyanın yazılacağı dizin")
    a = p.parse_args(argv)

    if a.db:
        db = Path(a.db)
    else:
        from src.config import settings
        db = Path(settings.CUREMENU_DB_PATH)
    if not db.is_file():
        print(json.dumps({"hata": "veritabanı dosyası bulunamadı"}, ensure_ascii=False))
        return 2
    if a.apply and not a.yedek_dizin:
        print(json.dumps({"hata": "--apply için --yedek-dizin zorunlu; hiçbir şey yazılmadı"}, ensure_ascii=False))
        return 2

    if not a.apply:
        conn = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
        try:
            print(json.dumps({"kip": "kuru_kosu", **_plan(conn)[1]}, ensure_ascii=False))
        finally:
            conn.close()
        return 0

    conn = sqlite3.connect(str(db), isolation_level=None, timeout=30)
    try:
        conn.execute("BEGIN IMMEDIATE")  # başka yazıcı yedek ile yazma arasına giremez
        try:
            yedek = _yedekle(conn, Path(a.yedek_dizin))
            degisen, ozet = _plan(conn)
            if ozet["bekleyen_klinik_inceleme_once"] != ozet["bekleyen_klinik_inceleme_sonra"]:
                raise RuntimeError("bekleyen klinik inceleme KPI sayısı değişecekti; temizlik yapılmadı")
            conn.executemany("UPDATE decision_events SET metadata = ? WHERE rowid = ?",
                             [(yeni, rowid) for rowid, yeni in degisen])
            kalan = len(_plan(conn)[0])
            if kalan:
                raise RuntimeError("uygulama sonrası temizlenmemiş satır kaldı; geri alındı")
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:  # başarısız ROLLBACK asıl hatayı örtmesin
                conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()
    print(json.dumps({"kip": "uygulandi", "yedek": yedek.name, "guncellenen_satir": len(degisen),
                      "kalan_degisecek_satir": 0, "bekleyen_klinik_inceleme": ozet["bekleyen_klinik_inceleme_sonra"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
