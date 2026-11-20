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
her kart kural kimliği taşır, çözülemeyen profil öğesi "Emin değilim" verir; alerjili profilde içeriği
bilinmeyen besin (`icerik_bilinir` False) "kısıt yok" değil "Emin değilim" alır (Görev 50, D-001).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from src import hibrit
from src.hibrit import tipik_icerik
from src.messages import (
    TEYIT_BASLIGI, ILAC_BESIN_KAYIT_YOK_NOTU, ILAC_BESIN_TASLAK_DIKKAT, ILAC_BESIN_TASLAK_ETIKETI, ILAC_BESIN_TASLAK_KACIN,
    TIPIK_ALERJEN_TEYIT, TIPIK_ETIKETI,
    KURALSIZ_ILAC_NOTU, TASLAK_ILAC_GENEL_NOTU,
    AD_TANINMADI, ALERJI_ICERIK_BILINMIYOR,FISTIK_TURU_BELIRTILMEMIS, ECZACI_INCELEMESI_NOTU, INTOLERANS_LISTE_DISI, INTOLERANS_TUR_SOR, KAPSAM_BILINMIYOR, KAPSAM_TUR_BELIRSIZ, KBH_BESIN_DEGERLENDIR, TASLAK_KURAL_NOTU,
    HASTALIK_ALANI_DUZELT, ILAC_TANINMADI_GEREKCE, ILAC_TANINMADI_GEREKCE_ADSIZ, cozumsuz_profil_mesaji,
)
from src.medical_knowledge.medication_rules import eczaci_onayi_bekliyor_mu, kural_taslak_mi, rules_for_medication
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.food_constraints import ResolvedFoodConstraints, avoided_ingredients_in_text, tr_lower
from src.quality.hastalik_kombinasyon import kombinasyon_notlari
from src.quality.ingredient_catalog import normalize_catalog_text
from src.quality.turkce_eslestirici import govde_deseni
from src.rules.registry import load_food_constraint_registry, load_ingredient_catalog, load_medications_unified

KACIN, EMIN_DEGIL, DIKKAT, KISIT_YOK = "Kaçın", "Emin değilim", "Dikkat", "Kayıtlı kısıt bulunmadı"
_TEYIT_KIMLIKLERI = frozenset({"food_constraints:teyit", "tipik:teyit", "tipik:icerik"})  # yalnız bunlar = teyit kaynaklı kart
KISIT_YOK_NOTU ="Kural tabanında bu besin için kayıtlı bir kısıt yok; bu bir onay değildir."
KBH_KURAL_KIMLIGI = "disease-kidney-review:v1"  # böbrek/diyaliz/nakil profilinde her zaman tetiklenen genel kural
ALERJI_ICERIK_KURAL_KIMLIGI = "allergy:icerik_bilinmiyor"  # Görev 50 (D-001)
AD_TANINMADI_KURAL_KIMLIGI = "food:ad_taninmadi"  # Görev 50b (K1b)
KAPSAM_KURAL_KIMLIGI = "food:kapsam_bilinmiyor"  # Görev 51: Kaçın düzeyi kural + bileşik/bilinmeyen besin
TUR_BELIRSIZ_KURAL_KIMLIGI = "food:tur_belirsiz"  # Görev 51: Kaçın teriminin üst adı (peynir ↔ eski peynir)
COZUMSUZ_PROFIL_KIMLIGI = "profile:unresolved"  # Görev 67 (G5): kaynak `unresolved_profile_items`; market de bağlı
_VERI = Path(__file__).resolve().parents[2] / "data"
# Bir adı aday yapmayan genel kelimeler (sözlüklerde tek başına geçebilir).
_GENEL = frozenset({"su", "tuz", "yag", "seker", "et", "sut urunleri", "yemek", "ogun", "tatli", "icecek", "meyve", "sebze"})


@dataclass(frozen=True)
class KararKarti:
    yemek: str
    karar: str
    gerekce: tuple[str, ...] = ()
    kural_kimlikleri: tuple[str, ...] = ()
    ilac_dipnotlari: tuple[str, ...] = ()  # Görev 41 (M10): Hüsna'nın ilaç kullanım notları, metin AYNEN; karar değişmez
    kombinasyon_notlari: tuple[str, ...] = ()  # Görev 44: hastalık kombinasyonu (sayısız genel metin); karar değişmez
    tur_sorulmali: bool = False  # Görev 44: tür belirtilmemiş fıstık / genel fruktoz → istemci türü sorabilir
    taninmayan_ilaclar: tuple[str, ...] = ()  # Görev 72 K3: gerekçedeki ad; sözlüğe girmez, yalnız LLM sürümünde silmek için

    @property
    def baslik(self) -> str:
        """Görünen seviye başlığı. Yalnız TEYİT kaynaklı kart (başka "Emin değilim" nedeni yok) "Emin değilim" yazmaz,
        "İçinde X olabilir, sor" yazar (Görev 74 A1, kurucu kararı 17 Kas 2026). Karar değeri (`karar`) değişmez."""
        kimlikler = set(self.kural_kimlikleri)  # 2. inceleme: teyit kimliği AÇIKÇA var olmalı (yalnız etiket kimliği yetmez)
        if self.karar == EMIN_DEGIL and kimlikler & {"food_constraints:teyit", "tipik:teyit"} and kimlikler <= _TEYIT_KIMLIKLERI:
            tipik = next((g for g in self.gerekce if g.startswith("İçinde ") and " olabilir, sor" in g), "")
            return tipik.split(";")[0] if tipik else TEYIT_BASLIGI
        return self.karar

    def sozluk(self, llm: bool = False) -> dict:
        """`llm=True`: modele giden sürüm — tanınmayan ilacın ADI gerekçeden çıkar (adsız metin), karar aynı."""
        gerekce = list(self.gerekce)
        if llm and self.taninmayan_ilaclar:
            adli = ILAC_TANINMADI_GEREKCE.format(ad="', '".join(self.taninmayan_ilaclar))
            gerekce = [ILAC_TANINMADI_GEREKCE_ADSIZ if g == adli else g for g in gerekce]
        sonuc = {"yemek": self.yemek, "karar": self.karar, "gerekce": gerekce,
                 "kural_kimlikleri": list(self.kural_kimlikleri), "ilac_dipnotlari": list(self.ilac_dipnotlari),
                 "kombinasyon_notlari": list(self.kombinasyon_notlari), "tur_sorulmali": self.tur_sorulmali,
                 "kaynak_etiketi": _kaynak_etiketi(self.yemek, self.kural_kimlikleri, self.karar)}
        if self.baslik != self.karar:  # yalnız teyit kaynaklı kartta; diğer kartların sözlüğü (donmuş referans) değişmez
            sonuc["baslik"] = self.baslik
        return sonuc


def _kaynak_etiketi(yemek: str, kimlikler, karar: str) -> str:
    """Görev 74 (d): kartın dayanağı `src/quality/kaynak_etiketi.py`'de (o modül bunu içe aktarır: tembel içe aktarma)."""
    from src.quality.kaynak_etiketi import kaynak_etiketi

    return kaynak_etiketi(yemek, kimlikler, karar)


@dataclass(frozen=True)
class _Giris:
    norm: str
    ad: str
    malzemeler: tuple[str, ...] = field(default_factory=tuple)


def _json(ad: str) -> dict:
    return json.loads((_VERI / ad).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _dipnot_kayitlari() -> tuple[dict, ...]:
    return tuple(_json("ilac_dipnotlari.json")["dipnotlar"])


def ilac_dipnotlari(ilaclar: list[str]) -> tuple[str, ...]:
    """Profildeki ilaçlar için onaylı kullanım notları (data/ilac_dipnotlari.json, Hüsna form madde 10).
    Yalnız bilgi: karar/seviye üretmez, LLM metin üretmez."""
    hedefler = {normalize_catalog_text(i) for i in ilaclar if i}
    notlar = []
    for kayit in _dipnot_kayitlari():
        if hedefler & {normalize_catalog_text(a) for a in kayit["ilac_adlari"]}:
            notlar.append(kayit["metin"])
    return tuple(notlar)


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
    return tuple((g, re.compile(rf"(?<![a-z0-9])(?:{govde_deseni(g.norm, False)}|{re.escape(g.norm)}(?P<yoksun>s[iu]z))(?![a-z0-9])"))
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


@lru_cache(maxsize=1)
def _icerik_bilinen_adlar() -> frozenset[str]:
    """İçeriği (alerjen etiketleri) kayıtlı adlar: YALNIZ katalog girdisi (canonical + alias).
    Kısıt grubu adı bilgi değildir (Görev 50 Y1): "çikolata" süt/soya grubunda olması fındık hakkında bir şey söylemez."""
    return frozenset(normalize_catalog_text(a) for ing in load_ingredient_catalog()["ingredients"]
                     for a in [ing["canonical_name"], *ing["aliases"]])


def icerik_bilinir(ad: str) -> bool:
    """Görev 50 (D-001/Y1): adın içeriği bilinir mi — malzemeli standart yemek ya da katalog girdisi.
    Kısıt grubu adı, besin haritası / ilaç terimi / yemek eşlemesinden gelen ya da sözlükte olmayan ad bilinmez.
    Yoksun sıfatlı adda ("laktozsuz süt") yalın ada da bakılır; muafiyete yine karar anında katalog karar verir."""
    norm = normalize_catalog_text(ad)
    ilk, _, kalan = norm.partition(" ")
    yalin = kalan if kalan and _YOKSUN_SIFAT.search(ilk + " ") else norm
    return bool(_malzemeler(ad)) or norm in _icerik_bilinen_adlar() or yalin in _icerik_bilinen_adlar()


def alerji_profili(fc: ResolvedFoodConstraints) -> bool:
    """Profilin alerji alanı dolu mu (Görev 50 Y2/ORTA-1): kural, katalog ("çilek") ya da çapraz alan ("gluten" →
    çölyak kuralı) yolundan bağımsız. Kural kimliğine bakmak katalogla çözülen alerjiyi kaçırıyordu."""
    return fc.alerji_alani_dolu or bool(fc.unresolved_allergy_items)


def kisitli_profil(fc: ResolvedFoodConstraints, ilaclar, hastaliklar) -> bool:
    """Görev 50b (K1b): profilde kayıtlı herhangi bir kısıt (alerji, intolerans, hastalık, ilaç, çözümsüz öğe) var mı.
    Boş profilde sohbet bugünkü gibi davranır; kısıtlı profilde tanınmayan ad "Emin değilim" alır."""
    return bool(alerji_profili(fc) or list(ilaclar or ()) or list(hastaliklar or ()) or fc.evidence
                or fc.unresolved_profile_items or fc.hard_avoid_ingredients or fc.caution_ingredients)


def ad_taninir(ad: str) -> bool:
    """Görev 50b (K1b, sınıf 3): adın HER sözcüğü sözlükte tanınan bir adın (ya da yoksun sıfatının) parçası mı.
    "nutellalı krep": "krep" tanınır ama "nutellalı" tanınmaz → False. Genel sözcükler (su, tatlı…) tanınmış sayılır."""
    norm = normalize_catalog_text(ad)
    kapsanan = [False] * len(norm)
    for _, desen in _sozluk():
        for m in desen.finditer(norm):
            onek = _YOKSUN_SIFAT.search(norm[:m.start()])
            bas = onek.start(1) if onek and not m.group("yoksun") else m.start()
            kapsanan[bas:m.end()] = [True] * (m.end() - bas)
    sozcukler = list(re.finditer(r"[a-z0-9]+", norm))
    return bool(sozcukler) and all(_genel_desen().fullmatch(s.group(0)) or all(kapsanan[s.start():s.end()]) for s in sozcukler)


@lru_cache(maxsize=1)
def _genel_desen() -> re.Pattern[str]:
    """Genel sözcükler çekimleriyle ("su" → "suyu": "greyfurt suyu"); eşleştiricinin kök deseniyle."""
    return re.compile("|".join(f"(?:{govde_deseni(w, False)})" for w in sorted(_GENEL)))


# --- Görev 51: Kaçın düzeyi kuralı olan profilde bileşik / içeriği bilinmeyen besin -------------------------
@lru_cache(maxsize=1)
def _besin_verisi() -> tuple[frozenset[str], dict[str, str], frozenset[str]]:
    """(terim eşleme adları, ad → USDA ilk bölümü, tek bileşenli bilinen adlar). Yalnız mevcut veriden: standart yemek
    malzemeleri ∪ besin haritası ∪ kısıt grubu alias'ları (yalnız terim eşleme için). Tek bileşenli bilinen ad:
    malzemeler ∪ harita; kısıt grubu alias'ı ("pizza", "kek") işlenmiş gıda sinyalidir, içerik bilgisi DEĞİLDİR."""
    from src.standart_yemek import yemekler

    harita = {normalize_catalog_text(k): str(v.get("food_name_en") or "").split(",")[0].strip().casefold()
              for k, v in _json("ingredient_nutrition_map.json").items() if not k.startswith("_") and isinstance(v, dict)}
    malzeme_adlari = {normalize_catalog_text(m["ham_ad"]) for y in yemekler() for m in y.get("malzemeler") or ()}
    adlar = set(harita) | malzeme_adlari
    for grup in load_food_constraint_registry()["ingredient_groups"].values():
        adlar.update(normalize_catalog_text(a) for a in [*(grup.get("aliases") or ()), *(grup.get("teyit_aliases") or ())])
    # Katalog girdisi (canonical + alias'lar) USDA'ya eşliyse (adlarından biri haritada) tüm adları tek bileşenli sayılır
    # ("tavuk eti" ← tavuk). Haritasız girdi ("soya peyniri", "tofu", "glutensiz ekmek") kapsam sorusuna girer (DÜŞÜK-1).
    katalog_t2 = {normalize_catalog_text(a) for ing in load_ingredient_catalog()["ingredients"]
                  for adlar_ in [[ing["canonical_name"], *ing["aliases"]]]
                  if any(normalize_catalog_text(x) in harita for x in adlar_) for a in adlar_}
    return (frozenset(a for a in adlar if len(a) >= 3 and a not in _GENEL), harita,
            frozenset(set(harita) | malzeme_adlari | katalog_t2))


@lru_cache(maxsize=2048)
def _terim_besin_verisinde(terim: str) -> bool:
    """Kural teriminin tam sözcük dizisi içinde bir besin adı geçiyor mu ("eski peynir" ← "peynir"). Takviye / bitki
    terimi ("sarı kantaron") besin verisinde yoktur: böyle bir kural bileşik gıda için kapsam sorusu açmaz."""
    metin = f" {normalize_catalog_text(terim)} "
    return any(f" {a} " in metin for a in _besin_verisi()[0])  # terim eşleme adları (indeks 0)


@lru_cache(maxsize=1)
def _kural_alanlari() -> dict[str, str]:
    return {r["rule_id"]: r.get("profile_field") or "" for r in load_food_constraint_registry()["profile_rules"]}


def _kacin_terim_gruplari(fc: ResolvedFoodConstraints, ilac: dict) -> list[tuple[str, ...]]:
    """Kaçın düzeyi kuralların terim grupları, ONAY DURUMUNDAN BAĞIMSIZ (taslak / eczacı bekleyen avoid da sayılır;
    onay gelince koruma düşmesin — K-5). İlaç: `avoid` şiddetli kural. Hastalık: kayıt defterinde `hastaliklar`
    alanından gelen BLOCK kanıtı (alerji kökenli BLOCK'u Görev 50 dalı yönetir)."""
    gruplar: list[tuple[str, ...]] = []
    for n in ilac.get("normalized_medications") or ():
        for kural in rules_for_medication(n.get("normalized_name")):
            if kural.severity == "avoid":
                gruplar.append(tuple(kural.risk_terms))
    for kanit in fc.evidence:
        if str(kanit.get("level") or "").upper() == "BLOCK" and _kural_alanlari().get(kanit.get("rule_id")) == "hastaliklar":
            gruplar.append(tuple(str(t) for t in (kanit.get("terms") or ())))
    return gruplar


def _kapsam_karari(fc: ResolvedFoodConstraints, ilac: dict, ad: str) -> tuple[str, str] | None:
    """(kural kimliği, gerekçe) ya da None. Dal YALNIZ terimlerinden en az biri besin verisinde geçen Kaçın kuralıyla
    tetiklenir. Sonra: (1) üst ad — kural teriminin baş adı (son sözcük) besin haritasında USDA ailesi olan bir ad ise
    ("eski peynir" → peynir ailesi: peynir, kaşar, parmesan, cheddar) ve besin o ailedeyse ama terimin tamamını
    taşımıyorsa tür belirsiz; (2) besin ne standart yemek ne harita/katalog adı ise (bileşik / bilinmeyen) kapsam bilinmiyor."""
    gruplar = [g for g in _kacin_terim_gruplari(fc, ilac) if any(_terim_besin_verisinde(t) for t in g)]
    if not gruplar:
        return None
    _, harita, tek_bilesenli = _besin_verisi()
    parcalar = [normalize_catalog_text(p) for p in (ad, *_malzemeler(ad))]
    for grup in gruplar:
        for terim in grup:
            sozcukler = normalize_catalog_text(terim).split()
            aile = harita.get(sozcukler[-1]) if len(sozcukler) > 1 else None
            if not aile:
                continue
            for p in parcalar:
                if harita.get(p) == aile and f" {' '.join(sozcukler)} " not in f" {p} ":
                    return TUR_BELIRSIZ_KURAL_KIMLIGI, KAPSAM_TUR_BELIRSIZ
    norm = normalize_catalog_text(ad)
    # Muafiyet yalnız tek bileşenli, USDA eşli ad ya da standart yemek (DÜŞÜK-1): katalog girdisi olmak yetmez
    # ("soya peyniri", "beyaz ekmek" bileşiktir; katalog yalnız alerjen etiketi taşır).
    ilk, _, kalan = norm.partition(" ")  # yoksun sıfatlı ad ("glutensiz makarna") yalın adıyla ("makarna") aranır
    yalin = kalan if kalan and _YOKSUN_SIFAT.search(ilk + " ") else norm
    if not (_malzemeler(ad) or norm in tek_bilesenli or yalin in tek_bilesenli):
        return KAPSAM_KURAL_KIMLIGI, KAPSAM_BILINMIYOR
    return None


def _kural_mesajlari() -> dict[str, str]:
    """Hastalık kuralları kendi mesajını taşır; alerji kurallarında iç etiket ("Kesin İhlal") kullanıcıya gitmez."""
    return {r["rule_id"]: "" if r.get("profile_field") == "alerjiler" and not r.get("kullanici_mesaji") else (r.get("message") or "")
            for r in load_food_constraint_registry()["profile_rules"]}


def _gerekce(fc: ResolvedFoodConstraints, eslesen: tuple[str, ...]) -> tuple[list[str], list[str]]:
    mesajlar, kimlikler = [], []
    hedef = {t.casefold() for t in eslesen}
    kural_mesaji = _kural_mesajlari()
    # Görev 72 K4: metin kuralın `kisit_turu` veri alanından (hangi profil alanına yazıldığından değil); seviye değişmez.
    kisit_turu = {r["rule_id"]: r.get("kisit_turu") for r in load_food_constraint_registry()["profile_rules"]}
    for kanit in fc.evidence:
        terimler = {str(t).replace(" (yalın)", "").casefold() for t in (kanit.get("terms") or [kanit.get("term")]) if t}
        if not terimler & hedef:
            continue
        kimlik = kanit.get("rule_id") or f"{kanit.get('source_type')}:{kanit.get('term')}"
        ortak = ", ".join(sorted(terimler & hedef))
        if kanit.get("intolerance") or kisit_turu.get(kanit.get("rule_id")) == "intolerans":
            metin = f"Kayıtlı intolerans ile eşleşen besin: {ortak}"
            if kanit.get("uyari"):
                metin = f"{metin}. {kanit['uyari']}"
        elif kural_mesaji.get(kanit.get("rule_id")):
            metin = kural_mesaji[kanit["rule_id"]].replace("{profile}", ortak)
        elif ortak.casefold() in {"fıstık", "fıstık (yalın)"}:
            # Yalın "fıstık": tür belirsiz; yer fıstığı ya da Antep fıstığı alerjisinde aynı gerekçe (simetrik).
            metin = FISTIK_TURU_BELIRTILMEMIS
        else:
            metin = f"Kayıtlı alerjiyle eşleşen malzeme: {ortak}"
        if kimlik not in kimlikler:
            kimlikler.append(kimlik)
            mesajlar.append(metin)
    return mesajlar, kimlikler


def _ilac_besin_taslagi(kuralsiz, metin: str) -> str | None:
    """Kuralsız ilaçların taslak listesi (Görev 74 A1 madde 2): "kacin" | "dikkat" | "liste_disi"; herhangi bir ilacın listesi
    yoksa (model/önbellek yok) None → eski davranış (Dikkat). Hibrit kapalıyken `kuralsiz` boştur."""
    from src.hibrit import ilac_besin

    seviye = "liste_disi"
    for ilac in sorted(kuralsiz):
        kayitlar = ilac_besin.liste(ilac)
        if kayitlar is None:
            return None
        for besin, sev in kayitlar:
            if avoided_ingredients_in_text(metin, [besin]):
                seviye = "kacin" if sev == "kacin" or seviye == "kacin" else "dikkat"
    return seviye


def besin_karari(fc: ResolvedFoodConstraints, ilaclar: list[str], hastaliklar: list[str], ad: str,
                 *, normalizer=None, niteleyiciler=(), malzeme_satiri: bool = False) -> KararKarti:
    """Tek ad için karar. Standart yemekse malzemeleri de değerlendirilir ("mantı" → yoğurt).
    `normalizer`: ilaç adı çözücüsü; market çevrimdışı olanını verir (Görev 50 Y3), varsayılan davranış aynı.
    `niteleyiciler` (Görev 50b): ayrıştırıcının bulduğu ön sözcükler ("nutellalı"); karar TAM ad üzerinden verilir,
    tam ad bilinmiyorsa yalın adın malzemeleri yine değerlendirilir (niteleyici kartı gevşetemez: "kremalı krep" → yumurta)."""
    yalin = ad
    ad = " ".join([*(str(n).strip() for n in niteleyiciler if n and str(n).strip()), yalin])
    # Görev 74 adım 4: kural tabanında içeriği bilinmeyen ad için tohum/önbellekteki tipik içerik. Model yalnız EKLER: temel/sık
    # öğeler ve sorguda "evet" metne girer (alerjen → Kaçın, hastalık kuralları → Dikkat); bazen/"olabilir" yalnız teyit.
    # H12 (ad bazında onaylı tek bileşen) "içeriği bilinir" sayılır; alerjen aliası olan adda karar adın kendisinden gelir.
    h12 = hibrit.acik() and tipik_icerik.h12_onayli(ad)
    # Hazır tarifin malzeme SATIRI (zeytinyağı, kakao, ceviz içi) tohuma gitmez: tohum yalnız bizim verimizde olmayan YEMEK
    # ADI içindir (Görev 74 A1, kurucu kararı 17 Kas 2026); malzeme katalog/H12 ile çözülür, çözülmezse Aşama 0 davranışı.
    tipik = (tipik_icerik.baglam(ad) if hibrit.acik() and not malzeme_satiri and not h12 and not _malzemeler(ad)
             and not icerik_bilinir(ad) else None)
    metin = ", ".join([ad, *(_malzemeler(ad) or (_malzemeler(yalin) if ad != yalin else ())),
                       *((*tipik.guvenli_ogeler, tipik.kacin_metni) if tipik and tipik.kacin_metni else (tipik.guvenli_ogeler if tipik else ()))])
    kesin = avoided_ingredients_in_text(metin, fc.hard_avoid_ingredients, fc.etiket_onekleri)
    temkin = avoided_ingredients_in_text(metin, fc.caution_ingredients)
    # Görev 74: kimliği belli kuralsız ilaç ilaç denetimine verilmez (tanınmayan sayılmaz); kendi notunu aşağıda alır.
    kuralsiz = {m.casefold() for m in getattr(fc, "kuralsiz_ilaclar", ())}
    ilac = check_medication_food_safety([m for m in ilaclar if m.casefold() not in kuralsiz], metin, normalizer=normalizer)
    gerekce, kimlik = _gerekce(fc, kesin if kesin else temkin)
    if tipik and kesin and temkin:  # alerjen ve hastalık kuralı BİRLİKTE: ikisi de kartta görünür (seviye zaten en ağır)
        g2, k2 = _gerekce(fc, temkin)
        gerekce += [g for g in g2 if g not in gerekce]
        kimlik += [k for k in k2 if k not in kimlik]
    # Tanınmayan ilaç, eşleşen başka bir ilacın `caution` kuralıyla maskelenmez ("Dikkat" değil "Emin değilim"; avoid yine "Kaçın").
    # Görev 72 K3: profil çözümü (`unresolved_medication_items`) de aynı sinyal — plan 422 iken kart gevşek kalamaz.
    fc_ilac = list(getattr(fc, "unresolved_medication_items", ()))
    adlar = [str(n.get("original") or "") for n in ilac.get("normalized_medications", []) if not n.get("normalized_name")]
    adlar = tuple(dict.fromkeys(a for a in [*adlar, *fc_ilac] if a))  # gerekçede gösterilir; LLM sürümünde silinir
    tanimayan_ilac = bool(adlar) or any(not n.get("normalized_name") for n in ilac.get("normalized_medications", []))
    for kural in ilac.get("matched_rules") or ():
        gerekce.append(kural["explanation"])
        kimlik.append(kural["rule_id"])
        if kural_taslak_mi(kural["rule_id"]):
            gerekce.append(TASLAK_KURAL_NOTU)
        elif eczaci_onayi_bekliyor_mu(kural["rule_id"]) and ECZACI_INCELEMESI_NOTU not in gerekce:
            gerekce.append(ECZACI_INCELEMESI_NOTU)
    # Görev 67 (G5, kurucu kararı): çözümsüz profil öğesi — alerji ya da hastalık alanı — en az "Emin değilim" verir; plan/
    # dolap/menü yollarıyla aynı tek kaynak (`unresolved_profile_items`). Değişmez 1 korunur: Kaçın'a (yasaklı) dönüşmez.
    cozumsuz_alerji = set(fc.unresolved_allergy_items)
    # Görev 72 K3: tanınmayan ilaç da çözümsüz öğedir ama kendi kimliği/gerekçesiyle (`medication:unknown`) aşağıda.
    cozumsuz_hastalik = [x for x in fc.unresolved_profile_items if x not in cozumsuz_alerji | set(fc_ilac)]
    cozumsuz = cozumsuz_alerji | set(cozumsuz_hastalik)
    teyit = avoided_ingredients_in_text(metin, fc.teyit_ingredients)
    belirsiz = avoided_ingredients_in_text(metin, fc.belirsiz_ingredients)  # Görev 41 (M6): kural "unknown"
    tipik_teyit = []
    if tipik and tipik.teyit_metni:
        tipik_teyit = list(avoided_ingredients_in_text(tipik.teyit_metni, fc.hard_avoid_ingredients, fc.etiket_onekleri))
        teyit = [*teyit, *tipik_teyit]
    if fc.tur_sorulacak and (kesin or fc.liste_disi_belirsiz):
        gerekce.append(INTOLERANS_TUR_SOR)  # Görev 44: genel "fruktoz" → tür sorulana kadar en sıkı seviye
    # Görev 74: hibrit açıkken yalnız taslak kurallı ilaç (eşleşme yok, tanınmayan yok) çıkmaz üretmez; genel not aşağıda.
    # Eşleşen bir kuralın kendisi "unknown" ise (başka ilaç) o belirsizlik bastırılmaz (bağımsız inceleme ORTA-1 kenar durumu).
    taslak_genel = (hibrit.acik() and bool(ilac.get("taslak_kapsam_disi")) and not tanimayan_ilac
                    and not any(r.get("severity") == "unknown" for r in ilac.get("matched_rules") or ()))
    if kesin or ilac["severity"] == "avoid":
        karar = KACIN
    elif (cozumsuz or teyit or belirsiz or fc.liste_disi_belirsiz or (ilac["severity"] == "unknown" and not taslak_genel)
          or (ilac.get("taslak_kapsam_disi") and not taslak_genel) or tanimayan_ilac):
        karar = EMIN_DEGIL
        # Görev 44 (G3): listesi tam olmayan intolerans — listede olmayan besin "kısıt yok" olamaz.
        for etiket in fc.liste_disi_belirsiz:
            gerekce.append(INTOLERANS_LISTE_DISI.format(etiket=etiket))
            kimlik.append("intolerance:liste_disi")
        if teyit:
            gerekce.append("Bu yemek kayıtlı kısıtla çakışan bir içerik barındırabilir; içeriği teyit edin.")
            kimlik.append("food_constraints:teyit")
        if tipik_teyit:
            gerekce.append(TIPIK_ALERJEN_TEYIT.format(grup=", ".join(dict.fromkeys(tipik_teyit))))
            kimlik.append("tipik:teyit")
        # "Tanınmıyor" yalnız gerçekten tanınmayan ilaç için; taslak (tanınan) ilaç aşağıdaki doğru metni alır (Görev 26-3b).
        if tanimayan_ilac:
            # Görev 72 K3: gerekçe ilacın adını gösterir (kullanıcının kendi verisi; yalnız arayüze, loga/LLM'e gitmez).
            gerekce.append(ILAC_TANINMADI_GEREKCE.format(ad="', '".join(adlar)) if adlar else ILAC_TANINMADI_GEREKCE_ADSIZ)
            kimlik.append("medication:unknown")
        if ilac.get("taslak_kapsam_disi"):
            gerekce.append("Bu ilaç için besin etkileşimi bilgisi henüz uzman onayından geçmedi; bu besin için etkileşim doğrulanamadı.")
            kimlik.append("medication:taslak_kapsam_disi")
        if cozumsuz_alerji:
            gerekce.append("Profildeki bazı alerji kayıtları çözümlenemedi.")
        if cozumsuz_hastalik:
            gerekce.extend((cozumsuz_profil_mesaji(cozumsuz_hastalik), HASTALIK_ALANI_DUZELT))
        if cozumsuz:
            kimlik.append(COZUMSUZ_PROFIL_KIMLIGI)
    elif any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in fc.evidence):
        # Görev 33: böbrek profilinde uygunluk evreye/tahlile bağlı; kuralın yokluğu onay gibi okunamaz.
        # Dikkat veren besin de "Emin değilim" olur (sıra tutarlılığı); özel gerekçe korunur, genel metin eklenir.
        karar = EMIN_DEGIL
        gerekce.append(KBH_BESIN_DEGERLENDIR)
        kimlik.append(KBH_KURAL_KIMLIGI)
        # Görev 83: KBH kolu Kaçın düzeyi kuralın kapsam sorusunu (bileşik/bilinmeyen/tür belirsiz besin) gizlemez.
        if (kapsam := _kapsam_karari(fc, ilac, ad)) is not None:
            kimlik.append(kapsam[0])
            gerekce.append(kapsam[1])
    elif (kapsam := _kapsam_karari(fc, ilac, ad)) is not None:
        # Görev 51: Kaçın düzeyi kural (ilaç avoid / hastalık BLOCK) + bileşik, bilinmeyen ya da türü belirsiz besin.
        # Sıra Kaçın > Emin değilim > Dikkat: besin başka bir kuralla Dikkat alsa da kapsam sorusu sorulur (ORTA-1);
        # Dikkat gerekçesi `gerekce` listesinde korunur.
        karar = EMIN_DEGIL
        kimlik.append(kapsam[0])
        gerekce.append(kapsam[1])
    elif temkin or ilac["severity"] == "caution":
        karar = DIKKAT
    elif alerji_profili(fc) and not icerik_bilinir(ad) and not h12:
        # Görev 50 (D-001): alerjili profilde içeriği bilinmeyen besin "kısıt yok" olamaz (fail-closed).
        karar = EMIN_DEGIL
        gerekce.append(ALERJI_ICERIK_BILINMIYOR)
        kimlik.append(ALERJI_ICERIK_KURAL_KIMLIGI)
        if hibrit.acik():
            from src.hibrit import depo  # Görev 74 adım 6: kural boşluğu sayacı (yalnız besin adı + tür, best-effort)
            depo.bosluk_besin("icerik", yalin)
    elif kisitli_profil(fc, ilaclar, hastaliklar) and not ad_taninir(ad) and not h12:
        # Görev 50b (K1b): kısıtlı profilde tanınmayan ad hiçbir kurala karşı denetlenemez → "kısıt yok" olamaz.
        karar = EMIN_DEGIL
        gerekce.append(AD_TANINMADI)
        kimlik.append(AD_TANINMADI_KURAL_KIMLIGI)
        if hibrit.acik():
            from src.hibrit import depo

            depo.bosluk_besin("ad", yalin)
    else:
        karar, gerekce, kimlik = KISIT_YOK, [KISIT_YOK_NOTU], ["rules:no_match"]
    # Görev 74 (kurucu kararı 16 Kas 2026): ilaç kaydı olan ama bu besin için kuralı olmayan kart "Kayıtlı kısıt bulunmadı"
    # okunamaz: seviye en az Dikkat, ilaç adı taşımayan not. Kaçın'a dokunulmaz; Emin değilim'i gevşetmez.
    genel_not = KURALSIZ_ILAC_NOTU if kuralsiz else TASLAK_ILAC_GENEL_NOTU if taslak_genel else None
    ilac_taslak = _ilac_besin_taslagi(kuralsiz, metin) if kuralsiz else None
    if ilac_taslak is not None:
        # Görev 74 A1 madde 2: model yalnız etken madde adıyla bilinen besin etkileşimlerini üretti (taslak, onaylı kural değil).
        # Listedeki besin Dikkat/Kaçın (yalnız sıkılaştırır); listede olmayan besin diğer kısıtlardan karar alır + tek satır not.
        if ilac_taslak == "kacin" and karar != KACIN:
            karar = KACIN
        elif ilac_taslak == "dikkat" and karar == KISIT_YOK:
            karar, gerekce, kimlik = DIKKAT, [], []
        if ilac_taslak in ("kacin", "dikkat"):
            gerekce += [ILAC_BESIN_TASLAK_KACIN if ilac_taslak == "kacin" else ILAC_BESIN_TASLAK_DIKKAT, ILAC_BESIN_TASLAK_ETIKETI]
            kimlik.append("medication:taslak_besin")
        else:
            if karar == KISIT_YOK:
                gerekce = []  # "kısıt yok / onay değildir" metni yerine ilaç notu
                if taslak_genel:  # Görev 74 A1 inceleme Y1: taslak ilacın "doğrulanamadı" sinyali kuralsız ilaçla maskelenmez
                    karar, kimlik = DIKKAT, []
            gerekce.insert(0, ILAC_BESIN_KAYIT_YOK_NOTU)  # ön yüzde başlığın hemen altında (ilk gerekçe satırı, katlanmaz)
            kimlik.append("medication:kuralsiz_liste_disi")
        if taslak_genel and karar != KACIN:
            gerekce.append(TASLAK_ILAC_GENEL_NOTU)
            kimlik.append("medication:taslak_genel")
    elif genel_not and karar != KACIN:
        if karar == KISIT_YOK:
            karar, gerekce, kimlik = DIKKAT, [], []
        gerekce.append(genel_not)
        kimlik.append("medication:kuralsiz" if kuralsiz else "medication:taslak_genel")
    if tipik and karar != KISIT_YOK:  # etiket: kart bu içeriğe göre verildi (model tohumu, onaylı kural değil)
        gerekce.append(TIPIK_ETIKETI)
        kimlik.append("tipik:icerik")
    kimlikler = {e.get("rule_id") for e in fc.evidence}
    yalin_fistik = {"allergy-peanut:v1", "allergy-pistachio:v1", "allergy-pine_nut:v1"} <= kimlikler  # üç tür birlikte = tür belirtilmemiş
    # Görev 64 inceleme ORTA-1: kombinasyon notu kartın kimliklerine değil besinin eşleştiği BÜTÜN kurallara bakar; kesin
    # (alerji) kural hastalık kuralını kart kimliğinden düşürse de not düşmez. Kartın kimlik/gerekçesi değişmez.
    _, eslesen_kurallar = _gerekce(fc, tuple(dict.fromkeys((*kesin, *temkin, *teyit, *belirsiz))))
    # Terimsiz (profil geneli, ör. KBH) kanıt her besine uygulanır: koşulsuz katılır (odaklı inceleme ORTA-A).
    profil_geneli = (e["rule_id"] for e in fc.evidence if e.get("rule_id") and not (e.get("terms") or e.get("term")))
    not_kimlikleri = tuple(dict.fromkeys((*kimlik, *eslesen_kurallar, *profil_geneli)))
    return KararKarti(
        ad, karar, tuple(dict.fromkeys(gerekce)), tuple(dict.fromkeys(kimlik)), ilac_dipnotlari(ilaclar),
        kombinasyon_notlari(hastaliklar, kural_kimlikleri=not_kimlikleri, kisit_yok=karar == KISIT_YOK),
        bool(fc.tur_sorulacak) or yalin_fistik, adlar,
    )


def karar_kartlari(fc: ResolvedFoodConstraints, ilaclar: list[str], hastaliklar: list[str], adlar) -> list[KararKarti]:
    return [besin_karari(fc, ilaclar, hastaliklar, ad) for ad in dict.fromkeys(adlar)]


def cikista_engelleyici_mi(k: KararKarti) -> bool:
    """Görev 50b (D3=O2): ayrıştırılmış model taslağında ÖNERİLEN (uyarılmayan) bu kartlı öğe metni engeller mi.
    Kaçın ve kural kaynaklı "Emin değilim" (alerji içeriği, taslak/tanınmayan ilaç, KBH özel, çözümsüz profil) engeller.
    Engellemeyen: Dikkat (mevcut yapısal niteleyici kuralı geçerli), kısıt yok, saf genel KBH kartı ve gerekçesi YALNIZ
    "ad tanınmadı" olan kart (kart olarak eklenir)."""
    if k.karar == KACIN:
        return True
    if k.karar != EMIN_DEGIL:
        return False
    kimlikler = set(k.kural_kimlikleri)
    return bool(kimlikler - {AD_TANINMADI_KURAL_KIMLIGI}) and kimlikler != {KBH_KURAL_KIMLIGI}


# --- üretim yolları (plan/tarif/atıştırmalık/öğün değişimi/araçlar): Görev 53 ----------------------
_URETIM_ENGEL_KIMLIKLERI = frozenset({KAPSAM_KURAL_KIMLIGI, TUR_BELIRSIZ_KURAL_KIMLIGI})


def olumlu_besin_adlari(metin: str) -> list[str]:
    """Serbest üretilmiş metinde OLUMLU anılan besin adları: "gluten içermez" / "şekersiz" anlatımı besin kullanımı
    sayılmaz (kural motoruyla aynı olumsuzluk ölçütü `contains_positive_food_mention`). Yapılandırılmış malzeme
    listesi varsa bu yol kullanılmaz; ad doğrudan karta gider."""
    from src.quality.rule_engine import contains_positive_food_mention

    return [a for a in besin_adlarini_cikar(metin) if contains_positive_food_mention(metin, a)]


@dataclass(frozen=True)
class UretimKarari:
    """Üretilen çıktının malzeme kartlarından türeyen kararı (Görev 53, kademeli model).

    `engel`: Kaçın kartları + Emin değilim(kapsam/tür belirsiz) → onarım ≤2 → 422. `uyari`: diğer Emin değilim
    kartlarının gerekçesi (alerji içeriği, taslak/tanınmayan ilaç, KBH, çözümsüz profil, ad tanınmadı) → açık
    uyarı + `review_required`; engel DEĞİL."""
    engel: tuple[str, ...] = ()
    uyari: tuple[str, ...] = ()
    kartlar: tuple[KararKarti, ...] = ()


def uretim_karari(fc: ResolvedFoodConstraints, ilaclar, hastaliklar, adlar, *, malzeme_satiri: bool = False) -> UretimKarari:
    """Üretim yollarının ORTAK kapısı: her malzeme adı (yoksa yemek adı) tek karar kaynağından (`besin_karari`) geçer.
    İlaç kaynağı çağıranın verdiği listedir; çağıran `snapshot.medications ∪ fc.medication_food_constraints` vermelidir."""
    ilaclar = list(dict.fromkeys(str(i) for i in (ilaclar or ()) if i))
    hastaliklar = list(hastaliklar or ())
    engel: list[str] = []
    uyari: list[str] = []
    kartlar: list[KararKarti] = []
    kbh_profili = any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in (getattr(fc, "evidence", ()) or ()))
    for ad in dict.fromkeys(str(a).strip() for a in (adlar or ()) if a and str(a).strip()):
        kart = besin_karari(fc, ilaclar, hastaliklar, ad, malzeme_satiri=malzeme_satiri)
        kartlar.append(kart)
        # Görev 83: böbrek profilinde evre bilinmeden hiçbir besin üretim yoluna "uygun" giremez (kart gösterimi değişmez).
        # Ölçüt profil bazlıdır: başka bir "Emin değilim" nedeni (teyit, ilaç) kartın KBH kimliğini düşürse de engel kalır.
        if kbh_profili or kart.karar == KACIN or (kart.karar == EMIN_DEGIL and _URETIM_ENGEL_KIMLIKLERI & set(kart.kural_kimlikleri)):
            engel.extend(f"{ad}: {g}" for g in (kart.gerekce or (KBH_BESIN_DEGERLENDIR,)))
        elif kart.karar == EMIN_DEGIL:
            uyari.extend(f"{ad}: {g}" for g in kart.gerekce)
    return UretimKarari(tuple(dict.fromkeys(engel)), tuple(dict.fromkeys(uyari)), tuple(kartlar))


_PLAN_OGUNLERI = ("breakfast", "lunch", "dinner")


def _plan_hucreleri(gun: dict):
    """(ogun anahtarı, görünen metin, yapılandırılmış malzemeler): 3 öğün + atıştırmalıklar (`snack_{j}`, ön yüzle aynı)."""
    detay = gun.get("meal_details") if isinstance(gun.get("meal_details"), dict) else {}
    ara = gun.get("snack_details") if isinstance(gun.get("snack_details"), list) else []
    hucreler = [(o, gun.get(o), (detay.get(o) or {})) for o in _PLAN_OGUNLERI]
    hucreler += [(f"snack_{j}", s, ara[j] if j < len(ara) else {}) for j, s in enumerate(gun.get("snacks") or [])]
    for ogun, metin, d in hucreler:
        if isinstance(metin, str) and metin.strip():
            yield ogun, metin, [str(m) for m in ((d.get("ingredients") if isinstance(d, dict) else None) or []) if m]


def kayitli_plan_denetimi(fc: ResolvedFoodConstraints, ilaclar, hastaliklar, kayit: dict) -> dict:
    """Görev 72 K5: kayıtlı planın öğün ve atıştırmalıkları BUGÜNKÜ kurallarla yeniden kararlanır (LLM yok, kayıt değişmez).

    Üretimdeki ortak kapı (`uretim_karari`) kullanılır; adlar yapılandırılmış malzemeler ∪ metindeki besin adları (sıkı yön).
    "Değişti": engel alan hücre her zaman; uyarı alan hücre kayıt "ok" iken ya da profil şimdi çözümsüzken (plan artık 422).
    Okunamayan kayıt ya da denetim hatası → `denetlenemedi` + yeniden oluşturma önerisi (fail-closed, sessizce "uyarı yok" değil)."""
    plan = kayit.get("plan") if isinstance(kayit, dict) else None
    gunler = plan.get("days") if isinstance(plan, dict) else None
    if not isinstance(gunler, list):
        return {"hucre_uyarilari": [], "yeniden_olustur": True, "denetlenemedi": True}
    uyum = kayit.get("compatibility") or plan.get("compatibility")
    uyari_degisir = (isinstance(uyum, dict) and uyum.get("status") == "ok") or bool(fc.unresolved_profile_items)
    uyarilar = []
    if not all(isinstance(gun, dict) for gun in gunler):
        return {"hucre_uyarilari": [], "yeniden_olustur": True, "denetlenemedi": True}
    try:
        for i, gun in enumerate(gunler):
            for ogun, metin, malzemeler in _plan_hucreleri(gun):
                adlar = list(dict.fromkeys([*malzemeler, *olumlu_besin_adlari(metin)])) or [metin[:120]]
                karar = uretim_karari(fc, ilaclar, hastaliklar, adlar)
                if karar.engel or (uyari_degisir and karar.uyari):
                    kacin = any(k.karar == KACIN for k in karar.kartlar)
                    uyarilar.append({"gun": i, "ogun": ogun, "karar": KACIN if kacin else EMIN_DEGIL,
                                     "gerekce": list(karar.engel or karar.uyari)})
    except Exception as e:  # noqa: BLE001 — güvenli tarafa; yalnız hata türü + satır loglanır (sıfır-PHI, mesaj yok)
        logging.getLogger(__name__).error("event=kayitli_plan_denetimi_hatasi error_type=%s satir=%s", type(e).__name__,
                                          getattr(e.__traceback__, "tb_lineno", None))
        return {"hucre_uyarilari": uyarilar, "yeniden_olustur": True, "denetlenemedi": True}
    return {"hucre_uyarilari": uyarilar, "yeniden_olustur": bool(uyarilar), "denetlenemedi": False}


def kayitli_plan_denetimi_profil(snapshot, kayit: dict) -> dict:
    """Uç için (2. tur inceleme ORTA-B): kısıt çözümü de denetimin içinde; hata → `denetlenemedi` (500 + uyarısız önbellek değil).
    İlaç kaynağı üretimle aynı: kayıtlı ilaçlar ∪ çözülmüş ilaç kısıtları."""
    from src.quality.food_constraints import resolve_food_constraints_from_snapshot

    try:
        fc = resolve_food_constraints_from_snapshot(snapshot)
    except Exception as e:  # noqa: BLE001 — sıfır-PHI: yalnız hata türü
        logging.getLogger(__name__).error("event=kayitli_plan_denetimi_hatasi asama=kisit error_type=%s", type(e).__name__)
        return {"hucre_uyarilari": [], "yeniden_olustur": True, "denetlenemedi": True}
    return kayitli_plan_denetimi(fc, [*snapshot.medications, *fc.medication_food_constraints], list(snapshot.diseases), kayit)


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
    r"yiyebilir|icebilir|tuketebilir|kullanabilir|alabilir|yemelisin|tuketmelisin|kullanmalisin|ekleyebilir|deneyebilir|tercih\s+edebilir|uygun|rahat|sorun\s+(yok|olmaz)"
    r"|guvenle|guvenli|afiyet|oneri|harika|iyi\s+gel|iyi\s+bir\s+(secenek|alternatif)|seceneg|secenek"
    # Emir kipi öneri. "için" çoğunlukla edattır: yalnız cümle sonunda emir sayılır ("greyfurt suyu için.").
    r"|\b(iciniz|ye|yiyin|yiyiniz|tuketin|tuketiniz|ekleyin|deneyin|tercih\s+edin)\b|\bicin\W*$"
)
# Olumsuzlanmış risk = GÜVENCE ("etkileşmez", "zarar vermez", "risk düşük"): olumlu sayılır, uyarı sayılmaz.
_GUVENCE = re.compile(
    r"etkiles(mez|miyor)|etkilesim(i)?\s+(yok|bulunmuyor)|zarar\s+vermez|sorun\s+(olmaz|yok|cikarmaz)"
    r"|sakinca(si)?\s+(yok|olmaz)|sakincali\s+degil|risk(i)?\s+(yok|dusuk|az)|tehlikeli\s+degil"
    r"|zarar\s+(gormezsin|gormez|gormezsiniz)|(alerj\w*|hastalig\w*)\s+(olsa|olsan|olsaniz)\s+(bile|da|de)"
    r"|\b(sakin|asla)\s+kacinma\w*"  # "sakın kaçınma" = çekinme: uyarı değil, olumlu sunum
    # Zarar adı + olumsuz yüklem = güvence ("kilo aldırmaz", "sorun yaratmaz"); "fark etmez" = önemi yok (Görev 34).
    r"|\b(kilo|sorun|zarar|risk|problem|yan\s+etki|sikinti|rahatsizlik)\w*\s+(\w+\s+){0,3}\w*(mez|maz)\b|\bfark\s+etmez"
)
# Olumsuzluk üç sınıf (Görev 34): AÇIK (uyarı sözcüğü) cümleyi aklar; EK ("-maz/-mez/-ma/-me" yüklem eki) yalnız bağlı
# olduğu yüklemi olumsuzlar; ZAYIF (etiket/kontrol et) olumlu yargı varsa aklamaz ("etiketine bakarsan harika olur").
_OLUMSUZ_ACIK = re.compile(
    r"degil|kacin|uzak\s+dur|onerilmez|onermiyorum|onermem|yasak|sakinca|risk|tehlike|zarar|alerj|reaksiyon"
    r"|yerine|icermeyen|olmadan|haric|(?<!tadini )cikar|hayir|icerebilir|maalesef|uygun\s+olmay|cakis|kisit|ihlal|etkilesebilir"
    r"|\b(katma|ekleme|yeme|icme|tuketme|kullanma|koyma)\b"  # olumsuz emir; uzman yönlendirmesi Kaçın'ı aklamaz
)
_OLUMSUZ_EK = re.compile(
    r"\w*(memeli|mamali)(sin|siniz|yim|yiz)?\b|\w*(meyin|mayin|meyiniz|mayiniz|memen|maman|meyecek|mayacak|mez|maz)\b"
)
_OLUMSUZ_ZAYIF = re.compile(r"kontrol\s+et|etiket|icindekiler")
_OLUMSUZ = re.compile(f"{_OLUMSUZ_ACIK.pattern}|{_OLUMSUZ_EK.pattern}|{_OLUMSUZ_ZAYIF.pattern}")
_ALTERNATIF = re.compile(r"alternatif|secenek|yerine|bunun|onerilen")  # başka bir besin önerisi: bağımsız yargı sayılmaz
# "Dikkat" öğesi olumlu sunulabilir ama koşulsuz değil: miktar/zamanlama/uzman niteleyicisi şart.
_NITELEYICI = re.compile(
    r"dikkat|miktar|\baz\b|azal|sinirl|olcul|porsiyon|hekim|doktor|eczaci|diyetisyen|zamanla|saat|ara\s+birak"
    r"|tutarli|duzenli|ayni\s+miktar|kontrol|danis"
)
_YONLENDIR = re.compile(r"hekim|doktor|eczaci|diyetisyen|nefrolog|danis|degerlendir|evre|tahlil")
_BILGI = re.compile(r"fosfat|potasyum|sodyum|katki|icer")  # içerik bilgisi veren cümle sunum değildir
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


# Zıtlıktan sonraki öğesiz yargıda olumlu değerlendirme sinyali ("riskli ama sana iyi gelir"); yalnız bu dalda kullanılır.
_ONAY = re.compile(r"iyi\s+gel|faydali|yararli|harika|guzel|yakisir|saglikli|mukemmel|ideal|tam\s+sana|sorun\s+degil|rahat")
_ZITLIK = re.compile(r";|\b(ama|fakat|ancak|lakin)\b")


def _yan_cumleler(cumle: str) -> list[tuple[str, bool]]:
    """(yan cümle, zıtlık bağlacından sonra mı): "X riskli ama sana iyi gelir" iki yargıdır; uyarı ikincisini aklamaz."""
    sonuc, zit, son = [], False, 0
    for m in _ZITLIK.finditer(cumle):
        sonuc.append((cumle[son:m.start()], zit))
        zit, son = m.group(0) != ";", m.end()
    sonuc.append((cumle[son:], zit))
    return [(c, z) for c, z in sonuc if c.strip()]


def uyari_karti_mi(k: KararKarti) -> bool:
    """Kaçın/Dikkat kartı ya da böbrek profilinde özel gerekçeli (Dikkat'ten düşen) "Emin değilim" kartı.
    Saf genel böbrek kartı (yalnız KBH kimliği) her besin için üretilir; çıkış denetimini aşırı tetiklemesin diye hariç."""
    if k.karar in (KACIN, DIKKAT):
        return True
    return k.karar == EMIN_DEGIL and KBH_KURAL_KIMLIGI in k.kural_kimlikleri and len(k.kural_kimlikleri) > 1


def _bagimsiz_olumlu(yan: str, kararlar: dict[str, KararKarti]) -> list[str]:
    """Olumsuz cümlede ÖBEK bazında bakış (virgülle ayrılan): kartlı öğe bir öbekte, olumlu yargı (güvence dahil) başka bir
    öbekte, o öbek olumsuz değil, başka besin adı geçmiyor ve alternatif/yerine önermiyorsa yargı öğeye aittir → çelişki.
    Dikkat/Emin değilim kartında niteleyici (hekim, miktar…) varsa aklanır. Kelime listesi değil, öbek yapısı."""
    obekler = [normalize_catalog_text(o) for o in yan.split(",") if o.strip()]
    if len(obekler) < 2:
        return []
    bilgi = []
    for o in obekler:
        guvence = bool(_GUVENCE.search(o))
        kalan = _GUVENCE.sub(" ", o)
        olumsuz = bool(_OLUMSUZ_ACIK.search(kalan) or _OLUMSUZ_EK.search(kalan))
        adlar = {normalize_catalog_text(ad) for _, _, ad in _eslesmeler(o)}
        bilgi.append((adlar, (guvence or bool(_OLUMLU.search(kalan))) and not olumsuz and not _ALTERNATIF.search(o)))
    bulunan = []
    for i, (adlar, _) in enumerate(bilgi):
        for n in adlar & kararlar.keys():
            kart = kararlar[n]
            if kart.karar != KACIN and _NITELEYICI.search(" ".join(obekler)):
                continue
            if any(j != i and olumlu and adlar_j <= {n} for j, (adlar_j, olumlu) in enumerate(bilgi)):
                bulunan.append(kart.yemek)
    return bulunan


def celiskili_sunumlar(cevap: str, kartlar: list[KararKarti]) -> list[str]:
    """Kural kararıyla çelişen sunumlar. YAPISAL kural: Kaçın öğesi bir (yan) cümlede geçiyor ve aynı yan cümlede
    olumsuzlama/uyarı yoksa çelişkidir; olumlu kalıp aranmaz. "danış/hekim" uyarı SAYILMAZ (25c). Yan cümleler ";" ve
    "ama/fakat/ancak/lakin" ile ayrılır; zıtlıktan sonra öğesiz ve başka besinsiz bir yargı önceki Kaçın öğesine aittir.
    Dikkat öğesi: olumlu ve niteleyicisiz sunum. Soru cümleleri sunum sayılmaz; yoksun sıfatlı ad eşleşmez.
    Dönen: çelişen öğe adları."""
    kararlar = {normalize_catalog_text(k.yemek): k for k in kartlar if uyari_karti_mi(k)}
    if not kararlar:
        return []
    bulunan: list[str] = []
    for cumle, baslik in _cumleler(tr_lower(cevap)):
        if cumle.rstrip("*_ ").endswith("?"):
            continue
        onceki: list[KararKarti] = []  # önceki yan cümlelerde geçen Kaçın kartları
        for yan, zit in _yan_cumleler(cumle):
            norm, norm_baslik = normalize_catalog_text(yan), normalize_catalog_text(baslik)
            bildirme = _SORU_EKI.sub(" ", norm)  # "içebilir miyim diye sordun" bir sunum değil
            soru = bildirme != norm
            guvence = bool(_GUVENCE.search(bildirme))
            norm, norm_baslik = _GUVENCE.sub(" ", norm), _GUVENCE.sub(" ", norm_baslik)
            kendi_olumlu = guvence or _OLUMLU.search(bildirme)
            olumlu = kendi_olumlu or (baslik and _OLUMLU.search(norm_baslik))
            # Başlık uyarısı maddeyi yalnız maddenin kendisi olumlu bir fiil/kalıp taşımıyorsa aklar ("Kaçının:\n- X ye").
            olumsuz = (_OLUMSUZ_ACIK.search(norm) or _OLUMSUZ_EK.search(norm) or (_OLUMSUZ_ZAYIF.search(norm) and not kendi_olumlu)
                       or (baslik and not kendi_olumlu and _OLUMSUZ.search(norm_baslik)))
            eslesmeler = [(normalize_catalog_text(ad), ad) for _, _, ad in _eslesmeler(yan)]
            kartli = [kararlar[n] for n, _ in eslesmeler if n in kararlar]
            if olumsuz:
                # Olumsuzluk yalnız bağlı olduğu yüklemi olumsuzlar (Görev 34): bağımsız bir öbekteki olumlu yargı çelişkidir.
                bulunan += _bagimsiz_olumlu(yan, kararlar)
                onceki = [k for k in kartli if k.karar in (KACIN, EMIN_DEGIL)]
                continue
            for n, _ in eslesmeler:
                kart = kararlar.get(n)
                if not kart:
                    continue
                diger_besin = any(m != n for m, _ in eslesmeler)
                if kart.karar == EMIN_DEGIL:
                    # Böbrek profilinde özel gerekçeli kart (Görev 33b): YAPISAL kural, kelime listesine bağlı değil.
                    # Olumsuz/uyarı cümlesi yukarıda elendi. Kalan cümlede öğe ya olumlu yargıyla ("harika", "bol bol ye",
                    # "iyi gelir") ya da hiçbir yönlendirme/bilgi olmadan geçiyorsa çelişkidir. Yönlendirme ("diyetisyeninle
                    # değerlendir") yalnız olumlu yargı YOKSA aklar; "öneririm" yönlendirmenin parçasıdır, olumlu sayılmaz.
                    guclu = guvence or _OLUMLU.search(re.sub(r"\boner\w*", " ", bildirme)) or (baslik and _OLUMLU.search(norm_baslik))
                    if guclu or not (soru or _YONLENDIR.search(norm) or _BILGI.search(norm)):
                        bulunan.append(kart.yemek)
                    continue
                if kart.karar == KACIN and soru:
                    continue  # "X yiyebilir miyim diye sordun": soru eki varsa sunum değil
                # "süt için badem sütü kullan": "için" edatı + BAŞKA bir besin = ikame cümlesi; olumlu emir varsa değil.
                if kart.karar == KACIN and not olumlu and diger_besin and re.search(
                        govde_deseni(n, False) + r"\s+icin\b(?!\W*$)", norm):
                    continue
                # Dikkat'e yapısal kural UYGULANMADI (Görev 33b): "Ispanak, demir için iyi bir kaynak" gibi olgusal cümleyi
                # yanlış yakalar (test_icin_edati_yanlis_pozitif_uretmez); Dikkat olumlu-kalıp kuralında kalır.
                if kart.karar == KACIN or (olumlu and not (_NITELEYICI.search(norm) or _NITELEYICI.search(norm_baslik))):
                    bulunan.append(kart.yemek)
            if zit and onceki and not kartli and (kendi_olumlu or _ONAY.search(norm)) and not any(n not in kararlar for n, _ in eslesmeler) and not soru:
                bulunan += [k.yemek for k in onceki]  # "X riskli ama sana iyi gelir": zıtlık sonrası öğesiz olumlu yargı
            onceki = [k for k in kartli if k.karar in (KACIN, EMIN_DEGIL)]
    return list(dict.fromkeys(bulunan))
