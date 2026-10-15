"""plan_oku: kayıtlı haftalık planı gün gün okur (yalnız öğün adları; sayılar butce_durum'dan)."""
from __future__ import annotations

import json
from datetime import timedelta

from pydantic import Field, field_validator

from src import saat
from src.budget.durum import gun_indeksi
from src.curebot_v2.araclar import GirdiTemel, hata, tamam
from src.curebot_v2.araclar.butce_durum import tarih_coz
from src.curebot_v2.baglam import TurBaglami
from src.database import artifact_getir

ACIKLAMA = (
    "Kayıtlı haftalık planı döner. gun: 'bugun', 'yarin', bir gün adı (ör. 'Salı') veya boş (tüm hafta). "
    "Yalnız öğün adlarını verir; kalori için butce_durum kullan."
)
_OGUNLER = ("breakfast", "lunch", "dinner", "snack")


class Girdi(GirdiTemel):
    gun: str = Field(default="", max_length=20)  # `str | None` Gemini şemasında anyOf üretir; boş = tüm hafta

    @field_validator("gun", mode="before")
    @classmethod
    def _bos(cls, v):
        return "" if v is None else v


def _plan(tb: TurBaglami) -> dict | None:
    kayit = artifact_getir(tb.kimlik, tb.snapshot.target_key, "weekly_plan", conn=tb.db)
    try:
        plan = json.loads(kayit["data_json"])["plan"] if kayit else None
    except (TypeError, ValueError, KeyError):
        return None
    return plan if isinstance(plan, dict) else None


def _gun(d: dict) -> dict:
    return {"gun": d.get("day"), "ogunler": {o: d.get(o) for o in _OGUNLER if d.get(o)}}


def calistir(tb: TurBaglami, g: Girdi) -> dict:
    plan = _plan(tb)
    if plan is None:
        return tamam({"plan": None}, kaynak="kayitli_plan")  # plan yok: hata değil, boş sonuç
    gunler = [d for d in (plan.get("days") or []) if isinstance(d, dict)]
    ifade = (g.gun or "").strip().lower()
    if not ifade:
        secilen = gunler
    else:
        if ifade in ("yarin", "yarın"):
            tarih = saat.bugun() + timedelta(days=1)
        elif ifade in ("bugun", "bugün"):
            tarih = tarih_coz("bugun")
        else:
            tarih = None
        if tarih is not None:
            i = gun_indeksi(plan, tarih)
            secilen = [gunler[i]] if i is not None and i < len(gunler) else []
        else:
            secilen = [d for d in gunler if ifade in str(d.get("day") or "").lower()]
            if not secilen:
                return hata("gun_bulunamadi")
    return tamam({"plan": [_gun(d) for d in secilen]}, bilinmiyor=["kalori"] if secilen else [], kaynak="kayitli_plan")
