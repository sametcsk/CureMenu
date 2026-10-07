"""Yemek/malzeme adı arama (Görev 23a-2). Deterministik: LLM YOK, ağ YOK, sorgu LOGLANMAZ.

Kaynaklar (öncelik sırasıyla): (1) `data/yemek_eslemeleri.json` açık USDA karşılığı olan yemekler, (2) malzeme
(katalog çözümlemesi + `ingredient_nutrition_map.json` -> `core_foods`, motorun kendi yolu), (3) `verified_recipes`.

Dürüstlük kuralları
- Çözülemeyen değer `None` = "bilinmiyor" (0 değil). Eşlenemeyen yemek ("simit") açıkça `eslenemeyen` döner, tahmin edilmez.
- Katalog çözümlemesi sorgudan FARKLI bir ada indirdiyse (ör. "domates salçası" -> "domates") sonuç `yaklasik` + çözülen ad
  + `alt_sinir` (gerçek değer daha YÜKSEK olabilir) bayrağıyla döner; sessizce değil. (Görev 24 düzelene kadar.)
- Seçilen sonuç `ref` ile döner; bütçe değerleri istemciden değil, `ref` sunucuda yeniden çözülerek alınır (sahte "USDA" etiketi olmaz).
"""
from __future__ import annotations

import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

from src import standart_yemek as _standart
from src.messages import ARAMA_KISIT_MESAJI, ARAMA_PROFIL_GEREKLI, ARAMA_TASLAK_MESAJI, arama_yaklasik_uyarisi
from src.quality.ingredient_catalog import normalize_catalog_text
from src.quality.measurements import get_measurement_converter
from src.quality.nutrition import _clean_and_resolve_ingredient_name, sodyum_belirsiz_adlar
from src.verified_recipes import malzeme_kisit_degerlendirmesi, suz_tarifleri

BESIN_KAYNAGI = "usda_sr_legacy_v1"
MAX_SORGU = 80
VARSAYILAN_SONUC = 8
_ESLEME_YOLU = Path(__file__).resolve().parent.parent / "data" / "yemek_eslemeleri.json"
_ES_ANLAMLI_YOLU = Path(__file__).resolve().parent.parent / "data" / "malzeme_es_anlamlilari.json"
_BIRIMLER = (
    "su bardağı", "çay bardağı", "yemek kaşığı", "tatlı kaşığı", "çay kaşığı", "porsiyon", "bardak", "kase", "tabak", "dilim", "adet",
    "avuç", "gram", "kg", "ml", "gr", "lt", "g",
)
_SAYI = r"\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?"
_BIRIM_DESENI = "|".join(re.escape(b) for b in sorted(_BIRIMLER, key=len, reverse=True))
_BASTA = re.compile(rf"^({_SAYI}|yarım|yarim|çeyrek|ceyrek)\s*({_BIRIM_DESENI})?\s+(.+)$")
_SONDA = re.compile(rf"^(.+?)\s+({_SAYI})\s*({_BIRIM_DESENI})?$")
_GRAM_BIRIMLERI = {"g", "gr", "gram"}


MAX_GRAM = 5000.0


class AramaSorguHatasi(ValueError):
    """Boş/aşırı uzun sorgu ya da geçersiz miktar."""


@lru_cache(maxsize=1)
def _esleme() -> dict[str, Any]:
    return json.loads(_ESLEME_YOLU.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _es_anlamlilar() -> dict[str, dict[str, str]]:
    """`data/malzeme_es_anlamlilari.json`: yazılan ad -> {hedef, gerekce, kaynak}. Yalnız TANIMLI ve KAYNAKLI satırlar."""
    return es_anlamlilari_dogrula(json.loads(_ES_ANLAMLI_YOLU.read_text(encoding="utf-8")))


def es_anlamlilari_dogrula(veri: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Her satır `ad`, `hedef`, `gerekce`, `kaynak` taşımak ZORUNDA: kaynaksız eş anlamlı sessizce kabul edilmez."""
    sonuc: dict[str, dict[str, str]] = {}
    for g in veri["esanlamlilar"]:
        eksik = [a for a in ("ad", "hedef", "gerekce", "kaynak") if not str(g.get(a) or "").strip()]
        if eksik:
            raise ValueError(f"malzeme_es_anlamlilari.json: satırda zorunlu alan eksik {eksik}: {g!r}")
        sonuc[_kucuk(g["ad"]).strip()] = g
    return sonuc


def _kucuk(metin: str) -> str:
    return metin.replace("İ", "i").replace("I", "ı").lower()


def _norm(metin: str) -> str:
    return normalize_catalog_text(metin)


def sorguyu_ayristir(sorgu: str) -> tuple[str, float | None, str | None]:
    """'1 kase mercimek çorbası' / 'mercimek çorbası 1 kase' / '150 g elma' -> (ad, miktar, birim)."""
    metin = re.sub(r"\s+", " ", _kucuk(sorgu or "").strip())
    if not metin or len(metin) > MAX_SORGU:
        raise AramaSorguHatasi("gecersiz_sorgu")
    miktar_metni = birim = None
    ad = metin
    desenler = ((_BASTA, (1, 2, 3)), (_SONDA, (2, 3, 1)))
    if re.match(r"^(yarım|yarim) (yağlı|yagli)", metin):  # "yarım yağlı süt" bir ürün adıdır, yarım adet değil
        desenler = desenler[1:]
    for desen, sira in desenler:
        m = desen.match(metin)
        if m:
            miktar_metni, birim, ad = (m.group(i) for i in sira)
            break
    miktar = None
    if miktar_metni:
        miktar, _ = get_measurement_converter().parse_quantity(miktar_metni)
        if miktar is None or miktar <= 0 or miktar > MAX_GRAM:  # "0 adet", "99999 g": sessizce 100 g'a düşürülmez
            raise AramaSorguHatasi("gecersiz_miktar")
    ad = ad.strip()
    if not ad:
        raise AramaSorguHatasi("gecersiz_sorgu")
    return ad, miktar, (birim or None)


def _sinirla(gram: float) -> float:
    if not 0 < gram <= MAX_GRAM:
        raise AramaSorguHatasi("gecersiz_miktar")
    return round(gram, 2)


def _gram_ve_metin(
    ad_anahtari: str, miktar: float | None, birim: str | None, varsayilan: tuple[str, float] | None = None,
    birimler: dict[str, float] | None = None,
) -> tuple[float | None, str, bool]:
    """(gram, porsiyon_metni, varsayilan_mi). Çevrilemezse varsayılan porsiyon ya da 100 g (varsayılan_mi=True)."""
    if birim in _GRAM_BIRIMLERI and miktar:
        return _sinirla(float(miktar)), f"{miktar:g} g", False
    if birimler is not None:
        sayi = miktar if miktar else 1.0
        if birim in birimler:
            return _sinirla(round(sayi * birimler[birim], 2)), f"{sayi:g} {birim}", False
        if varsayilan and (birim in (None, "porsiyon")):
            return _sinirla(round(sayi * varsayilan[1], 2)), (f"{sayi:g} × {varsayilan[0]}" if sayi != 1 else varsayilan[0]), birim is None and not miktar
    elif miktar:
        sonuc = get_measurement_converter().convert_to_grams(ad_anahtari, f"{miktar:g} {birim or 'adet'}")
        if sonuc.is_resolved:
            return _sinirla(round(sonuc.gramaj, 2)), f"{miktar:g} {birim or 'adet'}", False
    if varsayilan:
        return varsayilan[1], varsayilan[0], True
    return 100.0, "100 g", True


def _core_food(conn: sqlite3.Connection, food_id: str) -> sqlite3.Row | tuple | None:
    return conn.execute(
        "SELECT food_id, name_en, kalori_100g, sodyum_100g, potasyum_100g, fosfor_100g FROM core_foods WHERE food_id = ? AND aktif = 1",
        (food_id,),
    ).fetchone()


def _olcekle(deger: float | None, gram: float) -> float | None:
    return None if deger is None else round(float(deger) * gram / 100.0, 1)


def _kayit(ref: str, tur: str, ad: str, **alanlar: Any) -> dict[str, Any]:
    kayit = {
        "ref": ref, "tur": tur, "ad": ad, "sorgu_adi": None, "cozulen_ad": None, "yaklasik": False, "alt_sinir": False,
        "uyari": None, "porsiyon": None, "kalori": None, "sodyum_mg": None, "potasyum_mg": None, "fosfor_mg": None,
        "kaynak": BESIN_KAYNAGI, "food_id": None, "recipe_id": None,
        **alanlar,
    }
    kayit["bilinmeyen"] = [k for k in ("kalori", "sodyum_mg", "potasyum_mg", "fosfor_mg") if kayit[k] is None]
    return kayit


def _besin_kaydi(conn, ref, tur, ad, food_id, gram, porsiyon_metni, varsayilan_mi, **ek) -> dict[str, Any] | None:
    cf = _core_food(conn, food_id)
    if cf is None:
        return None
    return _kayit(
        ref, tur, ad, food_id=food_id,
        porsiyon={"metin": porsiyon_metni, "gram": gram, "varsayilan": varsayilan_mi},
        kalori=_olcekle(cf[2], gram), sodyum_mg=_olcekle(cf[3], gram), potasyum_mg=_olcekle(cf[4], gram), fosfor_mg=_olcekle(cf[5], gram),
        **ek,
    )


def _yemek_adaylari(ad_norm: str) -> list[dict[str, Any]]:
    bulunan = []
    for y in _esleme()["yemekler"]:
        adlar = {_norm(y["ad"]), *(_norm(t) for t in y.get("takma_adlar", []))}
        if ad_norm in adlar:
            bulunan.append(y)
    return bulunan


def _eslenemeyen(ad_norm: str) -> dict[str, str] | None:
    for e in _esleme()["eslenemeyen"]:
        if _norm(e["ad"]) == ad_norm:
            return e
    return None


def _anahtar_coz(ad: str) -> tuple[str | None, dict[str, str] | None]:
    """Besin çözümlemesi (KESİN): tam ad (motorun kendi yolu) -> tanımlı eş anlamlı -> yoksa None (bilinmiyor).
    Genel ada GERİ DÜŞÜLMEZ ("domates salçası" -> "domates" yok). Alerjen kataloğu bu yolda KULLANILMAZ."""
    esleme = get_measurement_converter().ingredient_map
    anahtar = _clean_and_resolve_ingredient_name(ad, get_measurement_converter())
    if anahtar in esleme:
        return anahtar, None
    es = _es_anlamlilar().get(_kucuk(ad).strip())
    if es and es["hedef"] in esleme:
        return es["hedef"], es
    return None, None


def _sodyumu_bilinmez_yap(kayit: dict[str, Any], anahtar: str) -> None:
    """Tuzsuz/analog USDA kaydı: sodyum bilinmiyor (kcal/makro/K/P geçerli). Politika: data/malzeme_sodyum_belirsiz.json."""
    gerekce = sodyum_belirsiz_adlar().get(anahtar)
    if gerekce is None:
        return
    kayit["sodyum_mg"] = None
    kayit["bilinmeyen"] = [k for k in ("kalori", "sodyum_mg", "potasyum_mg", "fosfor_mg") if kayit[k] is None]
    kayit["uyari"] = ((kayit["uyari"] + " ") if kayit["uyari"] else "") + f"Sodyum bilinmiyor: {gerekce}"


def _malzeme_kaydi(conn: sqlite3.Connection, ad: str, miktar, birim) -> dict[str, Any] | None:
    esleme = get_measurement_converter().ingredient_map
    anahtar, es = _anahtar_coz(ad)
    if anahtar is None:
        return None
    giris = esleme[anahtar]
    if giris.get("status") != "mapped" or not giris.get("food_id"):
        return _kayit(f"m:{anahtar}", "malzeme", anahtar, sorgu_adi=ad,
                      uyari="USDA'da bu malzeme için doğrudan karşılık yok; değerler bilinmiyor.", yaklasik=False)
    gram, metin, varsayilan = _gram_ve_metin(anahtar, miktar, birim)
    ref = f"m:{anahtar}:{gram:g}:{'v' if varsayilan else 'n'}:{ad}"
    kayit = _besin_kaydi(conn, ref, "malzeme", anahtar, giris["food_id"], gram, metin, varsayilan)
    if kayit is None:
        return None
    kayit["sorgu_adi"] = ad
    if es:  # tanımlı eş anlamlı: yaklaşık DEĞİL, ama kaynaklı ve görünür
        kayit.update(cozulen_ad=anahtar, uyari=f"'{ad}' → '{anahtar}' (tanımlı eş anlamlı: {es['gerekce']}).")
    _sodyumu_bilinmez_yap(kayit, anahtar)
    if varsayilan:
        kayit["uyari"] = ((kayit["uyari"] + " ") if kayit["uyari"] else "") + "Porsiyon çevrilemedi; 100 g gösteriliyor."
    return kayit


def _tarif_kayitlari(conn: sqlite3.Connection, ad_norm: str, limit: int, snapshot: Any) -> list[dict[str, Any]]:
    """Doğrulanmış tarifler, ALIŞILMIŞ yoldan (`suz_tarifleri`): profil alerji/kısıt süzgeci + kısmi (usda_partial) sayı kapısı.
    Profil yoksa (snapshot None) tarif sonucu DÖNMEZ (fail-closed). Eşleşme sözcük başı."""
    if snapshot is None or limit <= 0:
        return []
    parcalar = ad_norm.split()
    sonuc = []
    for r in suz_tarifleri(snapshot, limit=None, conn=conn):
        sozcukler = _norm(r["ad"]).split()
        if parcalar and not all(any(w.startswith(p) for w in sozcukler) for p in parcalar):
            continue
        llm = r.get("besin_kaynagi") == "llm_estimate"
        sonuc.append(_kayit(
            f"t:{r['recipe_id']}", "tarif", r["ad"], recipe_id=r["recipe_id"],
            porsiyon={"metin": r.get("porsiyon") or "1 porsiyon", "gram": None, "varsayilan": False},
            kalori=r["kalori"], sodyum_mg=r["sodyum_mg"], potasyum_mg=r.get("potasyum_mg"), fosfor_mg=r.get("fosfor_mg"),
            kaynak=r.get("mineral_kaynagi") or r.get("besin_kaynagi"), yaklasik=bool(r.get("yaklasik")) or llm,
            uyari="Tarif kaydındaki kalori/makro tahmin ya da kısmi hesaptır (yaklaşık)." if (llm or r.get("yaklasik")) else None,
        ))
        if len(sonuc) >= limit:
            break
    return sonuc


MAX_ADET = 20.0


def _standart_adet(yemek: dict[str, Any], miktar: float | None, birim: str | None) -> tuple[float, bool]:
    """(porsiyon adedi, varsayılan_mi). Gram verilirse porsiyon_gram'a oranlanır. Başka birim ('kase', 'adet', 'bardak'...) YALNIZ
    porsiyon tanımının birimiyle AYNIYSA ölçeklenir ('3 adet (150 g)' için '2 adet' = 2/3 porsiyon); 'porsiyon' kelimesi adet sayar.
    Uyuşmayan birimde (ör. '2 su bardağı' vs '1 kase') ÖLÇEKLENMEZ: 1 porsiyon + varsayılan uyarısı (hacim tahmin edilmez)."""
    n, tanim_birimi = _standart.porsiyon_birimi(yemek)
    if birim in _GRAM_BIRIMLERI and miktar:
        adet = float(miktar) / float(yemek["porsiyon_gram"])
    elif birim == "porsiyon":
        adet = float(miktar) if miktar else 1.0
    elif birim is not None and birim == tanim_birimi:
        adet = (float(miktar) if miktar else 1.0) / n
    elif birim is None and not miktar:
        return 1.0, True
    elif birim is None and miktar and tanim_birimi:  # "2 menemen": sayı porsiyon tanımının birimine göre
        adet = float(miktar) / n
    else:
        return 1.0, True
    if not 0 < adet <= MAX_ADET:
        raise AramaSorguHatasi("gecersiz_miktar")
    return round(adet, 6), False


def _standart_kaydi(conn: sqlite3.Connection, yemek: dict[str, Any], adet: float, varsayilan: bool, sorgu_adi: str | None) -> dict[str, Any]:
    """ONAYLI standart yemeğin porsiyon değerleri (motor; LLM yok). Çözülemeyen/politika durumu uyarıyla görünür."""
    h = _standart.hesapla(conn, yemek)
    ol = lambda v: None if v is None else round(v * adet, 1)  # noqa: E731
    uyarilar = []
    if h["durum"] == "bilinmiyor":
        uyarilar.append(f"Değerler bilinmiyor: {h['neden']}.")
    if h["yaklasik"]:
        uyarilar.append(f"Çözülemeyen malzeme ({', '.join(h['cozulemeyen'])}): değerler en az bu kadardır (alt sınır).")
    if h["sodyum_mg"] is None and h["durum"] != "bilinmiyor":
        uyarilar.append("Sodyum bilinmiyor" + (f": tuzsuz/analog USDA kaydı ({', '.join(h['sodyum_belirsiz'])})." if h["sodyum_belirsiz"] else "."))
    if varsayilan:
        uyarilar.append("Miktar/birim porsiyon tanımıyla uyuşmadığı ya da belirtilmediği için 1 porsiyon (" + yemek["porsiyon_tanimi"] + ") gösteriliyor.")
    gram = round(float(yemek["porsiyon_gram"]) * adet, 2)
    return _kayit(
        f"s:{yemek['id']}:{adet:g}", "standart_yemek", yemek["ad"], sorgu_adi=sorgu_adi, standart_yemek_id=yemek["id"],
        porsiyon={"metin": yemek["porsiyon_tanimi"] if adet == 1 else f"{adet:g} × {yemek['porsiyon_tanimi']}", "gram": gram, "varsayilan": varsayilan},
        kalori=ol(h["kalori"]), sodyum_mg=ol(h["sodyum_mg"]), potasyum_mg=ol(h["potasyum_mg"]), fosfor_mg=ol(h["fosfor_mg"]),
        yaklasik=h["yaklasik"], alt_sinir=h["alt_sinir"], kaynak="standart_yemek (diyetisyen onaylı) · USDA hesap",
        onaylayan=yemek.get("onaylayan"), onay_tarihi=yemek.get("onay_tarihi"), uyari=" ".join(uyarilar) or None,
    )


def _standart_sonuc(conn: sqlite3.Connection, yemek: dict[str, Any], ozet: dict[str, Any], miktar, birim, snapshot: Any) -> dict[str, Any]:
    """Taslak: SAYI DÖNMEZ, yalnız bilgi. Onaylı: profil kısıt süzgecinden geçerse değerler; geçmezse GÖSTERİLMEZ."""
    bos = {"sorgu_ozeti": ozet, "sonuclar": [], "eslenemeyen": None, "taslak": None, "engellenen": None}
    if yemek["durum"] == "taslak":
        return {**bos, "taslak": {"ad": yemek["ad"], "mesaj": ARAMA_TASLAK_MESAJI}}
    if yemek["durum"] != "onayli":
        return {**bos, "eslenemeyen": {"ad": yemek["ad"], "neden": "Diyetisyen tarafından reddedildi; değer yok."}}
    if snapshot is None:  # fail-closed: kısıt denetimi yapılamıyorsa onaylı yemek de gösterilmez
        return {**bos, "engellenen": {"ad": yemek["ad"], "neden": ARAMA_PROFIL_GEREKLI}}
    riskler, kisit_uyarilari = malzeme_kisit_degerlendirmesi(snapshot, [m["ham_ad"] for m in yemek["malzemeler"]])
    if riskler:
        return {**bos, "engellenen": {"ad": yemek["ad"], "neden": ARAMA_KISIT_MESAJI}}
    adet, varsayilan = _standart_adet(yemek, miktar, birim)
    kayit = _standart_kaydi(conn, yemek, adet, varsayilan, ozet["ad"])
    if kisit_uyarilari:  # engel değil ama dikkat gerektiren kural çıktıları (ör. ilaç-besin) görünür
        kayit["uyari"] = ((kayit["uyari"] + " ") if kayit["uyari"] else "") + " ".join(kisit_uyarilari)
    return {**bos, "sonuclar": [kayit]}


def ara(conn: sqlite3.Connection, sorgu: str, limit: int = VARSAYILAN_SONUC, snapshot: Any = None) -> dict[str, Any]:
    """Sorgudan sonuç listesi. Sorgu metni hiçbir yere yazılmaz."""
    ad, miktar, birim = sorguyu_ayristir(sorgu)
    ad_norm = _norm(ad)
    sonuclar: list[dict[str, Any]] = []
    eslenemeyen = _eslenemeyen(ad_norm)

    for y in _yemek_adaylari(ad_norm):
        gram, metin, varsayilan = _gram_ve_metin(
            y["id"], miktar, birim, varsayilan=(y["varsayilan_porsiyon"]["metin"], y["varsayilan_porsiyon"]["gram"]),
            birimler=y.get("birimler") or {},
        )
        kayit = _besin_kaydi(conn, f"y:{y['id']}:{gram:g}:{'v' if varsayilan else 'n'}", "yemek", y["ad"], y["food_id"], gram, metin, varsayilan, sorgu_adi=ad)
        if kayit:
            kayit["uyari"] = y.get("not")
            sonuclar.append(kayit)
    standart = _standart.bul(ad) if not sonuclar else None
    taslak = engellenen = None
    if standart is not None:  # standart yemekse ham malzeme kaydına ("kuru fasulye" = ÇİĞ fasulye) DÜŞÜLMEZ
        ss = _standart_sonuc(conn, standart, {"ad": ad, "miktar": miktar, "birim": birim}, miktar, birim, snapshot)
        sonuclar.extend(ss["sonuclar"])
        taslak, engellenen = ss["taslak"], ss["engellenen"]
        eslenemeyen = ss["eslenemeyen"]  # standart yemekte eski "eşlenemedi" kaydı geçersiz: karar standart yemek durumundadır
    elif not sonuclar and eslenemeyen is None:
        malzeme = _malzeme_kaydi(conn, ad, miktar, birim)
        if malzeme:
            sonuclar.append(malzeme)
    sonuclar.extend(_tarif_kayitlari(conn, ad_norm, max(0, limit - len(sonuclar)), snapshot))  # doğrulanmış tarifler taslaktan bağımsız
    return {
        "sorgu_ozeti": {"ad": ad, "miktar": miktar, "birim": birim},
        "sonuclar": sonuclar[:limit],
        "eslenemeyen": ({"ad": eslenemeyen["ad"], "neden": eslenemeyen["neden"]} if eslenemeyen else None),
        "taslak": taslak, "engellenen": engellenen,
    }


def ref_coz(conn: sqlite3.Connection, ref: str, snapshot: Any = None) -> dict[str, Any] | None:
    """Seçilen sonucu `ref`'ten SUNUCUDA yeniden hesaplar (istemci değerine güvenilmez); yaklaşık/varsayılan bayrakları ve aranan ad
    ref'teki verilerden yeniden türetilir. Geçersiz/eksik/bozuk ref -> None."""
    if not isinstance(ref, str) or len(ref) > 220:
        return None
    tur, _, geri = ref.partition(":")
    try:
        if tur == "t":
            return next((k for k in _tarif_kayitlari(conn, "", 10_000, snapshot) if k["ref"] == ref), None)
        if tur == "s":  # standart yemek: YALNIZ onaylı + profil kısıt süzgecinden geçen
            kimlik, _, adet_metni = geri.partition(":")
            yemek = next((y for y in _standart.yemekler() if y["id"] == kimlik and y["durum"] == "onayli"), None)
            adet = float(adet_metni)
            if yemek is None or snapshot is None or not 0 < adet <= MAX_ADET:
                return None
            riskler, kisit_uyarilari = malzeme_kisit_degerlendirmesi(snapshot, [m["ham_ad"] for m in yemek["malzemeler"]])
            if riskler:
                return None
            kayit = _standart_kaydi(conn, yemek, adet, False, None)
            if kisit_uyarilari:
                kayit["uyari"] = ((kayit["uyari"] + " ") if kayit["uyari"] else "") + " ".join(kisit_uyarilari)
            return kayit
        kimlik, gram_metni, *kalan = geri.split(":", 3 if tur == "m" else 2)
        gram = float(gram_metni)
        if not 0 < gram <= MAX_GRAM:
            return None
        varsayilan = (kalan[0] if kalan else "n") == "v"
        metin = "100 g" if varsayilan and tur == "m" else f"{gram:g} g"
        if tur == "y":
            y = next((e for e in _esleme()["yemekler"] if e["id"] == kimlik), None)
            if y is None:
                return None
            return _besin_kaydi(conn, ref, "yemek", y["ad"], y["food_id"], gram, metin, varsayilan, uyari=y.get("not"))
        if tur == "m":
            giris = get_measurement_converter().ingredient_map.get(kimlik)
            if not giris or giris.get("status") != "mapped" or not giris.get("food_id"):
                return None
            if len(kalan) < 2 or not kalan[1]:  # sorgu adı olmadan eşleşme doğrulanamaz: bozuk/kurcalanmış ref reddedilir
                return None
            sorgu_adi = kalan[1]
            cozulen, es = _anahtar_coz(sorgu_adi)
            if cozulen != kimlik:  # ref, bu sorgu adının çözümüyle uyuşmuyor (kurcalanmış)
                return None
            kayit = _besin_kaydi(conn, ref, "malzeme", kimlik, giris["food_id"], gram, metin, varsayilan, sorgu_adi=sorgu_adi)
            if kayit and es:
                kayit.update(cozulen_ad=kimlik, uyari=f"'{sorgu_adi}' → '{kimlik}' (tanımlı eş anlamlı: {es['gerekce']}).")
            if kayit:
                _sodyumu_bilinmez_yap(kayit, kimlik)
            if kayit and varsayilan:
                kayit["uyari"] = ((kayit["uyari"] + " ") if kayit["uyari"] else "") + "Porsiyon çevrilemedi; 100 g gösteriliyor."
            return kayit
    except (ValueError, TypeError, KeyError, IndexError):
        return None
    return None
