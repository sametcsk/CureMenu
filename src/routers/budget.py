"""Günlük beslenme bütçesi uç noktaları (Görev 23a). LLM YOK; hepsi `saglik` rıza kapısı altında.

Router ince: bağlamı kurar (profil, plan, güvenlik denetimi, tarif çözümü) ve `src/budget/servis.py`'ye devreder.
"""
from datetime import date
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from src.auth import get_current_account_id, get_current_user
from src.budget import servis
from src.budget.baglam import denetim_sonucu, kur as baglam_kur, siki
from src.budget.servis import Baglam
from src.database import get_db
from src.messages import ELLE_GIRIS_KALDIRILDI, GECERSIZ_TARIH
from src.privacy.consent import saglik_rizasi_sart
from src.saat import bugun as saat_bugun

router = APIRouter(prefix="/api/budget", tags=["budget"], dependencies=[Depends(saglik_rizasi_sart)])


def _tarih(tarih: str | None) -> date:
    if not tarih:
        return saat_bugun()
    try:
        return date.fromisoformat(tarih)
    except ValueError:
        raise HTTPException(status_code=422, detail=GECERSIZ_TARIH)


_denetim_sonucu = denetim_sonucu  # testler `src.routers.budget._denetim_sonucu`'yu yamalar; `_baglam` bunu çağrı anında okur
_siki = siki


def _baglam(kimlik: str, account_id: str, kimin_icin: str, db: sqlite3.Connection) -> Baglam:
    return baglam_kur(kimlik, account_id, kimin_icin, db, denetim=_denetim_sonucu)


@router.get("/today")
def bugun(kimin_icin: str = "kendim", tarih: str | None = None, kimlik: str = Depends(get_current_user),
          account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    return {"success": True, **servis.gun_durumu(_baglam(kimlik, account_id, kimin_icin, db), _tarih(tarih))}


@router.get("/week")
def hafta(kimin_icin: str = "kendim", kimlik: str = Depends(get_current_user),
          account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    return {"success": True, **servis.hafta(_baglam(kimlik, account_id, kimin_icin, db), saat_bugun())}


def _kaldirildi() -> None:
    raise HTTPException(status_code=410, detail=ELLE_GIRIS_KALDIRILDI)


# Ürün değişmezi (Görev 29): giriş uçları 410; gövde okunmaz, rıza + kimlik kapısı router düzeyinde.
@router.post("/snack-preview")
def atistirmalik_onizleme():
    _kaldirildi()


@router.post("/apply-suggestion")
def oneriyi_uygula():
    _kaldirildi()


@router.get("/habits")
@router.post("/habits")
@router.delete("/habits/{habit_id}")
def aliskanlik_uclari(habit_id: str | None = None):
    _kaldirildi()
