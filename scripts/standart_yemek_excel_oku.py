"""Diyetisyenin doldurduğu onay Excel'ini okur; onay + düzeltmeleri data/standart_yemekler.json'a uygular. Görev 24b.

VARSAYILAN KURU ÇALIŞTIRMADIR (dosyaya yazmaz; plan + hatalar). `--uygula` yalnız planı gözden geçirdikten sonra.
Kurallar (fail-closed, ya hep ya hiç): HERHANGİ bir hata varsa HİÇBİR şey yazılmaz.
  Evet   -> taslak yemeği onaylar (--onaylayan zorunlu). Evet ile DÜZELTME birlikte olamaz.
  Düzelt -> düzeltmeleri uygular; yemek 'taslak'a döner (yeniden onay gerekir). Düzeltme formatı Excel'deki yönergede.
  Hayır  -> yemeği 'reddedildi' yapar (aramada hiç görünmez).
  boş    -> değişiklik yok.
Sürüm kodu: Excel'in dışa aktarıldığı andan sonra yemek DEĞİŞMİŞSE o yemek reddedilir (eski onay yeni içeriğe geçmesin).

    python scripts/standart_yemek_excel_oku.py --excel .tmp/reports/standart_yemekler_onay.xlsx --onaylayan "Dyt. Ad Soyad"
    python scripts/standart_yemek_excel_oku.py --excel ... --onaylayan "Dyt. Ad Soyad" --uygula
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts import _xlsx_min as xlsx  # noqa: E402
from scripts.standart_yemek_excel import SUTUN, VARSAYILAN_CIKTI, surum_kodu  # noqa: E402
from src import standart_yemek  # noqa: E402
from src.quality.measurements import get_measurement_converter  # noqa: E402

KARAR = {"evet": "evet", "düzelt": "duzelt", "duzelt": "duzelt", "hayır": "hayir", "hayir": "hayir"}
ANAHTARLAR = {"porsiyon_gram": float, "pismis_toplam_gram": float, "porsiyon_tanimi": str, "pisirme_notu": str}


class OkumaHatasi(ValueError):
    pass


def _hucre(satir: list, ad: str):
    i = SUTUN[ad]
    return satir[i] if i < len(satir) else None


def _bos(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _sayi(v, ne: str) -> float:
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        raise OkumaHatasi(f"{ne}: sayı değil ({v!r})") from None
    if not x > 0:
        raise OkumaHatasi(f"{ne}: pozitif olmalı ({v!r})")
    return x


def _yemek_duzeltmeleri(metin: str) -> tuple[dict, list[tuple[str, float]]]:
    ayar: dict = {}
    eklenen: list[tuple[str, float]] = []
    for parca in (p.strip() for p in str(metin).split(";") if p.strip()):
        if parca.lower().startswith("ekle:"):
            ad, _, gram = parca[5:].partition("=")
            if not ad.strip():
                raise OkumaHatasi(f"ekle: malzeme adı boş ({parca!r})")
            eklenen.append((ad.strip(), _sayi(gram, f"ekle: {ad.strip()} gram")))
            continue
        anahtar, _, deger = parca.partition("=")
        anahtar = anahtar.strip()
        if anahtar not in ANAHTARLAR:
            raise OkumaHatasi(f"bilinmeyen düzeltme anahtarı {anahtar!r} (geçerli: {', '.join(ANAHTARLAR)}, ekle:)")
        if anahtar == "pismis_toplam_gram" and deger.strip().lower() in ("yok", "bilinmiyor"):
            ayar[anahtar] = None
        elif ANAHTARLAR[anahtar] is float:
            ayar[anahtar] = _sayi(deger, anahtar)
        elif not deger.strip():
            raise OkumaHatasi(f"{anahtar} boş")
        else:
            ayar[anahtar] = deger.strip()
    return ayar, eklenen


def _cozulemeyenleri_yenile(yemek: dict) -> None:
    harita = get_measurement_converter().ingredient_map
    yemek["cozulemeyen_malzemeler"] = sorted({m["ham_ad"] for m in yemek["malzemeler"] if harita.get(m["ham_ad"], {}).get("status") != "mapped"})


def planla(satirlar: list[list], yemekler: list[dict], onaylayan: str | None, tarih: str | None) -> tuple[list[dict], list[str], list[str]]:
    """(yeni yemek listesi, plan satırları, hatalar). Hata varsa çağıran HİÇBİR ŞEY yazmaz."""
    yeni = copy.deepcopy(yemekler)
    kimlik = {y["id"]: y for y in yeni}
    eski = {y["id"]: y for y in yemekler}
    bloklar: dict[str, dict] = {}
    yinelenen: list[str] = []
    for satir in satirlar:
        tur = _hucre(satir, "satir")
        yid = _hucre(satir, "id")
        if tur == "YEMEK" and yid:
            if str(yid) in bloklar:
                yinelenen.append(str(yid))
            bloklar[str(yid)] = {"yemek": satir, "malzemeler": []}
        elif tur == "MALZEME" and yid and str(yid) in bloklar:
            bloklar[str(yid)]["malzemeler"].append(satir)
    plan: list[str] = []
    hatalar: list[str] = [f"{y}: Excel'de yinelenen YEMEK satırı (blok ezilirdi)" for y in dict.fromkeys(yinelenen)]
    for yid, blok in bloklar.items():
        ys = blok["yemek"]
        karar_ham = _hucre(ys, "onay")
        malz_duz = [(sira, _hucre(s, "duzeltme")) for sira, s in enumerate(blok["malzemeler"]) if not _bos(_hucre(s, "duzeltme"))]
        yemek_duz = _hucre(ys, "duzeltme")
        if _bos(karar_ham):
            if malz_duz or not _bos(yemek_duz):
                hatalar.append(f"{yid}: DÜZELTME yazılmış ama ONAY boş (Düzelt seçin)")
            continue
        karar = KARAR.get(str(karar_ham).strip().lower())
        if karar is None:
            hatalar.append(f"{yid}: ONAY değeri geçersiz {karar_ham!r} (Evet/Düzelt/Hayır)")
            continue
        if yid not in kimlik:
            hatalar.append(f"{yid}: veri dosyasında yok")
            continue
        if str(_hucre(ys, "kod") or "") != surum_kodu(eski[yid]):
            hatalar.append(f"{yid}: Excel güncel değil (yemek dışa aktarımdan sonra değişmiş); Excel'i yeniden üretin")
            continue
        y = kimlik[yid]
        try:
            if karar == "evet":
                if malz_duz or not _bos(yemek_duz):
                    raise OkumaHatasi("Evet ile DÜZELTME birlikte olamaz (Düzelt seçin)")
                if y["durum"] != "taslak":
                    raise OkumaHatasi(f"yalnız taslak onaylanır (şimdiki durum: {y['durum']})")
                if _bos(onaylayan):
                    raise OkumaHatasi("--onaylayan zorunlu")
                y.update(durum="onayli", onaylayan=onaylayan.strip(), onay_tarihi=tarih or date.today().isoformat(),
                         kaynak="standart ev tarifi; diyetisyen onaylı")
                plan.append(f"{yid}: ONAYLANACAK ({onaylayan.strip()})")
            elif karar == "hayir":
                y.update(durum="reddedildi", onaylayan=None, onay_tarihi=None)
                plan.append(f"{yid}: REDDEDİLECEK")
            else:
                ayar, eklenen = ({}, []) if _bos(yemek_duz) else _yemek_duzeltmeleri(yemek_duz)
                if not malz_duz and not ayar and not eklenen:
                    raise OkumaHatasi("Düzelt seçildi ama düzeltme yok")
                degisenler = []
                silinecek = set()
                for sira, deger in malz_duz:
                    m = y["malzemeler"][sira]
                    if str(deger).strip().lower() == "sil":
                        if m["ham_ad"] == "tuz":
                            raise OkumaHatasi("tuz satırı silinemez (gramı değiştirin)")
                        silinecek.add(sira)
                        degisenler.append(f"{m['ham_ad']} SİL")
                    else:
                        yeni_gram = _sayi(deger, f"{m['ham_ad']} gram")
                        degisenler.append(f"{m['ham_ad']} {m['gram']:g}->{yeni_gram:g} g")
                        m["gram"] = yeni_gram
                y["malzemeler"] = [m for i, m in enumerate(y["malzemeler"]) if i not in silinecek]
                for ad, gram in eklenen:
                    y["malzemeler"].append({"ham_ad": ad, "gram": gram, "not": "diyetisyen eklemesi"})
                    degisenler.append(f"{ad} EKLE {gram:g} g")
                for anahtar, deger in ayar.items():
                    degisenler.append(f"{anahtar}: {y.get(anahtar)!r}->{deger!r}")
                    y[anahtar] = deger
                _cozulemeyenleri_yenile(y)
                y.update(durum="taslak", onaylayan=None, onay_tarihi=None)  # içerik değişti: yeniden onay
                plan.append(f"{yid}: DÜZELTİLECEK (yeniden onay gerekir): " + "; ".join(degisenler))
            standart_yemek.yemegi_dogrula(y)
        except (OkumaHatasi, standart_yemek.StandartYemekHatasi) as e:
            hatalar.append(f"{yid}: {e}")
    if hatalar:
        return yemekler, plan, hatalar
    return yeni, plan, []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--excel", default=VARSAYILAN_CIKTI)
    ap.add_argument("--dosya", default=str(standart_yemek.VERI_YOLU))
    ap.add_argument("--onaylayan")
    ap.add_argument("--tarih")
    ap.add_argument("--uygula", action="store_true", help="yaz (varsayılan: kuru çalıştırma)")
    a = ap.parse_args(argv)
    dosya = Path(a.dosya)
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    yemekler = standart_yemek.dogrula(veri)
    yeni, plan, hatalar = planla(xlsx.oku(a.excel), yemekler, a.onaylayan, a.tarih)
    for satir in plan:
        print("  +", satir)
    if hatalar:
        print(f"HATA ({len(hatalar)}): HİÇBİR ŞEY YAZILMADI", file=sys.stderr)
        for h in hatalar:
            print("  -", h, file=sys.stderr)
        return 1
    if not plan:
        print("Değişiklik yok.")
        return 0
    if not a.uygula:
        print(f"KURU ÇALIŞTIRMA: {len(plan)} yemek değişecek; yazılmadı. Uygulamak için --uygula.")
        return 0
    veri["yemekler"] = yeni
    standart_yemek.dogrula(veri)
    dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(plan)} yemek güncellendi -> {dosya}. Değişiklik git ile izlenir; commit etmeyi unutmayın.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
