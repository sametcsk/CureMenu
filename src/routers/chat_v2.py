"""CureBot v2 ucu (Görev 25d-2): bayrak KAPALIYKEN 404; ajan döngüsü 25d-3'te gelir.

Ön kapılar v1 ile ORTAK bağımlılıktır (kopya yok): yurt dışı rıza kapısı (`yurtdisi_rizasi_sart`) ve aynı hız
sınırı sınıfı (12/dk, `authenticated_user_or_ip`). Bayrak kontrolü kapılardan ÖNCE çalışır; kapalıyken uç yokmuş gibi davranır.
"""
from fastapi import APIRouter, Depends, HTTPException, Request

from src.config import settings
from src.messages import CUREBOT_V2_HENUZ_YOK
from src.models import ChatRequest
from src.privacy.consent import yurtdisi_rizasi_sart
from src.rate_limit import authenticated_user_or_ip, limiter


def _bayrak_acik() -> None:
    if not settings.CUREBOT_V2:
        raise HTTPException(status_code=404, detail="Not Found")


router = APIRouter(tags=["chat_v2"])


@router.post("/api/chat/v2", dependencies=[Depends(_bayrak_acik), Depends(yurtdisi_rizasi_sart)])
@limiter.limit("12/minute", key_func=authenticated_user_or_ip)
async def chat_v2(request: Request, req: ChatRequest):
    raise HTTPException(status_code=501, detail=CUREBOT_V2_HENUZ_YOK)
