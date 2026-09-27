"""Kurucu kararı 27.09 B3: servis süt ürünü düzeltme script'i (geçici DB; canlı DB'ye dokunmaz)."""
import json
import sqlite3

import pytest

from scripts import fix_recipe_servis_malzemeleri as fix
from scripts.catalog_pipeline import hat
from src.quality.rule_engine import RuleEngine


@pytest.fixture
def db(tmp_path):
    tarifler = {t["recipe_id"]: t for t in hat.fikstur_oku()}
    yol = tmp_path / "t.db"
    conn = sqlite3.connect(yol)
    conn.execute("CREATE TABLE verified_recipes (recipe_id TEXT PRIMARY KEY, malzemeler_json TEXT, hazirlanis TEXT)")
    for d in fix.DUZELTMELER:
        t = tarifler[d["recipe_id"]]
        # Fikstür düzeltilmiş hali taşır (B3 dev DB'de uygulandı); betik düzeltme öncesi halle sınanır.
        once = [m for m in json.loads(t["malzemeler_json"])
                if not (isinstance(m, dict) and m.get("ham_ad") == d["malzeme"]["ham_ad"])]
        conn.execute("INSERT INTO verified_recipes VALUES (?, ?, ?)", (t["recipe_id"], json.dumps(once, ensure_ascii=False),
                                                                     t["hazirlanis"]))
    conn.commit()
    conn.close()
    return yol


def _malzemeler(yol, recipe_id):
    with sqlite3.connect(yol) as conn:
        return json.loads(conn.execute("SELECT malzemeler_json FROM verified_recipes WHERE recipe_id = ?",
                                       (recipe_id,)).fetchone()[0])


def test_dry_run_yazmaz(db):
    once = [_malzemeler(db, d["recipe_id"]) for d in fix.DUZELTMELER]
    sonuc = fix.uygula(str(db))
    assert [p["durum"] for p in sonuc["plan"]] == ["eklenecek", "eklenecek"] and sonuc["guncellenen"] == 0
    assert [_malzemeler(db, d["recipe_id"]) for d in fix.DUZELTMELER] == once


def test_apply_yedekler_ekler_ve_idempotent(db, tmp_path):
    sonuc = fix.uygula(str(db), apply=True, yedek_dizini=str(tmp_path / "yedek"))
    assert sonuc["guncellenen"] == 2 and sonuc["yedek"]
    for d in fix.DUZELTMELER:
        malzemeler = _malzemeler(db, d["recipe_id"])
        assert malzemeler[-1] == d["malzeme"]
    ikinci = fix.uygula(str(db), apply=True, yedek_dizini=str(tmp_path / "yedek"))
    assert [p["durum"] for p in ikinci["plan"]] == ["zaten_var", "zaten_var"] and ikinci["guncellenen"] == 0
    assert ikinci["yedek"] is None
    assert len(_malzemeler(db, fix.DUZELTMELER[0]["recipe_id"])) == len(set(
        json.dumps(m, ensure_ascii=False) for m in _malzemeler(db, fix.DUZELTMELER[0]["recipe_id"])))


def test_hazirlanis_uyusmazsa_atlar(db):
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE verified_recipes SET hazirlanis = 'başka metin' WHERE recipe_id = ?",
                     (fix.DUZELTMELER[1]["recipe_id"],))
    sonuc = fix.uygula(str(db), apply=True, yedek_dizini=str(db.parent / "y"))
    assert [p["durum"] for p in sonuc["plan"]] == ["eklenecek", "hazirlanis_uyusmuyor"]
    assert fix.main(["--db-path", str(db)]) == 1


@pytest.mark.parametrize("alerji", ["süt", "süt alerjisi", "inek sütü proteini"])
def test_eklenen_servis_malzemesi_sut_profilinde_bloke_eder(alerji):
    for d in fix.DUZELTMELER:
        sonuc = RuleEngine().check_rules({"alerjiler": [alerji], "hastaliklar": []}, "", [d["malzeme"]["ad"]],
                                         structured_ingredients=True)
        assert sonuc["found_risks"], (alerji, d["malzeme"]["ad"])


def test_provenans_kaydi_kurucu_kararini_tasir():
    k = fix.PROVENANS_KAYDI
    assert (k["tur"], k["yon"], k["onaylayan"], k["gerekli_uzman"]) == \
        ("tarif_veri_duzeltmesi", "kisitlama", "kurucu", "diyetisyen")
    assert "27.09 B3" in k["gerekce"]
