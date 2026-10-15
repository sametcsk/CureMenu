"""butce_durum: günün bütçesi (hedef/tüketilen/kalan) — ekrandaki bütçe motoruyla AYNI sayılar."""
from __future__ import annotations

from datetime import date, timedelta

from pydantic import Field

from src import saat
from src.budget import servis
from src.curebot_v2.araclar import GirdiTemel, hata, tamam
from src.curebot_v2.baglam import TurBaglami

ACIKLAMA = (
    "Belirli bir günün kalori/sodyum bütçesini döner (hedef, tüketilen, kalan, plandan kalan). 'bugun', 'dun' veya "
    "YYYY-MM-DD. Hedef hesaplanamıyorsa null gelir."
)


class Girdi(GirdiTemel):
    tarih: str = Field(default="bugun", max_length=10)


def tarih_coz(metin: str) -> date | None:
    """Tarih ifadesini `src.saat` gününe göre çözer; geçersizse None."""
    ifade = (metin or "bugun").strip().lower()
    if ifade in ("bugun", "bugün"):
        return saat.bugun()
    if ifade in ("dun", "dün"):
        return saat.bugun() - timedelta(days=1)
    try:
        return date.fromisoformat(ifade)
    except ValueError:
        return None


def calistir(tb: TurBaglami, g: Girdi) -> dict:
    tarih = tarih_coz(g.tarih)
    if tarih is None:
        return hata("gecersiz_tarih")
    durum = servis.gun_durumu(tb.butce(), tarih)
    bilinmiyor = ["hedef_kalori"] if (durum.get("hedef") or {}).get("kcal") is None else []
    return tamam({"tarih": tarih.isoformat(), **durum}, bilinmiyor=bilinmiyor, kaynak="butce_motoru")
