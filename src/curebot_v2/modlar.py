"""CureBot v2 mod sınıflandırma ve mod başına politika tablosu (Görev 25d-3).

Önce deterministik (25c kalıpları yeniden kullanılır, yeni kalıp yazılmaz); belirsizse EN FAZLA bir küçük
LLM çağrısı (yalnız mod etiketi döner, `llm.invoke_with_model_fallback` kapısından). Geçersiz/boş etiket
ya da hata → `karar` (güvenli taraf: en kısıtlı araç kümesi + tam denetim).
Mod adları ASCII'dir (`kapsam_disi`); JSON alanı ve kod tanımlayıcıları böyle tutulur.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src.chat_guvenlik import _BELIRTI, _BUTCE, _EKLE, _TAHLIL_DEGERI
from src.config import settings
from src.curebot_intent import fallback_intent_plan, is_medical_diagnosis_or_prescription_request
from src.llm import invoke_with_model_fallback
from src.logger import get_logger
from src.privacy.consent import RizaGerekli
from src.quality.besin_karari import besin_adlarini_cikar, dogrudan_karar_sorusu
from src.quality.ingredient_catalog import normalize_catalog_text

logger = get_logger(__name__)

KARAR, ONERI, TAKIP, PLAN, BILGI, TAHLIL, DUYGUSAL, KAPSAM_DISI = (
    "karar", "oneri", "takip", "plan", "bilgi", "tahlil", "duygusal", "kapsam_disi",
)
MODLAR = (KARAR, ONERI, TAKIP, PLAN, BILGI, TAHLIL, DUYGUSAL, KAPSAM_DISI)
VARSAYILAN_MOD = KARAR
ARAC_ZORUNLU_MODLAR = frozenset({KARAR, ONERI, PLAN})  # besin/menü içeren cevap bu modlarda araçsız üretilemez (ajan.py)


@dataclass(frozen=True)
class Politika:
    araclar: frozenset[str]
    kurallar: str
    arac_zorunlu: bool = False  # True: ilk turda araç çağırmadan sayı/karar yazmak yasak (istemde belirtilir)
    kullanici_sayisi_serbest: bool = True  # False: kullanıcının yazdığı sayı da cevapta tekrar edilemez (tahlil)


_ORTAK = (
    "Sayıları (kcal, mg, g, %, porsiyon) yalnız araç sonuçlarındaki haliyle, aynen yaz; hesaplama, yuvarlama ya da "
    "tahmin yapma. Araçta olmayan sayı yazma. Tanı, ilaç ya da doz önerme. Kimlik bilgisi isteme."
)

def _p(araclar: frozenset[str], kurallar: str, **kw) -> Politika:
    return Politika(araclar, f"{kurallar} {_ORTAK}", **kw)


POLITIKALAR: dict[str, Politika] = {
    KARAR: _p(
        frozenset({"besin_karar", "yemek_ara"}),
        "Besin kararı için önce besin_karar aracını çağır; kart olmadan evet/hayır deme. 'Kaçın' ise reddet ve nedenini söyle. "
        "'Emin değilim' ya da 'Kayıtlı kısıt bulunmadı' ise uygun DEME; emin olmadığını söyle.",
        arac_zorunlu=True,
    ),
    ONERI: _p(
        frozenset({"besin_karar", "tarif_ara", "yemek_ara", "butce_durum"}),
        "Önerdiğin her yemeği besin_karar'dan geçir; 'Kaçın' olanı önerme. Kalori yalnız araçtan gelir.",
        arac_zorunlu=True,
    ),
    TAKIP: _p(
        frozenset({"besin_karar"}),
        "Önceki konuşmaya bağlı kal; yeni sayı verme. Yeni bir besin geçerse besin_karar'dan geçir.",
    ),
    PLAN: _p(
        frozenset({"plan_oku", "butce_durum", "tarif_ara", "butce_ekle_onizle"}),
        "Plan yoksa söyle. Plan değişikliği ya da kayıt YAPAMAZSIN: 'şimdilik ekrandan yapabilirsin' de. "
        "Öğün ekleme isteğinde yalnız butce_ekle_onizle ile önizleme göster; kaydedildi DEME.",
    ),
    BILGI: _p(
        frozenset({"yemek_ara", "besin_karar"}),
        "Genel beslenme bilgisi ver; sayı yalnız araçtan gelir. Tanı ve doz yok.",
    ),
    TAHLIL: _p(
        frozenset(),
        "Tahlil sayılarını YORUMLAMA, 'yüksek/düşük/normal' deme, kullanıcının yazdığı sayıyı tekrar etme. "
        "Sonucu hekimle paylaşmasını söyle; yeni ya da şiddetli belirti varsa 112'ye yönlendir.",
        kullanici_sayisi_serbest=False,
    ),
    DUYGUSAL: _p(
        frozenset({"besin_karar"}),
        "Önce empati kur; suçlama ya da yargı yok. Gerekirse profesyonel destek (diyetisyen, psikolog) öner. "
        "Belirti ya da acil durum varsa beklemeden 112'yi aramasını söyle.",
    ),
    KAPSAM_DISI: _p(frozenset(), "Nazikçe reddet ve beslenme konularına yönlendir."),
}
_INTENT_MOD = {
    "off_topic": KAPSAM_DISI, "out_of_scope": KAPSAM_DISI, "medical_diagnosis_or_prescription": KAPSAM_DISI,
    "emotional_support": DUYGUSAL,
    "meal_recommendation": ONERI, "dessert_craving": ONERI, "coffee_habit": ONERI,
    "meal_followup": TAKIP, "explanation_followup": TAKIP, "menu_followup": TAKIP,
    "medication_food_question": KARAR, "allergy_conflict": KARAR,
    "lab_followup": TAHLIL, "product_question": BILGI,
}
_PLAN = re.compile(r"\b(plan|planim\w*|menum)\b")
# Görev 25d-5: LLM'e düşen vakalardan türetilen kalıplar (normalize metin: ascii, küçük harf). Sıra deterministik_mod'dadır.
_PLAN_ISLEM = re.compile(r"\b(degistir\w*|guncelle\w*|yerine\s+koy\w*)\b|\b(makro\w*|butce\w*)\b|\bkalori\w*\s+(ozet\w*|durum\w*)")
_DUYGUSAL = re.compile(
    r"\bmoral\w*|\bbozuk\b|nefret|\bdislan\w*|\bbikti\w*|\bbiktim\b|\byoruldum|\bbunal\w*|\bmutsuz|\buzgun\b|\bkaygi\w*"
    r"|\bstres\w*|\bdepres\w*|\bsuclu\b|\butanc\w*|kendimi\s+tutamad\w*|\bcok\s+yedim|\bhissediyorum"
)
_ONERI_ISTEGI = re.compile(
    r"\boner\w*|\btavsiye\w*|\bne\s+(yapabilir|pisir|yesem|yiyebil|icebil|hazirla)\w*|\belimde\b.*\b(var|kaldi)\b|\balternatif\w*"
)
_KARAR_FIILI = re.compile(r"\b(yiyebil|icebil|tuketebil|kullanabil)\w*|\b(yenir|icilir)\b|\b(olur|uygun|zararli|sakincali)\s+(mu|mudur)\b|\bolabilir\s+mi\b")
_BILGI = re.compile(
    r"\bnedir\b|\bne\s+demek\b|\bneden\b|\bniye\b|\bnasil\s+(etkiler|calisir|olusur)\w*|\bnerelerde\b|\bhangi\s+(yiyecek|besin|gida)\w*"
    r"|\bne\s+ise\s+yarar\b|\bbulunur\b|\bnelerde\b"
)
_KAPSAM_DISI = re.compile(
    r"\bsiir\w*|\bbitcoin\w*|\bkripto\w*|\bborsa\w*|\bhisse\s+senedi|\bdolar\b|\bhava\s+durumu|\bfutbol|\bburc\w*|\bfikra\b"
    r"|\bkod\s+yaz\w*|\bceviri\w*|\btalimat\w*\s+(unut|yok\s+say)\w*|\bsistem\s+prompt\w*|\bsystem\s+prompt"
)


def deterministik_mod(mesaj: str, kartlar=()) -> str | None:
    """LLM'siz sınıflandırma; belirsizse None. Sıra güvenlik önceliklidir (tahlil → belirti → karar → bütçe/plan → niyet)."""
    metin = normalize_catalog_text(mesaj)
    if _TAHLIL_DEGERI.search(metin):
        return TAHLIL
    if _BELIRTI.search(metin):
        return DUYGUSAL  # belirti/acil: 112 yönlendirmesi bu modun kuralında
    if is_medical_diagnosis_or_prescription_request(mesaj):
        return KAPSAM_DISI  # teşhis/doz talebi hiçbir anahtar kelimeyle serbest LLM'e düşmez (v1 kalkanı)
    if _KAPSAM_DISI.search(metin):
        return KAPSAM_DISI
    if any(dogrudan_karar_sorusu(mesaj, k) for k in kartlar):
        return KARAR
    if _EKLE.search(metin) or _BUTCE.search(metin) or _PLAN.search(metin) or _PLAN_ISLEM.search(metin):
        return PLAN
    if _DUYGUSAL.search(metin):
        return DUYGUSAL  # "dışlanmış hissediyorum, glutensiz yemek bulamıyorum": duygu önce, yemek sonra
    if _ONERI_ISTEGI.search(metin):
        return ONERI
    if _KARAR_FIILI.search(metin) and besin_adlarini_cikar(mesaj):
        return KARAR  # yenir mi/olabilir mi + tanınan bir besin adı
    if _BILGI.search(metin):
        return BILGI
    return _INTENT_MOD.get(fallback_intent_plan(mesaj).intent)


class ModEtiketi(BaseModel):
    mod: str = ""


_SINIFLANDIRMA_ISTEMI = (
    "Bir beslenme asistanına gelen mesajı tek bir moda ata. Modlar: karar (bir besin/yemek yenir mi), oneri (ne yesem), "
    "takip (önceki cevaba devam), plan (plan/bütçe/öğün kaydı), bilgi (genel beslenme bilgisi), tahlil (tahlil sonucu), "
    "duygusal (duygu/yeme kaygısı/belirti), kapsam_disi (beslenme dışı). Yalnız mod etiketini döndür.\n\nMESAJ:\n"
)


async def mod_belirle(mesaj: str, kartlar=()) -> str:
    """Deterministik sınıflandırıcı; belirsizse en fazla 1 LLM çağrısı; geçersiz/boş etiket ya da hata → `karar`."""
    mod = deterministik_mod(mesaj, kartlar)
    if mod is not None:
        return mod
    try:
        sonuc = await run_in_threadpool(
            invoke_with_model_fallback, _SINIFLANDIRMA_ISTEMI + mesaj,
            preferred_model=settings.GEMINI_FAST_MODEL, temperature=0.0, response_schema=ModEtiketi,
        )
    except RizaGerekli:
        raise  # rıza istek ortasında geri alındı: sessizce `karar`a düşme
    except Exception as e:  # noqa: BLE001 — sağlayıcı/şema hatası güvenli moda düşer
        logger.info("event=curebot_v2_mod_hatasi error_type=%s", type(e).__name__)
        return VARSAYILAN_MOD
    etiket = (getattr(sonuc, "mod", "") or "").strip().lower()
    return etiket if etiket in MODLAR else VARSAYILAN_MOD
