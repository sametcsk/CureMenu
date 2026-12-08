"""Faz 2: USDA SR Legacy anlık görüntüsünün `core_foods` tablosuna yüklenmesi.

İki ayrı araç test edilir:

1. `scripts/build_core_foods_dataset.py` -- USDA arşivini okur, `data/` altına
   normalize edilmiş sabit bir CSV yazar. Tek seferlik ve ağ gerektirir.
2. `scripts/seed_core_foods.py` -- o CSV'yi `core_foods` tablosuna yükler.
   Her kurulumda/dağıtımda çalışır, çevrimdışıdır.

Testlerin hiçbiri 6 MB'lık gerçek arşivi indirmez; her biri kendi küçük
kurgusunu üretir. Ağa bağlı bir test, ağ çöktüğünde klinik veriyi doğrulamayı
bırakır ve bunu fark ettirmez.

Korunan asıl iddia şudur: **eksik besin öğesi sıfır değildir.** USDA'da lif
değeri olmayan 562 gıda vardır; bunlara `0.0` yazmak "bu gıdada lif yok"
demektir ve bu bir uydurmadır. Eksik olan `NULL` kalır.
"""

import csv
import hashlib
import io
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest


USDA_BASE = "FoodData_Central_sr_legacy_food_csv_2018-04/"


def _zip_yaz(yol, tablolar: dict[str, list[list[str]]]) -> str:
    """Testlik minik bir USDA arşivi üretir."""
    with zipfile.ZipFile(yol, "w") as z:
        for ad, satirlar in tablolar.items():
            tampon = io.StringIO()
            csv.writer(tampon, lineterminator="\n").writerows(satirlar)
            z.writestr(USDA_BASE + ad, tampon.getvalue())
    return str(yol)


@pytest.fixture()
def sahte_usda_zip(tmp_path):
    """Üç gıda: biri tam, biri lifsiz/sodyumsuz, biri 4 haneli NDB'li."""
    return _zip_yaz(
        tmp_path / "usda.zip",
        {
            "food.csv": [
                ["fdc_id", "data_type", "description", "food_category_id", "publication_date"],
                ["100", "sr_legacy_food", "Egg, whole, raw, fresh", "1", "2019-04-01"],
                ["200", "sr_legacy_food", "Oats, rolled", "20", "2019-04-01"],
                ["300", "sr_legacy_food", "Olive oil, salad or cooking", "4", "2019-04-01"],
            ],
            "sr_legacy_food.csv": [
                ["fdc_id", "NDB_number"],
                ["100", "1123"],
                ["200", "20038"],
                ["300", "4053"],
            ],
            "food_category.csv": [
                ["id", "code", "description"],
                ["1", "0100", "Dairy and Egg Products"],
                ["4", "0400", "Fats and Oils"],
                ["20", "2000", "Cereal Grains and Pasta"],
            ],
            "food_nutrient.csv": [
                ["id", "fdc_id", "nutrient_id", "amount"],
                # Yumurta -- altı öğenin hepsi var.
                ["1", "100", "1008", "143"],
                ["2", "100", "1003", "12.56"],
                ["3", "100", "1005", "0.72"],
                ["4", "100", "1004", "9.51"],
                ["5", "100", "1079", "0"],
                ["6", "100", "1093", "142"],
                # Yulaf -- lif var, sodyum var.
                ["7", "200", "1008", "389"],
                ["8", "200", "1003", "16.89"],
                ["9", "200", "1005", "66.27"],
                ["10", "200", "1004", "6.9"],
                ["11", "200", "1079", "10.6"],
                ["12", "200", "1093", "2"],
                # Zeytinyağı -- lif ve sodyum ÖLÇÜLMEMİŞ (satır hiç yok).
                ["13", "300", "1008", "884"],
                ["14", "300", "1003", "0"],
                ["15", "300", "1005", "0"],
                ["16", "300", "1004", "100"],
            ],
        },
    )


@pytest.fixture()
def veri_seti(tmp_path, sahte_usda_zip):
    from scripts.build_core_foods_dataset import veri_setini_insa_et

    cikti = tmp_path / "core_foods.csv"
    veri_setini_insa_et(sahte_usda_zip, str(cikti))
    return str(cikti)


def _csv_oku(yol) -> dict[str, dict]:
    with open(yol, encoding="utf-8", newline="") as fh:
        return {satir["food_id"]: satir for satir in csv.DictReader(fh)}


def _bos_db(tmp_path, monkeypatch) -> str:
    import src.database as db
    from src.config import settings

    db_file = tmp_path / "seed.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    monkeypatch.setattr(settings, "CUREMENU_DB_PATH", str(db_file))
    db.reset_db_state()
    db._ensure_db()
    return str(db_file)


@pytest.fixture()
def db_yolu(tmp_path, monkeypatch):
    return _bos_db(tmp_path, monkeypatch)


# --- 1. Veri seti inşası: USDA arşivinden normalize CSV --------------------


def test_veri_seti_her_sr_legacy_gidasi_icin_satir_uretir(veri_seti):
    assert set(_csv_oku(veri_seti)) == {"01123", "20038", "04053"}


def test_ndb_kimligi_bes_haneye_sifir_dolgulanir(veri_seti):
    """Klasik SR biçimi 5 hanedir; 4 haneli ham değer `1123` değil `01123`'tür.

    Karışık uzunluk, eşleme sözlüğünde sessiz ıskalama üretir.
    """
    satirlar = _csv_oku(veri_seti)
    assert "01123" in satirlar
    assert "1123" not in satirlar
    assert all(len(kimlik) == 5 for kimlik in satirlar)


def test_olculmemis_besin_ogesi_bos_kalir_sifir_olmaz(veri_seti):
    """ASIL İDDİA: zeytinyağının lifi ölçülmemiştir, sıfır değildir.

    `0.0` yazmak "bu gıdada lif yok" demektir. Ölçülmemiş olan bilinmiyordur.
    """
    zeytinyagi = _csv_oku(veri_seti)["04053"]
    assert zeytinyagi["lif_100g"] == ""
    assert zeytinyagi["sodyum_100g"] == ""


def test_olculmus_sifir_sifir_olarak_korunur(veri_seti):
    """Bunun tersi de doğru: yumurtanın lifi ÖLÇÜLMÜŞ ve sıfırdır.

    Ölçülmüş sıfırı boşa çevirmek de aynı ölçüde bilgi kaybıdır.
    """
    yumurta = _csv_oku(veri_seti)["01123"]
    assert yumurta["lif_100g"] == "0.0"


def test_makrolar_100g_bazinda_aktarilir(veri_seti):
    yulaf = _csv_oku(veri_seti)["20038"]
    assert yulaf["kalori_100g"] == "389.0"
    assert yulaf["protein_100g"] == "16.89"
    assert yulaf["karbonhidrat_100g"] == "66.27"
    assert yulaf["yag_100g"] == "6.9"


def test_sodyum_mg_olarak_kalir_gram_a_cevrilmez(veri_seti):
    """USDA sodyumu MG verir, kolon adı `_100g` ama birim mg'dir.

    Sessiz bir birim dönüşümü sodyumu 1000 kat yanlış yapardı -- hipertansiyon
    kısıtları bu sayıya bakar.
    """
    assert _csv_oku(veri_seti)["01123"]["sodyum_100g"] == "142.0"


def test_kategori_insan_okunur_olarak_cozulur(veri_seti):
    assert _csv_oku(veri_seti)["01123"]["kategori"] == "Dairy and Egg Products"


def test_ingilizce_ad_korunur_turkce_ad_bos_birakilir(veri_seti):
    """TR eşleme Faz 3'ün işidir. Buraya uydurma bir çeviri yazılmaz."""
    yumurta = _csv_oku(veri_seti)["01123"]
    assert yumurta["name_en"] == "Egg, whole, raw, fresh"
    assert yumurta["name_tr"] == ""


# --- 2. Tohumlama: CSV'den tabloya ----------------------------------------


def test_seed_satirlari_tabloya_yazar(veri_seti, db_yolu):
    from scripts.seed_core_foods import core_foods_yukle

    rapor = core_foods_yukle(veri_seti, db_yolu)

    conn = sqlite3.connect(db_yolu)
    try:
        adet = conn.execute("SELECT COUNT(*) FROM core_foods").fetchone()[0]
    finally:
        conn.close()
    assert adet == 3
    assert rapor.yazilan == 3


def test_seed_eksik_degeri_null_olarak_yazar(veri_seti, db_yolu):
    """CSV'deki boşluk veritabanında da NULL olmalı -- 0.0 değil."""
    from scripts.seed_core_foods import core_foods_yukle

    core_foods_yukle(veri_seti, db_yolu)

    conn = sqlite3.connect(db_yolu)
    try:
        lif, sodyum = conn.execute(
            "SELECT lif_100g, sodyum_100g FROM core_foods WHERE food_id = ?", ("04053",)
        ).fetchone()
    finally:
        conn.close()
    assert lif is None
    assert sodyum is None


def test_seed_iki_kez_calisinca_cogaltmaz(veri_seti, db_yolu):
    """Tohumlama dağıtımda tekrar çalışır; ikinci koşu satırları ikiye katlamamalı."""
    from scripts.seed_core_foods import core_foods_yukle

    core_foods_yukle(veri_seti, db_yolu)
    core_foods_yukle(veri_seti, db_yolu)

    conn = sqlite3.connect(db_yolu)
    try:
        adet = conn.execute("SELECT COUNT(*) FROM core_foods").fetchone()[0]
    finally:
        conn.close()
    assert adet == 3


def test_seed_degisen_degeri_gunceller(veri_seti, db_yolu, tmp_path):
    """USDA bir değeri düzeltirse tohumlama onu taşımalı, eskisini bırakmamalı."""
    from scripts.seed_core_foods import core_foods_yukle

    core_foods_yukle(veri_seti, db_yolu)

    guncel = tmp_path / "guncel.csv"
    with open(veri_seti, encoding="utf-8", newline="") as fh:
        satirlar = list(csv.DictReader(fh))
        basliklar = satirlar[0].keys()
    for satir in satirlar:
        if satir["food_id"] == "20038":
            satir["kalori_100g"] = "401.0"
    with open(guncel, "w", encoding="utf-8", newline="") as fh:
        yazici = csv.DictWriter(fh, fieldnames=list(basliklar))
        yazici.writeheader()
        yazici.writerows(satirlar)

    core_foods_yukle(str(guncel), db_yolu)

    conn = sqlite3.connect(db_yolu)
    try:
        kalori = conn.execute(
            "SELECT kalori_100g FROM core_foods WHERE food_id = ?", ("20038",)
        ).fetchone()[0]
    finally:
        conn.close()
    assert kalori == 401.0


def test_seed_adsiz_satiri_reddeder_ve_hicbir_sey_yazmaz(tmp_path, db_yolu):
    """Bozuk kaynak dosya yarım yüklenmemeli: ya hepsi, ya hiçbiri.

    Yarım dolu bir besin tablosu, eşleşmeyen malzemeyi "bilinmiyor" diye değil
    "yok" diye gösterir; sessizce eksik hesaplanmış tarif üretir.
    """
    from scripts.seed_core_foods import CoreFoodsVeriHatasi, core_foods_yukle

    bozuk = tmp_path / "bozuk.csv"
    bozuk.write_text(
        "food_id,name_en,name_tr,kategori,kalori_100g,protein_100g,"
        "karbonhidrat_100g,yag_100g,lif_100g,sodyum_100g\n"
        "01123,Egg,,Dairy,143.0,12.56,0.72,9.51,0.0,142.0\n"
        "09999,,,,100.0,1.0,1.0,1.0,1.0,1.0\n",
        encoding="utf-8",
    )

    with pytest.raises(CoreFoodsVeriHatasi):
        core_foods_yukle(str(bozuk), db_yolu)

    conn = sqlite3.connect(db_yolu)
    try:
        adet = conn.execute("SELECT COUNT(*) FROM core_foods").fetchone()[0]
    finally:
        conn.close()
    assert adet == 0, "reddedilen dosyadan satır sızdı"


def test_seed_sayisal_olmayan_degeri_reddeder(tmp_path, db_yolu):
    """`yaklasik_100` gibi bir değer sessizce NULL'a düşürülmemeli."""
    from scripts.seed_core_foods import CoreFoodsVeriHatasi, core_foods_yukle

    bozuk = tmp_path / "bozuk2.csv"
    bozuk.write_text(
        "food_id,name_en,name_tr,kategori,kalori_100g,protein_100g,"
        "karbonhidrat_100g,yag_100g,lif_100g,sodyum_100g\n"
        "01123,Egg,,Dairy,yaklasik_100,12.56,0.72,9.51,0.0,142.0\n",
        encoding="utf-8",
    )

    with pytest.raises(CoreFoodsVeriHatasi):
        core_foods_yukle(str(bozuk), db_yolu)


def test_seed_kayitlari_aktif_ve_zaman_damgali_yazar(veri_seti, db_yolu):
    from scripts.seed_core_foods import core_foods_yukle

    core_foods_yukle(veri_seti, db_yolu)

    conn = sqlite3.connect(db_yolu)
    try:
        aktif, olusturma = conn.execute(
            "SELECT aktif, created_at FROM core_foods WHERE food_id = ?", ("01123",)
        ).fetchone()
    finally:
        conn.close()
    assert aktif == 1
    assert olusturma, "created_at boş"


# --- 3. Depoya işlenen anlık görüntünün bütünlüğü -------------------------
#
# Buradaki testler bir tasarımı sürmez; depodaki klinik veriyi kilitler.
# Besin değerleri kod incelemesinde gözden kaçar: 7.793 satırlık bir CSV'de
# tek bir rakamın değişmesi hiçbir gözden geçiricinin fark edeceği bir şey
# değildir. Sağlama toplamı bunu bir test hatasına çevirir.

VERI_SETI_YOLU = Path(__file__).resolve().parent.parent / "data" / "core_foods_usda_sr_legacy.csv"
PROVENANS_YOLU = VERI_SETI_YOLU.with_suffix(".provenance.json")


@pytest.fixture(scope="module")
def provenans() -> dict:
    return json.loads(PROVENANS_YOLU.read_text(encoding="utf-8"))


def test_islenen_veri_seti_provenans_saglamasiyla_uyusur(provenans):
    """Veri değiştiyse provenans kaydı da bilinçli olarak güncellenmelidir."""
    # Provenans özeti CRLF'li (Windows) dosyadan alınmış; depo LF tutar (Linux/CI checkout'u). Satır sonu normalize
    # edilir: içerik bir bayt farklıysa özet yine tutmaz, yalnız platforma bağlı CRLF/LF farkı yok sayılır.
    ham = VERI_SETI_YOLU.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    saglama = hashlib.sha256(ham).hexdigest()
    assert saglama == provenans["sha256"], (
        "core_foods veri seti provenans kaydıyla uyuşmuyor. Veri kasıtlı "
        "değiştiyse build_core_foods_dataset.py'yi çalıştırıp provenansı tazeleyin."
    )


def test_islenen_veri_seti_bilinen_usda_degerlerini_tasir():
    """Dört referans gıda, USDA'nın yayımladığı değerlerle birebir tutmalı.

    Sağlama toplamı dosyanın değişmediğini söyler ama doğru olduğunu söylemez.
    Bu test, ilk üretimin de doğru olduğunu bağımsız olarak sabitler.
    """
    with open(VERI_SETI_YOLU, encoding="utf-8", newline="") as fh:
        satirlar = {satir["food_id"]: satir for satir in csv.DictReader(fh)}

    yumurta = satirlar["01123"]
    assert yumurta["name_en"] == "Egg, whole, raw, fresh"
    assert (yumurta["kalori_100g"], yumurta["protein_100g"]) == ("143.0", "12.56")
    assert yumurta["sodyum_100g"] == "142.0"

    zeytinyagi = satirlar["04053"]
    assert (zeytinyagi["kalori_100g"], zeytinyagi["yag_100g"]) == ("884.0", "100.0")

    domates = satirlar["11529"]
    assert (domates["kalori_100g"], domates["lif_100g"]) == ("18.0", "1.2")


def test_islenen_veri_setinde_olculmemis_ile_sifir_ayri_kalir(provenans):
    """Faz 2'nin asıl kazancı: 562 gıda "lifsiz" değil, "lifi bilinmiyor"."""
    with open(VERI_SETI_YOLU, encoding="utf-8", newline="") as fh:
        satirlar = list(csv.DictReader(fh))

    olculmemis = sum(1 for satir in satirlar if satir["lif_100g"] == "")
    olculmus_sifir = sum(1 for satir in satirlar if satir["lif_100g"] == "0.0")

    assert olculmemis == provenans["olculmemis_sayilari"]["lif_100g"]
    assert olculmus_sifir > 0, "ölçülmüş sıfırlar da boşa çevrilmiş"
    assert len(satirlar) == provenans["satir_sayisi"]


def test_gercek_veri_setinde_potasyum_fosfor_usda_kaydiyla_birebir_olcumsuz_bos():
    """Görev 23a-2: değerler USDA SR Legacy kaydıyla birebir (mg/100 g); USDA ölçmediyse boş (0 DEĞİL)."""
    veri = _csv_oku(VERI_SETI_YOLU)
    beklenen = {  # food_id: (sodyum, potasyum, fosfor)
        "01001": ("643.0", "24.0", "24.0"),     # Butter, salted
        "01123": ("142.0", "138.0", "198.0"),   # Egg, whole, raw, fresh
        "11529": ("5.0", "237.0", "24.0"),      # Tomatoes, red, ripe, raw
        "16069": ("6.0", "677.0", "281.0"),     # Lentils, raw
        "09003": ("1.0", "107.0", "11.0"),      # Apples, raw, with skin
    }
    for food_id, (na, k, p) in beklenen.items():
        satir = veri[food_id]
        assert (satir["sodyum_100g"], satir["potasyum_100g"], satir["fosfor_100g"]) == (na, k, p), food_id
    assert veri["01064"]["potasyum_100g"] == ""  # Greek yogurt (apricot): USDA K ölçmemiş -> bilinmiyor
