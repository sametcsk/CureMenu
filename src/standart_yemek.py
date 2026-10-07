"""Standart yemek tanımları: temel Türk yemekleri (malzeme + gram), diyetisyen onayına bağlı (Görev 24b).

İLKE: Tarif gramajı bir GİRDİDİR. LLM'in/taslağın yazdığı gramaj diyetisyen onaylamadan (`durum="onayli"`) KULLANICIYA GÖSTERİLMEZ
ve hiçbir hesaba girmez. `data/standart_yemekler.json` her açılışta doğrulanır (fail-closed): eksik alan, negatif gram, bilinmeyen durum,
boş `ham_ad` bu modülü YÜKLENEMEZ yapar; sessizce atlanmaz.
"""
from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

VERI_YOLU = Path(__file__).resolve().parent.parent / "data" / "standart_yemekler.json"
DURUMLAR = ("taslak", "onayli", "reddedildi")
_KIMLIK = re.compile(r"^[a-z0-9_]+$")


class StandartYemekHatasi(ValueError):
    """Veri dosyası geçersiz; hiçbir yemek yüklenmez."""


def _hata(yemek_id: str, mesaj: str) -> StandartYemekHatasi:
    return StandartYemekHatasi(f"standart_yemekler.json [{yemek_id}]: {mesaj}")


def _metin(yemek: dict[str, Any], alan: str, yemek_id: str) -> str:
    deger = yemek.get(alan)
    if not isinstance(deger, str) or not deger.strip():
        raise _hata(yemek_id, f"'{alan}' eksik ya da boş")
    return deger.strip()


def _pozitif(deger: Any, alan: str, yemek_id: str) -> float:
    if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not deger > 0:
        raise _hata(yemek_id, f"'{alan}' pozitif bir sayı olmalı (gelen: {deger!r})")
    return float(deger)


def yemegi_dogrula(yemek: dict[str, Any]) -> dict[str, Any]:
    """Tek yemeği doğrular; hata varsa StandartYemekHatasi. Dönen kayıt aynı yapıdır."""
    if not isinstance(yemek, dict):
        raise StandartYemekHatasi("standart_yemekler.json: yemek bir nesne olmalı")
    yemek_id = str(yemek.get("id") or "?")
    if not _KIMLIK.match(yemek_id):
        raise _hata(yemek_id, "'id' küçük harf/rakam/alt çizgi olmalı")
    _metin(yemek, "ad", yemek_id)
    _metin(yemek, "porsiyon_tanimi", yemek_id)
    _metin(yemek, "pisirme_notu", yemek_id)
    _metin(yemek, "kaynak", yemek_id)
    es = yemek.get("es_adlar")
    if not isinstance(es, list) or not all(isinstance(a, str) and a.strip() for a in es):
        raise _hata(yemek_id, "'es_adlar' bir metin listesi olmalı")
    porsiyon_gram = _pozitif(yemek.get("porsiyon_gram"), "porsiyon_gram", yemek_id)
    toplam = yemek.get("pismis_toplam_gram")
    if toplam is not None:  # None = pişmiş ağırlık bilinmiyor: porsiyon değeri HESAPLANMAZ (bilinmiyor)
        toplam = _pozitif(toplam, "pismis_toplam_gram", yemek_id)
        if porsiyon_gram > toplam:
            raise _hata(yemek_id, "porsiyon_gram, pismis_toplam_gram'dan büyük olamaz")
    malzemeler = yemek.get("malzemeler")
    if not isinstance(malzemeler, list) or not malzemeler:
        raise _hata(yemek_id, "'malzemeler' boş olamaz")
    for sira, m in enumerate(malzemeler):
        if not isinstance(m, dict) or not str(m.get("ham_ad") or "").strip():
            raise _hata(yemek_id, f"malzeme #{sira}: 'ham_ad' boş (ham_ad zorunludur)")
        _pozitif(m.get("gram"), f"malzemeler[{sira}].gram", yemek_id)
        if m.get("not") is not None and not isinstance(m["not"], str):
            raise _hata(yemek_id, f"malzeme #{sira}: 'not' metin olmalı")
    cozulemeyen = yemek.get("cozulemeyen_malzemeler")
    if not isinstance(cozulemeyen, list) or not all(isinstance(a, str) for a in cozulemeyen):
        raise _hata(yemek_id, "'cozulemeyen_malzemeler' bir metin listesi olmalı (boş olabilir)")
    durum = yemek.get("durum")
    if durum not in DURUMLAR:
        raise _hata(yemek_id, f"bilinmeyen durum {durum!r} (geçerli: {DURUMLAR})")
    if durum == "onayli":
        if not str(yemek.get("onaylayan") or "").strip():
            raise _hata(yemek_id, "onaylı yemekte 'onaylayan' zorunlu")
        try:
            date.fromisoformat(str(yemek.get("onay_tarihi") or ""))
        except ValueError:
            raise _hata(yemek_id, "onaylı yemekte 'onay_tarihi' ISO tarih (YYYY-MM-DD) olmalı") from None
    elif yemek.get("onaylayan") or yemek.get("onay_tarihi"):
        raise _hata(yemek_id, f"'{durum}' yemekte onaylayan/onay_tarihi dolu olamaz")
    return yemek


def dogrula(veri: dict[str, Any]) -> list[dict[str, Any]]:
    """Tüm dosyayı doğrular (kimlikler benzersiz, tüm yemekler geçerli)."""
    if not isinstance(veri, dict) or not isinstance(veri.get("yemekler"), list):
        raise StandartYemekHatasi("standart_yemekler.json: 'yemekler' listesi yok")
    gorulen: set[str] = set()
    for yemek in veri["yemekler"]:
        yemegi_dogrula(yemek)
        if yemek["id"] in gorulen:
            raise _hata(yemek["id"], "yinelenen id")
        gorulen.add(yemek["id"])
    return veri["yemekler"]


def yukle(yol: Path | str | None = None) -> list[dict[str, Any]]:
    """Dosyayı okur ve doğrular. Geçersizse StandartYemekHatasi (sessizce boş liste DÖNMEZ)."""
    dosya = Path(yol) if yol else VERI_YOLU
    try:
        veri = json.loads(dosya.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StandartYemekHatasi(f"standart_yemekler.json okunamadı: {e}") from e
    return dogrula(veri)


@lru_cache(maxsize=1)
def yemekler() -> tuple[dict[str, Any], ...]:
    """Varsayılan dosya, açılışta bir kez doğrulanıp önbelleğe alınır."""
    return tuple(yukle())
