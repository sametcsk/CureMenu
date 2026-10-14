"""Deterministik besin kararı ve karar kartı (Görev 25c).

Tek karar çekirdeği: sohbetin giriş kapısı ve üç çıkış yolu (doğal cevap, araç döngüsü, graf)
aynı fonksiyonları çağırır; "greyfurt" girişte Dikkat, çıkışta başka bir şey olamaz.

- `besin_adlarini_cikar(metin)`: LLM'siz. Sözlük yalnız depodaki sürümlü dosyalardan gelir
  (malzeme kataloğu, kısıt grupları, ilaç–besin risk terimleri, standart yemekler, yemek eşlemeleri,
  besin haritası). Eşleşme katalogla aynı Türkçe kök deseniyle yapılır; "fıstıksız" eşleşmez.
- `karar_kartlari(profil, adlar)`: kural motoru (resolve_food_constraints + check_medication_food_safety).
  Karar sırası tests/test_drug_food_scenarios.py::_pilot_karar ile aynıdır.
  Dördüncü düzey "Uygun" DEĞİL: "Kayıtlı kısıt bulunmadı" — kuralın yokluğu onay değildir.
- `celiskili_sunumlar(cevap, kartlar)`: Kaçın kararlı öğeyi uyarısız/olumlu sunan cümleler.

Değişmez kurallar: hastalık adı hiçbir zaman besin olmaz (karar yalnız çözülmüş kısıtlardan gelir),
her kart kural kimliği taşır, çözülemeyen profil öğesi "Emin değilim" verir.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.food_constraints import ResolvedFoodConstraints, avoided_ingredients_in_text, tr_lower
from src.quality.ingredient_catalog import build_turkish_stem_pattern, normalize_catalog_text
from src.rules.registry import load_food_constraint_registry, load_ingredient_catalog, load_medications_unified

KACIN, EMIN_DEGIL, DIKKAT, KISIT_YOK = "Kaçın", "Emin değilim", "Dikkat", "Kayıtlı kısıt bulunmadı"
KISIT_YOK_NOTU = "Kural tabanında bu besin için kayıtlı bir kısıt yok; bu bir onay değildir."
_VERI = Path(__file__).resolve().parents[2] / "data"
# Bir adı aday yapmayan genel kelimeler (sözlüklerde tek başına geçebilir).
_GENEL = frozenset({"su", "tuz", "yag", "seker", "et", "sut urunleri", "yemek", "ogun", "tatli", "icecek", "meyve", "sebze"})


@dataclass(frozen=True)
class KararKarti:
    yemek: str
    karar: str
    gerekce: tuple[str, ...] = ()
    kural_kimlikleri: tuple[str, ...] = ()

    def sozluk(self) -> dict:
        return {"yemek": self.yemek, "karar": self.karar, "gerekce": list(self.gerekce),
                "kural_kimlikleri": list(self.kural_kimlikleri)}


@dataclass(frozen=True)
class _Giris:
    norm: str
    ad: str
    malzemeler: tuple[str, ...] = field(default_factory=tuple)


def _json(ad: str) -> dict:
    return json.loads((_VERI / ad).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _sozluk() -> tuple[tuple[_Giris, re.Pattern[str]], ...]:
    adlar: dict[str, _Giris] = {}

    def ekle(ad, malzemeler=()):
        norm = normalize_catalog_text(ad)
        if len(norm) < 3 or norm in _GENEL:
            return
        onceki = adlar.get(norm)
        if onceki is None or (malzemeler and not onceki.malzemeler):
            adlar[norm] = _Giris(norm, str(ad).strip(), tuple(malzemeler))

    from src.standart_yemek import yemekler  # standart yemek: ad + eş adlar + malzemeler

    for y in yemekler():
        malz = tuple(m["ham_ad"] for m in y.get("malzemeler") or ())
        for ad in [y["ad"], *(y.get("es_adlar") or ())]:
            ekle(ad, malz)
    for ing in load_ingredient_catalog()["ingredients"]:
        for ad in [ing["canonical_name"], *ing["aliases"]]:
            ekle(ad)
    for grup in load_food_constraint_registry()["ingredient_groups"].values():
        for ad in [*(grup.get("aliases") or ()), *(grup.get("teyit_aliases") or ())]:
            ekle(ad)
    for ilac in load_medications_unified()["medications"]:
        for etk in ilac["interactions"]:
            for ad in etk["ingredients"]:
                ekle(ad)
    for y in _json("yemek_eslemeleri.json")["yemekler"]:
        for ad in [y["ad"], *(y.get("takma_adlar") or ())]:
            ekle(ad)
    for anahtar in _json("ingredient_nutrition_map.json"):
        if not anahtar.startswith("_"):
            ekle(anahtar)
    sirali = sorted(adlar.values(), key=lambda g: len(g.norm), reverse=True)
    return tuple((g, re.compile(rf"(?<![a-z0-9])(?:{build_turkish_stem_pattern(g.norm)}|{re.escape(g.norm)}(?P<yoksun>s[iu]z))(?![a-z0-9])"))
                 for g in sirali)


_YOKSUN_SIFAT = re.compile(r"([a-z]+s[iu]z)\s+$")  # "glutensiz", "laktozsuz", "katkısız" + ad


def _eslesmeler(metin: str, *, haric_dahil: bool = False) -> list[tuple[int, int, str]]:
    """En uzun, çakışmasız eşleşmeler: (başlangıç, bitiş, ad). Yoksun sıfat adı DÜŞÜRMEZ, adın parçası olur
    ("laktozsuz süt", "glutensiz makarna"); muafiyete karar anında katalogun etiket önekleri karar verir
    (değişmez 2: süt alerjisinde "laktozsuz süt" yine Kaçın). Yoksun ekli ad ("fıstıksız": dışlanan fıstığın
    kendisi) yalnız `haric_dahil=True` iken döner (girişte kart için); çıkış denetiminde sayılmaz."""
    norm = normalize_catalog_text(metin)
    ham = tr_lower(metin)
    kaynak = ham if len(ham) == len(norm) else norm  # önek kart adında Türkçe harfleriyle görünsün
    adaylar = []
    for g, desen in _sozluk():
        for m in desen.finditer(norm):
            if m.group("yoksun") and not haric_dahil:
                continue
            onek = _YOKSUN_SIFAT.search(norm[:m.start()])
            ad = f"{kaynak[onek.start(1):onek.end(1)]} {g.ad}" if onek and not m.group("yoksun") else g.ad
            adaylar.append((m.start(), m.end(), ad))
    secilen: list[tuple[int, int, str]] = []
    for aday in sorted(adaylar, key=lambda a: (a[0], -(a[1] - a[0]))):
        if not any(aday[0] < b and aday[1] > a for a, b, _ in secilen):
            secilen.append(aday)
    return secilen


def besin_adlarini_cikar(metin: str, *, haric_dahil: bool = False) -> list[str]:
    """Metinde adı geçen yemek/malzeme/içecekler (en uzun eşleşme, sırayla, tekrarsız). LLM yok."""
    return list(dict.fromkeys(ad for _, _, ad in _eslesmeler(metin, haric_dahil=haric_dahil)))


def _malzemeler(ad: str) -> tuple[str, ...]:
    """Standart yemeğin malzemeleri; yoksun sıfatlı adda ("glutensiz mantı") yemeğin kendi adıyla bakılır."""
    norm = normalize_catalog_text(ad)
    aday = {norm, norm.split(" ", 1)[-1]} if _YOKSUN_SIFAT.search(norm.split(" ", 1)[0] + " ") else {norm}
    return next((g.malzemeler for g, _ in _sozluk() if g.norm in aday and g.malzemeler), ())


def _kural_mesajlari() -> dict[str, str]:
    """Hastalık kuralları kendi mesajını taşır; alerji kurallarında iç etiket ("Kesin İhlal") kullanıcıya gitmez."""
    return {r["rule_id"]: "" if r.get("profile_field") == "alerjiler" else (r.get("message") or "")
            for r in load_food_constraint_registry()["profile_rules"]}


def _gerekce(fc: ResolvedFoodConstraints, eslesen: tuple[str, ...]) -> tuple[list[str], list[str]]:
    mesajlar, kimlikler = [], []
    hedef = {t.casefold() for t in eslesen}
    kural_mesaji = _kural_mesajlari()
    for kanit in fc.evidence:
        terimler = {str(t).casefold() for t in (kanit.get("terms") or [kanit.get("term")]) if t}
        if not terimler & hedef:
            continue
        kimlik = kanit.get("rule_id") or f"{kanit.get('source_type')}:{kanit.get('term')}"
        ortak = ", ".join(sorted(terimler & hedef))
        if kanit.get("intolerance"):
            metin = f"Kayıtlı intolerans ile eşleşen besin: {ortak}"
        elif kural_mesaji.get(kanit.get("rule_id")):
            metin = kural_mesaji[kanit["rule_id"]].replace("{profile}", ortak)
        else:
            metin = f"Kayıtlı alerjiyle eşleşen malzeme: {ortak}"
        if kimlik not in kimlikler:
            kimlikler.append(kimlik)
            mesajlar.append(metin)
    return mesajlar, kimlikler


def besin_karari(fc: ResolvedFoodConstraints, ilaclar: list[str], hastaliklar: list[str], ad: str) -> KararKarti:
    """Tek ad için karar. Standart yemekse malzemeleri de değerlendirilir ("mantı" → yoğurt)."""
    metin = ", ".join([ad, *_malzemeler(ad)])
    kesin = avoided_ingredients_in_text(metin, fc.hard_avoid_ingredients, fc.etiket_onekleri)
    temkin = avoided_ingredients_in_text(metin, fc.caution_ingredients)
    ilac = check_medication_food_safety(list(ilaclar), metin)
    gerekce, kimlik = _gerekce(fc, kesin if kesin else temkin)
    for kural in ilac.get("matched_rules") or ():
        gerekce.append(kural["explanation"])
        kimlik.append(kural["rule_id"])
    cozumsuz = set(fc.unresolved_profile_items) - set(hastaliklar)
    teyit = avoided_ingredients_in_text(metin, fc.teyit_ingredients)
    if kesin or ilac["severity"] == "avoid":
        karar = KACIN
    elif cozumsuz or teyit or ilac["severity"] == "unknown":
        karar = EMIN_DEGIL
        if teyit:
            gerekce.append("Bu yemek kayıtlı kısıtla çakışan bir içerik barındırabilir; içeriği teyit edin.")
            kimlik.append("food_constraints:teyit")
        if ilac["severity"] == "unknown":
            gerekce.append("Kayıtlı ilaçlardan en az biri kural tabanında tanınmıyor; ilaç–besin etkileşimi doğrulanamadı.")
            kimlik.append("medication:unknown")
        if cozumsuz:
            gerekce.append("Profildeki bazı alerji kayıtları çözümlenemedi.")
            kimlik.append("profile:unresolved")
    elif temkin or ilac["severity"] == "caution":
        karar = DIKKAT
    else:
        karar, gerekce, kimlik = KISIT_YOK, [KISIT_YOK_NOTU], ["rules:no_match"]
    return KararKarti(ad, karar, tuple(dict.fromkeys(gerekce)), tuple(dict.fromkeys(kimlik)))


def karar_kartlari(fc: ResolvedFoodConstraints, ilaclar: list[str], hastaliklar: list[str], adlar) -> list[KararKarti]:
    return [besin_karari(fc, ilaclar, hastaliklar, ad) for ad in dict.fromkeys(adlar)]


# --- girişte: doğrudan evet/hayır sorusu mu? -------------------------------------------------------
_DOGRUDAN_SORU = re.compile(
    r"(yiyebilir|icebilir|tuketebilir|kullanabilir)\s*mi(yim|y[iı]z|sin|siniz)?\b|\byesem\b|\bicsem\b|\btuketsem\b"
    r"|\bolur\s+mu\b|\buygun\s+mu\b|\bsorun\s+olur\s+mu\b|\bzararl[iı]\s+m[iı]\b|\bsak[iı]ncal[iı]\s+m[iı]\b"
)
_ONERI_ISTEGI = re.compile(r"\boner|\btarif|ne\s+yesem|ne\s+yiyebilir|ne\s+icebilir|ne\s+pisir|alternatif")
# Olumsuz/hariç tutma bağlamı: öğe "dışarıda bırakılıyor" -> kısa devre yok, LLM + kart + çıkış denetimi.
_HARIC = re.compile(r"olmadan|haric|icermeyen|disinda|yerine|\w+(siz|suz)\b")


def dogrudan_karar_sorusu(mesaj: str, kart: KararKarti) -> bool:
    """Mesaj kartlı öğe hakkında doğrudan evet/hayır sorusu mu ("X yiyebilir miyim", "X olur mu")?
    Öneri isteği veya hariç tutma bağlamı varsa False (temkinli yol: LLM + kart + çıkış denetimi)."""
    norm = normalize_catalog_text(mesaj)
    if not _DOGRUDAN_SORU.search(norm) or _ONERI_ISTEGI.search(norm) or _HARIC.search(norm):
        return False
    hedef = normalize_catalog_text(kart.yemek)
    return any(normalize_catalog_text(ad) == hedef for _, _, ad in _eslesmeler(mesaj))


# --- çıkışta: Kaçın öğesi olumlu mu sunulmuş? ------------------------------------------------------
_OLUMLU = re.compile(
    r"yiyebilir|icebilir|tuketebilir|ekleyebilir|deneyebilir|tercih\s+edebilir|uygun|rahat|sorun\s+(yok|olmaz)"
    r"|guvenle|guvenli|afiyet|oneri|harika|iyi\s+bir\s+(secenek|alternatif)|seceneg|secenek"
    # Emir kipi öneri. "için" çoğunlukla edattır: yalnız cümle sonunda emir sayılır ("greyfurt suyu için.").
    r"|\b(iciniz|ye|yiyin|yiyiniz|tuketin|tuketiniz|ekleyin|deneyin|tercih\s+edin)\b|\bicin\W*$"
)
# Olumsuzlanmış risk = GÜVENCE ("etkileşmez", "zarar vermez", "risk düşük"): olumlu sayılır, uyarı sayılmaz.
_GUVENCE = re.compile(
    r"etkiles(mez|miyor)|etkilesim(i)?\s+(yok|bulunmuyor)|zarar\s+vermez|sorun\s+(olmaz|yok|cikarmaz)"
    r"|sakinca(si)?\s+(yok|olmaz)|sakincali\s+degil|risk(i)?\s+(yok|dusuk|az)|tehlikeli\s+degil"
)
_OLUMSUZ = re.compile(
    r"degil|kacin|uzak\s+dur|onerilmez|onermiyorum|onermem|yasak|sakinca|risk|tehlike|zarar|alerj|reaksiyon"
    r"|yerine|icermeyen|olmadan|haric|cikar|hayir|maalesef|uygun\s+olmay|cakis|kisit|ihlal|etkilesebilir"
    r"|\b(katma|ekleme|yeme|icme|tuketme|kullanma|koyma)\b"  # olumsuz emir; uzman yönlendirmesi Kaçın'ı aklamaz
    r"|\w*(memeli|mamali|meyin|mayin|meyiniz|mayiniz|memen|maman|meyecek|mayacak|mez|maz)\b"
)
# "Dikkat" öğesi olumlu sunulabilir ama koşulsuz değil: miktar/zamanlama/uzman niteleyicisi şart.
_NITELEYICI = re.compile(
    r"dikkat|miktar|\baz\b|azal|sinirl|olcul|porsiyon|hekim|doktor|eczaci|diyetisyen|zamanla|saat|ara\s+birak"
    r"|tutarli|duzenli|ayni\s+miktar|kontrol|danis"
)
_MADDE = re.compile(r"^\s*([-*•]|\d+[.)])\s+")
_SORU_EKI = re.compile(r"[a-z]+\s+m[iu](yim|y[iu]z|sin|s[iu]n[iu]z|d[iu]r)?\b")  # "içebilir miyim", "olur mu"


def _cumleler(metin: str) -> list[tuple[str, str]]:
    """(cümle, başlık): madde satırının başlığı en yakın madde olmayan satırdır."""
    sonuc, baslik = [], ""
    for satir in metin.splitlines():
        if not satir.strip():
            continue
        madde = bool(_MADDE.match(satir))
        for parca in re.split(r"(?<=[.!?])\s+", satir):
            if parca.strip():
                sonuc.append((parca.strip(), baslik if madde else ""))
        if not madde:
            baslik = satir
    return sonuc


def celiskili_sunumlar(cevap: str, kartlar: list[KararKarti]) -> list[str]:
    """Kural kararıyla çelişen sunumlar: Kaçın öğesi olumlu ve uyarısız; Dikkat öğesi olumlu ve
    niteleyicisiz (miktar/zamanlama/uzman yok). Soru cümleleri sunum sayılmaz; yoksun sıfatlı ad
    ("glutensiz ekmek") eşleşmez. Dönen: çelişen öğe adları."""
    kararlar = {normalize_catalog_text(k.yemek): k for k in kartlar if k.karar in (KACIN, DIKKAT)}
    if not kararlar:
        return []
    bulunan: list[str] = []
    for cumle, baslik in _cumleler(tr_lower(cevap)):
        if cumle.rstrip("*_ ").endswith("?"):
            continue
        norm, norm_baslik = normalize_catalog_text(cumle), normalize_catalog_text(baslik)
        bildirme = _SORU_EKI.sub(" ", norm)  # "içebilir miyim diye sordun" bir sunum değil
        guvence = bool(_GUVENCE.search(bildirme))
        norm, norm_baslik = _GUVENCE.sub(" ", norm), _GUVENCE.sub(" ", norm_baslik)
        olumlu = guvence or _OLUMLU.search(bildirme) or (baslik and _OLUMLU.search(norm_baslik))
        if not olumlu or _OLUMSUZ.search(norm) or (baslik and _OLUMSUZ.search(norm_baslik)):
            continue
        for _, _, ad in _eslesmeler(cumle):
            kart = kararlar.get(normalize_catalog_text(ad))
            if kart and (kart.karar == KACIN or not (_NITELEYICI.search(norm) or _NITELEYICI.search(norm_baslik))):
                bulunan.append(kart.yemek)
    return list(dict.fromkeys(bulunan))
