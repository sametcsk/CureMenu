"""Görev 50b test yardımcısı: sohbet ayrıştırıcısının sahteleri (ürün kodunda kalıp listesi YOK; bu taklit yalnız testte).

- `notr_ayristir` (conftest autouse varsayılanı): Görev 50b öncesi davranışı taklit eder, yeni engel üretmez. Mesajda
  eski doğrudan-soru kalıbı + sözlükte bir ad varsa niyet `uygunluk_sorusu`, yoksa `diger`; besin listesi BOŞ (kartlar
  sözlükten gelir). Taslakta besin listesi boş: ikinci hat hiçbir şey eklemez, yalnız mevcut yapısal denetim çalışır.
- `tablo_ayristirici(tablo)`: metin → Ayristirma; tabloda olmayan metin `None` (ayrıştırılamadı).
- `dusen_ayristirici(hata)`: her çağrıda belirli bir hatayı taklit eder (None döner: istisna, zaman aşımı, şema).
Her sahte `cagrilar` listesine (kaynak, metin uzunluğu) yazar: çağrı sayısı testleri için.
"""
from __future__ import annotations

from src import sohbet_ayristirici as sa
from src.quality.besin_karari import _DOGRUDAN_SORU, _HARIC, _ONERI_ISTEGI, besin_adlarini_cikar
from src.quality.ingredient_catalog import normalize_catalog_text

GERCEK_AYRISTIR = sa.ayristir


class SahteAyristirici:
    def __init__(self, cevapla):
        self.cevapla = cevapla
        self.cagrilar: list[tuple[str, int]] = []

    async def __call__(self, metin, kaynak="mesaj"):
        self.cagrilar.append((kaynak, len(metin or "")))
        return self.cevapla(metin or "", kaynak)

    def sayi(self, kaynak=None) -> int:
        return sum(1 for k, _ in self.cagrilar if kaynak is None or k == kaynak)


def _notr(metin: str, kaynak: str):
    if kaynak != "mesaj":
        return sa.Ayristirma(niyet="diger", besinler=[])
    norm = normalize_catalog_text(metin)
    uygunluk = bool(_DOGRUDAN_SORU.search(norm)) and not _ONERI_ISTEGI.search(norm) and not _HARIC.search(norm) \
        and bool(besin_adlarini_cikar(metin))
    return sa.Ayristirma(niyet="uygunluk_sorusu" if uygunluk else "diger", besinler=[])


def notr_ayristir() -> SahteAyristirici:
    return SahteAyristirici(_notr)


def tablo_ayristirici(tablo: dict) -> SahteAyristirici:
    return SahteAyristirici(lambda metin, kaynak: tablo.get(metin))


def dusen_ayristirici() -> SahteAyristirici:
    return SahteAyristirici(lambda metin, kaynak: None)


def oge(ad, niteleyiciler=(), sunum="notr"):
    return sa.Oge(ad=ad, niteleyiciler=list(niteleyiciler), sunum=sunum)
