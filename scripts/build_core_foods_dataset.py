"""USDA SR Legacy arşivini `core_foods` için normalize edilmiş bir CSV'ye indirger.

Tek seferlik bir araçtır: USDA arşivini (6 MB zip, 2018-04 anlık görüntüsü) okur
ve `data/core_foods_usda_sr_legacy.csv` üretir. Üretilen dosya depoya işlenir;
dağıtım ve testler o dosyadan okur, bu script'i çalıştırmaz.

Neden indirilen arşiv değil de işlenmiş anlık görüntü depoda tutuluyor:

- Kurulum ve test ağa bağımlı olmaz. Ağa bağlı bir veri yolu, ağ çöktüğünde
  klinik veriyi doğrulamayı bırakır ve bunu fark ettirmez.
- Devlet dosya adresleri çürür. Sürüm sabitlenmezse aynı depo altı ay sonra
  farklı besin değerleriyle çalışmaya başlar ve kimse bunu bir commit'te görmez.
- Değişiklik incelenebilir olur: besin değeri değişirse `git diff` gösterir.

Kullanım:

    python scripts/build_core_foods_dataset.py --zip .tmp/usda/sr_legacy.zip
    python scripts/build_core_foods_dataset.py --indir   # arşivi kendisi çeker
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import sys
import urllib.request
import zipfile
from collections import defaultdict

USDA_ZIP_ADRESI = (
    "https://fdc.nal.usda.gov/fdc-datasets/"
    "FoodData_Central_sr_legacy_food_csv_2018-04.zip"
)

VARSAYILAN_CIKTI = "data/core_foods_usda_sr_legacy.csv"

# USDA besin öğesi kimlikleri -> bizim kolon adlarımız.
# 1008 (Energy/KCAL) seçildi; Atwater varyantları (2047/2048) SR Legacy'de boş.
# 1093 (Sodium) MG cinsindendir ve MG olarak kalır -- aşağıdaki nota bakın.
BESIN_OGELERI: dict[str, str] = {
    "1008": "kalori_100g",
    "1003": "protein_100g",
    "1005": "karbonhidrat_100g",
    "1004": "yag_100g",
    "1079": "lif_100g",
    "1093": "sodyum_100g",
    # Görev 23a-2: böbrek/hipertansiyon bütçesi için. İkisi de MG/100 g; dönüştürülmez.
    "1092": "potasyum_100g",
    "1091": "fosfor_100g",
}

# Kolon adları `_100g` ile biter ama birim her kolonda gram değildir:
# kalori kcal/100 g, makrolar g/100 g, sodyum **mg**/100 g'dir. USDA sodyumu
# zaten MG verir ve burada dönüştürülmez -- sessiz bir birim dönüşümü sodyumu
# 1000 kat yanlış yapar ve hipertansiyon kısıtları bu sayıya bakar.
CIKTI_ALANLARI: tuple[str, ...] = (
    "food_id",
    "name_en",
    "name_tr",
    "kategori",
    "kalori_100g",
    "protein_100g",
    "karbonhidrat_100g",
    "yag_100g",
    "lif_100g",
    "sodyum_100g",
    "potasyum_100g",
    "fosfor_100g",
)


class UsdaVeriHatasi(RuntimeError):
    """Kaynak arşiv beklenen biçimde değil."""


def ndb_kimligini_normalize_et(ham: str) -> str:
    """NDB numarasını klasik 5 haneli SR biçimine getirir (`1123` -> `01123`).

    Ham arşivde 2.099 kayıt 4 hanelidir. Karışık uzunluk, malzeme eşleme
    sözlüğünde sessiz ıskalamaya yol açar: `"01123"` aranır, `"1123"` bulunamaz
    ve malzeme "eşleşmedi" sayılır.
    """
    kimlik = ham.strip()
    if not kimlik.isdigit():
        raise UsdaVeriHatasi(f"NDB numarası sayısal değil: {ham!r}")
    return kimlik.zfill(5)


def _sayiyi_bicimle(ham: str) -> str:
    """Ölçülmüş değeri metne çevirir; ölçülmemiş olan boş kalır.

    Boş dönen değer "bu gıdada yok" demek değildir, "ölçülmemiş" demektir.
    Ayrımı korumak bu motorun tüm amacıdır: `0.0` bir iddiadır, boşluk değildir.
    """
    metin = (ham or "").strip()
    if not metin:
        return ""
    try:
        return str(float(metin))
    except ValueError as hata:
        raise UsdaVeriHatasi(f"besin değeri sayısal değil: {ham!r}") from hata


def _arsiv_tablosu(z: zipfile.ZipFile, taban: str, ad: str):
    """Arşivdeki bir CSV'yi sözlük satırları olarak akıtır."""
    try:
        fh = z.open(taban + ad)
    except KeyError as hata:
        raise UsdaVeriHatasi(f"arşivde {ad} yok") from hata
    with fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"))


def _taban_dizin(z: zipfile.ZipFile) -> str:
    for ad in z.namelist():
        if ad.endswith("/sr_legacy_food.csv"):
            return ad[: -len("sr_legacy_food.csv")]
    raise UsdaVeriHatasi("arşivde sr_legacy_food.csv bulunamadı")


def veri_setini_insa_et(zip_yolu: str, cikti_yolu: str) -> int:
    """Arşivi normalize edilmiş CSV'ye indirger; yazılan satır sayısını döndürür."""
    with zipfile.ZipFile(zip_yolu) as z:
        taban = _taban_dizin(z)

        # fdc_id -> NDB. Yalnızca burada görünenler SR Legacy'dir.
        ndb_eslemesi: dict[str, str] = {}
        for satir in _arsiv_tablosu(z, taban, "sr_legacy_food.csv"):
            kimlik = ndb_kimligini_normalize_et(satir["NDB_number"])
            if kimlik in ndb_eslemesi.values():
                raise UsdaVeriHatasi(f"sıfır dolgusu sonrası NDB çakışması: {kimlik}")
            ndb_eslemesi[satir["fdc_id"]] = kimlik

        kategoriler = {
            satir["id"]: satir["description"]
            for satir in _arsiv_tablosu(z, taban, "food_category.csv")
        }

        gidalar: dict[str, dict[str, str]] = {}
        for satir in _arsiv_tablosu(z, taban, "food.csv"):
            fdc = satir["fdc_id"]
            if fdc not in ndb_eslemesi:
                continue
            gidalar[fdc] = {
                "food_id": ndb_eslemesi[fdc],
                "name_en": satir["description"].strip(),
                # Türkçe ad Faz 3'ün işidir. Buraya makine çevirisi yazmak,
                # eşlemeyi doğrulanmamış bir tahminle tohumlamak olurdu.
                "name_tr": "",
                "kategori": kategoriler.get(satir["food_category_id"], ""),
            }

        # 36 MB'lık tablo; belleğe alınmaz, akıtılır.
        degerler: dict[str, dict[str, str]] = defaultdict(dict)
        for satir in _arsiv_tablosu(z, taban, "food_nutrient.csv"):
            kolon = BESIN_OGELERI.get(satir["nutrient_id"])
            if kolon is None or satir["fdc_id"] not in gidalar:
                continue
            degerler[satir["fdc_id"]][kolon] = _sayiyi_bicimle(satir["amount"])

    os.makedirs(os.path.dirname(cikti_yolu) or ".", exist_ok=True)
    with open(cikti_yolu, "w", encoding="utf-8", newline="") as fh:
        yazici = csv.DictWriter(fh, fieldnames=list(CIKTI_ALANLARI))
        yazici.writeheader()
        for fdc, gida in sorted(gidalar.items(), key=lambda ikili: ikili[1]["food_id"]):
            olculenler = degerler.get(fdc, {})
            # Hiç ölçülmemiş öge boş kalır; `dict.get` varsayılanı bilerek "".
            yazici.writerow(
                {**gida, **{kolon: olculenler.get(kolon, "") for kolon in BESIN_OGELERI.values()}}
            )
    return len(gidalar)


def _arsivi_indir(hedef: str) -> str:
    os.makedirs(os.path.dirname(hedef) or ".", exist_ok=True)
    if not os.path.exists(hedef):
        print(f"USDA arşivi indiriliyor: {USDA_ZIP_ADRESI}")
        urllib.request.urlretrieve(USDA_ZIP_ADRESI, hedef)
    return hedef


def main(argv: list[str] | None = None) -> int:
    ayrıstirici = argparse.ArgumentParser(description=__doc__)
    ayrıstirici.add_argument("--zip", dest="zip_yolu", help="yerel USDA arşivi")
    ayrıstirici.add_argument(
        "--indir", action="store_true", help="arşivi USDA'dan çek (.tmp/usda/ altına)"
    )
    ayrıstirici.add_argument("--cikti", default=VARSAYILAN_CIKTI)
    args = ayrıstirici.parse_args(argv)

    if not args.zip_yolu and not args.indir:
        ayrıstirici.error("--zip veya --indir verin")
    zip_yolu = args.zip_yolu or _arsivi_indir(".tmp/usda/sr_legacy.zip")

    adet = veri_setini_insa_et(zip_yolu, args.cikti)
    boyut = os.path.getsize(args.cikti)
    print(f"{adet} gıda yazıldı -> {args.cikti} ({boyut:,} bayt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
