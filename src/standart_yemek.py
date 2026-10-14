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


@lru_cache(maxsize=2)
def _oku(mtime_ns: int, boyut: int) -> tuple[dict[str, Any], ...]:
    return tuple(yukle())


def yemekler() -> tuple[dict[str, Any], ...]:
    """Varsayılan dosya doğrulanıp önbelleğe alınır; dosya DEĞİŞİNCE (onay iptali/düzeltme) önbellek geçersiz olur:
    geri çekilmiş bir 'onaylı' yemek süreç yeniden başlamadan da gösterilmeye devam ETMEZ. Bozuk dosya -> hata (sessiz eski veri yok)."""
    try:
        durum = VERI_YOLU.stat()
    except OSError as e:
        raise StandartYemekHatasi(f"standart_yemekler.json okunamadı: {e}") from e
    return _oku(durum.st_mtime_ns, durum.st_size)


def porsiyon_birimi(yemek: dict[str, Any]) -> tuple[float, str | None]:
    """`porsiyon_tanimi` başındaki (sayı, birim): '3 adet (150 g)' -> (3, 'adet'); '1 kase (250 ml)' -> (1, 'kase'). Tanınmazsa (1, None)."""
    m = re.match(r"^\s*(\d+(?:[.,]\d+)?)\s*([^\d(]+?)\s*(?:\(|$)", yemek["porsiyon_tanimi"])
    if not m:
        return 1.0, None
    return float(m.group(1).replace(",", ".")), m.group(2).strip().lower()


# ── Hesap (deterministik; LLM yok) ──
_SU_ADLARI = frozenset({"su", "kaynar su", "sıcak su", "ılık su", "soğuk su", "buz"})
KAPSAMA_ESIGI = 0.85  # motorun ≥%85 kütle kuralı; SU kütleden sayılmaz (su, ana malzemenin eksikliğini maskelemesin)


def _norm(metin: str) -> str:
    from src.quality.ingredient_catalog import normalize_catalog_text

    return normalize_catalog_text(metin)


def bul(ad: str, liste: list[dict[str, Any]] | tuple[dict[str, Any], ...] | None = None) -> dict[str, Any] | None:
    """Ad ya da eş ad TAM eşleşmesi (normalize); sorgunun parçasına/alt dizesine inilmez."""
    anahtar = _norm(ad)
    for y in (yemekler() if liste is None else liste):
        if anahtar in {_norm(y["ad"]), *(_norm(a) for a in y["es_adlar"])}:
            return y
    return None


def hesapla(conn: Any, yemek: dict[str, Any]) -> dict[str, Any]:
    """Tarifin PORSİYON başı kcal/Na/K/P'si, malzemelerden mevcut deterministik motorla (USDA).

    porsiyon değeri = tarifin toplam besini x (porsiyon_gram / pismis_toplam_gram); pismis_toplam_gram yoksa HESAP YOK (bilinmiyor).
    Çözülemeyen malzeme: su hariç kütle kapsaması ≥ %85 ve çözülemeyen yüksek enerjili değilse "yaklaşık" (alt sınır); aksi halde bilinmiyor.
    Sodyum politikası (tuzsuz/analog USDA kaydı) ve K/P/Na 'bilinmiyor' kuralları motordan AYNEN gelir."""
    from src.quality.nutrition import calculate_recipe_nutrition, sodyum_belirsiz_adlar, yuksek_enerjili_mi

    sonuc = {"durum": "bilinmiyor", "kalori": None, "sodyum_mg": None, "potasyum_mg": None, "fosfor_mg": None, "yaklasik": False,
             "alt_sinir": False, "kapsama": None, "cozulemeyen": [], "sodyum_belirsiz": [], "neden": None, "carpan": None}
    toplam = yemek.get("pismis_toplam_gram")
    if not toplam:
        sonuc["neden"] = "pişmiş toplam ağırlık yok: porsiyon değeri hesaplanamaz"
        return sonuc
    malz = [{"ad": m["ham_ad"], "ham_ad": m["ham_ad"], "miktar": f"{m['gram']:g} g"} for m in yemek["malzemeler"]]
    r = calculate_recipe_nutrition(malz, porsiyon_sayisi=1, conn=conn)
    if len(r.malzeme_dokumu) != len(malz):  # sıra eşleşmesi bozulduysa güvenli taraf: bilinmiyor
        sonuc["neden"] = "malzeme dökümü tutarsız"
        return sonuc
    cozulemeyen, cozulen_gram, cozulemeyen_gram = [], 0.0, 0.0
    for m, d in zip(yemek["malzemeler"], r.malzeme_dokumu):
        if d.gramaj is None:
            cozulemeyen.append(m["ham_ad"])
            cozulemeyen_gram += float(m["gram"])
        elif m["ham_ad"].strip().lower() not in _SU_ADLARI:
            cozulen_gram += float(m["gram"])
    sonuc["cozulemeyen"] = cozulemeyen
    sonuc["sodyum_belirsiz"] = sorted({m["ham_ad"] for m in yemek["malzemeler"] if m["ham_ad"].strip().lower() in sodyum_belirsiz_adlar()})
    if cozulemeyen:
        kapsama = cozulen_gram / (cozulen_gram + cozulemeyen_gram) if (cozulen_gram + cozulemeyen_gram) else 0.0
        sonuc["kapsama"] = round(kapsama, 4)
        if kapsama < KAPSAMA_ESIGI or any(yuksek_enerjili_mi(a) for a in cozulemeyen) or not r.yaklasik:
            sonuc["neden"] = f"çözülemeyen malzeme: {', '.join(cozulemeyen)}"
            return sonuc
        sonuc.update(durum="yaklasik", yaklasik=True, alt_sinir=True)
    elif r.tam_hesaplandi:
        sonuc["durum"] = "tam"
    else:
        sonuc["neden"] = "motor tam hesaplayamadı"
        return sonuc
    carpan = float(yemek["porsiyon_gram"]) / float(toplam)
    sonuc["carpan"] = round(carpan, 6)
    for alan in ("kalori", "sodyum_mg", "potasyum_mg", "fosfor_mg"):
        deger = getattr(r, alan)
        sonuc[alan] = None if deger is None else round(float(deger) * carpan, 1)
    return sonuc
