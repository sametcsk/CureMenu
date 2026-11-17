"""Görev 74 A1 madde 2: kuralsız ama tanınan ilaç için "Taslak kural (otomatik)" besin listesi.

Modele YALNIZ etken madde adı (INN) gider; kişi, profil, mesaj gitmez. Sonuç `bilgi_onbellegi`ne (tur `ilac_besin_taslak`, anahtar
etken madde adı, durum `canli_aday`) kullanıcı ilacı teyit ettiğinde ARKA PLANDA bir kez yazılır (`uret_ve_yaz`); istek yolu
yalnız önbelleği okur (`liste`). Onaylı kural dosyalarına (`src/rules/`) DOKUNULMAZ. Model yalnız
kısıt EKLER (Dikkat/Kaçın): onaylı kuralı gevşetemez, kuralı olmayan besinin kararı diğer kısıtlardan gelir. Model erişilemez /
rıza yok / şema bozuk → None: çağıran eski davranışı (Dikkat) korur. Sayı (doz, miktar) alınmaz.
"""
from __future__ import annotations

import logging
import time

from pydantic import BaseModel

from src.hibrit import depo
from src.quality.ingredient_catalog import normalize_catalog_text

logger = logging.getLogger("healmenu.hibrit.ilac_besin")

SURUM = "ilacbesin:v1"
TUR = "ilac_besin_taslak"

SEVIYELER = ("dikkat", "kacin")
SINIR = 40
_BASARISIZ_TTL_SN = 300.0
_basarisiz: dict[str, float] = {}  # süreç içi: model erişilemezse aynı etken madde için her istekte yeniden denenmez


class _Etkilesim(BaseModel):
    besin: str
    seviye: str  # "dikkat" | "kacin"


class _Cikti(BaseModel):
    etkilesimler: list[_Etkilesim]


_ISTEM = (
    "Etken madde (INN): {etken}\n"
    "Bu etken maddeyle klinik olarak bilinen BESİN etkileşimlerini listele (ör. greyfurt, K vitamini, alkol). "
    "Her kayıt için besin adı (Türkçe, tek besin) ve seviye ver: 'dikkat' (miktar/zamanlama ile sorunlu) ya da 'kacin'. "
    "Doz, miktar, sayı verme. Emin olmadığın besini yazma. Etkileşim yoksa boş liste dön."
)


def anahtar(etken: str) -> str:
    return normalize_catalog_text(etken)[:depo.AD_SINIRI]


def liste_gecerli(icerik) -> list[tuple[str, str]] | None:
    """Şema doğrulaması: [(besin, seviye)]; bozuksa None (fail-closed: eski davranış)."""
    olay = (icerik or {}).get("etkilesimler") if isinstance(icerik, dict) else None
    if not isinstance(olay, list):
        return None
    sonuc = []
    for o in olay[:SINIR]:
        if not isinstance(o, dict) or not isinstance(o.get("besin"), str) or o.get("seviye") not in SEVIYELER:
            return None
        if len(o["besin"]) > depo.AD_SINIRI:  # D3: model çıktısı uzun terim regex'i şişirmesin; bozuk şema = eski davranış
            return None
        if o["besin"].strip():
            sonuc.append((o["besin"].strip(), o["seviye"]))
    return sonuc


def _uret(etken: str) -> dict | None:
    from src.llm import invoke_with_model_fallback  # tek LLM kapısı: rıza, günlük tavan, maskeleme

    cevap = invoke_with_model_fallback(_ISTEM.format(etken=etken), temperature=0.0, response_schema=_Cikti)
    icerik = {"etkilesimler": [{"besin": e.besin, "seviye": e.seviye.strip().lower()} for e in cevap.etkilesimler]}
    return icerik if liste_gecerli(icerik) is not None else None


def liste(etken: str) -> list[tuple[str, str]] | None:
    """İSTEK YOLU: yalnız önbelleği OKUR, model çağırmaz. [(besin, seviye)] ya da None (boş/bozuk/reddedildi → çağıran eski
    davranışta kalır, Dikkat). Hata ürün isteğini bozmaz."""
    try:
        kayit = depo.onbellek_oku(TUR, anahtar(etken), SURUM)
        return liste_gecerli(kayit["icerik"]) if kayit and kayit["durum"] != "reddedildi" else None
    except Exception as e:  # noqa: BLE001
        logger.warning("event=hibrit_ilac_besin_okuma_hata hata=%s", type(e).__name__)
        return None


def uret_ve_yaz(etken: str) -> bool:
    """ARKA PLAN: kullanıcı ilacı teyit ettiğinde bir kez üretir (`/api/profile/ilac-teyit`). Önbellekte varsa model çağrılmaz.
    Başarısızlıkta (rıza yok, tavan, ağ, şema) yazılmaz; istek yolu Dikkat davranışında kalır. Hata dışarı sızmaz."""
    k = anahtar(etken)
    try:
        if depo.onbellek_oku(TUR, k, SURUM):
            return True
        if time.monotonic() < _basarisiz.get(k, 0.0):
            return False
        icerik = _uret(etken)
        if icerik is None:
            _basarisiz[k] = time.monotonic() + _BASARISIZ_TTL_SN
            return False
        depo.onbellek_yaz(TUR, k, SURUM, icerik, "canli_aday", None)
        return True
    except Exception as e:  # noqa: BLE001
        _basarisiz[k] = time.monotonic() + _BASARISIZ_TTL_SN
        logger.warning("event=hibrit_ilac_besin_hata hata=%s", type(e).__name__)
        return False
