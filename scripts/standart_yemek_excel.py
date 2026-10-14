"""Diyetisyen onay dosyası: standart yemekleri Excel'e döker (.tmp/reports/standart_yemekler_onay.xlsx). Görev 24b.

Her yemek AYRI satır bloğudur: bir YEMEK satırı (porsiyon, pişmiş ağırlık, motorun TASLAK HESABI) + malzeme satırları.
"Taslak hesap" kcal/Na/K/P YALNIZ BİLGİDİR: gramajlar onaylanana kadar hiçbir yerde kullanıcıya gösterilmez.
SARI sütunlar diyetisyenin doldurduğu yerlerdir: ONAY (Evet/Düzelt/Hayır) ve DÜZELTME.

    python scripts/standart_yemek_excel.py [--cikti dosya.xlsx] [--db healmenu.db]
Geri okuma: scripts/standart_yemek_excel_oku.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts import _xlsx_min as xlsx  # noqa: E402
from src import standart_yemek  # noqa: E402

VARSAYILAN_CIKTI = ".tmp/reports/standart_yemekler_onay.xlsx"
BASLIKLAR = ["Yemek ID", "Yemek", "Satır", "Malzeme (ham_ad)", "Gram (çiğ/girdi)", "Not", "Porsiyon tanımı", "Porsiyon gram (pişmiş)",
             "Pişmiş toplam gram", "TASLAK HESAP kcal/porsiyon", "TASLAK HESAP Na mg", "TASLAK HESAP K mg", "TASLAK HESAP P mg",
             "Hesap notu", "ONAY (Evet/Düzelt/Hayır)", "DÜZELTME", "Sürüm kodu (DEĞİŞTİRME)"]
GENISLIKLER = [22, 26, 11, 24, 12, 34, 22, 14, 14, 14, 14, 14, 14, 44, 18, 40, 16]
SUTUN = {ad: i for i, ad in enumerate(["id", "ad", "satir", "ham_ad", "gram", "not", "tanim", "pgram", "toplam", "kcal", "na", "k", "p", "hesap", "onay", "duzeltme", "kod"])}
YONERGE = [
    "NASIL DOLDURULUR: Her yemek için YEMEK satırındaki sarı ONAY hücresine Evet / Düzelt / Hayır yazın (açılır liste).",
    "Evet = bu gramajlar ve tuz doğru, yemek aramada GÖRÜNÜR olsun. Evet ile birlikte DÜZELTME yazmayın.",
    "Düzelt = aşağıdaki düzeltmeler uygulanır, yemek yeniden onaya (taslak) döner. Malzeme satırının sarı DÜZELTME hücresine yeni GRAM (sayı) ya da sil yazın.",
    "YEMEK satırının DÜZELTME hücresi: porsiyon_gram=150; pismis_toplam_gram=900; porsiyon_tanimi=1 kase; ekle: şeker=10 (noktalı virgülle ayırın).",
    "Hayır = bu yemek listeden çıkarılsın (reddedildi). TUZ satırını özellikle kontrol edin: gram bilgisi en çok düzeltilecek alandır.",
    "TASLAK HESAP sütunları yalnız bilgidir (USDA, deterministik); 'bilinmiyor' = güvenilir değer yok (değer uydurulmaz).",
]
# Diyetisyenden istenen kaynak değerleri. 'Satır' boş: geri okuyucu bu satırları ATLAR, yanıt elle işlenir (değer + kaynak).
VERI_ISTEKLERI = [
    "VERİ İSTEĞİ — Türk domates/biber salçası için 100 g'daki sodyum (mg) — kaynak (etiket/TürKomp). USDA SR Legacy'de yalnız "
    "tuzsuz salça kaydı var (11546, 59 mg/100 g); bu yüzden salçalı yemeklerde sodyum 'bilinmiyor'. Sarı hücreye: değer; kaynak.",
    "VERİ İSTEĞİ — tarhana için kaynak/etiket değeri gerekli: 100 g'da kcal, sodyum, potasyum, fosfor (mg) — kaynak (etiket/TürKomp). "
    "USDA'da karşılığı yok; tarhana çorbası 'bilinmiyor'. Sarı hücreye: değerler; kaynak.",
]


def surum_kodu(yemek: dict) -> str:
    """Yemeğin içeriğinin kısa özeti: Excel dışa aktarıldıktan sonra yemek değiştiyse geri okuma REDDEDİLİR (eski onay yeni içeriğe geçmesin)."""
    ozet = {k: yemek.get(k) for k in ("ad", "es_adlar", "malzemeler", "porsiyon_gram", "pismis_toplam_gram", "porsiyon_tanimi", "pisirme_notu")}
    return hashlib.sha256(json.dumps(ozet, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def _deger(v):
    return "bilinmiyor" if v is None else v


def hesap_notu(h: dict) -> str:
    parcalar = [f"durum: {h['durum']}"]
    if h["neden"]:
        parcalar.append(h["neden"])
    if h["yaklasik"]:
        parcalar.append(f"yaklaşık (alt sınır); kapsama %{round((h['kapsama'] or 0) * 100)}; çözülemeyen: {', '.join(h['cozulemeyen'])}")
    if h["cozulemeyen"]:
        parcalar.append(f"{', '.join(h['cozulemeyen'])} için kaynak/etiket değeri gerekli")
    if h["sodyum_mg"] is None and h["sodyum_belirsiz"]:
        parcalar.append(f"sodyum bilinmiyor (tuzsuz/analog USDA kaydı: {', '.join(h['sodyum_belirsiz'])})")
    return "; ".join(parcalar)


def sayfa_satirlari(yemekler: list[dict], conn) -> tuple[list[list], dict[str, str]]:
    """(satırlar, liste doğrulama haritası). Başlık satırı 1; yönerge satırları 'Satır' boş (okuyucu atlar)."""
    satirlar: list[list] = [[(b, "baslik") for b in BASLIKLAR]]
    for metin in YONERGE:
        satir = [None] * len(BASLIKLAR)
        satir[SUTUN["ad"]] = (metin, "kalin")
        satirlar.append(satir)
    satirlar.append([None] * len(BASLIKLAR))
    for metin in VERI_ISTEKLERI:
        satir = [None] * len(BASLIKLAR)
        satir[SUTUN["ad"]] = (metin, "kalin")
        satir[SUTUN["duzeltme"]] = (None, "sari")
        satirlar.append(satir)
    satirlar.append([None] * len(BASLIKLAR))
    onay_hucreleri = []
    for y in yemekler:
        h = standart_yemek.hesapla(conn, y)
        s = [None] * len(BASLIKLAR)
        for ad, deger in (("id", y["id"]), ("ad", y["ad"]), ("satir", "YEMEK"), ("tanim", y["porsiyon_tanimi"]), ("pgram", y["porsiyon_gram"]),
                          ("toplam", _deger(y["pismis_toplam_gram"])), ("kcal", _deger(h["kalori"])), ("na", _deger(h["sodyum_mg"])),
                          ("k", _deger(h["potasyum_mg"])), ("p", _deger(h["fosfor_mg"])), ("hesap", f"TASLAK HESAP — {hesap_notu(h)}"),
                          ("kod", surum_kodu(y))):
            s[SUTUN[ad]] = (deger, "gri")
        for ad in ("ham_ad", "gram", "not"):
            s[SUTUN[ad]] = (None, "gri")
        s[SUTUN["onay"]] = (None, "sari")
        s[SUTUN["duzeltme"]] = (None, "sari")
        satirlar.append(s)
        onay_hucreleri.append(f"{xlsx.sutun_harfi(SUTUN['onay'])}{len(satirlar)}")
        for m in y["malzemeler"]:
            s = [None] * len(BASLIKLAR)
            s[SUTUN["id"]], s[SUTUN["ad"]], s[SUTUN["satir"]] = y["id"], y["ad"], "MALZEME"
            s[SUTUN["ham_ad"]], s[SUTUN["gram"]], s[SUTUN["not"]] = m["ham_ad"], m["gram"], m.get("not")
            s[SUTUN["duzeltme"]] = (None, "sari")
            satirlar.append(s)
        satirlar.append([None] * len(BASLIKLAR))
    return satirlar, {" ".join(onay_hucreleri): "Evet,Düzelt,Hayır"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cikti", default=VARSAYILAN_CIKTI)
    ap.add_argument("--db", default="healmenu.db", help="core_foods içeren veritabanı (salt-okunur)")
    ap.add_argument("--dosya", default=str(standart_yemek.VERI_YOLU))
    a = ap.parse_args(argv)
    conn = sqlite3.connect(f"file:{a.db}?mode=ro&immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        yemekler = standart_yemek.yukle(a.dosya)
        satirlar, dogrulama = sayfa_satirlari(yemekler, conn)
    finally:
        conn.close()
    os.makedirs(os.path.dirname(a.cikti) or ".", exist_ok=True)
    xlsx.yaz(a.cikti, satirlar, GENISLIKLER, dogrulama)
    print(f"{len(yemekler)} yemek -> {a.cikti}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
