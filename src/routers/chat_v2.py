"""CureBot v2 ucu (Görev 25d-3): bayrak KAPALIYKEN 404; açıkken ajan çekirdeği (`src/curebot_v2/ajan.py`).

Ön kapılar v1 ile ORTAK (kopya yok): yurt dışı rıza kapısı, aynı hız sınırı SAYACI (`shared_limit`, kapsam "chat"),
aynı kota, hedef kişi çözümü, enjeksiyon uyarısı. Bayrak kontrolü kapılardan ÖNCE çalışır; kapalıyken uç yokmuş gibi davranır.
Yanıt JSON: {reply, kartlar, mod, kullanilan_araclar}. Konuşma sürekliliği (Görev 25d-5): hedef kişi ve son 6 tur
v1 ile AYNI kaynaktan (`interaction_logs`, maskeli) okunur; tur ajan sonunda aynı tabloya yazılır.
"""
import re
import sqlite3
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, model_validator

from src.auth import get_current_account_id, get_current_user
from src.curebot_v2.modlar import MODLAR
from src.db.telemetry import geri_bildirim_kaydet_db
from src.llm_telemetry import anonymize_account
from src.chat_guvenlik import tur_baslat
from src.config import settings
from src.curebot_v2 import ajan
from src.curebot_v2.baglam import TurBaglami, gecmis_mesajlari, konusma_oku, netlestirme_kaydet
from src.database import get_db
from src.llm_telemetry import set_llm_context
from src.messages import PROFIL_GEREKLI
from src.models import ChatRequest
from src.privacy.consent import yurtdisi_rizasi_sart
from src.profile_context import BEKLEYEN_SECIM_KAYNAGI, bekleyen_soru, resolve_target_snapshot_ayristirarak
from src.quota_gate import kota_tuket_veya_reddet
from src.rate_limit import authenticated_user_or_ip, chat_siniri, limiter
from src.routers.chat import _merge_medications, _prompt_injection_warning
from src.target_resolution import clarification_prompt, hedef_notu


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
    bekleyen = bekleyen_soru(loglar)  # Görev 72 K1: son tur cevaplanmamış netleştirmeyse (asıl mesaj, seçenekler)
    snapshot, hedef, ayristirma = await resolve_target_snapshot_ayristirarak(
        telefon, req.mesaj, req.kimin_icin, previous_target=onceki_hedef, db=db, bekleyen=bekleyen)  # Görev 67: tek ayrıştırma
    if hedef.source == BEKLEYEN_SECIM_KAYNAGI:  # seçenek cevabı → asıl soru seçilen kişiyle işlenir
        req.mesaj = bekleyen[0]
    if hedef.needs_clarification:  # belirsiz kişi: hiçbir profile düşülmez, cevap LLM'siz, kota yakılmaz
        soru = clarification_prompt(hedef)
        netlestirme_kaydet(telefon, req.conversation_id or "", req.mesaj, soru, hedef.secenekler, db)
        return {"reply": soru, "kartlar": [], "mod": "netlestirme", "kullanilan_araclar": [], "mesaj_id": uuid.uuid4().hex,
                "secenekler": [{"id": i, "etiket": e} for i, e in hedef.secenekler]}
    if snapshot.memory_namespace is None:
        raise HTTPException(status_code=400, detail=PROFIL_GEREKLI)
    ilaclar, _ = _merge_medications(list(snapshot.medications), req.mesaj)
    tg = tur_baslat(snapshot, req.mesaj, ilaclar, ayristirma)  # 30 sn son tarih + girişte deterministik karar kartları
    kota_tuket_veya_reddet(account_id, "chat", db)  # v1 ile aynı kota; klinik kapılar bunun önünde
    uyari = _prompt_injection_warning(req.mesaj)
    if uyari:
        return {"reply": uyari, "kartlar": [], "mod": "guardrail", "kullanilan_araclar": [], "mesaj_id": uuid.uuid4().hex}
    tb = TurBaglami(kimlik=telefon, account_id=account_id, snapshot=snapshot, db=db, ilaclar=tg.ilaclar,
                    konusma_id=req.conversation_id or "", gecmis=gecmis_mesajlari(loglar, snapshot))
    sonuc = (await ajan.calistir(tb, tg, req.mesaj)).sozluk()
    if (notu := hedef_notu(hedef)) is not None:  # Görev 67: seçili kişi notu (en sıkı / açık "ben")
        sonuc["reply"] = notu + str(sonuc.get("reply") or "")
    return {**sonuc, "mesaj_id": uuid.uuid4().hex}


_ARAC_AD = re.compile(r"^[a-z_]{1,32}$")
_KONUSMA_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


class GeriBildirimIstegi(BaseModel):
    """Cevap başına 👍/👎. Serbest metin YOK; 👎'da tek seçimlik sabit neden (beyaz liste). Mesaj metni alınmaz."""

    mesaj_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    konusma_id: str | None = Field(default=None, max_length=128)
    yol: Literal["v1", "v2"]
    mod: str | None = Field(default=None, max_length=32)
    araclar: list[str] = Field(default_factory=list, max_length=8)
    deger: Literal[1, -1]
    neden: Literal["yanlis_bilgi", "anlasilmadi", "gereksiz_uyari", "eksik_cevap", "diger"] | None = None

    @model_validator(mode="after")
    def _tutarli(self):
        if self.deger == 1 and self.neden is not None:
            raise ValueError("neden yalnız 👎 ile gönderilir")
        if self.yol == "v1" and self.mod is not None:
            raise ValueError("v1 için mod yok")
        if self.yol == "v2" and self.mod is not None and self.mod not in (*MODLAR, "netlestirme", "guardrail"):
            raise ValueError("bilinmeyen mod")
        if not all(_ARAC_AD.fullmatch(a) for a in self.araclar):
            raise ValueError("geçersiz araç adı")
        if self.konusma_id is not None and not _KONUSMA_ID.fullmatch(self.konusma_id):
            self.konusma_id = None  # biçimi tanınmayan kimlik saklanmaz (oy yine geçerli)
        return self


@router.post("/api/chat/geri-bildirim")
@limiter.limit("120/hour", key_func=authenticated_user_or_ip)
async def geri_bildirim(request: Request, req: GeriBildirimIstegi, account_id: str = Depends(get_current_account_id),
                        db: sqlite3.Connection = Depends(get_db)):
    """Oturumlu kullanıcının tek oyu (aynı mesaj için tekrar oy önceki oyun yerine geçer). Sağlık verisi taşımaz: rıza kapısı yok."""
    await run_in_threadpool(
        geri_bildirim_kaydet_db, anonymize_account(account_id), req.mesaj_id, yol=req.yol, deger=req.deger,
        neden=req.neden, konusma_id=req.konusma_id, mod=req.mod, araclar=req.araclar, conn=db,
    )
    return {"success": True}
