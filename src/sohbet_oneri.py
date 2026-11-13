"""CureBot sohbet önerisi — motorun aday havuzundan üretim (Görev 62 K1).

Kök neden (teşhis 13 Kas 2026): Kaçın düzeyi profilde (alerji / avoid ilaç / block hastalık) serbest üretimin
niteleyicili adları ("taze elma", "az zeytinyağı") motor sözlüğünde yok; kart "Emin değilim", çıkış denetimi metni
engelliyor. Model sözcük dağarcığı motorun kapalı sözlüğünün içinde kalmıyordu. Çözüm: besin ADLARI motorun kendi
sözlüğünden gelir; CHECK değişmez.

- Aday evreni yalnız VERİDEN: malzemeli standart yemek adları (T1) ∪ katalog kanonik adları (T2). Elle liste yok.
- Profil süzgeci `uretim_karari`'nın KENDİSİ; havuza yalnız "kısıt yok" ve Dikkat girer (kopya karar mantığı yok).
- Model yalnız havuz kimliği seçer (şema enum'u); içerik ekleyen niteleyici ("peynirli") serbest metin değil, ek kimliktir.
  Açıklama serbest metindir ve tüm cevap değişmemiş CHECK'ten geçer ("nutellalı krep" fail-closed kalır).
- Dikkat gerekçesi metne yazılmaz: karar kartı kanalından gelir (tek kanal; ilaç adı taslak ayrıştırıcısına gitmez).
- Yol yalnız `kacin_duzeyi_profil` doğruyken ve öneri niyetinde açılır; diğer profiller serbest yol (kurucu kararı).
- Zero-PHI: günlüğe yalnız aday sayısı.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, create_model
from starlette.concurrency import run_in_threadpool

from src.chat_guvenlik import _OGUN_NIYETLERI, TurGuvenligi
from src.llm import invoke_with_model_fallback
from src.logger import get_logger, log_failure
from src.messages import HAVUZ_DIKKAT_NOTU
from src.privacy.consent import RizaGerekli
from src.quality.besin_karari import DIKKAT, KISIT_YOK, uretim_karari
from src.quality.ingredient_catalog import load_ingredient_catalog, normalize_catalog_text
from src.standart_yemek import yemekler

logger = get_logger(__name__)

HAVUZ_ESIGI = 3  # istem formatı 2–3 seçenek ister; altında LLM çağrılmaz, taslak yok (kurucu onayı, 13 Kas 2026)


@dataclass(frozen=True)
class Aday:
    kimlik: str
    ad: str
    karar: str
    gerekce: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def aday_evreni() -> tuple[str, ...]:
    """T1 (malzemeli standart yemek) ∪ T2 (katalog kanonik adı); aynı ad bir kez."""
    adlar = [y["ad"] for y in yemekler() if y.get("malzemeler")]
    adlar += [i["canonical_name"] for i in load_ingredient_catalog()["ingredients"]]
    gorulen: dict[str, str] = {}
    for ad in adlar:
        gorulen.setdefault(normalize_catalog_text(ad), ad)
    return tuple(gorulen.values())


def aday_havuzu(fc, ilaclar, hastaliklar) -> list[Aday]:
    """Profil için havuz: `uretim_karari` kartı "kısıt yok" ya da Dikkat olan T1/T2 adları. İlaç kaynağı
    `uretim_karari` sözleşmesiyle aynı: kayıtlı ilaçlar ∪ çözülmüş ilaç kısıtları (sıkı yön)."""
    ilac = list(dict.fromkeys([*(ilaclar or ()), *fc.medication_food_constraints]))
    kartlar = uretim_karari(fc, ilac, list(hastaliklar or ()), aday_evreni()).kartlar
    uygun = [k for k in kartlar if k.karar in {KISIT_YOK, DIKKAT}]
    return [Aday(f"a{i}", k.yemek, k.karar, tuple(k.gerekce)) for i, k in enumerate(uygun)]


def havuz_yolu_mu(tg: TurGuvenligi | None, plan) -> bool:
    """Kaçın düzeyi profil (motorun yüklemi, `kacin_duzeyi_profil`) + öğün öneren niyet."""
    return bool(tg is not None and tg.kacin_profili and getattr(plan, "intent", "") in _OGUN_NIYETLERI)


async def havuz_hazirla(tg: TurGuvenligi | None, plan, fc) -> list[Aday] | None:
    """Havuz yolu değilse None (serbest yol). Süzgeç CPU işidir (ölçüm 0,1–0,8 sn): thread havuzunda koşar."""
    if not havuz_yolu_mu(tg, plan):
        return None
    havuz = await run_in_threadpool(aday_havuzu, fc, tg.ilaclar, list(tg.snapshot.diseases))
    logger.info("event=sohbet_havuz aday_sayisi=%d", len(havuz))
    return havuz


def secim_semasi(kimlikler) -> type[BaseModel]:
    """Model çıktısı: yalnız havuz kimlikleri (enum). Havuz dışı kimlik şemaya uymaz → StructuredOutputError."""
    kimlik = Literal[tuple(kimlikler)]
    secim = create_model("HavuzSecimi", aday_id=(kimlik, ...),
                         ek_aday_idleri=(list[kimlik], Field(default_factory=list, max_length=3)),
                         aciklama=(str, Field(min_length=1, max_length=300)))
    return create_model("HavuzCevabi", giris=(str, Field(max_length=200)),
                        secimler=(list[secim], Field(min_length=1, max_length=3)),
                        kisa_not=(str, Field(default="", max_length=200)))


def secim_uret(istem: str, sema: type[BaseModel]) -> BaseModel:
    """Tek LLM kapısı (rıza, tavan, maskeleme, son tarih `invoke_with_model_fallback`'te)."""
    return invoke_with_model_fallback(istem, temperature=0.4, response_schema=sema)


def _geri_bildirim(havuz: list[Aday], geri_bildirim) -> tuple[set[str], bool]:
    """Onarım geri bildirimi hangi değişkene uygulanır: (çıkarılacak kimlikler, havuz dışı ad/sunum reddi var mı).
    Havuzdaki adla eşleşen ret → o kimlik şemadan çıkar; eşleşmeyen ret (açıklamadaki besin, kural uyarısı) → açıklama."""
    nedenler = [normalize_catalog_text(str(r)) for r in ((geri_bildirim or {}).get("blocked_ingredients") or ()) if str(r).strip()]
    adlar = {normalize_catalog_text(a.ad): a.kimlik for a in havuz}
    return {adlar[n] for n in nedenler if n in adlar}, any(n not in adlar for n in nedenler)


def _istem(havuz: list[Aday], mesaj: str, havuz_disi_red: bool, niyet: str = "", onceki_ogun: str = "",
           son_oneriler=()) -> str:
    tekrar = ", ".join(str(t) for t in son_oneriler) or "none"
    adaylar = "\n".join(f"{a.kimlik}: {a.ad}{' [Dikkat]' if a.karar == DIKKAT else ''}" for a in havuz)
    onarim = ("\nÖNCEKİ TASLAK DENETİMDEN GEÇMEDİ: giriş, açıklama ve notta hiçbir besin adı, marka ya da -lı/-li sıfatı "
              "yazma; besin yalnız kimlikle seçilir." if havuz_disi_red else "")
    return f"""You are CureBot, a warm Turkish nutrition decision-support assistant (not a dietitian or physician).
USER MESSAGE: {mesaj}
INTENT: {niyet or "meal_recommendation"}; PREVIOUS MEAL LABEL: {onceki_ogun or "none"} (meal_followup: stay on that meal;
emotional_support: acknowledge in giris that food decisions can feel tiring and offer one manageable option)
RECENTLY SUGGESTED (prefer different candidates unless the user asks for one of them): {tekrar}
CANDIDATE FOODS (pre-checked by a deterministic rule engine for this person; choose ONLY by id):
{adaylar}
Return the schema:
- giris: one short Turkish opening sentence. Do not name any food.
- secimler: 2-3 options that fit the user's request (meal time, craving). aday_id = the main food. ek_aday_idleri =
  optional side foods from the list; anything a -lı/-li adjective would add must be chosen here by id, never written.
  aciklama = one short Turkish sentence on why it fits. Do not write any food name, brand, ingredient or adjective in it.
- kisa_not: empty unless genuinely needed; no food names.
Items marked [Dikkat] need caution: prefer others; never present them as unconditionally fine.
No calorie, macro or dose numbers. Never claim a food treats a disease or affects a medicine.{onarim}
"""


def _yaz(cevap: BaseModel, havuz: list[Aday]) -> str:
    """Şemalı seçim → metin. Adlar havuzdaki kanonik adla yazılır; Dikkat kalemine sabit uyarı cümlesi eklenir."""
    kimlikte = {a.kimlik: a for a in havuz}
    satirlar = []
    for s in cevap.secimler:
        ana = kimlikte[s.aday_id]
        ekler = [kimlikte[k] for k in dict.fromkeys(s.ek_aday_idleri) if k != s.aday_id]
        bas = f"- **{ana.ad}**" + (f", yanında {', '.join(e.ad for e in ekler)}" if ekler else "")
        dikkat = any(a.karar == DIKKAT for a in (ana, *ekler))
        satirlar.append(f"{bas}: {s.aciklama.strip()}" + (f" {HAVUZ_DIKKAT_NOTU}" if dikkat else ""))
    parcalar = [cevap.giris.strip(), "\n".join(satirlar)]
    if cevap.kisa_not.strip():
        parcalar.append(f"Kısa not: {cevap.kisa_not.strip()}")
    return "\n\n".join(p for p in parcalar if p)


def havuz_cevabi(havuz: list[Aday], mesaj: str, geri_bildirim, niyet: str = "", onceki_ogun: str = "",
                 son_oneriler=()) -> str:
    """`generate(feedback)` sözleşmesi, serbest üreticiyle (`generate_curebot_natural_answer`) aynı: taslak metin ya da "".
    "" = taslak yok (onarımla tükenmiş havuz, sağlayıcı/şema hatası): CHECK boş taslağı engeller, sohbet denetimli
    deterministik merdivene düşer (`chat.py`). Rıza hatası yutulmaz."""
    cikarilan, havuz_disi = _geri_bildirim(havuz, geri_bildirim)
    aktif = [a for a in havuz if a.kimlik not in cikarilan]
    if len(aktif) < HAVUZ_ESIGI:  # dar havuz: LLM çağrılmaz; taslak yok → denetimli deterministik merdiven
        return ""
    # İstem ve şema try DIŞINDA: kurulum (kod) hatası yutulmaz, istisna olarak yükselir (chat.py nötr cevap + log).
    istem, sema = _istem(aktif, mesaj, havuz_disi, niyet, onceki_ogun, son_oneriler), secim_semasi([a.kimlik for a in aktif])
    try:
        cevap = secim_uret(istem, sema)
    except RizaGerekli:
        raise
    except Exception as e:  # noqa: BLE001 — yalnız LLM çağrısı: sağlayıcı/şema hatası = taslak yok → denetimli merdiven
        log_failure(logger, "sohbet_havuz_uretim", e, component="chat")
        return ""
    return _yaz(cevap, aktif)
