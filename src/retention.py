"""Veri saklama (KVKK md.7): tek giriş noktası + uygulama içi günlük zamanlayıcı.

`uygula(apply=False)` kuru çalışmada yalnız sayar. Süreler aşağıdaki sabitlerde (kolay değişsin);
çevre değişkeniyle ayarlananlar `settings`'te. Hata/uygulama logları dosyaya yazılmaz (yalnız
stderr, bkz. `src/logger.py`); 90 günlük sınır platform log ayarıdır, burada silinecek dosya yok.
"""
import asyncio
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src import saat
from src.config import settings
from src.db.analytics import analytics_retention_summary_db
from src.db.privacy import retention_summary_db
from src.db.retention import (
    butce_oneri_retention_db,
    fotograf_retention_db,
    gecerli_hesap_idleri_db,
    yetim_hesap_retention_db,
)
from src.db.profiles import sifirlama_retention_db
from src.db.telemetry import GERI_BILDIRIM_SAKLAMA_GUN, geri_bildirim_retention_db, llm_usage_retention_db
from src.logger import get_logger, log_failure
from src.memory import delete_expired_user_memory, delete_orphan_user_memory

logger = get_logger(__name__)

# Sabit süreler (gün). Değiştirmek için yalnız bu satırlar.
FOTOGRAF_SAKLAMA_GUN = 7          # menü/buzdolabı/öğün fotoğrafı, yüklemeden sonra
LLM_USAGE_SAKLAMA_GUN = 365       # 12 ay
BUTCE_ONERI_SAKLAMA_GUN = 7       # günlük bütçe önerisi: süresi dolduktan (aynı gün sonu) 7 gün sonra silinir
SILINMIS_HESAP_EN_GEC_GUN = 30    # silinmiş hesabın artığı; günlük süpürme bunu garanti eder
LOG_SAKLAMA_GUN = 90              # bilgi: platform logları (dosya logu yok)
DONGU_SANIYE = 24 * 3600
YEDEK_SAKLAMA_GUN = 7             # günlük SQLite kopyası: son 7 gün (hesap silme artığı en çok bu kadar yedekte kalır)


def uygula(apply: bool = False, simdi: datetime | None = None) -> dict:
    """Tüm saklama kurallarını uygular (apply=False: yalnız sayar). Sayı raporu döner."""
    simdi = simdi or datetime.now(timezone.utc)

    def kesim(gun: int) -> str:
        return (simdi - timedelta(days=gun)).isoformat()

    genel = settings.CUREMENU_RETENTION_DAYS
    rapor = {
        "mode": "apply" if apply else "dry-run",
        "relational": retention_summary_db(kesim(genel), apply=apply),
        "analytics_events": analytics_retention_summary_db(
            kesim(settings.CUREMENU_ANALYTICS_RETENTION_DAYS), apply=apply
        ),
        "llm_usage": llm_usage_retention_db(kesim(LLM_USAGE_SAKLAMA_GUN), apply=apply),
        "mesaj_geri_bildirim": geri_bildirim_retention_db(kesim(GERI_BILDIRIM_SAKLAMA_GUN), apply=apply),
        "sifre_sifirlama": sifirlama_retention_db(kesim(7), apply=apply),  # süresi dolalı 7 gün
        "fotograflar": fotograf_retention_db(kesim(FOTOGRAF_SAKLAMA_GUN), apply=apply),
        "butce_oneriler": butce_oneri_retention_db(kesim(BUTCE_ONERI_SAKLAMA_GUN), apply=apply),
        "silinmis_hesap_satirlari": yetim_hesap_retention_db(apply=apply),
    }
    gecerli = gecerli_hesap_idleri_db()
    rapor["hafiza_sureli"] = delete_expired_user_memory(int(simdi.timestamp()) - genel * 86400, apply=apply)
    rapor["hafiza_silinmis_hesap"] = delete_orphan_user_memory(gecerli, apply=apply)
    rapor["sureler_gun"] = {
        "etkilesim_karar_hafiza": genel,
        "analytics_events": settings.CUREMENU_ANALYTICS_RETENTION_DAYS,
        "llm_usage": LLM_USAGE_SAKLAMA_GUN,
        "mesaj_geri_bildirim": GERI_BILDIRIM_SAKLAMA_GUN,
        "fotograf": FOTOGRAF_SAKLAMA_GUN,
        "butce_oneri": BUTCE_ONERI_SAKLAMA_GUN,
        "silinmis_hesap_en_gec": SILINMIS_HESAP_EN_GEC_GUN,
        "log_platform": LOG_SAKLAMA_GUN,
    }
    return rapor


def _isaret_dosyasi(ad: str = ".retention_last_run") -> Path:
    return Path(settings.CUREMENU_DB_PATH).resolve().with_name(ad)


def bugun_calisti_mi(simdi: float | None = None, ad: str = ".retention_last_run") -> bool:
    try:
        son = float((_isaret_dosyasi() if ad == ".retention_last_run" else _isaret_dosyasi(ad)).read_text().strip())
    except (OSError, ValueError):
        return False
    return (simdi or time.time()) - son < DONGU_SANIYE - 60


async def gunluk_dongu() -> None:
    """Uygulama ömrü boyunca günde bir kez `uygula(apply=True)`; yeniden başlatma aynı gün tekrar silmez."""
    while True:
        try:
            if not bugun_calisti_mi():
                rapor = await asyncio.to_thread(uygula, True)
                _isaret_dosyasi().write_text(str(time.time()))
                logger.info("event=retention_applied report=%s", json.dumps(rapor, ensure_ascii=False, default=str))
        except Exception as exc:  # saklama hatası ürün isteğini ASLA bozmaz
            log_failure(logger, "retention_run", exc, component="retention")
        await asyncio.sleep(3600)  # saatlik yoklama; işaret dosyası günde bire indirir


def _butunluk_denetimi(baglanti: sqlite3.Connection) -> str:
    return baglanti.execute("PRAGMA integrity_check").fetchone()[0]


def sqlite_yedek_al(db_path=None, hedef_dir=None, *, saklama_gun: int = YEDEK_SAKLAMA_GUN, simdi: datetime | None = None) -> dict:
    """SQLite yedek API'siyle tutarlı günlük kopya (`healmenu-YYYYMMDD.db`), bütünlük denetimi, `saklama_gun`'den eski kopyaları siler.

    Kaynağa yazmaz. Yarım dosya asla yedek adını almaz (geçici dosya + `os.replace`); bütünlük denetimi geçmezse hata verir ve
    önceki yedekler korunur. Aynı gün tekrar çalışırsa o günün kopyası yenilenir. Çıktı yalnız sayı/ad taşır (PHI yok).
    Yedek ASIL diskle aynı arıza alanındadır (kalıcı disk); disk dışı kopya hosting anlık görüntüsüne bağlıdır (docs/BACKUP_RESTORE_RUNBOOK.md).
    """
    kaynak = Path(db_path or settings.CUREMENU_DB_PATH).resolve(strict=True)
    hedef_dir = Path(hedef_dir) if hedef_dir else kaynak.parent / "backups"
    hedef_dir.mkdir(parents=True, exist_ok=True)
    simdi = simdi or saat.simdi()
    hedef = hedef_dir / f"healmenu-{simdi:%Y%m%d}.db"
    gecici = hedef.with_name(hedef.name + ".tmp")
    gecici.unlink(missing_ok=True)
    kaynak_baglanti = sqlite3.connect(str(kaynak))
    yedek_baglanti = sqlite3.connect(str(gecici))
    try:
        kaynak_baglanti.backup(yedek_baglanti)
        sonuc = _butunluk_denetimi(yedek_baglanti)
    except Exception:
        yedek_baglanti.close()
        kaynak_baglanti.close()
        gecici.unlink(missing_ok=True)
        raise
    yedek_baglanti.close()
    kaynak_baglanti.close()
    if sonuc != "ok":
        gecici.unlink(missing_ok=True)
        raise RuntimeError("yedek bütünlük denetimi başarısız; önceki yedekler korundu")
    os.replace(gecici, hedef)
    silinen = 0
    bugun = datetime(simdi.year, simdi.month, simdi.day)
    for dosya in hedef_dir.glob("healmenu-*.db"):
        eslesme = re.fullmatch(r"healmenu-(\d{8})\.db", dosya.name)
        if eslesme and (bugun - datetime.strptime(eslesme.group(1), "%Y%m%d")).days >= saklama_gun:
            dosya.unlink()
            silinen += 1
    return {"yedek": hedef.name, "boyut_bayt": hedef.stat().st_size, "silinen_eski": silinen, "saklama_gun": saklama_gun}


async def yedek_gunluk_dongu() -> None:
    """Uygulama ömrü boyunca günde bir `sqlite_yedek_al`; yeniden başlatma aynı gün tekrar yedeklemez. Hata ürün isteğini bozmaz."""
    ad = ".yedek_last_run"
    while True:
        try:
            if not bugun_calisti_mi(ad=ad):
                rapor = await asyncio.to_thread(sqlite_yedek_al)
                _isaret_dosyasi(ad).write_text(str(time.time()))
                logger.info("event=sqlite_backup_done report=%s", json.dumps(rapor, ensure_ascii=False))
        except Exception as exc:  # noqa: BLE001
            log_failure(logger, "sqlite_backup", exc, component="retention")
        await asyncio.sleep(3600)
