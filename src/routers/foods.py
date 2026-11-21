"""Yemek/malzeme adı arama ucu (Görev 23a-2). Deterministik: LLM ÇAĞIRMAZ, sorgu LOGLANMAZ.

Router ince: doğrular ve `src/food_search.py`'ye devreder. `saglik` rıza kapısı altındadır.
"""
from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request

from src.auth import get_current_user
from src.database import get_db
from src.food_search import AramaSorguHatasi, ara
from src.messages import ARAMA_ESLESME_YOK, ARAMA_SORGU_GECERSIZ
from src.profile_context import HedefBulunamadi, resolve_profile_snapshot
from src.privacy.consent import saglik_rizasi_sart
from src.rate_limit import authenticated_user_or_ip, limiter

class SorguyuGizle(logging.Filter):
    """Sunucu erişim günlüğünde arama metni (URL'deki `q`) YAZILMAZ: sağlık bağlamı taşıyabilir (zero-PHI)."""

    def filter(self, kayit: logging.LogRecord) -> bool:
        a = kayit.args
        if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[2], str) and a[2].startswith("/api/foods/search") and "?" in a[2]:
            kayit.args = (*a[:2], "/api/foods/search?q=[gizli]", *a[3:])
        return True


logging.getLogger("uvicorn.access").addFilter(SorguyuGizle())

router = APIRouter(prefix="/api/foods", tags=["foods"], dependencies=[Depends(saglik_rizasi_sart)])


@router.get("/search")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
def yemek_ara(request: Request, q: str = "", limit: int = 8, kimin_icin: str = "kendim", kimlik: str = Depends(get_current_user),
              db: sqlite3.Connection = Depends(get_db)):
    try:  # tarif sonuçları profil süzgecinden geçer; profil yoksa tarif DÖNMEZ (malzeme/yemek eşlemeleri yine çalışır)
        snapshot = resolve_profile_snapshot(kimlik, kimin_icin, db=db)
    except HedefBulunamadi:
        raise
    except HTTPException:
        snapshot = None
    try:
        sonuc = ara(db, q, limit=max(1, min(int(limit), 15)), snapshot=snapshot)
    except AramaSorguHatasi:
        raise HTTPException(status_code=422, detail=ARAMA_SORGU_GECERSIZ)
    mesaj = None
    if not sonuc["sonuclar"]:
        mesaj = (sonuc["taslak"] or sonuc["engellenen"] or {}).get("mesaj") or (sonuc["engellenen"] or {}).get("neden") or ARAMA_ESLESME_YOK
    return {"success": True, **sonuc, "mesaj": mesaj}
