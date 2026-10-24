"""CureBot sohbet güvenlik katmanı (Görev 25c; mevcut merdiven üzerinde, v2 değil).

`chat.py` yalnız buradaki fonksiyonları çağırır; borç dosyası büyümesin diye mantık burada durur.
- `tur_baslat`: istek süresi (30 sn) + girişteki besin adlarının deterministik karar kartları; kartlar
  `llm_kisit_metni` üzerinden araç ajanına ve graf düğümlerine "çelişme" kısıtı olarak gider.
- `dogrudan_karar_cevabi`: kartlı (Kaçın/Dikkat) öğe hakkında doğrudan evet/hayır sorusu → LLM YOK.
- `deterministik_cevap`: tahlil değeri, "yedim ekle", "bugün kaç kalori" → LLM'siz, dürüst cevap.
- `cikisi_denetle`: model metnindeki Kaçın öğesi olumlu sunulmuşsa ≤2 kısıtlı yeniden yazım,
  olmazsa fail-closed güvenli metin; Kaçın/Dikkat öğelerinin kartları her durumda eklenir.
- `hata_cevabi`: sağlayıcı hatası/süre aşımı → öğün şablonu yalnız öğün niyetinde, diğerinde nötr metin.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.config import settings
from src.llm import invoke_with_model_fallback, istek_suresi_baslat, parse_llm_response
from src.quota_gate import tavan_hatasinda_iade_et
from src.logger import get_logger
from src.messages import (
    CIKIS_GUVENLI_DEGIL, KAYIT_SOHBETTEN_YAPILMAZ, LLM_GUNLUK_TAVAN_ASILDI, NOTR_HATA_CEVABI, NOTR_HATA_KART_NOTU, TAHLIL_YORUMLANMAZ,
    butce_gun_cevabi, karar_kisa_cevabi,
)
from src.quality.besin_karari import (
    EMIN_DEGIL, KACIN, KBH_KURAL_KIMLIGI, KISIT_YOK, KararKarti, uyari_karti_mi, besin_adlarini_cikar, dogrudan_karar_sorusu, karar_kartlari, celiskili_sunumlar,
)
from src.quality.food_constraints import generate_with_safety_repair, resolve_food_constraints_from_snapshot
from src.quality.ingredient_catalog import normalize_catalog_text
from src.quality.llm_constraints import tur_kararlarini_kur

logger = get_logger(__name__)

_OGUN_NIYETLERI = {"meal_recommendation", "meal_followup", "dessert_craving", "coffee_habit", "emotional_support"}
_KAYIT_FIILI = r"(ekle|ekler\s+mi\w*|ekleyebilir\w*|ekleyin|kaydet|kaydeder\s+mi\w*|kaydedebilir\w*|kaydedin|isle|isler\s+mi\w*)"
_EKLE = re.compile(rf"\b(yedim|ictim|tukettim)\b.*\b{_KAYIT_FIILI}\b|\b{_KAYIT_FIILI}\b.*\b(yedim|ictim|tukettim)\b")
# Belirti/acil dili: kayıt ya da bütçe kısa devresi YAPILMAZ, mesaj merdivenin geri kalanına gider.
_BELIRTI = re.compile(r"nefes|bogaz\w*|sis(ti|iyor|lik)|kasin|dokuntu|bayil|agri|sanci|bulanti|kus(tum|ma)|ishal|alerjik|reaksiyon|acil|112")
_BUTCE = re.compile(
    r"\b(kac|ne\s+kadar)\s+(kalori|kcal|sodyum|tuz)\b.*\b(aldim|yedim|tukettim)\b"
    r"|\b(tuz|sodyum|kalori)\w*\s+ne\s+durumda"
    r"|\bbugun(ku)?\b.*\b(kalori|sodyum|tuz)\w*\b.*\b(durum\w*|kac|ne\s+kadar)\b"
)
# Tahlil DEĞERİ: tahlil terimi + hemen ardından sayı (en fazla bir kelime arayla) ya da "çıktı/geldi".
# Yalnız "tahlil" kelimesi ("dün tahlil yaptırdım, ne yiyebilirim") tetiklemez; mevcut tahlil rehberi yolu kalır.
_TAHLIL_TERIMI = (r"(tahlil|potasyum|sodyum|kreatinin|hba1c|inr|kolesterol|ldl|hdl|trigliserid|ferritin|b12|tsh|glukoz"
                  r"|seker|urik\s+asi[dt]|hemoglobin|vitamin\s+d|d\s+vitamini)"
                  r"(?!(li|lu|siz|suz)\b|\w*\s+hastalig)")  # "şekerli kek", "şeker hastalığım" tahlil değeri değil
# Sayıdan sonra porsiyon/tüketim/süre birimi gelirse tahlil değeri değildir ("sodyum 400 mg aldım", "2 dilim").
_SAYI = r"\d+(?:[.,]\d+)?(?!\s*(mg(?!\s*/)|g\b|gr\b|gram|dilim|bardak|kasik|adet|porsiyon|kcal|kalori|yil))"
_TAHLIL_DEGERI = re.compile(rf"\b{_TAHLIL_TERIMI}\w*\s+(\w+\s+)?{_SAYI}|\b{_TAHLIL_TERIMI}\w*\b.*\b(cikti|geldi)\b")


@dataclass
class TurGuvenligi:
    snapshot: object
    ilaclar: list[str]
    kartlar: list[KararKarti] = field(default_factory=list)
    fc: object = None

    def kartlar_ile(self, ekler) -> list[KararKarti]:
        """Giriş kartları + ek kartlar (aynı ad bir kez; giriş kartı önce)."""
        gorulen, sonuc = set(), []
        for k in [*self.kartlar, *ekler]:
            anahtar = normalize_catalog_text(k.yemek)
            if anahtar not in gorulen:
                gorulen.add(anahtar)
                sonuc.append(k)
        return sonuc


def tur_baslat(snapshot, mesaj: str, ilaclar: list[str]) -> TurGuvenligi:
    istek_suresi_baslat(settings.CHAT_TOPLAM_SURE_SN)
    fc = resolve_food_constraints_from_snapshot(snapshot)
    tg = TurGuvenligi(snapshot=snapshot, ilaclar=list(ilaclar), fc=fc)
    kartlar = karar_kartlari(fc, tg.ilaclar, list(snapshot.diseases), besin_adlarini_cikar(mesaj, haric_dahil=True))
    # "Kayıtlı kısıt bulunmadı" yalnız doğrudan sorulan öğe için gösterilir; aksi hâlde gürültü ve onay gibi okunur.
    tg.kartlar = [k for k in kartlar if k.karar != KISIT_YOK or dogrudan_karar_sorusu(mesaj, k)]
    # LLM'e "kesin karar" olarak yalnız kısıt bildiren kararlar gider; "kısıt bulunmadı" onay gibi okunur.
    tur_kararlarini_kur((k.yemek, k.karar) for k in kisit_kartlari(tg))
    return tg


def kisit_kartlari(tg: TurGuvenligi) -> list[KararKarti]:
    """LLM istemine "kesin karar" olarak girecek kartlar: "Kayıtlı kısıt bulunmadı" onay gibi okunur, girmez."""
    return [k for k in tg.kartlar if k.karar != KISIT_YOK]


def kart_olayi(kartlar) -> dict:
    return {"kartlar": _kbh_kartlarini_grupla([k.sozluk() for k in kartlar])}


def _kbh_kartlarini_grupla(kartlar: list[dict]) -> list[dict]:
    """Yalnız gösterim (karar kartları değişmez): yalnız genel KBH nedeniyle "Emin değilim" olan kartlar tek satırda birleşir."""
    def genel(k: dict) -> bool:
        return k["karar"] == EMIN_DEGIL and k["kural_kimlikleri"] == [KBH_KURAL_KIMLIGI]

    adlar = [k["yemek"] for k in kartlar if genel(k)]
    if len(adlar) < 2:
        return kartlar
    sonuc, eklendi = [], False
    for k in kartlar:
        if not genel(k):
            sonuc.append(k)
        elif not eklendi:
            sonuc.append({**k, "yemek": ", ".join(adlar)})
            eklendi = True
    return sonuc


def dogrudan_karar_cevabi(tg: TurGuvenligi, mesaj: str) -> str | None:
    hedef = [k for k in tg.kartlar if uyari_karti_mi(k) and dogrudan_karar_sorusu(mesaj, k)]
    return karar_kisa_cevabi([k.sozluk() for k in hedef]) if hedef else None


def _gun_durumu(telefon: str, account_id: str, snapshot, db) -> dict | None:
    from src.budget import servis
    from src.routers.budget import _baglam
    from src.saat import bugun

    try:
        return servis.gun_durumu(_baglam(telefon, account_id, snapshot.target_key, db), bugun())
    except Exception as e:  # aile kapsamı / profil yok: deterministik yol devre dışı, merdiven devam eder
        logger.info("event=chat_budget_answer_skipped error_type=%s", type(e).__name__)
        return None


def deterministik_cevap(mesaj: str, *, telefon: str, account_id: str, snapshot, db) -> tuple[str, str] | None:
    """(cevap, response_path) ya da None. Sıra: bütçe sayısı → kayıt isteği → tahlil değeri."""
    metin = normalize_catalog_text(mesaj)
    if _TAHLIL_DEGERI.search(metin):
        return TAHLIL_YORUMLANMAZ, "lab_value_redirect"  # metin 112/acil yönlendirmesini zaten taşır
    if _BELIRTI.search(metin):
        return None
    if _BUTCE.search(metin):
        durum = _gun_durumu(telefon, account_id, snapshot, db)
        if durum is not None:
            return butce_gun_cevabi(durum), "budget_status"
    if _EKLE.search(metin):
        return KAYIT_SOHBETTEN_YAPILMAZ, "log_request_redirect"
    return None


def cikis_kartlari(tg: TurGuvenligi, cevap: str) -> list[KararKarti]:
    """Cevapta adı geçen Kaçın/Dikkat öğelerinin kartları (dışarıda bırakılan adlar sayılmaz)."""
    kartlar = karar_kartlari(tg.fc, tg.ilaclar, list(tg.snapshot.diseases), besin_adlarini_cikar(cevap))
    return [k for k in kartlar if uyari_karti_mi(k)]


def cikis_celiskisi(tg: TurGuvenligi, cevap: str) -> list[str]:
    return celiskili_sunumlar(cevap or "", tg.kartlar_ile(cikis_kartlari(tg, cevap or "")))


def _yeniden_yaz(cevap: str, ogeler: list[tuple[str, str]]) -> str:
    """Kısıtlı yeniden yazım. Modele yalnız (besin adı, karar) gider; gerekçe metni (ilaç adı) gitmez."""
    istem = (
        "Aşağıdaki Türkçe beslenme cevabını yeniden yaz. Kural motorunun bu kişi için kararları: "
        f"{'; '.join(f'{ad}: {karar}' for ad, karar in ogeler)}. 'Kaçın' olanı önerme ve uygun/yenebilir diye sunma; "
        "gerekiyorsa yalnız kaçınılması gerektiğini söyle ve yerine başka bir seçenek ver. 'Dikkat' olanı koşulsuz uygun "
        "diye sunma; miktar ve zamanlama için hekime ya da diyetisyene danışılmasını söyle. 'Emin değilim' olanı da "
        "uygun diye sunma; uygunluğunun kişiye ve tahlillere göre değiştiğini, hekime ya da diyetisyene danışılması "
        "gerektiğini söyle. Kalori, makro ya da doz "
        f"sayısı yazma. Diğer içeriği koru. Yalnız yeni cevabı döndür.\n\nCEVAP:\n{cevap}"
    )
    return parse_llm_response(invoke_with_model_fallback(istem, temperature=0.2)).strip()


async def cikisi_denetle(tg: TurGuvenligi, cevap: str, max_onarim: int = 2) -> tuple[str, list[KararKarti], int]:
    """Model metnini denetler: (son metin, eklenecek kartlar, onarım sayısı).
    Kural kararıyla çelişen sunum varsa ≤2 kısıtlı yeniden yazım; geçmezse fail-closed güvenli metin."""
    from starlette.concurrency import run_in_threadpool

    def denetle(taslak):
        celiski = cikis_celiskisi(tg, taslak)
        return {"blocked": bool(celiski) or not (taslak or "").strip(), "reasons": celiski}

    ilk = cevap
    karar_of = {k.yemek: k.karar for k in tg.kartlar_ile(cikis_kartlari(tg, ilk))}

    async def uret(geri_bildirim):
        if geri_bildirim is None:
            return ilk
        ogeler = [(ad, karar_of.get(ad, KACIN)) for ad in geri_bildirim.get("blocked_ingredients") or []]
        return await run_in_threadpool(_yeniden_yaz, ilk, ogeler)

    try:
        son, guvenlik, onarim = await generate_with_safety_repair(generate=uret, check=denetle, constraints=tg.fc, max_repairs=max_onarim)
    except Exception as e:  # yeniden yazım çağrısı düştü: denetlenmemiş metin ASLA geçmez
        logger.info("event=chat_output_repair_failed error_type=%s", type(e).__name__)
        son, guvenlik, onarim = ilk, denetle(ilk), 0
    if guvenlik.get("blocked"):
        son = CIKIS_GUVENLI_DEGIL
    return son, tg.kartlar_ile(cikis_kartlari(tg, son if son != CIKIS_GUVENLI_DEGIL else ilk)), onarim


def ogun_sablonu_uygun_mu(plan, tg: TurGuvenligi | None) -> bool:
    """Öğün şablonu yalnız öğün niyetinde ve girişte kartlı bir besin/soru yokken."""
    return (getattr(plan, "intent", "") in _OGUN_NIYETLERI and not getattr(plan, "needs_safety_gate", False)
            and getattr(plan, "risk_subject", "") != "explicit_food_request" and not (tg and tg.kartlar))


def hata_cevabi(plan, tg: TurGuvenligi | None, sablon) -> str:
    """Sağlayıcı hatası / süre aşımı cevabı. `sablon()` yalnız öğün niyetinde çağrılır.

    Hata günlük LLM harcama tavanındansa (Görev 28-2) öğün şablonu da dahil sabit nazik metin döner."""
    if tavan_hatasinda_iade_et():  # kota hakkı da geri verilir
        return LLM_GUNLUK_TAVAN_ASILDI
    if ogun_sablonu_uygun_mu(plan, tg):
        return sablon()
    return NOTR_HATA_CEVABI + (NOTR_HATA_KART_NOTU if tg and tg.kartlar else "")

