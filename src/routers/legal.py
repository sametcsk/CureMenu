from fastapi import APIRouter, HTTPException

from src.privacy.legal import metin_getir, sayfa_metni

router = APIRouter()


@router.get("/api/legal/{sayfa}")
async def hukuki_metin(sayfa: str, surum: str | None = None):
    """Herkese açık hukuki metin (giriş gerekmez). `surum` verilirse o sürüm, yoksa güncel."""
    try:
        return metin_getir(surum) if surum else sayfa_metni(sayfa)
    except KeyError:
        raise HTTPException(status_code=404, detail="Metin bulunamadı")
