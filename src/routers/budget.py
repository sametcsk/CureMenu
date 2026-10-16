"""Günlük beslenme bütçesi uç noktaları (Görev 23a). LLM YOK; hepsi `saglik` rıza kapısı altında.

Router ince: bağlamı kurar (profil, plan, güvenlik denetimi, tarif çözümü) ve `src/budget/servis.py`'ye devreder.
"""
from datetime import date
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.auth import get_current_account_id, get_current_user
from src.budget import servis
from src.budget.baglam import denetim_sonucu, kur as baglam_kur, siki
from src.budget.servis import Baglam, ButceHatasi
from src.database import get_db
from src.messages import (
    BUTCE_ALISKANLIK_BULUNAMADI, BUTCE_ALISKANLIK_GUVENLIK, BUTCE_ARAMA_REF_GECERSIZ, BUTCE_ALISKANLIK_ONAY_GEREKLI, BUTCE_KALEM_GUVENLIK,
    BUTCE_OGUN_DURUMU_DEGISTI, BUTCE_ONERI_BULUNAMADI,
    BUTCE_ONERI_SURESI_DOLDU, BUTCE_ONERI_UYGULANMIS, BUTCE_PLAN_DEGISTI, GECERSIZ_TARIH,
)
from src.privacy.consent import saglik_rizasi_sart
from src.saat import bugun as saat_bugun
from src.profile_context import resolve_profile_snapshot
from src.food_search import ref_coz

router = APIRouter(prefix="/api/budget", tags=["budget"], dependencies=[Depends(saglik_rizasi_sart)])


_HATA_KODU = {
    "bulunamadi": (404, BUTCE_ONERI_BULUNAMADI),
    "uygulanmis": (409, BUTCE_ONERI_UYGULANMIS),
    "suresi_doldu": (410, BUTCE_ONERI_SURESI_DOLDU),
    "plan_degisti": (409, BUTCE_PLAN_DEGISTI),
    "onay_gerekli": (422, BUTCE_ALISKANLIK_ONAY_GEREKLI),
    "aliskanlik_guvenlik": (422, BUTCE_ALISKANLIK_GUVENLIK),
    "kalem_guvenlik": (422, BUTCE_KALEM_GUVENLIK),
    "ogun_durumu_degisti": (409, BUTCE_OGUN_DURUMU_DEGISTI),
}


class AtistirmalikIstegi(BaseModel):
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    tarih: str | None = None
    ad: str = Field(..., min_length=2, max_length=120)
    kalori: float | None = Field(default=None, ge=0, le=5000)
    sodyum_mg: float | None = Field(default=None, ge=0, le=20000)
    # Arama sonucundan seçildiyse: değerler ISTEMCİDEN DEĞİL, `ref` sunucuda yeniden çözülerek alınır (kaynak etiketi sahte olamaz).
    arama_ref: str | None = Field(default=None, max_length=220)


class OneriUygulaIstegi(BaseModel):
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    oneri_id: str = Field(..., min_length=8, max_length=64)


class AliskanlikIstegi(BaseModel):
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    ad: str = Field(..., min_length=2, max_length=120)
    kalori: float | None = Field(default=None, ge=0, le=5000)
    sodyum_mg: float | None = Field(default=None, ge=0, le=20000)
    saat_dilimi: Literal["sabah", "ogle", "aksam", "gece"]
    siklik: Literal["her_gun", "hafta_ici", "hafta_sonu"] = "her_gun"
    onay: bool = False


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


def _hata(e: ButceHatasi) -> HTTPException:
    kod, mesaj = _HATA_KODU[e.kod]
    return HTTPException(status_code=kod, detail=mesaj if not e.ayrinti else {"mesaj": mesaj, **e.ayrinti})


@router.get("/today")
def bugun(kimin_icin: str = "kendim", tarih: str | None = None, kimlik: str = Depends(get_current_user),
          account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    return {"success": True, **servis.gun_durumu(_baglam(kimlik, account_id, kimin_icin, db), _tarih(tarih))}


@router.post("/snack-preview")
def atistirmalik_onizleme(req: AtistirmalikIstegi, kimlik: str = Depends(get_current_user),
                          account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    kalem = {"ad": req.ad, "kalori": req.kalori, "sodyum_mg": req.sodyum_mg}  # serbest giriş: kullanıcı beyanı, K/P bilinmiyor
    if req.arama_ref:
        snapshot = resolve_profile_snapshot(kimlik, req.kimin_icin, db=db) if req.arama_ref.startswith(("t:", "s:")) else None
        secilen = ref_coz(db, req.arama_ref, snapshot=snapshot)
        if secilen is None:
            raise HTTPException(status_code=422, detail=BUTCE_ARAMA_REF_GECERSIZ)
        kalem = {
            "ad": secilen["ad"], "kalori": secilen["kalori"], "sodyum_mg": secilen["sodyum_mg"],
            "potasyum_mg": secilen["potasyum_mg"], "fosfor_mg": secilen["fosfor_mg"], "yaklasik": secilen["yaklasik"],
            "besin_kaynagi": f"{secilen['kaynak']}:{secilen['food_id'] or secilen['recipe_id'] or secilen.get('standart_yemek_id')}",
        }
        if secilen.get("alt_sinir"):
            # Eksik (çözülemeyen) malzemeli yemeğin değeri ALT SINIRDIR; bütçeye gerçek değermiş gibi girmez: bilinmiyor.
            kalem.update(kalori=None, sodyum_mg=None, potasyum_mg=None, fosfor_mg=None)
    return {"success": True, **servis.atistirmalik_onizle(_baglam(kimlik, account_id, req.kimin_icin, db), _tarih(req.tarih), kalem)}


@router.post("/apply-suggestion")
def oneriyi_uygula(req: OneriUygulaIstegi, kimlik: str = Depends(get_current_user),
                   account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    try:
        return {"success": True, **servis.oneriyi_uygula(_baglam(kimlik, account_id, req.kimin_icin, db), req.oneri_id)}
    except ButceHatasi as e:
        raise _hata(e)


@router.get("/week")
def hafta(kimin_icin: str = "kendim", kimlik: str = Depends(get_current_user),
          account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    return {"success": True, **servis.hafta(_baglam(kimlik, account_id, kimin_icin, db), saat_bugun())}


@router.get("/habits")
def aliskanliklar(kimin_icin: str = "kendim", kimlik: str = Depends(get_current_user),
                  account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    return {"success": True, "aliskanliklar": servis.aliskanliklari_getir(_baglam(kimlik, account_id, kimin_icin, db))}


@router.post("/habits")
def aliskanlik_ekle(req: AliskanlikIstegi, kimlik: str = Depends(get_current_user),
                    account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    try:
        return {"success": True, **servis.aliskanlik_kaydet(
            _baglam(kimlik, account_id, req.kimin_icin, db), req.ad, req.kalori, req.sodyum_mg, req.saat_dilimi, req.siklik, req.onay)}
    except ButceHatasi as e:
        raise _hata(e)


@router.delete("/habits/{habit_id}")
def aliskanlik_sil(habit_id: str, kimin_icin: str = "kendim", kimlik: str = Depends(get_current_user),
                   account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    try:
        servis.aliskanlik_sil(_baglam(kimlik, account_id, kimin_icin, db), habit_id)
    except ButceHatasi:
        raise HTTPException(status_code=404, detail=BUTCE_ALISKANLIK_BULUNAMADI)
    return {"success": True}
