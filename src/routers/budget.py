"""Günlük beslenme bütçesi uç noktaları (Görev 23a). LLM YOK; hepsi `saglik` rıza kapısı altında.

Router ince: bağlamı kurar (profil, plan, güvenlik denetimi, tarif çözümü) ve `src/budget/servis.py`'ye devreder.
"""
from datetime import date
import json
import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.auth import get_current_account_id, get_current_user
from src.budget import servis
from src.budget.servis import Baglam, ButceHatasi
from src.database import artifact_getir, get_db, profil_getir_db
from src.db.meal_status import plan_ref
from src.messages import (
    BUTCE_ALISKANLIK_BULUNAMADI, BUTCE_ALISKANLIK_GUVENLIK, BUTCE_ARAMA_REF_GECERSIZ, BUTCE_ALISKANLIK_ONAY_GEREKLI, BUTCE_KALEM_GUVENLIK,
    BUTCE_OGUN_DURUMU_DEGISTI, BUTCE_ONERI_BULUNAMADI,
    BUTCE_ONERI_SURESI_DOLDU, BUTCE_ONERI_UYGULANMIS, BUTCE_PLAN_DEGISTI, GECERSIZ_TARIH, PROFIL_BULUNAMADI,
)
from src.models import RecipeRecommendation
from src.privacy.consent import saglik_rizasi_sart
from src.saat import bugun as saat_bugun
from src.profile_context import resolve_profile_snapshot
from src.food_search import ref_coz
from src.quality.evidence import render_finding
from src.routers.profile import _kalori_sinirlari, plan_ogun_degisimini_uygula
from src.routers.tools import _check_tool_output_safety
from src.verified_recipes import guvenli_dogrulanmis_tarif, suz_tarifleri

router = APIRouter(prefix="/api/budget", tags=["budget"], dependencies=[Depends(saglik_rizasi_sart)])

_KATEGORI = {"breakfast": "kahvaltı", "lunch": "ana yemek", "dinner": "ana yemek"}
_ARA_OGUN = "ara öğün"
_ADAY_SINIRI = 15  # güvenlik denetimi pahalı: kalori sırasına göre ilk N aday denetlenir
_AILE_MESAJI = "Günlük bütçe tek bir kişi için hesaplanır; aile/çoklu seçim desteklenmiyor."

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


def _denetim_sonucu(snapshot, model: RecipeRecommendation) -> dict[str, Any]:
    s = _check_tool_output_safety(snapshot, model)
    kural_idleri = [f"{f.get('restriction_type')}:{f.get('restriction_identifier')}" for f in (s.get("evidence_findings") or [])]
    nedenler = list(s.get("reasons") or [])
    return {"blocked": bool(s["blocked"]), "takildi": bool(s["blocked"] or kural_idleri), "kural_idleri": kural_idleri,
            "nedenler": nedenler, "uyari": s.get("warning") or "",
            # Kural motorunun kullanıcıya okunur açıklaması (ör. ilaç–besin etkileşimi); kimlik yalnız teknik ayrıntıdır.
            "aciklamalar": list(dict.fromkeys(a for a in (render_finding(f) for f in (s.get("evidence_findings") or [])) if a.strip()))}


def _siki(karar: dict[str, Any]) -> dict[str, Any]:
    """Alışkanlık ve önerilen yemek için SIKI ölçüt: engel VEYA herhangi bir kural bulgusu (ör. statin + greyfurt, 'caution')."""
    return {**karar, "blocked": karar["takildi"]}


def _baglam(kimlik: str, account_id: str, kimin_icin: str, db: sqlite3.Connection) -> Baglam:
    profil = profil_getir_db(kimlik, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    snapshot = resolve_profile_snapshot(kimlik, kimin_icin, db=db)
    if snapshot.target_scope not in ("self", "member"):
        raise HTTPException(status_code=422, detail=_AILE_MESAJI)
    uye = profil.ana_kullanici if snapshot.target_scope == "self" else next(
        m for m in profil.aile_uyeleri if m.id == snapshot.target_key
    )
    kayit = artifact_getir(kimlik, snapshot.target_key, "weekly_plan", conn=db)
    try:
        plan = json.loads(kayit["data_json"])["plan"] if kayit else None
    except (TypeError, ValueError, KeyError):
        plan = None
    plan = plan if isinstance(plan, dict) else None
    onbellek: dict[str, dict | None] = {}

    def kalem_denetle(ad: str) -> dict[str, Any]:
        return _denetim_sonucu(snapshot, RecipeRecommendation(name=ad, ingredients=[ad], preparation="Bütçe kalemi.", portion=""))

    def denetle(ad: str) -> dict[str, Any]:
        return _siki(kalem_denetle(ad))

    def tarif_cozucu(ad: str):
        if ad not in onbellek:
            tarif, safety = guvenli_dogrulanmis_tarif(snapshot, ad, conn=db)
            onbellek[ad] = None if tarif is None or (safety is not None and safety["blocked"]) else tarif
        return onbellek[ad]

    def aday_getir(slot: dict[str, Any]):
        kategori = _KATEGORI.get(slot["ogun"], _ARA_OGUN)
        adaylar = [
            t for t in suz_tarifleri(snapshot, kategori=kategori, limit=None, conn=db)
            if t["kalori"] is not None and slot["kalori"] is not None and t["kalori"] < slot["kalori"]
        ]
        adaylar.sort(key=lambda t: (-t["kalori"], t["recipe_id"]))
        # Her aday, tüm malzemeleriyle AYNI güvenlik denetiminden (ilaç-besin dahil) geçer; geçmeyen sunulmaz.
        return [
            t for t in adaylar[:_ADAY_SINIRI]
            if not _siki(_denetim_sonucu(snapshot, RecipeRecommendation(
                name=t["ad"], ingredients=list(t["malzemeler"]) or [t["ad"]],
                preparation=t.get("hazirlanis") or "Bütçe önerisi.", portion=t.get("porsiyon") or "")))["blocked"]
        ]

    def plan_degistirici(gun: int, ogun: str, degisimler: list[dict]):
        return plan_ogun_degisimini_uygula(kimlik, account_id, kimin_icin, gun, ogun, degisimler, db)

    return Baglam(
        kimlik=kimlik, account_id=account_id, target_key=snapshot.target_key,
        makro_key="self" if snapshot.target_scope == "self" else snapshot.target_key,
        uye=uye.model_dump(mode="json"), kalori_sinirlari=_kalori_sinirlari(), plan=plan,
        plan_ref=plan_ref(plan) if plan else None, tarif_cozucu=tarif_cozucu, aday_getir=aday_getir,
        denetle=denetle, kalem_denetle=kalem_denetle, plan_degistirici=plan_degistirici, db=db,
    )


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
