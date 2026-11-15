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


def oneriler(ad: str) -> list[str]:
    """Tanınmayan yazım için yakın etken madde ADAYLARI (kendiliğinden eşlenmez). Zaten tanınan/kimliği belli ad → boş."""
    anahtar = normalize_text(ad)
    if not anahtar or canonical_medication_name(ad) is not None or anahtar in _katalog():
        return []
    yakin = difflib.get_close_matches(anahtar, _tek_etkenli_adlar(), n=ONERI_SAYISI, cutoff=ONERI_ESIGI)
    return [_katalog()[k][1] for k in yakin]
