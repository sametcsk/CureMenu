"""CureBot v2 ajan döngüsü (Görev 25d-3): mod → politika → araç adımları → çıkış denetimi.

Kendi döngüsü: her Gemini çağrısı `invoke_with_model_fallback(tools=...)` kapısından (rıza + maskeleme + yedek model);
v2 kendi istemcisini KURMAZ. Sınırlar: en fazla `CUREBOT_V2_MAX_ARAC_ADIMI` araç adımı, toplam süre `llm.kalan_sure()`
(30 sn belirteci `tur_baslat`ta kurulur). Politika dışı ya da tekrar eden araç çağrısı ÇALIŞTIRILMAZ, modele hata olarak döner.
Yazma aracı yoktur; kimlik/hedef modele hiç verilmez.
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from starlette.concurrency import run_in_threadpool

from src import llm as llm_modulu
from src.chat_guvenlik import TurGuvenligi, deterministik_cevap, uygunluk_cevabi
from src.config import settings
from src.curebot_v2 import araclar as arac_kaydi
from src.curebot_v2 import modlar
from src.curebot_v2.baglam import TurBaglami, tur_kaydet
from src.curebot_v2.denetim import Kanit, arac_eksik, cikisi_denetle_v2, emin_degilim_eki, kartlari_birlestir
from src.logger import get_logger
from src.curebot_intent import is_medical_diagnosis_or_prescription_request
from src.quota_gate import tavan_hatasinda_iade_et
from src.messages import LLM_GUNLUK_TAVAN_ASILDI, CUREBOT_V2_ARACSIZ, CUREBOT_V2_KAPSAM_DISI, TIBBI_TESHIS_REDDI, NOTR_HATA_CEVABI, NOTR_HATA_KART_NOTU
from src.privacy.consent import RizaGerekli
from src.quality.llm_constraints import llm_kisit_metni

logger = get_logger(__name__)

ARAC_ONARIM_SAYISI = 1  # araç-zorunluluğu onarımı; çıkış denetimi kalan hakla (2 − bu) çalışır → TOPLAM onarım ≤2
ARAC_ONARIM_ISTEMI = (
    "ÖNCE ARACI ÇAĞIR: cevabında besin/menü var ama bu turda hiçbir araç çağırmadın. Önce uygun aracı çağır, "
    "yemek ve kararları yalnız araç sonuçlarına dayandır; sonra cevabı yeniden yaz."
)
SURE_ESIGI_SN = 1.0  # `llm.invoke_with_model_fallback` ile aynı: kalan süre bunun altındaysa yeni adım başlamaz

_SISTEM = (
    "Sen CureBot'sun: kişiye özel beslenme DESTEĞİ veren bir asistan; tanı, tedavi ya da doz önermezsin. "
    "Türkçe, kısa ve net yaz. Besin kararı ve sayı yalnız araçlardan gelir; araç sonucunda olmayan bir şeyi uydurma. "
    "Aynı aracı aynı argümanlarla ikinci kez çağırma. Kural motorunun 'Kaçın' dediği besini uygun diye sunma."
)


@dataclass
class AjanSonucu:
    reply: str
    mod: str
    kartlar: list[dict] = field(default_factory=list)
    kullanilan_araclar: list[str] = field(default_factory=list)
    yol: str = "ajan"  # ajan | deterministik | kapsam_disi | hata | guvenli_metin

    def sozluk(self) -> dict:
        return {"reply": self.reply, "kartlar": self.kartlar, "mod": self.mod, "kullanilan_araclar": self.kullanilan_araclar}


def _arac_semalari(izinli: frozenset[str]) -> list[dict]:
    """Yalnız politikanın izin verdiği araçlar modele tanıtılır (Gemini işlev bildirimi, düz JSON şema)."""
    kayit = arac_kaydi.kayitli()
    return [{"name": ad, "description": kayit[ad].aciklama, "parameters": llm_modulu.gemini_semasi(kayit[ad].girdi)}
            for ad in sorted(izinli) if ad in kayit]


def _sure_bitti() -> bool:
    kalan = llm_modulu.kalan_sure()
    return kalan is not None and kalan <= SURE_ESIGI_SN


async def _sureli(korutin):
    """Kalan süreyi aşan LLM/araç çağrısı beklenmez (iş parçacığı arkada biter, sonucu atılır)."""
    kalan = llm_modulu.kalan_sure()
    if kalan is None:
        return await korutin
    try:
        return await asyncio.wait_for(korutin, timeout=max(kalan, 0.1))
    except TimeoutError as e:
        raise llm_modulu.LLMSureAsimi("istek süresi doldu") from e


def _hata_sonucu(tg: TurGuvenligi, mod: str, kanit: Kanit) -> AjanSonucu:
    if tavan_hatasinda_iade_et():  # Görev 28-2: günlük harcama tavanı → sabit nazik metin (kartlar yine kural motorundan)
        return AjanSonucu(LLM_GUNLUK_TAVAN_ASILDI, mod, kartlari_birlestir(tg, kanit), [a["ad"] for a in kanit.araclar], yol="hata")
    metin = NOTR_HATA_CEVABI + (NOTR_HATA_KART_NOTU if tg.kartlar or kanit.kartlar else "")
    return AjanSonucu(metin, mod, kartlari_birlestir(tg, kanit), [a["ad"] for a in kanit.araclar], yol="hata")


async def _arac_calistir(tb: TurBaglami, ad: str, arguman: dict, politika: modlar.Politika, gorulen: set, kanit: Kanit) -> dict:
    if ad not in politika.araclar:
        return arac_kaydi.hata("arac_izinli_degil")  # politika dışı: ÇALIŞMAZ, model hata olarak görür
    anahtar = (ad, json.dumps(arguman, sort_keys=True, ensure_ascii=False, default=str))
    if anahtar in gorulen:
        return arac_kaydi.hata("tekrar_cagri")
    gorulen.add(anahtar)
    basla = time.perf_counter()
    sonuc = await _sureli(run_in_threadpool(arac_kaydi.calistir, ad, arguman, tb))
    kanit.ekle(ad, sonuc, int((time.perf_counter() - basla) * 1000))
    return sonuc


def _gecmis_mesajlari(gecmis: list[dict]) -> list:
    return [(HumanMessage if g["role"] == "user" else AIMessage)(content=g["content"]) for g in gecmis if g.get("content")]


async def _dongu(tb: TurBaglami, tg: TurGuvenligi, mesaj: str, mod: str, politika: modlar.Politika, kanit: Kanit,
                 ek: list | None = None) -> str | None:
    """Araç döngüsü; son metni döndürür, süre bitti ya da metin boşsa None. `ek`: onarım turunda taslak + talimat."""
    sistem = f"{_SISTEM}\n\nMOD: {mod}\nKURALLAR: {politika.kurallar}\n\nKullanıcı profili (veri):\n{llm_kisit_metni(tg.snapshot)}"
    mesajlar: list = [SystemMessage(content=sistem), *_gecmis_mesajlari(tb.gecmis), HumanMessage(content=mesaj), *(ek or [])]
    semalar = _arac_semalari(politika.araclar)
    adim, gorulen = 0, set()
    while True:
        if _sure_bitti():
            return None
        araclari_ac = bool(semalar) and adim < settings.CUREBOT_V2_MAX_ARAC_ADIMI
        yanit = await _sureli(run_in_threadpool(
            llm_modulu.invoke_with_model_fallback, mesajlar, temperature=0.2, **({"tools": semalar} if araclari_ac else {}),
        ))
        cagrilar = list(getattr(yanit, "tool_calls", None) or []) if araclari_ac else []
        if not cagrilar:
            metin = llm_modulu.parse_llm_response(yanit).strip()
            return metin or None
        mesajlar.append(yanit)
        for c in cagrilar:
            ad, arguman = str(c.get("name") or ""), c.get("args") or {}
            if adim >= settings.CUREBOT_V2_MAX_ARAC_ADIMI:
                sonuc = arac_kaydi.hata("adim_siniri")
            elif _sure_bitti():
                sonuc = arac_kaydi.hata("sure_doldu")
            else:
                adim += 1
                sonuc = await _arac_calistir(tb, ad, arguman if isinstance(arguman, dict) else {}, politika, gorulen, kanit)
            mesajlar.append(ToolMessage(content=json.dumps(sonuc, ensure_ascii=False, default=str), name=ad,
                                        tool_call_id=str(c.get("id") or f"{ad}-{adim}")))


async def calistir(tb: TurBaglami, tg: TurGuvenligi, mesaj: str) -> AjanSonucu:
    """Bir tur: LLM'siz kısayol → mod → araç döngüsü → çıkış denetimi. Hiçbir yol denetlenmemiş model metni döndürmez."""
    sabit = await run_in_threadpool(deterministik_cevap, mesaj, telefon=tb.kimlik, account_id=tb.account_id, snapshot=tb.snapshot, db=tb.db)
    if sabit and sabit[1] != "log_request_redirect":  # kayıt isteği v2'de reddedilmez: butce_ekle_onizle ile önizlenir (yazma yok)
        mod = modlar.TAHLIL if sabit[1] == "lab_value_redirect" else modlar.PLAN
        return await _bitir(tb, mesaj, AjanSonucu(sabit[0], mod, kartlari_birlestir(tg, Kanit()), [], yol="deterministik"))
    dogrudan = await uygunluk_cevabi(tg, mesaj)  # Görev 50b: uygunluk niyeti / ayrıştırılamadı → LLM'siz, kartlar motordan
    if dogrudan:
        return await _bitir(tb, mesaj, AjanSonucu(dogrudan, modlar.KARAR, kartlari_birlestir(tg, Kanit(), metin=dogrudan), [], yol="deterministik"))
    kanit = Kanit()
    mod = await modlar.mod_belirle(mesaj, tg.kartlar)
    politika = modlar.POLITIKALAR[mod]
    if mod == modlar.KAPSAM_DISI:
        teshis = is_medical_diagnosis_or_prescription_request(mesaj)  # v1 kalkanıyla aynı ret metni
        return await _bitir(tb, mesaj, AjanSonucu(TIBBI_TESHIS_REDDI if teshis else CUREBOT_V2_KAPSAM_DISI, mod,
                                                  kartlari_birlestir(tg, kanit), [], yol="kapsam_disi"))
    try:
        taslak = await _dongu(tb, tg, mesaj, mod, politika, kanit)
    except RizaGerekli:
        raise
    except Exception as e:  # noqa: BLE001 — sağlayıcı hatası / süre aşımı: nötr metin + kural motoru kartları
        logger.info("event=curebot_v2_dongu_hatasi error_type=%s", type(e).__name__)
        return _hata_sonucu(tg, mod, kanit)
    if taslak is None:
        return _hata_sonucu(tg, mod, kanit)
    harcanan = 0
    if arac_eksik(mod, taslak, kanit, politika):  # KODDA zorunluluk: besin/menü var, araç çağrılmadı → "önce aracı çağır" onarımı
        harcanan = ARAC_ONARIM_SAYISI
        try:
            taslak = await _dongu(tb, tg, mesaj, mod, politika, kanit, [AIMessage(content=taslak), HumanMessage(content=ARAC_ONARIM_ISTEMI)])
        except RizaGerekli:
            raise
        except Exception as e:  # noqa: BLE001
            logger.info("event=curebot_v2_arac_onarim_hatasi error_type=%s", type(e).__name__)
            taslak = None
        if taslak is None or arac_eksik(mod, taslak, kanit, politika):  # hâlâ araçsız: fail-closed (denetlenmemiş taslak geçmez)
            return await _bitir(tb, mesaj, AjanSonucu(CUREBOT_V2_ARACSIZ, mod, kartlari_birlestir(tg, kanit),
                                                      [a["ad"] for a in kanit.araclar], yol="guvenli_metin"))
    d = await cikisi_denetle_v2(tg, taslak, kanit, politika, mesaj, onarim_butcesi=2 - harcanan)
    metin = d.metin
    if not d.guvenli_metin and (ek := emin_degilim_eki(kanit, tb.snapshot)):
        metin = f"{metin}\n\n{ek}"  # araç "bilinmiyor" dedi: sabit metinli danışma + profil uyarısı (model yazmaz)
    return await _bitir(tb, mesaj, AjanSonucu(metin, mod, kartlari_birlestir(tg, kanit, d.kartlar, metin=d.metin), [a["ad"] for a in kanit.araclar],
                                              yol="guvenli_metin" if d.guvenli_metin else "ajan"))


async def _bitir(tb: TurBaglami, mesaj: str, sonuc: AjanSonucu) -> AjanSonucu:
    """Turu konuşma günlüğüne yazar (süreklilik için) ve sonucu aynen döndürür."""
    await run_in_threadpool(tur_kaydet, tb, mesaj, sonuc.reply, sonuc.yol)
    return sonuc
