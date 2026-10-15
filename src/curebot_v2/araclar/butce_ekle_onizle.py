"""butce_ekle_onizle: "şunu yedim" kalemi eklenirse günün durumu NE OLUR — YALNIZ önizleme kartı; DB'ye YAZMAZ.

`servis.atistirmalik_onizle` öneri satırı yazdığı için burada çağrılmaz; salt-okuma parçalardan kurulur:
`kalem_denetle` (güvenlik) + `gun_durumu` + `atistirmalik_etkisi`. Kaydetme v1 onay akışındadır (25d'de yazma yok).
"""
from __future__ import annotations

from pydantic import Field

from src import saat
from src.budget import servis
from src.budget.oneri import atistirmalik_etkisi
from src.curebot_v2.araclar import GirdiTemel, hata, tamam
from src.curebot_v2.baglam import TurBaglami
from src.food_search import AramaSorguHatasi, ara
from src.privacy.redaction import redact_text

ACIKLAMA = (
    "Bir yiyeceğin bugünkü bütçeye etkisini ÖNİZLER (kaydetmez). Besin değeri veritabanından gelir; eşleşme yoksa "
    "sayı üretmez. Kaydetme kullanıcı onayıyla ekrandan yapılır."
)


class Girdi(GirdiTemel):
    yemek: str = Field(min_length=2, max_length=80)  # miktar dahil olabilir: "2 dilim ekmek"


def calistir(tb: TurBaglami, g: Girdi) -> dict:
    try:
        sonuc = ara(tb.db, g.yemek, limit=1, snapshot=tb.snapshot)
    except AramaSorguHatasi:
        return hata("gecersiz_sorgu")
    eslesme = next((s for s in sonuc["sonuclar"] if s.get("kalori") is not None or s.get("sodyum_mg") is not None), None)
    if eslesme is None:
        return tamam({"eslesme": None, "onay_gerekli": False}, bilinmiyor=["besin_degeri"], kaynak="food_search")
    b = tb.butce()
    kalem = {"ad": redact_text(eslesme["ad"]), "kalori": eslesme["kalori"], "sodyum_mg": eslesme["sodyum_mg"],
             "potasyum_mg": eslesme.get("potasyum_mg"), "fosfor_mg": eslesme.get("fosfor_mg"), "yaklasik": eslesme["yaklasik"]}
    guvenlik = b.kalem_denetle(kalem["ad"])
    ozet = {"ad": eslesme["ad"], "porsiyon": eslesme["porsiyon"], "kalori": eslesme["kalori"], "sodyum_mg": eslesme["sodyum_mg"],
            "yaklasik": eslesme["yaklasik"], "kaynak": eslesme["kaynak"], "ref": eslesme["ref"]}
    if guvenlik.get("blocked"):
        return tamam({"eslesme": ozet, "guvenlik": guvenlik, "etki": None, "onay_gerekli": False},
                     bilinmiyor=list(eslesme.get("bilinmeyen") or []), kaynak="butce_motoru")
    durum = servis.gun_durumu(b, saat.bugun())
    etki = atistirmalik_etkisi(durum, kalem, b.aday_getir)
    return tamam({"eslesme": ozet, "guvenlik": guvenlik, "etki": etki, "onay_gerekli": True},
                 bilinmiyor=list(eslesme.get("bilinmeyen") or []), kaynak="butce_motoru")
