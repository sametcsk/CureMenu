"""CureBot v2 araç kaydı (Görev 25d-2): hepsi SALT-OKUMA.

Sözleşme: girdi `extra="forbid"` Pydantic şeması (kimlik/hedef alanı yok → model kişi seçemez); çıktı her zaman
`{"ok": bool, "veri": ..., "bilinmiyor": [...], "kaynak": str}`. Bilinmeyen sayı `None` + `bilinmiyor` listesinde;
ASLA 0. Hata modele yapılandırılmış kodla döner; istisna ayrıntısı ve girdi metni loglanmaz (zero-PHI).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError

from src.curebot_v2.baglam import TurBaglami
from src.logger import get_logger

logger = get_logger(__name__)


class GirdiTemel(BaseModel):
    model_config = ConfigDict(extra="forbid")  # modelin uydurduğu `kisi`/`telefon` gibi alanlar reddedilir


def saf(veri: Any) -> Any:
    """Motor çıktısını JSON-güvenli kopyaya çevirir (model/SSE'ye giden her şey düz veri olmalı)."""
    return json.loads(json.dumps(veri, ensure_ascii=False, default=str))


def tamam(veri: Any, *, bilinmiyor=(), kaynak: str = "") -> dict[str, Any]:
    return {"ok": True, "veri": saf(veri), "bilinmiyor": sorted(set(bilinmiyor)), "kaynak": kaynak}


def hata(kod: str) -> dict[str, Any]:
    return {"ok": False, "hata_kodu": kod}


@dataclass(frozen=True)
class Arac:
    ad: str
    aciklama: str
    girdi: type[BaseModel]
    calistir: Callable[[TurBaglami, Any], dict[str, Any]]


def kayitli() -> dict[str, Arac]:
    from src.curebot_v2.araclar import (  # noqa: PLC0415 — döngüsel import'u önler
        besin_karar, butce_durum, butce_ekle_onizle, plan_oku, tarif_ara, yemek_ara,
    )

    moduller = (besin_karar, yemek_ara, butce_durum, plan_oku, tarif_ara, butce_ekle_onizle)
    return {m.__name__.rsplit(".", 1)[1]: Arac(m.__name__.rsplit(".", 1)[1], m.ACIKLAMA, m.Girdi, m.calistir) for m in moduller}


def calistir(ad: str, ham_arguman: dict[str, Any] | None, tb: TurBaglami) -> dict[str, Any]:
    """Aracı doğrular ve çalıştırır; ASLA istisna sızdırmaz."""
    arac = kayitli().get(ad)
    if arac is None:
        return hata("bilinmeyen_arac")
    try:
        girdi = arac.girdi.model_validate(ham_arguman or {})
    except ValidationError:
        return hata("gecersiz_arguman")
    try:
        return arac.calistir(tb, girdi)
    except HTTPException as e:  # bağlam kurulamadı: aile kapsamı / profil yok
        return hata("hedef_desteklenmiyor" if e.status_code == 422 else "profil_yok")
    except Exception as e:  # noqa: BLE001 — araç hatası modele kod olarak gider
        logger.warning("event=curebot_v2_arac_hatasi arac=%s error_type=%s", ad, type(e).__name__)
        return hata("arac_hatasi")
