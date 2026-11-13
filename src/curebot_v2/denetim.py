"""CureBot v2 çıkış denetimi (Görev 25d-3): model metni kullanıcıya gitmeden önceki değişmezler.

Sıra (CLAUDE.md fail-closed): (a) sayı kanıtı → (b) 25c çıkış denetimi (`cikisi_denetle`, yeniden kullanılır) →
(c) ihlalde ≤2 onarım (`generate_with_safety_repair`) → olmazsa güvenli metin + araç kartları.
(d) Karar kartları YALNIZ araç çıktısından (ve girişteki deterministik kural motoru kartlarından) gelir; model
metninden kart ÜRETİLMEZ.

Sayı çıkarımı yalnız KANIT KONTROLÜ içindir (CLAUDE.md: serbest metinden klinik sayı alınıp kullanılmaz): burada
hiçbir değer üretilmez, yalnız "bu sayı bir araç çıktısında var mı" sorulur.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from starlette.concurrency import run_in_threadpool

from src.chat_guvenlik import TurGuvenligi, cikisi_denetle, olay_kartlari
from src.curebot_v2.modlar import ARAC_ZORUNLU_MODLAR, Politika
from src.llm import invoke_with_model_fallback, parse_llm_response
from src.logger import get_logger
from src.messages import CIKIS_GUVENLI_DEGIL, CUREBOT_V2_EMIN_DEGIL_EKI, CUREBOT_V2_SAYI_KANITSIZ
from src.presentation import KIDNEY_GUIDANCE, MEDICATION_GUIDANCE, _profile_context
from src.privacy.consent import RizaGerekli
from src.quality.besin_karari import besin_adlarini_cikar
from src.quality.food_constraints import generate_with_safety_repair
from src.quality.ingredient_catalog import normalize_catalog_text

logger = get_logger(__name__)

_SAYI = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?"  # "1.200", "350,5", "12"
_AILE = {  # birim → ailesi: kanıt (sayı, aile) çiftidir; "350 kcal" kanıtı "350 mg"yi AKLAMAZ
    "kcal": "kcal", "kilokalori": "kcal", "kalori": "kcal", "kal": "kcal", "kj": "kj",
    "mg": "mg", "miligram": "mg", "mcg": "mcg", "µg": "mcg", "mikrogram": "mcg", "ug": "mcg",
    "g": "g", "gr": "g", "gram": "g", "kg": "kg", "ml": "ml", "l": "l", "litre": "l",
    "%": "%", "yüzde": "%", "porsiyon": "por", "tablet": "doz", "kapsül": "doz", "damla": "doz",
    "ünite": "doz", "iu": "doz", "üi": "doz", "doz": "doz", "kez": "doz",
}
_BIRIMLER = "|".join(sorted(map(re.escape, _AILE), key=len, reverse=True))
_EK = r"(?:l[iıuü]k)?(?![a-zçğıöşü])"  # "350 kalorilik" evet; "3 gün" (g+ün) hayır
_ISIM_AILE = {"kalori": "kcal", "kcal": "kcal", "enerji": "kcal", "sodyum": "mg", "potasyum": "mg", "fosfor": "mg",
              "protein": "g", "karbonhidrat": "g", "yağ": "g", "lif": "g", "doz": "doz"}
_ISIMLER = "|".join(_ISIM_AILE)
# sayı[-sayı] birim | %/yüzde sayı | isim[:] sayı[-sayı] (birim önde: "Kalori: 350", "kalori 350-400")
_KLINIK = re.compile(
    rf"(?<![\w.,])({_SAYI})(?:\s*(?:-|–|ila|ile)\s*({_SAYI}))?\s*({_BIRIMLER}){_EK}"
    rf"|(%|yüzde)\s*({_SAYI})"
    rf"|(?<![a-zçğıöşü])({_ISIMLER})\w*(?:\s+(?:değeri|miktarı|oranı|yaklaşık|toplam))?\W{{0,3}}?({_SAYI})"
    rf"(?:\s*(?:-|–|ila|ile)\s*({_SAYI}))?",
    re.IGNORECASE,
)
_YAZI_SAYI = r"(?:bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on|yirmi|otuz|kırk|elli|altmış|yetmiş|seksen|doksan|yüz|bin|yarım|buçuk)"
_YAZI = re.compile(rf"(?<![a-zçğıöşü])({_YAZI_SAYI})\s+({_BIRIMLER}){_EK}", re.IGNORECASE)
_YAZI_YUZDE = re.compile(rf"(?<![a-zçğıöşü])yüzde\s+({_YAZI_SAYI})(?![a-zçğıöşü])", re.IGNORECASE)
_HER_SAYI = re.compile(rf"(?<![\w.,])({_SAYI})")
_SAAT = re.compile(r"\b\d{1,2}[:.]\d{2}\b(?!\s*(?:%|[a-zçğıöşü]))")  # "14:30" / "12.30 sonra"; "12.50 gram" korunur
_TARIH = re.compile(r"\d{4}-\d{2}-\d{2}")
_KANIT_DISI_ALANLAR = frozenset({"ref", "id", "recipe_id", "kural_kimlikleri", "tarih"})  # kimlik/tarih sayıları klinik kanıt değildir
MAKS_ONARIM = 2  # TOPLAM: sayı onarımı + 25c onarımı birlikte en fazla 2 yeniden yazım


def _kanon(metin: str) -> str:
    """NFKC (tam genişlik rakam, ㎎, NBSP…) + küçük harf; mikro işareti tek biçim (µ)."""
    return unicodedata.normalize("NFKC", metin or "").lower().replace("\u03bc", "\u00b5")


def normalize_sayi(ham: str) -> str | None:
    """"1.200" → "1200", "350,50" → "350.5"; sayı değilse None. Yalnız karşılaştırma anahtarı."""
    metin = ham.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", metin):
        metin = metin.replace(".", "")
    try:
        return format(Decimal(metin.replace(",", ".")).normalize(), "f")
    except InvalidOperation:
        return None


def klinik_sayilar(metin: str) -> list[tuple[str, str]]:
    """Metindeki klinik sayılar: (normalize sayı, birim ailesi). Birim önde/arkada, aralık ve ekli biçimler dahil;
    yazıyla sayı + klinik birim ("üç yüz kalori", "yüzde otuz") `("yazı:üç", aile)` olur ve hiçbir kanıtla eşleşmez."""
    t = _kanon(metin)
    sonuc: list[tuple[str, str]] = []

    def ekle(ham, aile):
        if ham and (n := normalize_sayi(ham)) is not None:
            sonuc.append((n, aile))

    for m in _KLINIK.finditer(t):
        n1, n2, birim, on, n3, isim, n4, n5 = m.groups()
        if birim:
            aile = _AILE.get(birim.lower())
            if aile is None:  # tanımsız birim sessizce geçmez
                sonuc.append((n1, "?"))
                continue
            ekle(n1, aile)
            ekle(n2, aile)
        elif on:
            ekle(n3, "%")
        else:
            aile = _ISIM_AILE[isim]
            ekle(n4, aile)
            ekle(n5, aile)
    sonuc += [(f"yazı:{m.group(1)}", _AILE.get(m.group(2).lower(), "?")) for m in _YAZI.finditer(t)]
    sonuc += [(f"yazı:{m.group(1)}", "%") for m in _YAZI_YUZDE.finditer(t)]
    return sonuc


def her_sayi(metin: str) -> set[str]:
    return {n for m in _HER_SAYI.finditer(_kanon(metin)) if (n := normalize_sayi(m.group(1))) is not None}


def _sayi_ciftleri(metin: str, joker: bool = False) -> set[tuple[str, str]]:
    """Metin için kanıt çiftleri: birimli sayılar kendi ailesiyle. `joker=True` (yalnız KULLANICI mesajı): birimsiz
    sayılar "*" (her aile) olur; araç çıktısında birimsiz/ailesiz sayı kanıt SAYILMAZ (aile ayrımını delmesin)."""
    temiz = _SAAT.sub(" ", _TARIH.sub(" ", _kanon(metin)))
    cift = set(klinik_sayilar(temiz))
    return cift | {(n, "*") for n in her_sayi(temiz)} if joker else cift


def _anahtar_ailesi(anahtar: str) -> str:
    k = anahtar.lower()
    if "kcal" in k or "kalori" in k or "enerji" in k:
        return "kcal"
    if k.endswith("_mg") or any(x in k for x in ("sodyum", "potasyum", "fosfor")):
        return "mg"
    if k.endswith("_g") or any(x in k for x in ("gram", "protein", "karbonhidrat", "yag", "lif")):
        return "g"
    if "porsiyon" in k:
        return "por"
    if "yuzde" in k or "oran" in k:
        return "%"
    return "*"


def _yapraklar(veri: Any, aile: str = "*"):
    """Araç çıktısındaki kanıt sayıları. Aile YALNIZ doğrudan anahtardan (ya da liste içindeki skalerlerin üst anahtarından)
    gelir; ailesiz ("*") sayı kanıt olmaz."""
    if isinstance(veri, bool):
        return
    if isinstance(veri, (int, float)):
        if aile != "*":
            yield format(Decimal(str(veri)).normalize(), "f"), aile
    elif isinstance(veri, str):
        yield from _sayi_ciftleri(veri)  # metin içindeki birimli sayılar (örn. "1 dilim (30 g)")
    elif isinstance(veri, dict):
        for k, v in veri.items():
            if k not in _KANIT_DISI_ALANLAR:
                yield from _yapraklar(v, _anahtar_ailesi(str(k)))  # alt anahtar üst ailesini DEVRALMAZ
    elif isinstance(veri, (list, tuple)):
        for v in veri:
            yield from _yapraklar(v, aile)


@dataclass
class Kanit:
    """Tur boyunca araçlardan toplanan yapılandırılmış çıktı: sayı kümesi + kartlar + araç kaydı (PHI yok)."""
    sayilar: set[tuple[str, str]] = field(default_factory=set)
    kartlar: list[dict] = field(default_factory=list)
    araclar: list[dict] = field(default_factory=list)
    bilinmiyor: set[str] = field(default_factory=set)  # araçların "doğrulayamadım" dediği kalemler (Görev 25d-5)

    def ekle(self, ad: str, sonuc: dict, sure_ms: int) -> None:
        self.araclar.append({"ad": ad, "ok": bool(sonuc.get("ok")), "sure_ms": sure_ms})
        if not sonuc.get("ok"):
            return
        self.bilinmiyor.update(str(x) for x in sonuc.get("bilinmiyor") or ())
        veri = sonuc.get("veri")
        self.sayilar.update(_yapraklar(veri))
        if ad == "besin_karar":
            self.kartlar += [{"tur": "karar", **k} for k in (veri or {}).get("kartlar", [])]
        elif ad == "butce_ekle_onizle":  # eşleşme yoksa da kart çıkar (eslesme=None, onay_gerekli=False): sayı uydurulmaz
            self.kartlar.append({"tur": "butce_onizleme", **(veri or {})})  # önizleme: DB'ye yazılmaz, onay ekrandan


def sayi_ihlalleri(cevap: str, kanit: set, kullanici_sayilari: set, politika: Politika) -> list[str]:
    """Kanıtsız klinik sayılar. Kanıt/kullanıcı sayısı (sayı, birim ailesi) çiftidir; düz str "*" (her aile) sayılır.
    Kullanıcı sayısı yalnız aynen (türetme yok) ve tahlil modunda hiç tekrar edilemez. Denetim hatası → fail-closed."""
    def cift(kume):
        return {(x, "*") if isinstance(x, str) else x for x in kume}

    try:
        izinli = cift(kanit) | (cift(kullanici_sayilari) if politika.kullanici_sayisi_serbest else set())
        ihlal = [f"{n} {aile}" for n, aile in klinik_sayilar(cevap) if (n, aile) not in izinli and (n, "*") not in izinli]
        if not politika.kullanici_sayisi_serbest:
            ihlal += sorted(her_sayi(cevap) & {x if isinstance(x, str) else x[0] for x in kullanici_sayilari})
    except Exception as e:  # noqa: BLE001 — sayı denetimi çökerse metin geçmez
        logger.warning("event=curebot_v2_sayi_denetim_hatasi error_type=%s", type(e).__name__)
        return ["denetim_hatasi"]
    return sorted(set(ihlal))


def _sayi_yeniden_yaz(cevap: str, ihlaller: list[str], izinli: set) -> str:
    istem = (
        "Aşağıdaki Türkçe beslenme cevabını yeniden yaz. Şu sayıları ve onlara dayanan ifadeleri çıkar: "
        f"{', '.join(ihlaller)}. Kalori, mg, g, % ya da porsiyon sayısı yalnız şunlardan biri olabilir: "
        f"{', '.join(sorted({n for n, _ in izinli})) or '(hiçbiri)'}. Yeni sayı üretme, hesaplama yapma. Tanı, doz ya da tahlil yorumu ekleme. "
        f"Diğer içeriği koru. Yalnız yeni cevabı döndür.\n\nCEVAP:\n{cevap}"
    )
    return parse_llm_response(invoke_with_model_fallback(istem, temperature=0.2)).strip()


@dataclass
class DenetimSonucu:
    metin: str
    kartlar: list = field(default_factory=list)  # 25c çıkış kartları (kural motoru); araç kartları ajanda birleşir
    onarim: int = 0
    guvenli_metin: bool = False


def arac_eksik(mod: str, taslak: str, kanit: Kanit, politika: Politika) -> bool:
    """Görev 25d-5 (KODDA zorunluluk): öneri/plan/karar modunda taslak besin/menü içeriyor ama bu turda politikanın
    araçlarından hiçbiri BAŞARIYLA çağrılmadıysa True. Besin tespiti deterministik sözlükten (`besin_adlarini_cikar`);
    model beyanına güvenilmez. Yalnız yapı kontrolüdür: hiçbir değer üretmez."""
    if mod not in ARAC_ZORUNLU_MODLAR or any(a["ok"] and a["ad"] in politika.araclar for a in kanit.araclar):
        return False
    return bool(besin_adlarini_cikar(taslak or ""))


def emin_degilim_eki(kanit: Kanit, snapshot) -> str:
    """Araç 'bilinmiyor' döndürdüyse deterministik ek: hekime/diyetisyene danışma + profilde KBH/ilaç varsa ilgili uyarı.
    Metin sabittir (model yazmaz); sayı içermez."""
    if not kanit.bilinmiyor:
        return ""
    baglam = _profile_context(snapshot.quality_profile())
    parcalar = [CUREBOT_V2_EMIN_DEGIL_EKI]
    if baglam["kidney"]:
        parcalar.append(KIDNEY_GUIDANCE)
    if baglam["medications"]:
        parcalar.append(MEDICATION_GUIDANCE)
    return "\n\n".join(parcalar)


async def _sayi_denetle(cevap: str, kanit: Kanit, kullanici_sayilari: set, politika: Politika, tg: TurGuvenligi, butce: int):
    ihlaller: list[str] = []

    def kontrol(taslak: str) -> dict:
        ihlaller[:] = sayi_ihlalleri(taslak, kanit.sayilar, kullanici_sayilari, politika)
        return {"blocked": bool(ihlaller) or not (taslak or "").strip(), "reasons": list(ihlaller)}

    async def uret(geri_bildirim):
        if geri_bildirim is None:
            return cevap
        return await run_in_threadpool(_sayi_yeniden_yaz, cevap, list(ihlaller), kanit.sayilar)

    try:
        return await generate_with_safety_repair(generate=uret, check=kontrol, constraints=tg.fc, max_repairs=butce)
    except RizaGerekli:
        raise
    except Exception as e:  # noqa: BLE001 — onarım çağrısı düştü: denetlenmemiş metin ASLA geçmez
        logger.info("event=curebot_v2_sayi_onarim_hatasi error_type=%s", type(e).__name__)
        return cevap, kontrol(cevap), 0


async def cikisi_denetle_v2(tg: TurGuvenligi, cevap: str, kanit: Kanit, politika: Politika, kullanici_mesaji: str,
                            onarim_butcesi: int = MAKS_ONARIM) -> DenetimSonucu:
    """Model metnini denetler; her yol ya doğrulanmış metin ya da güvenli metin döndürür.
    `onarim_butcesi`: araç-zorunluluğu onarımı bir tur harcadıysa kalan hak (TOPLAM onarım ≤2 sınırı genişlemez)."""
    kullanici_sayilari = _sayi_ciftleri(kullanici_mesaji, joker=True)
    metin, guvenlik, onarim = await _sayi_denetle(cevap, kanit, kullanici_sayilari, politika, tg, onarim_butcesi)
    if guvenlik.get("blocked"):
        return DenetimSonucu(CUREBOT_V2_SAYI_KANITSIZ, onarim=onarim, guvenli_metin=True)
    metin, kartlar, onarim_b = await cikisi_denetle(tg, metin, max_onarim=max(0, onarim_butcesi - onarim))  # 25c yeniden kullanılır; TOPLAM onarım ≤2
    if metin == CIKIS_GUVENLI_DEGIL:
        return DenetimSonucu(metin, kartlar, onarim + onarim_b, guvenli_metin=True)
    if sayi_ihlalleri(metin, kanit.sayilar, kullanici_sayilari, politika):  # yeniden yazım yeni sayı sokmuş olabilir
        return DenetimSonucu(CUREBOT_V2_SAYI_KANITSIZ, kartlar, onarim + onarim_b, guvenli_metin=True)
    return DenetimSonucu(metin, kartlar, onarim + onarim_b)


def kartlari_birlestir(tg: TurGuvenligi, kanit: Kanit, cikis_kartlari=(), *, metin: str = "") -> list[dict]:
    """Giriş (kural motoru) kartları + araç kartları + çıkış (kural motoru) kartları; aynı yemek bir kez. Model metni kart üretmez.
    `metin` kartları zaten yazdıysa (`kart_metni`) o karar kartları tekrar gönderilmez (Görev 62 K4, tek kanal metin)."""
    gorulen: set[str] = set()
    sonuc: list[dict] = []
    for k in [*({"tur": "karar", **c.sozluk()} for c in olay_kartlari(tg, tg.kartlar, metin)), *kanit.kartlar,
              *({"tur": "karar", **c.sozluk()} for c in olay_kartlari(tg, cikis_kartlari, metin))]:
        ad = normalize_catalog_text(k.get("yemek") or (k.get("eslesme") or {}).get("ad") or "")
        if ad and f'{k["tur"]}:{ad}' in gorulen:
            continue
        gorulen.add(f'{k["tur"]}:{ad}')  # adsız kart tekilleştirilmez (sessizce düşmesin)
        sonuc.append(k)
    return sonuc
