"""Standart yemek onay Excel'i ve geri okuma (Görev 24b): stdlib xlsx, sarı sütunlar, kuru çalıştırma, ya hep ya hiç."""
from __future__ import annotations

import json
import shutil
import sqlite3
import zipfile
from pathlib import Path

import pytest

from scripts import _xlsx_min as xlsx
from scripts.standart_yemek_excel import SUTUN, sayfa_satirlari, surum_kodu
from scripts.standart_yemek_excel import main as disa_aktar
from scripts.standart_yemek_excel_oku import main as oku_main
from scripts.standart_yemek_excel_oku import planla
from src import standart_yemek

VERI = Path(__file__).resolve().parents[1] / "data" / "standart_yemekler.json"


@pytest.fixture()
def conn(test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle
    from src.database import _ensure_db

    _ensure_db()
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    c = sqlite3.connect(test_db_path)
    c.row_factory = sqlite3.Row
    yield c
    c.close()


@pytest.fixture()
def dosya(tmp_path):
    hedef = tmp_path / "standart.json"
    shutil.copy(VERI, hedef)
    return hedef


def _hucre_degeri(h):
    return h[0] if isinstance(h, tuple) else h


def _excel(conn, tmp_path, dosya):
    satirlar, dogrulama = sayfa_satirlari(standart_yemek.yukle(dosya), conn)
    yol = tmp_path / "onay.xlsx"
    xlsx.yaz(str(yol), satirlar, None, dogrulama)
    return yol


def _doldur(yol, yemek_id, *, onay=None, duzeltme=None, malzeme_duzeltme: dict[str, object] | None = None):
    """Diyetisyen davranışı: sarı hücreleri doldurup kaydeder (okunan satırlar yeniden yazılır)."""
    satirlar = xlsx.oku(str(yol))
    for satir in satirlar:
        if len(satir) <= SUTUN["satir"] or satir[SUTUN["id"]] != yemek_id:
            continue
        while len(satir) <= SUTUN["kod"]:  # Excel boş sondaki hücreleri yazmaz
            satir.append(None)
        if satir[SUTUN["satir"]] == "YEMEK":
            satir[SUTUN["onay"]] = onay
            satir[SUTUN["duzeltme"]] = duzeltme
        elif satir[SUTUN["satir"]] == "MALZEME" and malzeme_duzeltme and satir[SUTUN["ham_ad"]] in malzeme_duzeltme:
            satir[SUTUN["duzeltme"]] = malzeme_duzeltme[satir[SUTUN["ham_ad"]]]
    xlsx.yaz(str(yol), satirlar)


def _durum(dosya, yemek_id):
    return next(y for y in standart_yemek.yukle(dosya) if y["id"] == yemek_id)


# ── xlsx yazıcı/okuyucu ──
def test_xlsx_gidis_donus_metin_sayi_unicode(tmp_path):
    yol = tmp_path / "a.xlsx"
    xlsx.yaz(str(yol), [["Ad", "Gram"], ["şeker & <tuz>", 1.5], [("İ ı ş ğ", "sari"), 10], [None, "x"]])
    satirlar = xlsx.oku(str(yol))
    assert satirlar[1] == ["şeker & <tuz>", 1.5] and satirlar[2] == ["İ ı ş ğ", 10] and satirlar[3] == [None, "x"]


def test_excelin_kaydettigi_paylasilan_dizgi_bicimi_okunur(tmp_path):
    """Excel kaydedince metni sharedStrings'e taşır (t="s"); okuyucu bunu da çözmeli."""
    yol = tmp_path / "excel_kayit.xlsx"
    xlsx.yaz(str(yol), [["a"]])
    with zipfile.ZipFile(yol) as z:
        parcalar = {n: z.read(n) for n in z.namelist()}
    parcalar["xl/sharedStrings.xml"] = ('<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="2" uniqueCount="2">'
                                        '<si><t>Evet</t></si><si><r><t>Dü</t></r><r><t>zelt</t></r></si></sst>').encode()
    parcalar["xl/worksheets/sheet1.xml"] = ('<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                                            '<row r="2"><c r="B2" t="s"><v>0</v></c><c r="C2" t="s"><v>1</v></c><c r="E2"><v>3.5</v></c></row></sheetData></worksheet>').encode()
    with zipfile.ZipFile(yol, "w") as z:
        for n, b in parcalar.items():
            z.writestr(n, b)
    assert xlsx.oku(str(yol))[1] == [None, "Evet", "Düzelt", None, 3.5]


# ── dışa aktarma ──
def test_export_30_blok_sari_sutunlar_taslak_hesap_motorla_ayni(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    yemekler = standart_yemek.yukle(dosya)
    satirlar = xlsx.oku(str(yol))
    yemek_satirlari = [s for s in satirlar if len(s) > SUTUN["satir"] and s[SUTUN["satir"]] == "YEMEK"]
    malzeme_satirlari = [s for s in satirlar if len(s) > SUTUN["satir"] and s[SUTUN["satir"]] == "MALZEME"]
    assert len(yemek_satirlari) == 30 and len(malzeme_satirlari) == sum(len(y["malzemeler"]) for y in yemekler)
    menemen = next(s for s in yemek_satirlari if s[SUTUN["id"]] == "menemen")
    h = standart_yemek.hesapla(conn, next(y for y in yemekler if y["id"] == "menemen"))
    assert (menemen[SUTUN["kcal"]], menemen[SUTUN["na"]], menemen[SUTUN["k"]], menemen[SUTUN["p"]]) == (h["kalori"], h["sodyum_mg"], h["potasyum_mg"], h["fosfor_mg"])
    assert "TASLAK HESAP" in menemen[SUTUN["hesap"]] and menemen[SUTUN["kod"]] == surum_kodu(next(y for y in yemekler if y["id"] == "menemen"))
    tarhana = next(s for s in yemek_satirlari if s[SUTUN["id"]] == "tarhana_corbasi")
    assert tarhana[SUTUN["kcal"]] == "bilinmiyor" and "tarhana" in tarhana[SUTUN["hesap"]]  # değer uydurulmaz


def test_export_onay_ve_duzeltme_sutunlari_sari_ve_acilir_liste(conn, tmp_path, dosya):
    satirlar, dogrulama = sayfa_satirlari(standart_yemek.yukle(dosya), conn)
    yemek_satiri = next(s for s in satirlar if not isinstance(s[SUTUN["satir"]], type(None)) and _hucre_degeri(s[SUTUN["satir"]]) == "YEMEK")
    assert yemek_satiri[SUTUN["onay"]] == (None, "sari") and yemek_satiri[SUTUN["duzeltme"]] == (None, "sari")
    malzeme_satiri = next(s for s in satirlar if s[SUTUN["satir"]] == "MALZEME")
    assert malzeme_satiri[SUTUN["duzeltme"]] == (None, "sari")
    yol = tmp_path / "x.xlsx"
    xlsx.yaz(str(yol), satirlar, None, dogrulama)
    with zipfile.ZipFile(yol) as z:
        assert "FFFFFF00" in z.read("xl/styles.xml").decode()  # sarı dolgu
        sayfa = z.read("xl/worksheets/sheet1.xml").decode()
    assert 'type="list"' in sayfa and "Evet,Düzelt,Hayır" in sayfa and sayfa.count(' s="2"') >= 30 * 2


def test_export_betigi_dosya_uretir(tmp_path, dosya, test_db_path, conn):
    cikti = tmp_path / "o" / "onay.xlsx"
    assert disa_aktar(["--cikti", str(cikti), "--db", test_db_path, "--dosya", str(dosya)]) == 0 and cikti.exists()


def test_veri_istekleri_salca_sodyumu_ve_tarhana_sorulur_okuyucu_atlar(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    satirlar = xlsx.oku(str(yol))
    istekler = [s for s in satirlar if len(s) > SUTUN["ad"] and str(s[SUTUN["ad"]] or "").startswith("VERİ İSTEĞİ")]
    assert len(istekler) == 2 and "salçası için 100 g'daki sodyum" in istekler[0][SUTUN["ad"]] and "tarhana" in istekler[1][SUTUN["ad"]]
    tarhana = next(s for s in satirlar if len(s) > SUTUN["hesap"] and s[SUTUN["id"]] == "tarhana_corbasi" and s[SUTUN["satir"]] == "YEMEK")
    assert "tarhana için kaynak/etiket değeri gerekli" in tarhana[SUTUN["hesap"]]
    for s in istekler:  # diyetisyen sarı hücreyi doldursa da geri okuma etkilenmez (elle işlenir)
        s.extend([None] * (len(SUTUN) - len(s)))
        s[SUTUN["duzeltme"]] = "850; etiket"
    xlsx.yaz(str(yol), satirlar)
    onceki = dosya.read_text(encoding="utf-8")
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--uygula"]) == 0 and dosya.read_text(encoding="utf-8") == onceki


# ── geri okuma ──
def test_kuru_calistirma_yazmaz_uygula_yazar_evet_onaylar(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "menemen", onay="Evet")
    onceki = dosya.read_text(encoding="utf-8")
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--onaylayan", "Dyt. Test"]) == 0
    assert dosya.read_text(encoding="utf-8") == onceki  # KURU ÇALIŞTIRMA: dosya aynı
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--onaylayan", "Dyt. Test", "--tarih", "2026-10-09", "--uygula"]) == 0
    m = _durum(dosya, "menemen")
    assert (m["durum"], m["onaylayan"], m["onay_tarihi"]) == ("onayli", "Dyt. Test", "2026-10-09")
    assert all(y["durum"] == "taslak" for y in standart_yemek.yukle(dosya) if y["id"] != "menemen")


def test_duzelt_gramlari_uygular_yemek_taslakta_kalir_cozulemeyen_yenilenir(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "menemen", onay="Düzelt", duzeltme="porsiyon_gram=130; ekle: sumak=10", malzeme_duzeltme={"tuz": 3, "karabiber": "sil"})
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--uygula"]) == 0
    m = _durum(dosya, "menemen")
    assert m["durum"] == "taslak" and m["onaylayan"] is None and m["porsiyon_gram"] == 130.0
    assert {x["ham_ad"]: x["gram"] for x in m["malzemeler"]}["tuz"] == 3.0 and "karabiber" not in {x["ham_ad"] for x in m["malzemeler"]}
    assert m["cozulemeyen_malzemeler"] == ["sumak"]  # eklenen malzeme haritada yok -> güncellendi


def test_duzelt_onayli_yemegi_taslaga_dondurur(conn, tmp_path, dosya):
    from scripts.standart_yemek_onayla import onayla

    onayla(dosya, "cacik", "Dyt. Test", "2026-10-08")
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "cacik", onay="Düzelt", malzeme_duzeltme={"tuz": 1})
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--uygula"]) == 0
    c = _durum(dosya, "cacik")
    assert c["durum"] == "taslak" and c["onaylayan"] is None  # içerik değişti: yeniden onay


def test_hayir_reddeder(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "simit", onay="Hayır")
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--uygula"]) == 0
    assert _durum(dosya, "simit")["durum"] == "reddedildi"


@pytest.mark.parametrize("kwargs,aciklama", [
    ({"onay": "Evet", "duzeltme": "porsiyon_gram=100"}, "evet+düzeltme"),
    ({"onay": "Evet", "malzeme_duzeltme": {"tuz": 2}}, "evet+malzeme düzeltmesi"),
    ({"onay": "Belki"}, "geçersiz onay"),
    ({"onay": "Düzelt"}, "düzelt ama düzeltme yok"),
    ({"onay": "Düzelt", "malzeme_duzeltme": {"tuz": -3}}, "negatif gram"),
    ({"onay": "Düzelt", "malzeme_duzeltme": {"tuz": "çok"}}, "sayı değil"),
    ({"onay": "Düzelt", "malzeme_duzeltme": {"tuz": "sil"}}, "tuz silinemez"),
    ({"onay": "Düzelt", "duzeltme": "bilinmeyen_alan=5"}, "bilinmeyen anahtar"),
    ({"onay": "Düzelt", "duzeltme": "porsiyon_gram=99999"}, "porsiyon > pişmiş toplam"),
    ({"onay": None, "duzeltme": "porsiyon_gram=100"}, "onaysız düzeltme"),
])
def test_hatali_excel_hicbir_sey_yazilmaz_ya_hep_ya_hic(conn, tmp_path, dosya, capsys, kwargs, aciklama):
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "simit", onay="Evet")  # GEÇERLİ bir onay da var: hata yüzünden o da YAZILMAMALI
    _doldur(yol, "menemen", **kwargs)
    onceki = dosya.read_text(encoding="utf-8")
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--onaylayan", "Dyt. Test", "--uygula"]) == 1, aciklama
    assert dosya.read_text(encoding="utf-8") == onceki, aciklama
    assert "HİÇBİR ŞEY YAZILMADI" in capsys.readouterr().err


def test_evet_icin_onaylayan_zorunlu(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "simit", onay="Evet")
    assert oku_main(["--excel", str(yol), "--dosya", str(dosya), "--uygula"]) == 1
    assert _durum(dosya, "simit")["durum"] == "taslak"


def test_eski_excel_surum_kodu_uyusmuyorsa_reddedilir(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    _doldur(yol, "simit", onay="Evet")
    veri = json.loads(dosya.read_text(encoding="utf-8"))
    for y in veri["yemekler"]:
        if y["id"] == "simit":
            y["malzemeler"][0]["gram"] = 999  # dışa aktarımdan SONRA yemek değişti
    dosya.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    yemekler = standart_yemek.yukle(dosya)
    _yeni, _plan, hatalar = planla(xlsx.oku(str(yol)), yemekler, "Dyt. Test", None)
    assert any("Excel güncel değil" in h for h in hatalar)


def test_yinelenen_yemek_satiri_hata_sayilir(conn, tmp_path, dosya):
    yol = _excel(conn, tmp_path, dosya)
    satirlar = xlsx.oku(str(yol))
    ilk = next(s for s in satirlar if len(s) > SUTUN["satir"] and s[SUTUN["satir"]] == "YEMEK" and s[SUTUN["id"]] == "simit")
    satirlar.append(list(ilk))
    xlsx.yaz(str(yol), satirlar)
    _yeni, _plan, hatalar = planla(xlsx.oku(str(yol)), standart_yemek.yukle(dosya), "Dyt. T", None)
    assert any("yinelenen" in h for h in hatalar)


def test_surum_kodu_ad_ve_es_adlari_da_kapsar():
    y = {"ad": "A", "es_adlar": ["a"], "malzemeler": [], "porsiyon_gram": 1, "pismis_toplam_gram": 2, "porsiyon_tanimi": "1 adet", "pisirme_notu": "x"}
    assert surum_kodu(y) != surum_kodu({**y, "ad": "B"}) and surum_kodu(y) != surum_kodu({**y, "es_adlar": ["b"]})
