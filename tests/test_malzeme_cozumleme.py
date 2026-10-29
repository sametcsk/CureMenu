"""Görev 24a: malzemeler genel ada indirgenmez; 72 eşlemenin her biri için karar (b: kendi USDA kaydı / c: bilinmiyor);
sodyum politikası (tuzsuz/analog kayıt: sodyum bilinmiyor); ALERJEN eşleşmeleri DEĞİŞMEDİ (fotoğraf testi)."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KARARLAR = list(csv.DictReader(io.StringIO((ROOT / "data" / "malzeme_esleme_kararlari.csv").read_text(encoding="utf-8"))))
FOTO_YOLU = ROOT / "tests" / "fixtures" / "alerjen_esleme_24a.json"
ALERJILER = ["yer fıstığı", "ceviz", "fındık", "badem", "yumurta", "süt", "laktoz", "gluten", "buğday", "susam", "soya", "balık", "kakao"]


def alerjen_fotografi() -> dict[str, dict[str, bool]]:
    """Her (malzeme adı: hem ham_ad hem katalog adı) x alerji için kural motorunun 'risk bulundu' kararı."""
    from src.quality.rule_engine import RuleEngine

    motor = RuleEngine()
    terimler = sorted({k["ham_ad"] for k in KARARLAR} | {k["harvester_ad"] for k in KARARLAR})
    return {
        t: {a: bool(motor.check_rules({"alerjiler": [a], "hastaliklar": []}, "", [t], structured_ingredients=True)["found_risks"]) for a in ALERJILER}
        for t in terimler
    }


def test_72_eslemenin_karari_ve_dagilimi():
    assert len(KARARLAR) == 72
    assert sum(k["karar"] == "b" for k in KARARLAR) == 60 and sum(k["karar"] == "c" for k in KARARLAR) == 12
    assert all(k["gerekce"] for k in KARARLAR)


@pytest.mark.parametrize("k", KARARLAR, ids=[f"{k['ham_ad']}->{k['karar']}" for k in KARARLAR])
def test_motor_ham_ad_kendi_kaydina_cozulur_ya_da_cozulemez(k):
    from src.quality.measurements import get_measurement_converter
    from src.quality.nutrition import _extract_ingredient_and_amount

    conv = get_measurement_converter()
    ad, _ = _extract_ingredient_and_amount({"ad": k["harvester_ad"], "ham_ad": k["ham_ad"], "miktar": "100 g"}, conv)
    giris = conv.ingredient_map.get(ad)
    if k["karar"] == "b":
        assert ad == k["harita_anahtari"] and giris["status"] == "mapped" and giris["food_name_en"] == k["usda_kaydi"]
        assert ad != k["harvester_ad"].lower() or k["ham_ad"].lower() == k["harvester_ad"].lower()  # katalog (genel) adına inmedi
    else:
        assert giris is None or giris["status"] != "mapped"  # karşılık yok: bilinmiyor (tahmin yok)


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


@pytest.mark.parametrize("k", KARARLAR, ids=[f"{k['ham_ad']}->{k['karar']}" for k in KARARLAR])
def test_arama_ayni_karari_verir(conn, k):
    from src.food_search import ara

    if k["ham_ad"].lower() in ("hindistan cevizi yağı veya zeytinyağı",) or " veya " in k["ham_ad"]:
        pytest.skip("'X veya Y' alternatifi arama sorgusu değildir")
    sonuc = [s for s in ara(conn, k["ham_ad"], limit=20, snapshot=None)["sonuclar"] if s["tur"] in ("malzeme", "yemek")]  # yemek: yemek_eslemeleri.json ayrıca tanımlıysa
    if k["karar"] == "b":
        assert sonuc and sonuc[0]["ad"] == k["harita_anahtari"] and sonuc[0]["cozulen_ad"] is None and sonuc[0]["yaklasik"] is False
        assert sonuc[0]["kalori"] is not None
        if k["sodyum_politikasi"] != "-":
            assert sonuc[0]["sodyum_mg"] is None and "Sodyum bilinmiyor" in sonuc[0]["uyari"]
    else:
        assert all(s["kalori"] is None and s["sodyum_mg"] is None and s["potasyum_mg"] is None for s in sonuc)  # değer UYDURULMAZ


def test_salca_sodyumu_domatesin_degeri_degil_ve_bilinmiyor(conn):
    from src.food_search import ara

    salca = ara(conn, "domates salçası")["sonuclar"][0]
    domates = ara(conn, "domates")["sonuclar"][0]
    assert salca["kalori"] != domates["kalori"] and salca["potasyum_mg"] != domates["potasyum_mg"]  # 82 vs 18 kcal: farklı kayıt
    assert domates["sodyum_mg"] == 5.0 and salca["sodyum_mg"] is None  # 5 mg (domates) ASLA salçaya yazılmaz; salçanınki bilinmiyor


def test_genel_ada_geri_dusme_yok_katalog_kullanilmaz(conn):
    from pathlib import Path as P
    from src.food_search import ara

    kaynak = (P(__file__).resolve().parents[1] / "src" / "food_search.py").read_text(encoding="utf-8")
    assert "IngredientCatalog" not in kaynak  # alerjen kataloğu besin çözümlemesinde YOK
    assert ara(conn, "kaşar peynirli köy kahvaltısı")["sonuclar"] == []  # bir alt dize ("kaşar") ya da kısmi eşleşmeyle bir malzemeye indirilmez
    assert ara(conn, "hindistan cevizli kurabiye")["sonuclar"] == []


def test_tanimli_es_anlamli_kaynaklidir_ve_calisir(conn, monkeypatch):
    from src import food_search
    from src.food_search import ara

    monkeypatch.setattr(food_search, "_es_anlamlilar", lambda: {"yumurta ak": {"ad": "yumurta ak", "hedef": "yumurta beyazı",
                        "gerekce": "aynı ürün", "kaynak": "USDA Egg, white"}})
    r = ara(conn, "yumurta ak")["sonuclar"][0]
    assert r["ad"] == "yumurta beyazı" and r["cozulen_ad"] == "yumurta beyazı" and "tanımlı eş anlamlı" in r["uyari"] and r["yaklasik"] is False

    veri = json.loads((ROOT / "data" / "malzeme_es_anlamlilari.json").read_text(encoding="utf-8"))
    for satir in veri["esanlamlilar"]:  # gerçek tablodaki her satır kaynaklı ve gerekçeli
        assert satir["kaynak"] and satir["gerekce"] and satir["hedef"]


def test_sodyum_politikasi_her_satir_kaynakli_ve_haritada():
    from src.quality.measurements import get_measurement_converter

    esleme = get_measurement_converter().ingredient_map
    veri = json.loads((ROOT / "data" / "malzeme_sodyum_belirsiz.json").read_text(encoding="utf-8"))
    assert len(veri["girisler"]) == 22
    for g in veri["girisler"]:
        assert g["tur"] in veri["turler"] and g["usda_kaydi"] and g["gerekce"]
        assert esleme[g["ad"]]["status"] == "mapped" and esleme[g["ad"]]["food_name_en"].startswith(g["usda_kaydi"][:20])


def test_motor_tarifte_salca_sodyumu_bilinmiyor_kcal_ve_potasyum_gecerli(conn):
    from src.quality.nutrition import calculate_recipe_nutrition

    r = calculate_recipe_nutrition([{"ad": "domates", "ham_ad": "domates salçası", "miktar": "50 g"}, {"ad": "yulaf ezmesi", "miktar": "50 g"}],
                                   porsiyon_sayisi=1, conn=conn)
    assert r.tam_hesaplandi is True and r.sodyum_mg is None and r.besin_detay_json["sodyum_bilinmiyor"] is True
    assert r.kalori > 0 and r.potasyum_mg > 500  # 50 g salça ~507 mg K: domates değil, salça kaydı
    salca = next(d for d in r.malzeme_dokumu if d.malzeme == "domates salçası")
    assert salca.sodyum_mg is None and salca.potasyum_mg == pytest.approx(507.0, abs=0.5)


def test_alerjen_eslesmeleri_degismedi_fotograf():
    """Besin çözümlemesi düzeltmesi alerjen yolunu ETKİLEMEZ: 72 eşlemenin hem ham hem katalog adı x 13 alerji kararı sabit."""
    beklenen = json.loads(FOTO_YOLU.read_text(encoding="utf-8"))
    assert alerjen_fotografi() == beklenen


def test_haritadaki_peynir_ezme_salca_puresi_quark_labne_anahtarlari_siniflandirilmis():
    """Yeni bir eşleme eklenirse sodyum kararı (bilinmiyor politikası YA DA güvenli kayıt) AÇIKÇA verilmek zorunda."""
    import re
    from src.quality.measurements import get_measurement_converter

    veri = json.loads((ROOT / "data" / "malzeme_sodyum_belirsiz.json").read_text(encoding="utf-8"))
    siniflandirilmis = {g["ad"] for g in veri["girisler"]} | {g["ad"] for g in veri["guvenli_kayitlar"]}
    desen = re.compile(r"peynir|ezme|salça|salca|püre|quark|labne")
    siniflanmamis = [k for k, v in get_measurement_converter().ingredient_map.items()
                     if v["status"] == "mapped" and desen.search(k) and k not in siniflandirilmis]
    assert siniflanmamis == [], siniflanmamis
    assert all(g["usda_kaydi"] and g["gerekce"] for g in veri["guvenli_kayitlar"])


def test_es_anlamli_satiri_kaynaksiz_kabul_edilmez():
    from src.food_search import es_anlamlilari_dogrula

    assert es_anlamlilari_dogrula({"esanlamlilar": []}) == {}
    iyi = {"ad": "yumurta ak", "hedef": "yumurta beyazı", "gerekce": "aynı ürün", "kaynak": "USDA Egg, white"}
    assert "yumurta ak" in es_anlamlilari_dogrula({"esanlamlilar": [iyi]})
    for eksik in ("kaynak", "gerekce", "hedef"):
        with pytest.raises(ValueError):
            es_anlamlilari_dogrula({"esanlamlilar": [{**iyi, eksik: ""}]})
