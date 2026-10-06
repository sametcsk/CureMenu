"""Günün bütçe durumu: hedef, tüketilen, kalan. Saf fonksiyonlar (DB/HTTP yok); girdiyi çağıran toplar.

Kural: bilinmeyen değer 0 sayılmaz. Toplam yalnız bilinen kalemlerin toplamıdır; kaç kalemin bilinmediği ayrıca
döner (`*_bilinmeyen_kalem`) ve bu sayı > 0 iken toplam bir ALT SINIRDIR.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from src.rules.daily_limits import katla

_HAFTA_GUNLERI = ("pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar")
LLM_TAHMINI = "llm_estimate"

TarifCozucu = Callable[[str], "dict[str, Any] | None"]


def gun_indeksi(plan: dict[str, Any], tarih: date) -> int | None:
    """Plandaki gün sırası: önce gün adı eşleşmesi, yoksa haftanın günü sırası; plana sığmıyorsa None."""
    gunler = plan.get("days") or []
    ad = _HAFTA_GUNLERI[tarih.weekday()]
    for i, gun in enumerate(gunler):
        if isinstance(gun, dict) and ad in katla(gun.get("day")):
            return i
    return tarih.weekday() if tarih.weekday() < len(gunler) else None


def yaklasik_mi(tarif: dict[str, Any] | None) -> bool:
    """Tarif yaklaşık sayıyor mu: USDA kısmi hesap ya da doğrulanmamış (llm_estimate) içerik kaynağı."""
    return bool(tarif) and bool(tarif.get("yaklasik") or tarif.get("icerik_kaynagi") == LLM_TAHMINI)


def _olcekle(deger: float | None, oran: float) -> float | None:
    return None if deger is None else round(float(deger) * oran, 1)


def ogun_degerleri(
    yuvalar: list[dict[str, Any]],
    gun: int,
    durumlar: dict[tuple[int, str], str],
    porsiyonlar: dict[tuple[int, str], float],
    tarif_cozucu: TarifCozucu,
) -> list[dict[str, Any]]:
    """O günün öğünleri: besin = doğrulanmış tarif değeri × porsiyon oranı. Tarif yoksa değerler None (bilinmiyor)."""
    sonuc = []
    for yuva in yuvalar:
        if yuva["gun"] != gun:
            continue
        anahtar = (gun, yuva["ogun"])
        oran = float(porsiyonlar.get(anahtar, 1.0))
        tarif = tarif_cozucu(yuva["ad"])
        sonuc.append({
            "gun": gun,
            "ogun": yuva["ogun"],
            "ad": yuva["ad"],
            "durum": durumlar.get(anahtar),
            "porsiyon_orani": oran,
            "recipe_id": tarif.get("recipe_id") if tarif else None,
            "kalori": _olcekle(tarif.get("kalori"), oran) if tarif else None,
            "sodyum_mg": _olcekle(tarif.get("sodyum_mg"), oran) if tarif else None,
            "yaklasik": yaklasik_mi(tarif),
            "dogrulanmis_tarif": tarif is not None,
        })
    return sonuc


class _Toplam:
    def __init__(self) -> None:
        self.kalori = 0.0
        self.sodyum_mg = 0.0
        self.kalori_bilinmeyen = 0
        self.sodyum_bilinmeyen = 0
        self.yaklasik = False
        self.kalemler: list[dict[str, Any]] = []

    def ekle(self, kaynak: str, ad: str, kalori: float | None, sodyum_mg: float | None, yaklasik: bool = False) -> None:
        if kalori is None:
            self.kalori_bilinmeyen += 1
        else:
            self.kalori += float(kalori)
        if sodyum_mg is None:
            self.sodyum_bilinmeyen += 1
        else:
            self.sodyum_mg += float(sodyum_mg)
        self.yaklasik = self.yaklasik or yaklasik
        self.kalemler.append({"kaynak": kaynak, "ad": ad, "kalori": kalori, "sodyum_mg": sodyum_mg, "yaklasik": yaklasik})


def gunluk_durum(
    tarih: str,
    hedef: dict[str, Any],
    ogunler: list[dict[str, Any]],
    makro_ozeti: dict[str, Any] | None,
    kalemler: list[dict[str, Any]],
    aliskanliklar: list[dict[str, Any]],
) -> dict[str, Any]:
    """Tüketilen = onaylı (yedim/farklı) plan öğünleri + takip kartı kayıtları + eklenen kalemler + yerleşen alışkanlıklar."""
    t = _Toplam()
    for o in ogunler:
        if o["durum"] == "yedim":
            t.ekle("plan", o["ad"], o["kalori"], o["sodyum_mg"], o["yaklasik"])
        elif o["durum"] == "farkli":
            t.ekle("plan_farkli", o["ad"], None, None)  # ne yendiği bilinmiyor: ikisi de bilinmiyor
    if makro_ozeti and makro_ozeti.get("kayit_sayisi"):
        t.kalori += float(makro_ozeti.get("toplam_kalori") or 0)
        t.kalori_bilinmeyen += int((makro_ozeti.get("hesaplanamayan_alanlar") or {}).get("kalori") or 0)
        t.sodyum_bilinmeyen += int(makro_ozeti["kayit_sayisi"])  # takip kartında sodyum alanı yok
        t.kalemler.append({"kaynak": "takip_karti", "ad": f"{makro_ozeti['kayit_sayisi']} kayıt", "kalori": makro_ozeti.get("toplam_kalori"),
                           "sodyum_mg": None, "yaklasik": False})
    for k in kalemler:
        t.ekle(k["kaynak"], k["ad"], k["kalori"], k["sodyum_mg"], bool(k.get("yaklasik")))
    for a in aliskanliklar:
        t.ekle("aliskanlik", a["ad"], a["kalori"], a["sodyum_mg"])

    kalan_ogunler = [o for o in ogunler if o["durum"] is None]
    planli_kalori = sum(o["kalori"] for o in kalan_ogunler if o["kalori"] is not None)
    planli_sodyum = sum(o["sodyum_mg"] for o in kalan_ogunler if o["sodyum_mg"] is not None)
    kcal = hedef["kcal"]
    sodyum_ust = hedef["sodyum_mg_ust"]["deger"]
    return {
        "tarih": tarih,
        "hedef": hedef,
        "tuketilen": {
            "kalori": round(t.kalori, 1),
            "sodyum_mg": round(t.sodyum_mg, 1),
            "kalori_bilinmeyen_kalem": t.kalori_bilinmeyen,
            "sodyum_bilinmeyen_kalem": t.sodyum_bilinmeyen,
            "alt_sinir": bool(t.kalori_bilinmeyen or t.sodyum_bilinmeyen),  # bilinmeyen varken toplam ALT SINIRDIR
            "yaklasik": t.yaklasik,
            "kalemler": t.kalemler,
        },
        "kalan": {
            "kalori": None if kcal is None else round(kcal - t.kalori, 1),
            "sodyum_mg": None if sodyum_ust is None else round(sodyum_ust - t.sodyum_mg, 1),
        },
        "planlanan_kalan": {
            "ogunler": kalan_ogunler,
            "kalori": round(planli_kalori, 1),
            "sodyum_mg": round(planli_sodyum, 1),
            "kalori_bilinmeyen_ogun": sum(1 for o in kalan_ogunler if o["kalori"] is None),
            "sodyum_bilinmeyen_ogun": sum(1 for o in kalan_ogunler if o["sodyum_mg"] is None),
        },
        # Aşım YALNIZ bilgidir: ertesi günün hedefi/porsiyonu bununla değişmez.
        "asim": {
            "kalori": None if kcal is None else round(max(0.0, t.kalori - kcal), 1),
            "sodyum_mg": None if sodyum_ust is None else round(max(0.0, t.sodyum_mg - sodyum_ust), 1),
        },
        "potasyum": {"durum": "bilinmiyor", "tuketilen_mg": None},  # veri yüklemesi: Görev 23a-2
        "eklenmis_seker": {"durum": "bilinmiyor", "tuketilen_g": None},
    }
