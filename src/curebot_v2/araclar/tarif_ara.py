"""tarif_ara: profil süzgecinden VE sıkı güvenlik denetiminden geçen onaylı tarifler."""
from __future__ import annotations

from typing import Literal

from pydantic import Field

from src.budget.baglam import denetim_sonucu, siki
from src.curebot_v2.araclar import GirdiTemel, tamam
from src.curebot_v2.baglam import TurBaglami
from src.models import RecipeRecommendation
from src.verified_recipes import suz_tarifleri

ACIKLAMA = (
    "Profile uygun, uzman onaylı tarifleri listeler (kategori: kahvaltı / ana yemek / ara öğün). Kalori bilinmiyorsa "
    "null gelir (0 DEĞİLDİR). Kural motoruna takılan tarif listelenmez."
)
_ADAY_SINIRI = 15  # sıkı denetim pahalı: ilk N aday denetlenir (bütçe motoruyla aynı yaklaşım)


class Girdi(GirdiTemel):
    kategori: Literal["kahvaltı", "ana yemek", "ara öğün"]
    limit: int = Field(default=3, ge=1, le=5)


def calistir(tb: TurBaglami, g: Girdi) -> dict:
    adaylar = suz_tarifleri(tb.snapshot, kategori=g.kategori, limit=_ADAY_SINIRI, conn=tb.db)
    uygun = [
        t for t in adaylar
        if not siki(denetim_sonucu(tb.snapshot, RecipeRecommendation(
            name=t["ad"], ingredients=list(t["malzemeler"]) or [t["ad"]],
            preparation=t.get("hazirlanis") or "Tarif önerisi.", portion=t.get("porsiyon") or "")))["blocked"]
    ][: g.limit]
    satirlar = [
        {"recipe_id": t["recipe_id"], "ad": t["ad"], "kategori": t["kategori"], "porsiyon": t["porsiyon"],
         "kalori": t["kalori"], "sodyum_mg": t["sodyum_mg"], "yaklasik": t["yaklasik"], "kaynak": t["icerik_kaynagi"]}
        for t in uygun
    ]
    return tamam(
        {"tarifler": satirlar},
        bilinmiyor=[f"{s['ad']}:{alan}" for s in satirlar for alan in ("kalori", "sodyum_mg") if s[alan] is None],
        kaynak="onayli_tarifler",
    )
