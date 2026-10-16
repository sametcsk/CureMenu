"""CureBot v2 ucu (Görev 25d-3): bayrak KAPALIYKEN 404; açıkken ajan çekirdeği (`src/curebot_v2/ajan.py`).

Ön kapılar v1 ile ORTAK (kopya yok): yurt dışı rıza kapısı, aynı hız sınırı SAYACI (`shared_limit`, kapsam "chat"),
aynı kota, hedef kişi çözümü, enjeksiyon uyarısı. Bayrak kontrolü kapılardan ÖNCE çalışır; kapalıyken uç yokmuş gibi davranır.
Yanıt JSON: {reply, kartlar, mod, kullanilan_araclar}. Konuşma sürekliliği (Görev 25d-5): hedef kişi ve son 6 tur
v1 ile AYNI kaynaktan (`interaction_logs`, maskeli) okunur; tur ajan sonunda aynı tabloya yazılır.
"""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request

from src.auth import get_current_account_id, get_current_user
from src.chat_guvenlik import tur_baslat
from src.config import settings
from src.curebot_v2 import ajan
from src.curebot_v2.baglam import TurBaglami, gecmis_mesajlari, konusma_oku
from src.database import get_db
from src.llm_telemetry import set_llm_context
from src.messages import PROFIL_GEREKLI
from src.models import ChatRequest
from src.privacy.consent import yurtdisi_rizasi_sart
from src.profile_context import resolve_target_snapshot
from src.quota_gate import kota_tuket_veya_reddet
from src.rate_limit import authenticated_user_or_ip, chat_siniri
from src.routers.chat import _merge_medications, _prompt_injection_warning
from src.target_resolution import clarification_prompt


def _bayrak_acik() -> None:
    if not settings.CUREBOT_V2:
        raise HTTPException(status_code=404, detail="Not Found")


router = APIRouter(tags=["chat_v2"])


@router.post("/api/chat/v2", dependencies=[Depends(_bayrak_acik), Depends(yurtdisi_rizasi_sart)])
@chat_siniri
async def chat_v2(request: Request, req: ChatRequest, telefon: str = Depends(get_current_user),
                  account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    set_llm_context(feature="curebot_v2", conversation_id=req.conversation_id or "", account_id=telefon)
    onceki_hedef, loglar = konusma_oku(telefon, req.conversation_id, db)  # v1 ile aynı kaynak; hedef sürekliliği
    snapshot, hedef = resolve_target_snapshot(telefon, req.mesaj, req.kimin_icin, previous_target=onceki_hedef, db=db)
    if hedef.needs_clarification:  # belirsiz kişi: hiçbir profile düşülmez, LLM çağrılmaz, kota yakılmaz
        return {"reply": clarification_prompt(hedef), "kartlar": [], "mod": "netlestirme", "kullanilan_araclar": []}
    if snapshot.memory_namespace is None:
        raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
    ilaclar, _ = _merge_medications(list(snapshot.medications), req.mesaj)
    tg = tur_baslat(snapshot, req.mesaj, ilaclar)  # 30 sn son tarih + girişte deterministik karar kartları
    kota_tuket_veya_reddet(account_id, "chat", db)  # v1 ile aynı kota; klinik kapılar bunun önünde
    uyari = _prompt_injection_warning(req.mesaj)
    if uyari:
        return {"reply": uyari, "kartlar": [], "mod": "guardrail", "kullanilan_araclar": []}
    tb = TurBaglami(kimlik=telefon, account_id=account_id, snapshot=snapshot, db=db, ilaclar=tg.ilaclar,
                    konusma_id=req.conversation_id or "", gecmis=gecmis_mesajlari(loglar, snapshot))
    sonuc = await ajan.calistir(tb, tg, req.mesaj)
    return sonuc.sozluk()
