"""Yemek adı arama ucu (Görev 23a-2): deterministik, LLM/ağ yok, sorgu loglanmaz; bilinmiyor 0 değil; ad≠çözülen ad yaklaşık."""
from __future__ import annotations

import json
import socket
from datetime import datetime

import pytest
from test_api import login_with_profile

from src.db.core import get_connection


@pytest.fixture()
def besin(client, test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    login_with_profile(client, "05556660001", "Arama Kullanici")
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    return client


def _ara(client, q, **kw):
    return client.get("/api/foods/search", params={"q": q, **kw})


def test_haslanmis_yumurta_usda_degerleri_porsiyonla_olceklenir(besin):
    r = _ara(besin, "2 adet haşlanmış yumurta").json()
    y = r["sonuclar"][0]
    assert y["tur"] == "yemek" and y["porsiyon"]["metin"] == "2 adet" and y["porsiyon"]["gram"] == 100.0
    assert (y["kalori"], y["sodyum_mg"], y["potasyum_mg"], y["fosfor_mg"]) == (155.0, 124.0, 126.0, 172.0)  # USDA 01129 x 100 g
    assert y["kaynak"] == "usda_sr_legacy_v1" and y["food_id"] == "01129" and y["yaklasik"] is False and y["bilinmeyen"] == []


def test_simit_taslak_sayi_donmez_onay_bekliyor_bilgisi_doner(besin):
    r = _ara(besin, "simit").json()
    assert r["sonuclar"] == [] and r["taslak"]["ad"] == "Simit" and "onayı bekliyor" in r["taslak"]["mesaj"] and r["mesaj"] == r["taslak"]["mesaj"]
    assert r["eslenemeyen"] is None  # artık "eşlenemedi" değil: tanımlı ama onaysız


def test_mercimek_corbasi_1_kase_taslak_ham_mercimek_donmez(besin):
    r = _ara(besin, "1 kase mercimek çorbası").json()
    assert r["sorgu_ozeti"] == {"ad": "mercimek çorbası", "miktar": 1.0, "birim": "kase"}
    assert r["sonuclar"] == [] and r["taslak"]["ad"] == "Mercimek çorbası"  # çiğ mercimek değerleri çorba diye sunulmaz, sayı yok


def test_tarifi_varsa_mercimek_corbasi_tarif_olarak_doner_llm_ise_yaklasik(besin):
    with get_connection() as c:
        c.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, sodyum_mg, potasyum_mg, "
            "besin_kaynagi, aktif, created_at) VALUES ('t1', 'Mercimek Çorbası', 'çorba', '[{\"ad\": \"mercimek\"}]', 'x', '1 kase', 150, NULL, NULL, 'llm_estimate', 1, ?)",
            (datetime.now().isoformat(),),
        )
        c.commit()
    s = _ara(besin, "mercimek çorbası").json()["sonuclar"][0]
    assert s["tur"] == "tarif" and s["yaklasik"] is True and s["kalori"] == 150
    assert s["sodyum_mg"] is None and s["potasyum_mg"] is None and "sodyum_mg" in s["bilinmeyen"]  # 0 değil, bilinmiyor


@pytest.mark.parametrize("q", ["HAŞLANMIŞ YUMURTA", "Haşlanmış Yumurta", "haşlanmış yumurta", "  haşlanmış   yumurta  "])
def test_buyuk_kucuk_ve_i_varyantlari(besin, q):
    assert _ara(besin, q).json()["sonuclar"][0]["ad"] == "haşlanmış yumurta"


def test_buyuk_I_ve_noktali_I_cayda(besin):
    assert _ara(besin, "ŞEKERSİZ ÇAY").json()["sonuclar"][0]["ad"] == "şekersiz çay"
    assert _ara(besin, "Şekersiz Çay 2 bardak").json()["sonuclar"][0]["porsiyon"]["gram"] == 474.0


@pytest.mark.parametrize("q", ["", "   ", "a" * 81])
def test_bos_ya_da_cok_uzun_sorgu_422(besin, q):
    assert _ara(besin, q).status_code == 422


def test_salca_kendi_usda_kaydina_cozulur_domatese_inmez_sodyum_bilinmiyor(besin):
    r = _ara(besin, "domates salçası").json()["sonuclar"][0]
    assert r["ad"] == "domates salçası" and r["cozulen_ad"] is None and r["yaklasik"] is False  # genel ada İNMEZ
    assert r["food_id"] == "11546"  # USDA tomato paste (82 kcal), domates (18) DEĞİL
    assert r["kalori"] == 82.0 and r["potasyum_mg"] == 1014.0
    assert r["sodyum_mg"] is None and "sodyum_mg" in r["bilinmeyen"] and "Sodyum bilinmiyor" in r["uyari"]  # tuzsuz kayıt: 59 mg GÖSTERİLMEZ
    assert r["ref"] == "m:domates salçası:100:v:domates salçası"


def test_dogrudan_eslesen_malzeme_yaklasik_degil(besin):
    r = _ara(besin, "150 g elma").json()["sonuclar"][0]
    assert r["tur"] == "malzeme" and r["yaklasik"] is False and r["porsiyon"] == {"metin": "150 g", "gram": 150.0, "varsayilan": False}
    assert r["potasyum_mg"] is not None and r["cozulen_ad"] is None


def test_usda_olcmedigi_deger_bilinmiyor_sifir_degil(besin):
    with get_connection() as c:
        c.execute("UPDATE core_foods SET potasyum_100g = NULL WHERE food_id = '01129'")
        c.commit()
    y = _ara(besin, "haşlanmış yumurta").json()["sonuclar"][0]
    assert y["potasyum_mg"] is None and "potasyum_mg" in y["bilinmeyen"] and y["fosfor_mg"] == 86.0  # 172 x 50 g


def test_arama_llm_ve_ag_cagirmaz_kaynakta_llm_yok(besin, monkeypatch):
    def yasak(*a, **k):
        raise AssertionError("arama dış ağa çıktı")
    monkeypatch.setattr(socket.socket, "connect", yasak)
    assert _ara(besin, "haşlanmış yumurta").status_code == 200 and _ara(besin, "domates salçası").status_code == 200
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "src" / "food_search.py").read_text(encoding="utf-8").lower()
    for yasak_ifade in ("gemini", "langchain", "openai", "genai", "llm_client", "requests", "httpx", "urllib"):
        assert yasak_ifade not in kaynak.replace("llm_estimate", "")


def test_sorgu_uygulama_loglarina_yazilmaz(besin, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    _ara(besin, "çok özel sorgu metni xyzzy")
    # httpx test istemcisinin kendi "HTTP Request" satırı (URL) hariç: yalnız uygulama günlükleri denetlenir.
    uygulama = [k.getMessage() for k in caplog.records if not k.name.startswith(("httpx", "httpcore"))]
    assert not any("xyzzy" in m for m in uygulama)


def test_ref_sunucuda_yeniden_cozulur_sahte_ref_reddedilir(besin, test_db_path):
    import sqlite3
    from src.food_search import ref_coz

    c = sqlite3.connect(test_db_path)
    ok = ref_coz(c, "y:haslanmis_yumurta:100")
    assert ok["kalori"] == 155.0 and ok["kaynak"] == "usda_sr_legacy_v1"
    assert ref_coz(c, "y:haslanmis_yumurta:999999") is None  # makul gram sınırı
    assert ref_coz(c, "y:yok:100") is None and ref_coz(c, "x:1:2") is None and ref_coz(c, "m:01129") is None
    c.close()


def test_erisim_gunlugu_arama_metnini_gizler():
    import logging
    from src.routers.foods import SorguyuGizle

    kayit = logging.LogRecord("uvicorn.access", logging.INFO, "x", 1, '%s - "%s %s HTTP/%s" %d',
                              ("127.0.0.1:1", "GET", "/api/foods/search?q=diyabet+kurabiyesi", "1.1", 200), None)
    assert SorguyuGizle().filter(kayit) is True
    assert "diyabet" not in kayit.getMessage() and "[gizli]" in kayit.getMessage()
    digeri = logging.LogRecord("uvicorn.access", logging.INFO, "x", 1, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:1", "GET", "/api/budget/today", "1.1", 200), None)
    SorguyuGizle().filter(digeri)
    assert "/api/budget/today" in digeri.getMessage()


def _tarif_ekle(rid, ad, malzemeler, kaynak, kalori=300, detay="{}"):
    with get_connection() as c:
        c.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, sodyum_mg, "
            "besin_kaynagi, besin_detay_json, aktif, created_at) VALUES (?, ?, 'ana yemek', ?, 'x', '1 porsiyon', ?, 100, ?, ?, 1, ?)",
            (rid, ad, json.dumps(malzemeler, ensure_ascii=False), kalori, kaynak, detay, datetime.now().isoformat()),
        )
        c.commit()


def test_kismi_usda_tarifinin_sayisi_yaklasik_bayragi_yoksa_acilmaz(besin):
    _tarif_ekle("t_partial", "Kısmi Pilav", [{"ad": "pirinç"}], "usda_partial_v1")  # yaklaşık bayrağı yok -> sayılar kapalı
    s = _ara(besin, "kısmi pilav").json()["sonuclar"][0]
    assert s["kalori"] is None and s["sodyum_mg"] is None and "kalori" in s["bilinmeyen"]  # alt sınır sayı olarak sunulmaz


def test_alerjik_tarif_aramada_gelmez(client, test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    login_with_profile(client, "05556660002", "Arama Alerjik", alerjiler=["yer fıstığı"])
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    _tarif_ekle("t_fistik", "Fıstıklı Kurabiye", [{"ad": "yer fıstığı"}], "llm_estimate")
    _tarif_ekle("t_temiz", "Fıstıksız Kurabiye", [{"ad": "yulaf"}], "llm_estimate")
    adlar = [x["ad"] for x in _ara(client, "kurabiye").json()["sonuclar"]]
    assert "Fıstıklı Kurabiye" not in adlar and "Fıstıksız Kurabiye" in adlar


def test_tarif_sozcuk_basi_eslesir_alt_dize_degil(besin):
    _tarif_ekle("t_su", "Çorba Sunumu", [{"ad": "mercimek"}], "llm_estimate")
    assert [x for x in _ara(besin, "unu").json()["sonuclar"] if x["tur"] == "tarif"] == []  # "sunumu" içinde alt dize, sözcük başı DEĞİL
    assert len([x for x in _ara(besin, "sun").json()["sonuclar"] if x["tur"] == "tarif"]) == 1


@pytest.mark.parametrize("q", ["99999 g elma", "0 adet elma", "5001 g elma"])
def test_gecersiz_miktar_422(besin, q):
    assert _ara(besin, q).status_code == 422


def test_gram_iki_ondalik_ve_ref_tutarli(besin):
    r = _ara(besin, "1234.567 g elma").json()["sonuclar"][0]
    assert r["porsiyon"]["gram"] == 1234.57


def test_bozuk_ve_kurcalanmis_ref_none_doner_500_degil(besin, test_db_path):
    import sqlite3
    from src.food_search import ref_coz

    c = sqlite3.connect(test_db_path)
    for ref in ("m:yok:100:n:x", "m:domates:100", "m:domates:100:v", "m:domates:abc:n:x", "y:haslanmis_yumurta", "y::", "t:", ":", ""):
        assert ref_coz(c, ref) is None, ref
    assert ref_coz(c, "m:domates:100:v:domates salçası") is None  # ref, sorgu adının çözümüyle uyuşmuyor: kurcalanmış
    saglam = ref_coz(c, "m:domates salçası:100:v:domates salçası")
    assert saglam["yaklasik"] is False and saglam["sodyum_mg"] is None and saglam["kalori"] == 82.0
    assert "100 g" in saglam["uyari"] and "Sodyum bilinmiyor" in saglam["uyari"]  # varsayılan porsiyon + sodyum uyarısı korunur
    c.close()


def test_erisim_gunlugu_kodlanmis_ve_farkli_bicimleri_de_gizler():
    import logging
    from src.routers.foods import SorguyuGizle

    for yol in ("/api/foods/search?q=a%20b", "/api/foods/search?limit=3&q=diyabet", "/api/foods/search?"):
        kayit = logging.LogRecord("uvicorn.access", logging.INFO, "x", 1, '%s - "%s %s HTTP/%s" %d',
                                  ("1.1.1.1:1", "GET", yol, "1.1", 200), None)
        SorguyuGizle().filter(kayit)
        assert "diyabet" not in kayit.getMessage() and "a%20b" not in kayit.getMessage() and "[gizli]" in kayit.getMessage()
