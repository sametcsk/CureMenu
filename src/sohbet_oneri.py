"""CureBot sohbet önerisi — motorun aday havuzundan üretim (Görev 62 K1 / Görev 76a B.1-B.4).

- Aday evreni yalnız GERÇEK YEMEK ve ÇÖZÜLEN HAZIR TARİFLERDEN: malzemeli standart yemek adları (30 yemek) ∪
  `suz_tarifleri` ile profil kısıtlarından geçen hazır tarifler (146 tarif). Tek malzeme adı havuza girmez.
- Profil süzgeci `uretim_karari` ve `suz_tarifleri`'nin KENDİSİ; kopya karar mantığı yok.
- Model yalnız havuz kimliği seçer ve yemek adı içermeyen bağlantı cümlesi yazar. Şablonla render edilen yemek
  kısmı motor kimlikleriyle doğrulanır; model cümlesinde yemek adı geçerse çıkış denetimi engeller.
"""
from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, create_model
from starlette.concurrency import run_in_threadpool

from src.chat_guvenlik import _OGUN_NIYETLERI, TurGuvenligi
from src.llm import invoke_with_model_fallback
from src.logger import get_logger, log_failure
from src.messages import (
    DAR_HAVUZ_GENEL_MESAJI, DAR_HAVUZ_KBH_MESAJI, HAVUZ_DIKKAT_NOTU, KALORI_HESAPLANAMADI,
    ONCEKI_ONERI_YOK_TARIF_MESAJI,
)
from src.privacy.consent import RizaGerekli
from src.quality import besin_karari as _bk_mod
from src.quality.besin_karari import DIKKAT, KBH_KURAL_KIMLIGI, KISIT_YOK, uretim_karari
from src.quality.ingredient_catalog import normalize_catalog_text
from src.standart_yemek import bul as standart_yemek_bul, yemekler

logger = get_logger(__name__)

HAVUZ_ESIGI = 3  # istem formatı 2–3 seçenek ister; altında LLM çağrılmaz, taslak yok (kurucu onayı, 13 Kas 2026)


@dataclass(frozen=True)
class Aday:
    kimlik: str
    ad: str
    karar: str
    gerekce: tuple[str, ...] = ()
    kaynak: str = "standart"
    kategori: str = ""
    recipe_id: str | None = None


@lru_cache(maxsize=1)
def aday_evreni() -> tuple[str, ...]:
    """Standart yemekler (malzemeli gerçek yemekler; Görev 76a B.1 — ham katalog malzemeleri hariç)."""
    adlar = [y["ad"] for y in yemekler() if y.get("malzemeler")]
    gorulen: dict[str, str] = {}
    for ad in adlar:
        gorulen.setdefault(normalize_catalog_text(ad), ad)
    return tuple(gorulen.values())

_ASIL_BESIN_KARARI = _bk_mod.besin_karari
_ASIL_URETIM_KARARI = _bk_mod.uretim_karari
_HAVUZ_KILIDI = threading.Lock()
_HAVUZ_ONBELLEGI: dict[tuple, list[Aday]] = {}


def _tarif_imzasi(snapshot) -> tuple:
    if snapshot is None:
        return ()
    from src.config import settings
    from src.db.baglanti import get_connection

    db_yol = str(os.environ.get("CUREMENU_DB_PATH") or settings.CUREMENU_DB_PATH)
    try:
        with get_connection() as c:
            satir = c.execute("SELECT COUNT(*), COALESCE(MAX(rowid), 0) FROM verified_recipes WHERE aktif=1").fetchone()
        return (db_yol, int(satir[0]), int(satir[1]))
    except Exception:  # noqa: BLE001 — tablo yoksa önbellek anahtarı boş imza alır
        return (db_yol, 0, 0)


def _havuz_anahtari(fc, ilac: list[str], hastaliklar: list[str], snapshot) -> tuple:
    from src import hibrit

    return (
        _tarif_imzasi(snapshot),
        tuple(sorted(str(x) for x in (hastaliklar or ()))),
        tuple(sorted(str(x) for x in ilac)),
        tuple(sorted(str(x) for x in (getattr(snapshot, "allergies", ()) or ()))),
        tuple(sorted(str(x) for x in (getattr(snapshot, "intolerances", ()) or ()))),
        tuple(sorted(str(x) for x in (getattr(fc, "hard_avoid_ingredients", ()) or ()))),
        tuple(sorted(str(x) for x in (getattr(fc, "caution_ingredients", ()) or ()))),
        tuple(sorted(str(x) for x in (getattr(fc, "unresolved_profile_items", ()) or ()))),
        bool(hibrit.acik()),
    )


def aday_havuzu(fc, ilaclar, hastaliklar, snapshot=None, *, conn=None) -> list[Aday]:
    """Profil için gerçek yemek ve tarif havuzu (standart yemekler + çözülen hazır tarifler; Görev 76a B.1)."""
    ilac = list(dict.fromkeys([*(ilaclar or ()), *fc.medication_food_constraints]))
    onbellek_uygun = (
        conn is None
        and _bk_mod.besin_karari is _ASIL_BESIN_KARARI
        and _bk_mod.uretim_karari is _ASIL_URETIM_KARARI
        and uretim_karari is _ASIL_URETIM_KARARI
    )
    anahtar = _havuz_anahtari(fc, ilac, list(hastaliklar or ()), snapshot) if onbellek_uygun else None
    if anahtar is not None:
        with _HAVUZ_KILIDI:
            hazir = _HAVUZ_ONBELLEGI.get(anahtar)
            if hazir is not None:
                return list(hazir)

    kartlar = uretim_karari(fc, ilac, list(hastaliklar or ()), aday_evreni()).kartlar
    uygun_standart = [k for k in kartlar if k.karar in {KISIT_YOK, DIKKAT}]
    secilen: list[tuple[str, str, tuple[str, ...], str, str, str | None]] = []
    gorulen: set[str] = set()
    for k in uygun_standart:
        anahtar_ad = normalize_catalog_text(k.yemek)
        if anahtar_ad not in gorulen:
            gorulen.add(anahtar_ad)
            secilen.append((k.yemek, k.karar, tuple(k.gerekce), "standart", "", None))

    kbh_var = any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in (getattr(fc, "evidence", ()) or ()))
    if snapshot is not None and uygun_standart and not kbh_var and not getattr(fc, "unresolved_profile_items", ()):
        from src.verified_recipes import suz_tarifleri

        try:
            tarifler = suz_tarifleri(snapshot, limit=None, conn=conn)
        except Exception as exc:  # noqa: BLE001 — tarif tablosu yoksa standart yemekler yine korunur
            logger.info("event=sohbet_havuz_tarif_atlandi error_type=%s", type(exc).__name__)
            tarifler = []
        for r in tarifler:
            ad = str(r.get("ad") or "").strip()
            anahtar_ad = normalize_catalog_text(ad)
            if not ad or anahtar_ad in gorulen:
                continue
            gorulen.add(anahtar_ad)
            uyari = tuple(str(u) for u in (r.get("uyarilar") or ()) if str(u).strip())
            karar = DIKKAT if uyari else KISIT_YOK
            secilen.append((ad, karar, uyari, "tarif", str(r.get("kategori") or ""), r.get("recipe_id")))

    sonuc = [
        Aday(f"a{i}", ad, karar, gerekce, kaynak=kaynak, kategori=kategori, recipe_id=rid)
        for i, (ad, karar, gerekce, kaynak, kategori, rid) in enumerate(secilen)
    ]
    if anahtar is not None:
        with _HAVUZ_KILIDI:
            if len(_HAVUZ_ONBELLEGI) >= 64:
                _HAVUZ_ONBELLEGI.clear()
            _HAVUZ_ONBELLEGI[anahtar] = sonuc
    return list(sonuc)


def havuz_yolu_mu(tg: TurGuvenligi | None, plan) -> bool:
    """Kaçın düzeyi profil ya da KBH (havuz darlığı deterministik yönlendirmeye düşer) + öğün öneren niyet."""
    if tg is None or getattr(plan, "intent", "") not in _OGUN_NIYETLERI:
        return False
    kbh = any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in (getattr(tg.fc, "evidence", ()) or ()))
    return bool(tg.kacin_profili or kbh)


async def havuz_hazirla(tg: TurGuvenligi | None, plan, fc) -> list[Aday] | None:
    """Havuz yolu değilse None (serbest yol). Süzgeç CPU işidir: thread havuzunda koşar."""
    if not havuz_yolu_mu(tg, plan):
        return None
    havuz = await run_in_threadpool(aday_havuzu, fc, tg.ilaclar, list(tg.snapshot.diseases), tg.snapshot)
    logger.info("event=sohbet_havuz aday_sayisi=%d", len(havuz))
    return havuz


def dar_havuz_cevabi(tg: TurGuvenligi | None) -> str:
    """Eşik altı havuzda (ör. KBH) LLM/graf çağırmadan deterministik klinik yönlendirme (Görev 76a)."""
    if tg is not None and any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in (getattr(tg.fc, "evidence", ()) or ())):
        return DAR_HAVUZ_KBH_MESAJI
    return DAR_HAVUZ_GENEL_MESAJI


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


def _gecmis_metni(gecmis_turlar) -> str:
    parcalar = []
    for tur in (gecmis_turlar or ())[-8:]:
        rol = "Kullanıcı" if tur.get("role") == "user" else "CureBot"
        icerik = str(tur.get("content") or "").replace("\n", " ").strip()[:240]
        if icerik:
            parcalar.append(f"{rol}: {icerik}")
    return "\n".join(parcalar) or "none"


def _istem(havuz: list[Aday], mesaj: str, havuz_disi_red: bool, niyet: str = "", onceki_ogun: str = "",
           son_oneriler=(), gecmis_turlar=()) -> str:
    tekrar = ", ".join(str(t) for t in son_oneriler) or "none"
    adaylar = "\n".join(f"{a.kimlik}: {a.ad}{' [Dikkat]' if a.karar == DIKKAT else ''}" for a in havuz)
    kategoriler = ", ".join(f"{a.kimlik}={a.kategori}" for a in havuz if a.kategori)
    kat_satiri = f"\nCANDIDATE CATEGORIES: {kategoriler}" if kategoriler else ""
    gecmis = _gecmis_metni(gecmis_turlar)
    onarim = ("\nÖNCEKİ TASLAK DENETİMDEN GEÇMEDİ: giriş, açıklama ve notta hiçbir besin adı, marka ya da "
              "-lı/-li sıfatı yazma; besin yalnız kimlikle seçilir." if havuz_disi_red else "")
    return f"""You are CureBot, a warm Turkish nutrition decision-support assistant (not a dietitian or physician).
USER MESSAGE: {mesaj}
INTENT: {niyet or "meal_recommendation"}; PREVIOUS MEAL LABEL: {onceki_ogun or "none"} (meal_followup: stay on that meal;
emotional_support: acknowledge in giris that food decisions can feel tiring and offer one manageable option)
RECENTLY SUGGESTED (prefer different candidates unless the user asks for one of them): {tekrar}
RECENT CONVERSATION TURNS (masked):
{gecmis}
CANDIDATE DISHES & RECIPES (pre-checked by a deterministic rule engine for this person; choose ONLY by id):
{adaylar}{kat_satiri}
Return the schema:
- giris: one short Turkish opening sentence. NEVER write any food, drink, or ingredient name.
- secimler: 2-3 options that fit the user's request (meal time, craving, or available ingredients in USER MESSAGE).
  aday_id = the main dish/recipe. ek_aday_idleri = optional side dish from the list; never write foods in text.
  aciklama = one short Turkish connecting sentence on why it fits. STRICT: DO NOT write ANY food, drink, ingredient,
  brand, or -lı/-li adjective inside aciklama! Only write food-free connecting text (e.g. "Hafif ve pratik bir seçenek.").
- kisa_not: empty unless genuinely needed; NEVER write food names.
Items marked [Dikkat] need caution: prefer others; never present them as unconditionally fine.
No calorie, macro or dose numbers. Never claim a food treats a disease or affects a medicine.{onarim}
"""


def _serbest_metin_parcasi(cevap: BaseModel) -> str:
    return "\n".join(
        p.strip() for p in [cevap.giris, *(s.aciklama for s in cevap.secimler), cevap.kisa_not] if str(p or "").strip()
    )


def _yaz_detay(cevap: BaseModel, havuz: list[Aday]) -> tuple[str, str, tuple[Aday, ...]]:
    """Şemalı seçim → (tam metin, yalnız model prose metni, seçilen adaylar)."""
    kimlikte = {a.kimlik: a for a in havuz}
    satirlar, secilen = [], []
    for s in cevap.secimler:
        ana = kimlikte[s.aday_id]
        ekler = [kimlikte[k] for k in dict.fromkeys(s.ek_aday_idleri) if k != s.aday_id]
        secilen.extend([ana, *ekler])
        bas = f"- **{ana.ad}**" + (f", yanında {', '.join(e.ad for e in ekler)}" if ekler else "")
        dikkat = any(a.karar == DIKKAT for a in (ana, *ekler))
        satirlar.append(f"{bas}: {s.aciklama.strip()}" + (f" {HAVUZ_DIKKAT_NOTU}" if dikkat else ""))
    parcalar = [cevap.giris.strip(), "\n".join(satirlar)]
    if cevap.kisa_not.strip():
        parcalar.append(f"Kısa not: {cevap.kisa_not.strip()}")
    return "\n\n".join(p for p in parcalar if p), _serbest_metin_parcasi(cevap), tuple(secilen)


def _yaz(cevap: BaseModel, havuz: list[Aday]) -> str:
    """Şemalı seçim → metin. Adlar havuzdaki kanonik adla yazılır; Dikkat kalemine sabit uyarı cümlesi eklenir."""
    return _yaz_detay(cevap, havuz)[0]


def _istenen_kategoriler(mesaj: str = "") -> set[str]:
    norm_m = normalize_catalog_text(mesaj or "")
    kat: set[str] = set()
    if any(k in norm_m for k in ("kahvalti", "sabah")):
        kat.add("kahvaltı")
    if any(k in norm_m for k in ("aksam", "ogle", "yemek")):
        kat.update({"ana yemek", "salata", "çorba"})
    if any(k in norm_m for k in ("tatli", "ara ogun", "atistirmalik")):
        kat.update({"tatlı", "ara öğün", "içecek"})
    return kat


def _aday_kisalt(aktif: list[Aday], mesaj: str = "", son_oneriler=(), sinir: int = 36) -> list[Aday]:
    """İstem/şema boyutunu küçültür: tüm standart/katalog adaylarını + çeşitli/ilgili tarifleri korur (Antigravity)."""
    if len(aktif) <= sinir:
        return aktif
    son_kume = {normalize_catalog_text(str(x)) for x in (son_oneriler or ()) if str(x).strip()}
    istenen_kat = _istenen_kategoriler(mesaj)

    standartlar = [a for a in aktif if a.kaynak != "tarif"]
    tarifler = [a for a in aktif if a.kaynak == "tarif"]
    tarifler.sort(key=lambda a: (
        normalize_catalog_text(a.ad) in son_kume,
        a.karar == DIKKAT,
        bool(istenen_kat and a.kategori not in istenen_kat),
        a.kimlik,
    ))
    kalan = max(0, sinir - len(standartlar))
    if not kalan:
        return standartlar[:sinir]
    secilen_tarif: list[Aday] = []
    gorulen_kat: set[str] = set()
    for t in tarifler:
        if t.kategori and t.kategori not in gorulen_kat:
            secilen_tarif.append(t)
            gorulen_kat.add(t.kategori)
        if len(secilen_tarif) >= kalan:
            break
    sec_id = {a.kimlik for a in secilen_tarif}
    for t in tarifler:
        if len(secilen_tarif) >= kalan:
            break
        if t.kimlik not in sec_id:
            secilen_tarif.append(t)
    return [*standartlar, *secilen_tarif]


def havuz_yedek_cevabi(havuz: list[Aday], mesaj: str = "", son_oneriler=(), tg: TurGuvenligi | None = None) -> str:
    """Doğrulanmış havuz hazırken model zaman aşımı/429 verirse sabit güvenli prose ile 3 seçenek sunar (Antigravity)."""
    if len(havuz) < HAVUZ_ESIGI:
        return ""
    son_kume = {normalize_catalog_text(str(x)) for x in (son_oneriler or ()) if str(x).strip()}
    istenen_kat = _istenen_kategoriler(mesaj)
    sirali = sorted(
        havuz,
        key=lambda a: (
            normalize_catalog_text(a.ad) in son_kume,
            a.karar == DIKKAT,
            bool(istenen_kat and a.kategori not in istenen_kat),
            a.kaynak != "tarif",
            a.kimlik,
        ),
    )
    secimler_aday = sirali[:3]
    sema = secim_semasi([a.kimlik for a in secimler_aday])
    cevap = sema.model_validate({
        "giris": "Profilinize uygun şu seçenekleri değerlendirebilirsiniz:",
        "secimler": [{"aday_id": a.kimlik, "ek_aday_idleri": [], "aciklama": "Profil kısıtlarınızla uyumlu, pratik bir seçenektir."} for a in secimler_aday],
        "kisa_not": "",
    })
    metin, prose, secilen = _yaz_detay(cevap, secimler_aday)
    if tg is not None:
        from src.sohbet_ayristirici import Ayristirma

        tg.havuz_ciktilari[metin] = (prose, secilen)
        tg.taslak_ayristirma[metin] = Ayristirma(niyet="oneri")
    return metin


def havuz_cevabi(havuz: list[Aday], mesaj: str, geri_bildirim, niyet: str = "", onceki_ogun: str = "",
                 son_oneriler=(), gecmis_turlar=(), tg: TurGuvenligi | None = None) -> str:
    """`generate(feedback)` sözleşmesi: taslak metin ya da "". `tg` verilirse şablonlu kimlik doğrulama bilgisi kaydedilir."""
    cikarilan, havuz_disi = _geri_bildirim(havuz, geri_bildirim)
    aktif = [a for a in havuz if a.kimlik not in cikarilan]
    if len(aktif) < HAVUZ_ESIGI:  # dar havuz: LLM çağrılmaz; taslak yok → denetimli deterministik merdiven
        return ""
    alt_havuz = _aday_kisalt(aktif, mesaj, son_oneriler)
    istem = _istem(alt_havuz, mesaj, havuz_disi, niyet, onceki_ogun, son_oneriler, gecmis_turlar)
    sema = secim_semasi([a.kimlik for a in alt_havuz])
    try:
        cevap = secim_uret(istem, sema)
    except (RizaGerekli, TimeoutError):
        raise
    except Exception as e:  # noqa: BLE001 — sağlayıcı zaman aşımı dışı hata = taslak yok → denetimli merdiven
        hata_metni = f"{type(e).__name__} {e}".lower()
        if "timeout" in hata_metni or "timed out" in hata_metni:
            raise TimeoutError(str(e)) from e
        log_failure(logger, "sohbet_havuz_uretim", e, component="chat")
        return ""
    metin, prose, secilen = _yaz_detay(cevap, alt_havuz)
    if tg is not None:
        tg.havuz_ciktilari[metin] = (prose, secilen)
    return metin


_SIRA_KALIP = (
    (0, re.compile(r"\b(birinci\w*|ilk(?:i|inin|ine|ini)?|1\.\s*(?:seceneg|yeme|tarif)?)\b")),
    (1, re.compile(r"\b(ikinci\w*|2\.\s*(?:seceneg|yeme|tarif)?)\b")),
    (2, re.compile(r"\b(ucuncu\w*|3\.\s*(?:seceneg|yeme|tarif)?)\b")),
)


def son_oneri_tarif_cevabi(
    mesaj: str,
    snapshot,
    recent_topics: tuple[str, ...] | list[str],
    has_previous_turn: bool,
    *,
    db=None,
) -> str | None:
    """Görev 76a B.4: 'İkincisinin tarifi ne?' gibi önceki öneriye dönen tarif sorusunu deterministik çözer."""
    norm = normalize_catalog_text(mesaj)
    if not any(w in norm for w in ("tarif", "nasil yap", "malzeme")):
        return None
    hedef_ad = None
    topikler = [str(t).strip() for t in (recent_topics or ()) if str(t).strip()]
    for ad in topikler:
        if normalize_catalog_text(ad) in norm:
            hedef_ad = ad
            break
    if hedef_ad is None:
        idx = next((i for i, pat in _SIRA_KALIP if pat.search(norm)), None)
        if idx is None and any(w in norm for w in ("bunun ", "son ", "onceki ", "tarifi ne")):
            idx = 0 if len(topikler) == 1 else None
        if idx is not None:
            if not topikler:
                return ONCEKI_ONERI_YOK_TARIF_MESAJI if has_previous_turn else None
            if idx < len(topikler):
                hedef_ad = topikler[idx]
    if not hedef_ad:
        return ONCEKI_ONERI_YOK_TARIF_MESAJI if (has_previous_turn and not topikler and re.search(r"birinci|ikinci|ucuncu|ilk", norm)) else None

    from src.verified_recipes import guvenli_dogrulanmis_tarif

    tarif, safety = guvenli_dogrulanmis_tarif(snapshot, hedef_ad, conn=db)
    if tarif is not None and not (safety and safety.get("blocked")):
        kalori_satir = (
            f"Kalori (porsiyon): {'~' if tarif.get('yaklasik') else ''}{tarif['kalori']:g} kcal"
            if tarif.get("kalori") is not None else KALORI_HESAPLANAMADI
        )
        malzemeler = "\n".join(f"- {m}" for m in (tarif.get("malzemeler") or ()))
        hazirlanis = (tarif.get("hazirlanis") or "").strip() or "Hazırlanışı tarif kaydında yer almıyor."
        uyari_blok = ("\n\n**Dikkat:** " + " ".join(tarif.get("uyarilar") or ())) if tarif.get("uyarilar") else ""
        return f"### {tarif['ad']}\n\n**Malzemeler:**\n{malzemeler}\n\n**Hazırlanış:**\n{hazirlanis}\n\n{kalori_satir}{uyari_blok}"

    sy = standart_yemek_bul(hedef_ad)
    if sy is not None:
        fc = None
        from src.quality.food_constraints import resolve_food_constraints_from_snapshot

        fc = resolve_food_constraints_from_snapshot(snapshot)
        malz_adlari = list(dict.fromkeys(m["ham_ad"] for m in sy["malzemeler"] if m.get("ham_ad")))
        if not uretim_karari(fc, [*snapshot.medications, *fc.medication_food_constraints], list(snapshot.diseases),
                               malz_adlari, malzeme_satiri=True).engel:
            liste = "\n".join(f"- {m}" for m in malz_adlari)
            return f"### {sy['ad']}\n\n**Malzemeler:**\n{liste}\n\n**Hazırlama notu:** {sy['pisirme_notu']}\n\n{KALORI_HESAPLANAMADI}"
    return None
