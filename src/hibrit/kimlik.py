"""İlaç kimlik kataloğu (Görev 74 Aşama 1 adım 3): RxNorm etken madde (IN) ve çok etkenli (MIN) kimlikleri.

Katalog yalnız KİMLİK taşır; etkileşim kuralı üretmez. Üç durum:
- kurallı: `canonical_medication_name` tanır (bugünkü 16 ilaç) → bugünkü yol, bu modül karışmaz;
- kimliği belli kuralsız (`kimligi_belli`): katalogda birebir var, kurallı bir ilacın adını/takma adını İÇERMİYOR;
- tanınmayan: diğer her şey (fail-closed; bugünkü `medication:unknown`).

Tuzak kilidi (`medication_rules.py`): kuralsız kimlik kural kataloğuna EKLENMEZ. Kurallı bir ilacın tuzu/türevi/kombinasyonu
("lithium carbonate", "ramiprilat", "amlodipine / valsartan") kuralsız sayılmaz: kural atlanmasın diye tanınmayan kalır.
Yakın yazım yalnız ÖNERİdir; kayıt kullanıcı teyidiyle değişir (`/api/profile/ilac-teyit`).
"""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from pathlib import Path

from src.medical_knowledge.normalizer import LOCAL_MEDICATION_ALIASES, canonical_medication_name, normalize_text

KATALOG_YOLU = Path(__file__).resolve().parents[1] / "rules" / "ilac_kimlikleri.json"
ONERI_ESIGI = 0.8
ONERI_SAYISI = 3


@lru_cache(maxsize=1)
def _katalog() -> dict[str, tuple[str, str, str]]:
    """normalize edilmiş ad → (rxcui, ad, tur)."""
    veri = json.loads(KATALOG_YOLU.read_text(encoding="utf-8"))
    return {normalize_text(ad): (rxcui, ad, tur) for rxcui, ad, tur in veri["kimlikler"]}


@lru_cache(maxsize=1)
def _tek_etkenli_adlar() -> tuple[str, ...]:
    return tuple(k for k, (_, _, tur) in _katalog().items() if tur == "IN")


@lru_cache(maxsize=1)
def _kurali_olan_desen() -> re.Pattern[str]:
    """Kurallı ilaçların bütün ad/takma adları (tek kaynak: `LOCAL_MEDICATION_ALIASES`); sağ-açık: "ramiprilat" yakalanır."""
    adlar = sorted((re.escape(a) for a in LOCAL_MEDICATION_ALIASES if a), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(adlar) + ")")


def kimligi_belli(ad: str) -> bool:
    """Kimliği belli kuralsız ilaç mı? Kurallı ilaç ya da içinde kurallı ilaç geçen kayıt DEĞİL (fail-closed)."""
    anahtar = normalize_text(ad)
    if not anahtar or canonical_medication_name(ad) is not None or anahtar not in _katalog():
        return False
    return _kurali_olan_desen().search(anahtar) is None


_TR_ASCII = str.maketrans("ıöüşçğâîû", "iouscgaiu")


def harf_anahtari(ad: str) -> str:
    """Yapısal harf çevirisi anahtarı (kelime/ilaç listesi yok): Türkçe INN yazımı ile katalog yazımı aynı anahtara düşer
    (w→v, th→t, ph→f, x→ks, y→i, ce/ci/cy→s, c→k, çift harf, sondaki ünsüz sonrası e). Görev 74 A1 madde 1."""
    s = re.sub(r"[^a-z]", "", ad.lower().translate(_TR_ASCII))
    s = re.sub(r"c(?=[eiy])", "s", s)
    for a, b in (("ph", "f"), ("th", "t"), ("ch", "k"), ("x", "ks"), ("w", "v"), ("q", "k"), ("c", "k"), ("y", "i")):
        s = s.replace(a, b)
    return re.sub(r"(?<=[^aeiou])e$", "", re.sub(r"(.)\1+", r"\1", s))


@lru_cache(maxsize=1)
def _harf_dizini() -> dict[str, tuple[str, ...]]:
    """Anahtar → katalog adları (yalnız tek etkenli, harf-dışı karakter içermeyen adlar)."""
    dizin: dict[str, set[str]] = {}
    for k in _tek_etkenli_adlar():
        if k.replace(" ", "").isalpha() and len(k) >= 5:
            dizin.setdefault(harf_anahtari(k), set()).add(_katalog()[k][1])
    return {a: tuple(sorted(v)) for a, v in dizin.items()}


def oneriler(ad: str) -> list[str]:
    """Tanınmayan yazım için etken madde ADAYLARI (kendiliğinden eşlenmez; kullanıcı teyidi şart). Zaten tanınan/kimliği belli
    ad → boş. Önce yapısal harf çevirisiyle TEK ve kesin eşleşme ("Amlodipin" → amlodipine); sonra yakın yazım."""
    anahtar = normalize_text(ad)
    if not anahtar or canonical_medication_name(ad) is not None or anahtar in _katalog():
        return []
    sonuc: list[str] = []
    kesin = _harf_dizini().get(harf_anahtari(ad), ())
    if len(kesin) == 1 and _kurali_olan_desen().search(normalize_text(kesin[0])) is None:
        return [kesin[0]]  # tek ve kesin; kurallı ilacın tuzu/türevi önerilmez (tuzak kilidi)
    yakin = difflib.get_close_matches(anahtar, _tek_etkenli_adlar(), n=ONERI_SAYISI, cutoff=ONERI_ESIGI)
    sonuc += [o for o in (_katalog()[k][1] for k in yakin) if o not in sonuc]
    return sonuc[:ONERI_SAYISI]
