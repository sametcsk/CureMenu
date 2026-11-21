"""Tek Türkçe besin eşleştirici (Görev 26-5).

Beş yol (ilaç kuralı, kural motoru/katalog, kaçınma süzgeci, bütçe/plan süzgeci, tarif denetimi)
eskiden beş ayrı çekim desenine dayanıyordu; biri ek tanımadığında klinik bir sızıntı oluyordu.
Artık Türkçe çekimli eşleştirme regex'i YALNIZ bu modülde derlenir (koruma testi:
`tests/test_turkce_eslestirici.py::test_eslestirme_regex_yalniz_bu_modulde`).

Model: kök + en çok 3 ek. Metin `normalize` ile ASCII'ye iner (ı->i, ü->u, ö->o, ğ->g), bu yüzden
ek kümesi ünlü uyumu varyantlarını birlikte taşır. Kurallar:
- Çok sözcüklü terimde her sözcük çekimlenebilir ("tuz ikamesini", "greyfurt suyunu").
- k/t/p yumuşaması son sözcükte ve yalnız ≥4 harfli, ≥2 ünlülü kökte ("ekmek"->"ekmegi"; "sut"->"sudan",
  "malt"->"malda" üretilmez).
- -siz/-suz (yokluk) zincirde YOK: "sütsüz", "glutensiz" kuralı tetiklemez. Etiket muafiyeti (laktozsuz süt +
  süt alerjisi hâlâ Kaçın) çağıranın işidir (değişmez 2); bu modül yalnız sözcük sınırını belirler.
- Ek olmayan kalıntı ("birazdan" = biraz+dan, "salamura", "sütun") eşleşmez.
"""

import re
import unicodedata
from functools import lru_cache


def normalize(value: object) -> str:
    metin = str(value or "").casefold()
    for ham, isaret in _UYUM_ISARETI:
        metin = metin.replace(ham, isaret)
    folded = unicodedata.normalize("NFKD", metin)
    without_marks = "".join(char for char in folded if not unicodedata.combining(char))
    return without_marks.translate(str.maketrans({"ı": "i"})).strip()


MAKS_EK = 3

_EKLER = (
    "ler", "lar", "leri", "lari", "li", "lu", "lik", "luk", "ci", "cu", "ki",  # -siz/-suz YOK
    "si", "su", "i", "u", "e", "a", "ye", "ya", "yi", "yu", "ni", "nu", "ne", "na",
    "de", "da", "te", "ta", "den", "dan", "ten", "tan", "nde", "nda", "nden", "ndan",
    "s",  # İngilizce çoğul (USDA adları): "eggs", "pine nuts"
    "in", "un", "nin", "nun", "le", "la", "yle", "yla", "ile", "im", "um", "imiz", "umuz", "iniz", "unuz", "miz", "niz",
)
_EK_ZINCIRI = "(?:" + "|".join(sorted(_EKLER, key=len, reverse=True)) + "){0,%d}" % MAKS_EK
# Görev 84 A1-4: `_EKLER` aynen kalır (alerjen/kural eşleşmesi yapım eklerini bilerek de yakalar: "sütlü" → süt kuralı).
# Kimlik ("aynı besin") sorusu ise yalnız ÇEKİM eki farkını sayar; yapım eki başka kavramdır (sütlü ≠ süt).
_YAPIM_EKLERI = ("li", "lu", "lik", "luk", "ci", "cu", "ki")
_CEKIM_EKLERI = tuple(e for e in _EKLER if e not in _YAPIM_EKLERI)
_CEKIM_ZINCIRI = "(?:" + "|".join(sorted(_CEKIM_EKLERI, key=len, reverse=True)) + "){0,%d}" % MAKS_EK
_YUMUSAMA = {"k": "g", "t": "d", "p": "b"}
_YUMUSAMA_MIN_HARF = 4
SAG_ACIK_MIN_HARF = 4
# <4 harfli köklerle ("süt", "un", "lor", "egg") bitişen yemek-adı sonekleri (normalize, kök biçimi): "süttozu", "unhelvası".
YEMEK_SONEKLERI = (
    "sos", "toz", "tatli", "yag", "ezme", "krema", "corba", "salata", "pure", "suyu", "kaymag", "kurabiye", "boreg",
    "unu", "pilav", "kofte", "kebab", "maya", "surup", "surub", "helva", "recel", "tursu", "dolma", "kizartma",
)
_YEMEK_SONEKI_DESENI = "(?:" + "|".join(YEMEK_SONEKLERI) + ")"
_UNLU = re.compile(r"[aeiou]")

# Ünlü uyumu istisnası: "sütun" (column) ASCII'ye inince "sutun" = süt+ün olurdu. Süt kökü ü'den sonra arka ünlü "u"
# alamaz ("sütü/sütün/sütünü" olur, "sütun/sütunu" olmaz); bu yüzden ü+u dizilimi işaretlenir ve kökle eşleşmez.
# ASCII yazılmış "sutun" belirsizdir; fail-closed süt sayılır.
_UYUM_ISARETI = (("sütu", "sutxu"),)


# Sağ-açık eşleşmede kökün başka sözcüğün başı olduğu bilinen yanlış pozitifler: (terim öneki, o terimde reddedilecek
# devam deseni). Her kayıt tests/test_turkce_eslestirici.py'de kilitli.
_SAG_ACIK_ISTISNA: tuple[tuple[str, str], ...] = (
    ("bira", r"bira[kz]|birader"),  # bırak-, birazdan, birader
    ("dolma", r"dolmam"),       # dolmamış
    ("manti", r"mantik|mantig"),  # mantık, mantığı (logic) — mantı/mantısı eşleşir
    ("malt", r"maltodek"),     # maltodekstrin (çölyakta serbest)
    ("salam", r"salamura"),
    ("sirke", r"sirket"),       # şirket
    ("soya", r"soyad(?!an?(?![a-z0-9]))"),  # soyadı; "soyada/soyadan" (soya+da/dan) geçerli çekim
    ("arpa", r"arpacik"),       # arpacık (arpa değil)
    ("acma", r"acma(?:k|z|d|m|y(?:in|iniz|ip|acak|arak|im))"),  # açmak, açmaz, açmadan, açmamalı, açmayın (açma/açması/açmayı eşleşir)
    ("pisi", r"pisir"),         # pişirin, pişirme, pişirip (pişi/pişisi eşleşir)
    ("doner", r"doner(?:ken|di|ek|se)"),  # dönerken, dönerdi, dönerek, dönerse (döner/dönerci/dönerler/dönerimiz eşleşir)
    ("raki", r"rakip"),         # rakip
    ("salmon", r"salmonell"),   # salmonella
    ("bakla", r"baklav"),       # baklava ("acı bakla"/lupin değil)
    ("badem", r"bademcik"),     # bademcik
    ("demir", r"demirhindi"),   # demirhindi (tamarind)
    ("hindi", r"hindistan"),    # hindistan cevizi (hindi kanatlısı değil)
    ("barbun", r"barbunya"),    # barbunya (fasulye; barbun balığı değil)
    ("kahve", r"kahvere"),      # kahverengi
    ("elma", r"elmas(?:lar)?(?![a-z0-9])"),  # elmas/elmaslar (elması/elmasını = elma+iyelik eşleşir)
    ("malt", r"maltoz"),        # maltoz (malt şekeri; çölyakta ayrı karar)
)


# Tür belirtmeyen yalın terim ("fıstık (yalın)", registry `tur_belirsiz_aliases`), tür adı taşıyan çeşidin içinde eşleşmez:
# yalın "fıstık" yer fıstığı alerjisinde Kaçın (tür belirsiz), ama "antep fıstığı"/"çam fıstığı" yer fıstığı için serbest
# (çapraz reaktivite varsayılmaz). Muafiyet YALNIZ bu etiketli terimde: çam/Antep fıstığı alerjisinin kendi düz "fıstık"
# alias'ı Antep'i eskisi gibi yakalar (gevşeme yok).
YALIN_ETIKETI = " (yalin)"
_NITELENMIS_CESIT = {"fistik": ("antep", "cam")}


@lru_cache(maxsize=1)
def _bilesik_tablosu() -> dict[str, tuple[str, ...]]:
    """Kök -> bileşik alias'lar (food_constraints.json `bilesik_aliaslar`), normalize edilmiş."""
    from src.rules.registry import load_food_constraint_registry

    tablo = load_food_constraint_registry().get("bilesik_aliaslar") or {}
    return {normalize(kok): tuple(normalize(b) for b in bilesikler) for kok, bilesikler in tablo.items()}


@lru_cache(maxsize=4096)
def govde_deseni(needle: str, sag_acik: bool = True) -> str:
    """Normalize edilmiş terim için sınırsız (lookbehind/lookahead'siz) çekim deseni dizesi.

    `sag_acik` (varsayılan, TÜM seviyeler: Kaçın, Dikkat, teyit, intolerans, ilaç): son sözcüğün kökü ≥4 harfliyse
    kökten sonra her şey kabul edilir ("süttozu", "fıstıkezmesi", "soyasosu"); -siz/-suz yine yokluktur. Yanlış negatif
    kabul edilemez; bilinen yanlış pozitifler TEK ortak `_SAG_ACIK_ISTISNA` listesinde açıkça sayılır. <4 harfli köklerde
    ("süt", "un", "egg", "lor") sağ-açık eşleşme ilgisiz sözcük üretir ("unsweetened", "eggplant"): orada yalnız
    `YEMEK_SONEKLERI` ile birleşen bitişik yazım ("süttozu") ve bileşik alias tablosu kabul edilir. Kayıt/ayrıştırma
    yolları (besin adı çıkarıcı, profil çözümü) sınırlı zincir için `sag_acik=False` verir."""
    yalin = needle.endswith(YALIN_ETIKETI)
    if yalin:
        needle = needle[: -len(YALIN_ETIKETI)]
    kelimeler = needle.split()
    if not kelimeler:
        return ""
    # Önceki sözcükler çekimlenebilir ("tuz ikamesini") ya da bitişik yazılabilir ("soyasosu" = "soya sosu").
    on = "".join(re.escape(k) + rf"(?:{_EK_ZINCIRI}\s+|\s*)" for k in kelimeler[:-1])
    son = kelimeler[-1]
    acik = sag_acik and len(son) >= SAG_ACIK_MIN_HARF
    if acik:
        sonek = r"(?!s[iu]z)[a-z0-9]*"
    elif sag_acik:
        # <4 harfli kök: yalnız yemek-adı soneki ile bitişen yazım ("süttozu"); zincir da geçerli kalır.
        sonek = f"(?:{_EK_ZINCIRI}|{_YEMEK_SONEKI_DESENI}[a-z0-9]*)"
    else:
        sonek = _EK_ZINCIRI
    istisna_sag = ""
    if acik:
        yasak = [k for kok, k in _SAG_ACIK_ISTISNA if son == kok]
        istisna_sag = "".join(rf"(?!{k})" for k in yasak)
    govde = on + istisna_sag + re.escape(son) + sonek
    yumusak = _YUMUSAMA.get(son[-1])
    if yumusak and len(son) >= _YUMUSAMA_MIN_HARF and len(_UNLU.findall(son)) >= 2:
        # Tür adı taşıyan çeşit yalnız yumuşamış tam biçimde ("antep fıstığı") muaf; "antep fıstıklı/fıstık ezme" yakalanır.
        ezme = "(?=" + re.escape(son[:-1] + yumusak) + _EK_ZINCIRI + r"\s+ezme)"
        istisna = "".join(rf"(?:(?<!{re.escape(t)}\s)|{ezme})" for t in _NITELENMIS_CESIT.get(needle, ())) if yalin else ""
        govde += "|" + istisna + on + re.escape(son[:-1] + yumusak) + r"(?=[aeiuo])" + sonek
    if len(son) >= 6 and son.endswith(("esi", "asi")):
        # İyelik ekli bileşik ad ikinci/birinci kişi ekiyle de gelir: "tuz ikamesi" -> "ikameni/ikamen/ikamemi".
        # Sağ-açık DEĞİL (sınırlı ek zinciri): "ikame" + herhangi bir şey ilgisiz sözcük üretirdi.
        govde += "|" + on + re.escape(son[:-2]) + "[mn]" + _EK_ZINCIRI
    if needle.endswith("yagi"):
        # Bileşik adın iyelik eki ek alınca düşer: "tereyagi" -> "tereyagli", "susam yagi" -> "susam yagli".
        govde += "|" + on + re.escape(son[:-1]) + sonek
    # Bileşik alias'lar SEVİYEDEN BAĞIMSIZ: kök terim her yolda (Kaçın, Dikkat, teyit, intolerans, ilaç) bileşiklerini de
    # yakalar; sağ-açık davranış Dikkat'e taşınmaz, yalnız bu açık liste.
    for bilesik in _bilesik_tablosu().get(needle, ()):
        govde += "|" + govde_deseni(bilesik, sag_acik)[3:-1]
    return f"(?:{govde})"


@lru_cache(maxsize=4096)
def terim_deseni(needle: str, sag_acik: bool = True) -> re.Pattern[str]:
    """Sözcük sınırlı, derlenmiş desen; `needle` `normalize` çıktısı olmalı."""
    return re.compile(rf"(?<![a-z0-9]){govde_deseni(needle, sag_acik)}(?![a-z0-9])")


def eslesmeler(metin: object, terim: object, sag_acik: bool = True):
    """`terim`in `metin`deki tüm çekimli eşleşmeleri (re.Match; konumlar normalize metne göredir)."""
    needle = normalize(terim)
    return list(terim_deseni(needle, sag_acik).finditer(normalize(metin))) if needle else []


def eslesir(metin: object, terim: object, sag_acik: bool = True) -> bool:
    needle = normalize(terim)
    return bool(needle) and terim_deseni(needle, sag_acik).search(normalize(metin)) is not None


@lru_cache(maxsize=4096)
def _cekim_deseni(kok: str) -> re.Pattern[str]:
    kelimeler = kok.split()
    on = "".join(re.escape(k) + rf"(?:{_CEKIM_ZINCIRI}\s+|\s*)" for k in kelimeler[:-1])
    son = kelimeler[-1]
    govde = on + re.escape(son) + _CEKIM_ZINCIRI
    yumusak = _YUMUSAMA.get(son[-1])
    if yumusak and len(son) >= _YUMUSAMA_MIN_HARF and len(_UNLU.findall(son)) >= 2:
        govde += "|" + on + re.escape(son[:-1] + yumusak) + r"(?=[aeiuo])" + _CEKIM_ZINCIRI
    return re.compile(f"(?:{govde})")


def cekim_farki_mi(a: object, b: object) -> bool:
    """Görev 84 A1-4: iki ad aynı sözcüğün çekimleri mi? Biri ötekinin TAMAMININ yalnız ÇEKİM ekli (iyelik, hâl, çoğul,
    ünsüz yumuşaması) biçimiyse True ("ekmek"/"ekmeği", "kuzu ciğer"/"kuzu ciğeri"). Yapım eki ("sütlü", "etli", "tuzlu") ya da
    bileşik ("sütlaç") varsa False: bunlar başka kavramdır. `_bilesik_tablosu` ve sağ-açık eşleşme BURADA kullanılmaz."""
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return False
    return any(_cekim_deseni(kok).fullmatch(metin) is not None for metin, kok in ((na, nb), (nb, na)))
