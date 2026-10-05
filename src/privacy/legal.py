"""Sürümlü hukuki metinler (KVKK, Görev 21c).

Metinler `docs/legal/<ad>-v<N>.md` dosyalarıdır; bir sürüm yayımlandıktan sonra DEĞİŞTİRİLMEZ
(`tests/test_legal_texts.py` v1 özetlerini sabitler). Metin değişecekse yeni dosya (`-v2`) eklenir;
en yüksek sürüm "güncel" sayılır ve eski sürümle verilmiş rıza geçersizleşir (`src/privacy/consent.py`).
`{{ALAN}}` yer tutucuları `settings`ten doldurulur; değerler HTML'e girmeden önce de istemcide
DOMPurify'dan geçer.
"""

import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from src.config import settings

LEGAL_DIR = Path(__file__).resolve().parents[2] / "docs" / "legal"

# rıza türü / sayfa adı -> dosya öneki
RIZA_TURU_ONEKI = {
    "aydinlatma_okundu": "aydinlatma",
    "kullanim_kosullari": "kullanim-kosullari",
    "saglik": "riza-saglik",
    "yurtdisi": "riza-yurtdisi",
    "aile_beyan": "aile-beyan",
}
SAYFA_ONEKI = {
    "aydinlatma": "aydinlatma",
    "gizlilik": "gizlilik",
    "kullanim-kosullari": "kullanim-kosullari",
    "riza-saglik": "riza-saglik",
    "riza-yurtdisi": "riza-yurtdisi",
    "aile-beyan": "aile-beyan",
}

_SURUM_DOSYASI = re.compile(r"^(?P<onek>[a-z-]+)-v(?P<no>\d+)\.md$")
_YER_TUTUCU = re.compile(r"\{\{([A-Z_]+)\}\}")
_ONYAZI = re.compile(r"\A---\n(?P<govde>.*?)\n---\n", re.DOTALL)


class HukukiMetin(dict):
    """{surum, baslik, yururluk, durum, metin}"""


def _onyazi_ayir(ham: str) -> tuple[dict[str, str], str]:
    eslesme = _ONYAZI.match(ham.replace("\r\n", "\n"))
    if not eslesme:
        raise ValueError("Hukuki metin dosyasında önyazı (---) yok")
    alanlar = {}
    for satir in eslesme.group("govde").splitlines():
        anahtar, _, deger = satir.partition(":")
        alanlar[anahtar.strip()] = deger.strip()
    return alanlar, ham.replace("\r\n", "\n")[eslesme.end():].lstrip("\n")


def _yer_tutucu_degeri(ad: str) -> str:
    if ad not in _IZINLI_ALANLAR:
        raise ValueError(f"Bilinmeyen hukuki yer tutucu: {ad}")
    return str(getattr(settings, ad))


_IZINLI_ALANLAR = frozenset({
    *settings.LEGAL_TEXT_FIELDS,
    "LEGAL_ACCOUNT_DELETE_DAYS",
    "LEGAL_LOG_RETENTION_DAYS",
    "LEGAL_ANALYTICS_RETENTION_MONTHS",
})


def yer_tutucularini_doldur(metin: str) -> str:
    return _YER_TUTUCU.sub(lambda m: _yer_tutucu_degeri(m.group(1)), metin)


@lru_cache(maxsize=1)
def _surumler() -> dict[str, dict[int, Path]]:
    harita: dict[str, dict[int, Path]] = {}
    for yol in LEGAL_DIR.glob("*.md"):
        eslesme = _SURUM_DOSYASI.match(yol.name)
        if eslesme:
            harita.setdefault(eslesme.group("onek"), {})[int(eslesme.group("no"))] = yol
    return harita


def guncel_surum(onek: str) -> str:
    """`riza-saglik` -> `riza-saglik-v1` (diskteki en yüksek sürüm)."""
    surumler = _surumler().get(onek)
    if not surumler:
        raise KeyError(onek)
    return f"{onek}-v{max(surumler)}"


def riza_guncel_surumleri() -> dict[str, str]:
    """Rıza türü -> güncel sürüm kimliği."""
    return {tur: guncel_surum(onek) for tur, onek in RIZA_TURU_ONEKI.items()}


def surum_gecerli_mi(riza_turu: str, surum: str) -> bool:
    return riza_turu in RIZA_TURU_ONEKI and surum == guncel_surum(RIZA_TURU_ONEKI[riza_turu])


def metin_getir(surum: str, *, doldur: bool = True) -> HukukiMetin:
    """`riza-saglik-v1` gibi bir sürüm kimliğinin metni; yoksa KeyError."""
    eslesme = re.fullmatch(r"(?P<onek>[a-z-]+)-v(?P<no>\d+)", surum or "")
    if not eslesme:
        raise KeyError(surum)
    yol = _surumler().get(eslesme.group("onek"), {}).get(int(eslesme.group("no")))
    if yol is None:
        raise KeyError(surum)
    alanlar, govde = _onyazi_ayir(yol.read_text(encoding="utf-8"))
    return HukukiMetin(
        surum=alanlar["version"],
        baslik=alanlar["baslik"],
        yururluk=date.fromisoformat(alanlar["yururluk"]).isoformat(),
        durum=alanlar.get("durum", ""),
        metin=yer_tutucularini_doldur(govde) if doldur else govde,
    )


def sayfa_metni(sayfa: str) -> HukukiMetin:
    """Herkese açık sayfa adı (`aydinlatma`, `gizlilik`, ...) -> güncel sürümün metni."""
    if sayfa not in SAYFA_ONEKI:
        raise KeyError(sayfa)
    return metin_getir(guncel_surum(SAYFA_ONEKI[sayfa]))
