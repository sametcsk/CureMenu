import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src import messages
from src.auth import get_current_account_id
from src.db.consent import riza_ekle_db, riza_guncel_durumlar_db
from src.db.core import get_db
from src.db.profiles import profil_getir_by_account_db
from src.privacy.legal import guncel_surum, riza_guncel_surumleri, surum_gecerli_mi, RIZA_TURU_ONEKI

router = APIRouter()

# Hizmeti kullanmak için gerekli olanlar; yurt dışı isteğe bağlıdır (kapalıysa yalnız LLM özellikleri kapanır).
ZORUNLU_RIZALAR = ("aydinlatma_okundu", "kullanim_kosullari", "saglik")


class RizaIstegi(BaseModel):
    consent_type: Literal["aydinlatma_okundu", "kullanim_kosullari", "saglik", "yurtdisi", "aile_beyan"]
    version: str = Field(..., min_length=1, max_length=64)
    granted: bool
    member_id: str | None = Field(default=None, min_length=1, max_length=128)
    source: Literal["kayit", "profil", "ayarlar"] = "ayarlar"


def _uye_var_mi(profil, member_id: str) -> bool:
    return profil is not None and any(str(uye.id) == member_id for uye in profil.aile_uyeleri)


@router.get("/api/consent")
async def rizalari_getir(
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Güncel rıza durumu + sunucudaki güncel metin sürümleri. Eski sürümlü rıza `gecerli=false` görünür."""
    surumler = riza_guncel_surumleri()
    durumlar: dict[str, dict] = {}
    aile: list[dict] = []
    for kayit in riza_guncel_durumlar_db(account_id, conn=db):
        gecerli = kayit["granted"] and surum_gecerli_mi(kayit["consent_type"], kayit["version"])
        bilgi = {
            "granted": kayit["granted"],
            "version": kayit["version"],
            "created_at": kayit["created_at"],
            "gecerli": gecerli,
        }
        if kayit["member_id"] is None:
            durumlar[kayit["consent_type"]] = bilgi
        else:
            aile.append({"member_id": kayit["member_id"], "consent_type": kayit["consent_type"], **bilgi})
    eksik = [tur for tur in ZORUNLU_RIZALAR if not durumlar.get(tur, {}).get("gecerli")]
    return {
        "guncel_surumler": surumler,
        "durumlar": durumlar,
        "aile_beyanlari": aile,
        "eksik_zorunlu": eksik,
        "yurtdisi_gecerli": bool(durumlar.get("yurtdisi", {}).get("gecerli")),
    }


@router.post("/api/consent")
async def riza_kaydet(
    req: RizaIstegi,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Yeni rıza satırı ekler (geri alma = `granted=false`). Sürüm güncel değilse 409."""
    if not surum_gecerli_mi(req.consent_type, req.version):
        return JSONResponse(
            status_code=409,
            content={
                "code": "consent_version_mismatch",
                "guncel_surum": guncel_surum(RIZA_TURU_ONEKI[req.consent_type]),
                "detail": messages.RIZA_SURUMU_ESKI,
            },
        )
    if req.consent_type == "aile_beyan":
        if not req.member_id:
            raise HTTPException(status_code=422, detail="aile_beyan için member_id gerekli")
        if not _uye_var_mi(profil_getir_by_account_db(account_id, conn=db), req.member_id):
            raise HTTPException(status_code=404, detail="Aile üyesi bulunamadı")
    elif req.member_id is not None:
        raise HTTPException(status_code=422, detail="member_id yalnız aile_beyan için kullanılır")
    kayit = riza_ekle_db(
        account_id, req.consent_type, req.version, req.granted, req.source, req.member_id, conn=db
    )
    return {"ok": True, "kayit": kayit}
