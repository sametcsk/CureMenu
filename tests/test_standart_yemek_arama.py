"""Standart yemekler aramada (Görev 24b): taslak SAYI DÖNMEZ; onaylı değerler motorla birebir; tuz değişince sodyum değişir;
profil kısıt süzgeci; onay betiği."""
from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path

import pytest
from test_api import login_with_profile

from src import standart_yemek
from src.food_search import ara, ref_coz
from src.standart_yemek import hesapla, yemekler

YEMEKLER = list(yemekler())


def _onayli(yemek_id, **degisim):
    y = copy.deepcopy(next(x for x in YEMEKLER if x["id"] == yemek_id))
    y.update(durum="onayli", onaylayan="Dyt. Test", onay_tarihi="2026-10-08", **degisim)
    return y


@pytest.fixture()
def besin(client, test_db_path, monkeypatch):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    login_with_profile(client, "05558880001", "Standart Yemek")
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    return client


def _onayla(monkeypatch, *onayli):
    """Verilen yemekleri onaylı yapar (diğerleri taslak kalır)."""
    liste = tuple(onayli) + tuple(y for y in YEMEKLER if y["id"] not in {o["id"] for o in onayli})
    monkeypatch.setattr(standart_yemek, "yemekler", lambda: liste)


def _conn(test_db_path):
    c = sqlite3.connect(test_db_path)
    c.row_factory = sqlite3.Row
    return c


def test_taslak_yemekler_gorunmez_sayi_donmez_hepsi(besin, test_db_path):
    c = _conn(test_db_path)
    for y in YEMEKLER:
        for sorgu in (y["ad"], *y["es_adlar"]):
            r = ara(c, sorgu, snapshot=None)  # (HTTP hız sınırı 60/dk: döngü doğrudan)
            assert [s for s in r["sonuclar"] if s["tur"] == "standart_yemek"] == [], sorgu
            assert r["taslak"]["ad"] == y["ad"] and "onayı bekliyor" in r["taslak"]["mesaj"], sorgu
            assert r["eslenemeyen"] is None and not any(s["tur"] == "malzeme" for s in r["sonuclar"]), sorgu  # ham malzemeye düşmez
    http = besin.get("/api/foods/search", params={"q": "mercimek çorbası"}).json()
    assert http["sonuclar"] == [] and http["mesaj"] == http["taslak"]["mesaj"]


def test_onayli_gorunur_degerler_motorla_birebir(besin, test_db_path, monkeypatch):
    menemen = _onayli("menemen")
    _onayla(monkeypatch, menemen)
    r = besin.get("/api/foods/search", params={"q": "menemen"}).json()
    s = r["sonuclar"][0]
    assert s["tur"] == "standart_yemek" and s["ad"] == "Menemen" and r["taslak"] is None
    h = hesapla(_conn(test_db_path), menemen)
    assert (s["kalori"], s["sodyum_mg"], s["potasyum_mg"], s["fosfor_mg"]) == (h["kalori"], h["sodyum_mg"], h["potasyum_mg"], h["fosfor_mg"])
    assert h["durum"] == "tam" and s["yaklasik"] is False and s["onaylayan"] == "Dyt. Test" and s["porsiyon"]["gram"] == 260.0
    assert s["kaynak"].startswith("standart_yemek") and s["standart_yemek_id"] == "menemen"


def test_tuz_satiri_degisince_sodyum_degisir(test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle
    from src.database import _ensure_db

    _ensure_db()
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    c = _conn(test_db_path)
    az, cok = _onayli("menemen"), _onayli("menemen")
    for y, g in ((az, 1.0), (cok, 5.0)):
        for m in y["malzemeler"]:
            if m["ham_ad"] == "tuz":
                m["gram"] = g
    fark = hesapla(c, cok)["sodyum_mg"] - hesapla(c, az)["sodyum_mg"]
    assert fark == pytest.approx(4.0 * 38758.0 / 100.0 * (260.0 / 260.0), abs=0.5)  # 4 g tuz x 38758 mg/100 g (porsiyon çarpanı 1)
    assert hesapla(c, cok)["kalori"] == hesapla(c, az)["kalori"]  # tuz kalori eklemez
    assert hesapla(c, cok)["potasyum_mg"] == pytest.approx(hesapla(c, az)["potasyum_mg"], abs=1.0)  # tuzun kendi K'si (8 mg/100 g) ihmal edilebilir


def test_miktar_adet_ve_gram_carpani(besin, monkeypatch):
    _onayla(monkeypatch, _onayli("menemen"))
    bir = besin.get("/api/foods/search", params={"q": "menemen"}).json()["sonuclar"][0]
    iki = besin.get("/api/foods/search", params={"q": "2 tabak menemen"}).json()["sonuclar"][0]
    yarim = besin.get("/api/foods/search", params={"q": "130 g menemen"}).json()["sonuclar"][0]
    assert iki["kalori"] == pytest.approx(bir["kalori"] * 2, abs=0.2) and iki["porsiyon"]["gram"] == 520.0
    assert yarim["kalori"] == pytest.approx(bir["kalori"] / 2, abs=0.2) and yarim["porsiyon"]["gram"] == 130.0
    assert besin.get("/api/foods/search", params={"q": "99 tabak menemen"}).status_code == 422  # makul sınır


def test_salcali_onayli_yemekte_sodyum_bilinmiyor_politika_aynen(besin, monkeypatch):
    _onayla(monkeypatch, _onayli("kuru_fasulye"))
    s = besin.get("/api/foods/search", params={"q": "kuru fasulye"}).json()["sonuclar"][0]
    assert s["kalori"] and s["potasyum_mg"] and s["sodyum_mg"] is None and "sodyum_mg" in s["bilinmeyen"]
    assert "domates salçası" in s["uyari"]  # nedeni görünür


def test_cozulemeyen_malzemede_yaklasik_alt_sinir_ya_da_bilinmiyor(besin, monkeypatch):
    ezo = next(y for y in YEMEKLER if y["id"] == "ezogelin_corbasi")  # + küçük, düşük enerjili, karşılıksız malzeme
    _onayla(monkeypatch, _onayli("ezogelin_corbasi", malzemeler=[*ezo["malzemeler"], {"ham_ad": "sumak", "gram": 20.0}],
                                 cozulemeyen_malzemeler=["sumak"]), _onayli("tarhana_corbasi"))
    ezo = besin.get("/api/foods/search", params={"q": "ezogelin"}).json()["sonuclar"][0]
    assert ezo["yaklasik"] is True and ezo["alt_sinir"] is True and "sumak" in ezo["uyari"] and ezo["kalori"] is not None
    s = besin.get("/api/foods/search", params={"q": "tarhana"}).json()["sonuclar"][0]  # ana malzeme çözülemedi: değer UYDURULMAZ
    assert (s["kalori"], s["sodyum_mg"], s["potasyum_mg"], s["fosfor_mg"]) == (None, None, None, None) and "bilinmiyor" in s["uyari"]


def test_profil_kisit_suzgeci_onayli_yemek_gosterilmez(client, test_db_path, monkeypatch):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    login_with_profile(client, "05558880002", "Yumurta Alerjik", alerjiler=["yumurta"])
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    _onayla(monkeypatch, _onayli("menemen"), _onayli("cacik"))
    r = client.get("/api/foods/search", params={"q": "menemen"}).json()
    assert r["sonuclar"] == [] and "kısıt" in r["engellenen"]["neden"] and r["mesaj"]  # yumurtalı yemek: gösterilmez
    assert client.get("/api/foods/search", params={"q": "cacık"}).json()["sonuclar"][0]["ad"] == "Cacık"  # yumurtasız yemek görünür


def test_fistik_alerjisi_ve_fistikli_yemek_gosterilmez(client, test_db_path, monkeypatch):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    login_with_profile(client, "05558880003", "Fistik Alerjik", alerjiler=["yer fıstığı"])
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    fistikli = _onayli("cacik", id="fistikli_cacik", ad="Fıstıklı cacık", es_adlar=["fıstıklı cacık"],
                       malzemeler=[{"ham_ad": "yoğurt", "gram": 100}, {"ham_ad": "fıstık ezmesi", "gram": 20}, {"ham_ad": "tuz", "gram": 1}])
    _onayla(monkeypatch, fistikli)
    r = client.get("/api/foods/search", params={"q": "fıstıklı cacık"}).json()
    assert r["sonuclar"] == [] and r["engellenen"]["ad"] == "Fıstıklı cacık"


def test_profilsiz_snapshot_yoksa_onayli_bile_gosterilmez_ref_coz_fail_closed(test_db_path, monkeypatch):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    from src.database import _ensure_db

    _ensure_db()
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    _onayla(monkeypatch, _onayli("menemen"))
    c = _conn(test_db_path)
    r = ara(c, "menemen", snapshot=None)
    assert r["sonuclar"] == [] and r["engellenen"] is not None
    assert ref_coz(c, "s:menemen:1", snapshot=None) is None  # kısıt denetimi yapılamıyorsa değer yok
    assert ref_coz(c, "s:tarhana_corbasi:1", snapshot=object()) is None  # taslak: ref ile bile alınamaz
    assert ref_coz(c, "s:menemen:99", snapshot=object()) is None and ref_coz(c, "s:yok:1", snapshot=object()) is None


def test_butce_taslak_ref_ile_kalem_eklenemez_onayli_eklenir(besin, monkeypatch):
    r = besin.post("/api/budget/snack-preview", json={"ad": "Menemen", "arama_ref": "s:menemen:1"})
    assert r.status_code == 422  # taslak
    _onayla(monkeypatch, _onayli("menemen"))
    r = besin.post("/api/budget/snack-preview", json={"ad": "Menemen", "arama_ref": "s:menemen:1"})
    assert r.status_code == 200, r.text
    assert besin.post("/api/budget/apply-suggestion", json={"oneri_id": r.json()["oneri_id"]}).status_code == 200
    d = besin.get("/api/budget/today").json()
    kalem = next(k for k in d["tuketilen"]["kalemler"] if k["kaynak"] == "atistirmalik")
    assert kalem["kalori"] == pytest.approx(252.5, abs=0.2)  # motor değeri (menemen)


# ── Onay betiği ──
def _kopya(tmp_path):
    hedef = tmp_path / "standart.json"
    hedef.write_text((Path(__file__).resolve().parents[1] / "data" / "standart_yemekler.json").read_text(encoding="utf-8"), encoding="utf-8")
    return hedef


def test_onay_betigi_yalniz_taslagi_onaylar_ve_veriyi_gecerli_tutar(tmp_path):
    from scripts.standart_yemek_onayla import main, onayla
    from src.standart_yemek import StandartYemekHatasi, yukle

    dosya = _kopya(tmp_path)
    assert main(["--id", "simit", "--onaylayan", "Dyt. Test", "--tarih", "2026-10-09", "--dosya", str(dosya)]) == 0
    simit = next(y for y in yukle(dosya) if y["id"] == "simit")
    assert simit["durum"] == "onayli" and simit["onaylayan"] == "Dyt. Test" and simit["onay_tarihi"] == "2026-10-09"
    assert all(y["durum"] == "taslak" for y in yukle(dosya) if y["id"] != "simit")  # diğerleri değişmedi
    with pytest.raises(StandartYemekHatasi):
        onayla(dosya, "simit", "Dyt. Başka")  # tekrar onay yok
    assert main(["--id", "yok", "--onaylayan", "X", "--dosya", str(dosya)]) == 1
    assert main(["--id", "menemen", "--onaylayan", "  ", "--dosya", str(dosya)]) == 1
    assert main(["--id", "menemen", "--onaylayan", "X", "--tarih", "dün", "--dosya", str(dosya)]) == 1
    assert next(y for y in yukle(dosya) if y["id"] == "menemen")["durum"] == "taslak"  # hatalı çağrı dosyayı bozmadı


# ── İnceleme düzeltmeleri (Görev 24b tur 1) ──
def test_birim_porsiyon_tanimiyla_uyusmuyorsa_olceklenmez_uyari_verir(besin, monkeypatch):
    _onayla(monkeypatch, _onayli("mercimek_corbasi"), _onayli("mucver"))
    s = besin.get("/api/foods/search", params={"q": "2 su bardağı mercimek çorbası"}).json()["sonuclar"][0]
    assert s["porsiyon"]["gram"] == 250.0 and s["porsiyon"]["varsayilan"] is True  # 2x ÇARPILMADI (hacim tahmin edilmez)
    assert "uyuşmadığı" in s["uyari"]
    kase = besin.get("/api/foods/search", params={"q": "2 kase mercimek çorbası"}).json()["sonuclar"][0]
    assert kase["porsiyon"]["gram"] == 500.0 and kase["porsiyon"]["varsayilan"] is False  # tanımın birimi: ölçeklenir
    mucver = besin.get("/api/foods/search", params={"q": "2 adet mücver"}).json()["sonuclar"][0]  # tanım: 3 adet (150 g)
    assert mucver["porsiyon"]["gram"] == 100.0  # 2/3 porsiyon


def test_onay_geri_alininca_surec_yeniden_baslamadan_sayi_donmez(besin, tmp_path, monkeypatch):
    import os
    import shutil

    from scripts.standart_yemek_onayla import onayla

    gecici = tmp_path / "standart.json"
    shutil.copy(standart_yemek.VERI_YOLU, gecici)
    monkeypatch.setattr(standart_yemek, "VERI_YOLU", gecici)
    standart_yemek._oku.cache_clear()
    onayla(gecici, "menemen", "Dyt. Test", "2026-10-08")
    assert besin.get("/api/foods/search", params={"q": "menemen"}).json()["sonuclar"][0]["tur"] == "standart_yemek"
    veri = json.loads(gecici.read_text(encoding="utf-8"))
    for y in veri["yemekler"]:
        if y["id"] == "menemen":
            y.update(durum="reddedildi", onaylayan=None, onay_tarihi=None)
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    os.utime(gecici, ns=(1, 2_000_000_000_000_000_000))  # mtime kesin değişsin
    r = besin.get("/api/foods/search", params={"q": "menemen"}).json()
    assert r["sonuclar"] == [] and r["eslenemeyen"]["neden"].startswith("Diyetisyen tarafından reddedildi")  # eski onaylı sayı SIZMAZ


def test_kisit_uyarilari_kayda_yansir(besin, monkeypatch):
    from src import food_search

    _onayla(monkeypatch, _onayli("cacik"))
    monkeypatch.setattr(food_search, "malzeme_kisit_degerlendirmesi", lambda s, t: ([], ["İlaç-besin dikkat: kontrol edin."]))
    s = besin.get("/api/foods/search", params={"q": "cacık"}).json()["sonuclar"][0]
    assert "İlaç-besin dikkat" in s["uyari"]
    monkeypatch.setattr(food_search, "malzeme_kisit_degerlendirmesi", lambda s, t: (["risk"], []))
    r = besin.get("/api/foods/search", params={"q": "cacık"}).json()
    assert r["sonuclar"] == [] and r["engellenen"]


def test_butce_alt_sinir_standart_yemek_degerleri_bilinmiyor_girer(besin, monkeypatch):
    ezo = next(y for y in YEMEKLER if y["id"] == "ezogelin_corbasi")  # karşılıksız sumak: yaklaşık (alt sınır)
    _onayla(monkeypatch, _onayli("ezogelin_corbasi", malzemeler=[*ezo["malzemeler"], {"ham_ad": "sumak", "gram": 20.0}],
                                 cozulemeyen_malzemeler=["sumak"]))
    ara_sonuc = besin.get("/api/foods/search", params={"q": "ezogelin"}).json()["sonuclar"][0]
    assert ara_sonuc["alt_sinir"] is True and ara_sonuc["kalori"] is not None  # aramada alt sınır görünür
    r = besin.post("/api/budget/snack-preview", json={"ad": "Ezogelin", "arama_ref": ara_sonuc["ref"]})
    assert r.status_code == 200, r.text
    assert besin.post("/api/budget/apply-suggestion", json={"oneri_id": r.json()["oneri_id"]}).status_code == 200
    d = besin.get("/api/budget/today").json()
    assert d["tuketilen"]["kalori"] == 0 and d["tuketilen"]["kalori_bilinmeyen_kalem"] == 1 and d["tuketilen"]["alt_sinir"] is True  # sayı GİRMEDİ


def test_onay_betigi_kod_uyusmuyorsa_reddeder(tmp_path):
    import shutil

    from scripts.standart_yemek_excel import surum_kodu
    from scripts.standart_yemek_onayla import main

    dosya = tmp_path / "s.json"
    shutil.copy(standart_yemek.VERI_YOLU, dosya)
    simit = next(y for y in standart_yemek.yukle(dosya) if y["id"] == "simit")
    assert main(["--id", "simit", "--onaylayan", "Dyt. T", "--kod", "yanlis0000000", "--dosya", str(dosya)]) == 1
    assert next(y for y in standart_yemek.yukle(dosya) if y["id"] == "simit")["durum"] == "taslak"
    assert main(["--id", "simit", "--onaylayan", "Dyt. T", "--kod", surum_kodu(simit), "--dosya", str(dosya)]) == 0
