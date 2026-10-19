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
    "in", "un", "nin", "nun", "le", "la", "yle", "yla", "ile", "im", "um", "imiz", "umuz", "iniz", "unuz", "miz", "niz",
)
_EK_ZINCIRI = "(?:" + "|".join(sorted(_EKLER, key=len, reverse=True)) + "){0,%d}" % MAKS_EK
_YUMUSAMA = {"k": "g", "t": "d", "p": "b"}
_YUMUSAMA_MIN_HARF = 4
_UNLU = re.compile(r"[aeiou]")

# Ünlü uyumu istisnası: "sütun" (column) ASCII'ye inince "sutun" = süt+ün olurdu. Süt kökü ü'den sonra arka ünlü "u"
# alamaz ("sütü/sütün/sütünü" olur, "sütun/sütunu" olmaz); bu yüzden ü+u dizilimi işaretlenir ve kökle eşleşmez.
# ASCII yazılmış "sutun" belirsizdir; fail-closed süt sayılır.
_UYUM_ISARETI = (("sütu", "sutxu"),)


# Tür belirtmeyen yalın terim, tür adı taşıyan çeşidin içinde eşleşmez: yalın "fıstık" yer fıstığı alerjisinde Kaçın
# (tür belirsiz), ama "antep fıstığı"/"çam fıstığı" kendi alias'larıyla karar verir (çapraz reaktivite varsayılmaz).
_NITELENMIS_CESIT = {"fistik": ("antep", "cam")}


@lru_cache(maxsize=4096)
def govde_deseni(needle: str) -> str:
    """Normalize edilmiş terim için sınırsız (lookbehind/lookahead'siz) çekim deseni dizesi."""
    kelimeler = needle.split()
    if not kelimeler:
        return ""
    on = "".join(re.escape(k) + _EK_ZINCIRI + r"\s+" for k in kelimeler[:-1])
    son = kelimeler[-1]
    govde = on + re.escape(son) + _EK_ZINCIRI
    yumusak = _YUMUSAMA.get(son[-1])
    if yumusak and len(son) >= _YUMUSAMA_MIN_HARF and len(_UNLU.findall(son)) >= 2:
        # Tür adı taşıyan çeşit yalnız yumuşamış tam biçimde ("antep fıstığı") muaf; "antep fıstıklı/fıstık ezme" yakalanır.
        ezme = "(?=" + re.escape(son[:-1] + yumusak) + _EK_ZINCIRI + r"\s+ezme)"
        istisna = "".join(rf"(?:(?<!{re.escape(t)}\s)|{ezme})" for t in _NITELENMIS_CESIT.get(needle, ()))
        govde += "|" + istisna + on + re.escape(son[:-1] + yumusak) + r"(?=[aeiuo])" + _EK_ZINCIRI
    if needle.endswith("yagi"):
        # Bileşik adın iyelik eki ek alınca düşer: "tereyagi" -> "tereyagli", "susam yagi" -> "susam yagli".
        govde += "|" + on + re.escape(son[:-1]) + _EK_ZINCIRI
    return f"(?:{govde})"


@lru_cache(maxsize=4096)
def terim_deseni(needle: str) -> re.Pattern[str]:
    """Sözcük sınırlı, derlenmiş desen; `needle` `normalize` çıktısı olmalı."""
    return re.compile(rf"(?<![a-z0-9]){govde_deseni(needle)}(?![a-z0-9])")


def eslesmeler(metin: object, terim: object):
    """`terim`in `metin`deki tüm çekimli eşleşmeleri (re.Match; konumlar normalize metne göredir)."""
    needle = normalize(terim)
    return list(terim_deseni(needle).finditer(normalize(metin))) if needle else []


def eslesir(metin: object, terim: object) -> bool:
    needle = normalize(terim)
    return bool(needle) and terim_deseni(needle).search(normalize(metin)) is not None
