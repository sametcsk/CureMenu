"""yemek_ara: USDA + onaylı standart yemek/tarif araması (besin değerleri); bilinmeyen değer None."""
from __future__ import annotations

from pydantic import Field

from src.curebot_v2.araclar import GirdiTemel, hata, tamam
from src.curebot_v2.baglam import TurBaglami
from src.food_search import AramaSorguHatasi, ara

ACIKLAMA = (
    "Yemek/malzeme adını veritabanında arar; porsiyon başına kalori ve sodyum döner. Bilinmeyen değer null gelir "
    "(0 DEĞİLDİR). Aranan yemek bulunamazsa sonuç boştur; değer uydurma."
)
_ALANLAR = ("ref", "tur", "ad", "porsiyon", "kalori", "sodyum_mg", "potasyum_mg", "fosfor_mg", "yaklasik", "alt_sinir", "kaynak", "uyari")


class Girdi(GirdiTemel):
    sorgu: str = Field(min_length=2, max_length=80)
    limit: int = Field(default=3, ge=1, le=5)


def calistir(tb: TurBaglami, g: Girdi) -> dict:
    try:
        sonuc = ara(tb.db, g.sorgu, limit=g.limit, snapshot=tb.snapshot)
    except AramaSorguHatasi:
        return hata("gecersiz_sorgu")
    satirlar = [{k: s.get(k) for k in _ALANLAR} | {"bilinmeyen": list(s.get("bilinmeyen") or [])} for s in sonuc["sonuclar"]]
    engel = sonuc.get("engellenen") or None
    return tamam(
        {
            "sonuclar": satirlar,
            "eslenemeyen": sonuc.get("eslenemeyen"),
            "profil_engeli": bool(engel),  # profil kısıtı yüzünden gösterilmeyen standart yemek
        },
        bilinmiyor=[f"{s['ad']}:{alan}" for s in satirlar for alan in s["bilinmeyen"]],
        kaynak="food_search",
    )
