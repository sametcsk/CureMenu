"""DONDURULMUŞ referans (Görev 26-5c): Görev 26-5 öncesi (d93fd0c) M2 eşleştiricisi, değiştirilmeden.

Bu dosya ELLE DEĞİŞTİRİLMEZ; amaç "eskiden yakalanan her (metin, kural) çifti yenisinde de yakalanır" testinin referansı
olmasıdır (tests/test_eslestirici_gevseme_yok.py). Eski sağ-açık sonek: terim sözcük başında, devamı serbest, -siz/-suz hariç.
"""
import re
from functools import lru_cache

# "İ".lower() is "i" followed by a combining dot, which then fails to equal a
# catalog term spelled "inek sütü". Fold the two Turkish I letters by hand first.
_TR_LOWER_MAP = str.maketrans({"İ": "i", "I": "ı"})

# Turkish "-siz/-sız/-suz/-süz" means "without": "glutensiz" is a gluten-free
# food, the exact opposite of a gluten hit.
_PRIVATIVE_SUFFIX = r"s[ıiuü]z"


def tr_lower(text: object) -> str:
    return str(text or "").translate(_TR_LOWER_MAP).lower()


_YUMUSAMA_TR = {"k": "ğ", "p": "b", "t": "d", "ç": "c"}
_UNLU_TR = re.compile(r"[aeıioöuü]")


@lru_cache(maxsize=1024)
def _avoid_pattern(term: str) -> re.Pattern[str]:
    # The term has to start a word, so "buğday" does not fire on "karabuğday"
    # (buckwheat — a different food) and "un" does not fire on "koyun". The
    # lookbehind rejects only a preceding *letter*: a digit or punctuation still
    # opens a word ("3yumurta" stays a hit). Suffixes remain open because
    # Turkish is agglutinative — "sütlü", "yumurtalı" and "buğdaylı" all carry
    # the ingredient. Consonant softening ("ekmek" -> "ekmeği") follows the catalog
    # rule: only when the last word has two+ vowels, so "süt" never becomes "suda".
    kok = re.escape(term)
    son_kelime = term.rsplit(" ", 1)[-1]
    if son_kelime[-1:] in _YUMUSAMA_TR and len(_UNLU_TR.findall(son_kelime)) >= 2:
        kok = rf"(?:{kok}|{re.escape(term[:-1] + _YUMUSAMA_TR[son_kelime[-1]])}(?=[aeıioöuü]))"
    return re.compile(rf"(?<![^\W\d_]){kok}(?!{_PRIVATIVE_SUFFIX})")


def avoided_ingredients_in_text(text: object, avoid_terms, etiket_onekleri=None) -> tuple[str, ...]:
    """Which hard-avoid ingredients a piece of text actually names.

    Deliberately narrower than a raw `avoid in text` scan, which reads
    "Glutensiz yulaf" as containing gluten and "Karabuğday" as containing
    buğday — dropping safe food for *naming what it excludes*, the same
    inversion invariants #1/#2 forbid. It never matches less than the catalog
    term itself: only a leading letter or a privative suffix suppresses a hit.

    `etiket_onekleri(terim)` (ör. `ResolvedFoodConstraints.etiket_onekleri`) verilirse, terimden hemen
    önceki kelime profilin eşleştiği grubun ürün etiketiyse ("glutensiz yulaf") eşleşme sayılmaz.
    """
    haystack = tr_lower(text)
    if not haystack:
        return ()
    hits: list[str] = []
    for term in avoid_terms or ():
        needle = tr_lower(term).strip()
        if not needle:
            continue
        onekler = {tr_lower(o) for o in (etiket_onekleri(term) if etiket_onekleri else ())}
        for eslesme in _avoid_pattern(needle).finditer(haystack):
            onceki = haystack[:eslesme.start()].split()
            if not (onceki and onceki[-1] in onekler):
                hits.append(needle)
                break
    return tuple(dict.fromkeys(hits))


