"""Görev 20: intolerans seçim listesi (katalog eşlemeli), 422, göç ve en sıkı karar. Yalnız sentetik profiller."""
import json
import sqlite3

import pytest
from pydantic import ValidationError

from scripts.intolerans_goc import ONEK, geri_al, goc
from src.messages import INTOLERANS_MESAJI
from src.models import AileUyesiEkleRequest
from src.quality.food_constraints import resolve_food_constraints
from src.quality.rule_engine import RuleEngine
from src.rules.registry import (
    RuleRegistryError,
    load_food_constraint_registry,
    load_intolerance_options,
    parse_intolerance_options,
)
from tests.test_api import login_with_profile

GRUPLAR = load_food_constraint_registry()["ingredient_groups"]


def _secenek(**ek):
    return {"id": "x", "etiket": "X", "ingredient_groups": ["gluten"], **ek}


def _ham(*secenekler):
    return {"schema_version": 1, "options": list(secenekler)}


def test_liste_yalniz_dogrulanmis_uc_secenek():
    assert list(load_intolerance_options()) == ["laktoz", "gluten_hassasiyeti", "sulfit"]
    assert load_intolerance_options()["gluten_hassasiyeti"]["ingredient_groups"] == ["gluten"]
    assert "Hastalıklar bölümünden seçin" in load_intolerance_options()["gluten_hassasiyeti"]["aciklama"]


@pytest.mark.parametrize("ham", [
    _ham(_secenek(ingredient_groups=[])),
    _ham(_secenek(ingredient_groups=["olmayan_grup"])),
    _ham(_secenek(), _secenek()),
    _ham(_secenek(id="")),
    _ham(),
    {"schema_version": 2, "options": [_secenek()]},
])
def test_sema_hatalari_fail_closed(ham):
    with pytest.raises(RuleRegistryError):
        parse_intolerance_options(ham, GRUPLAR)


def test_liste_disi_deger_422_model_seviyesinde():
    with pytest.raises(ValidationError):
        AileUyesiEkleRequest(ad="Ayse", yas=30, cinsiyet="kadın", intoleranslar=["fruktoz"])
    assert AileUyesiEkleRequest(ad="Ayse", yas=30, cinsiyet="kadın", intoleranslar=["laktoz"]).intoleranslar == ["laktoz"]


def test_liste_disi_deger_api_422_kayit_aninda(client):
    login_with_profile(client, "05001112233", "Test Kisi")
    kotu = client.post("/api/profile/save", json={
        "kullanici_adi": "Test Kisi", "ad": "Ali", "yas": 31, "cinsiyet": "erkek", "intoleranslar": ["fruktoz"],
    })
    assert kotu.status_code == 422
    iyi = client.post("/api/profile/save", json={
        "kullanici_adi": "Test Kisi", "ad": "Ali", "yas": 31, "cinsiyet": "erkek", "intoleranslar": ["laktoz"],
    })
    assert iyi.status_code == 200
    assert client.get("/api/profile/me").json()["profil"]["ana_kullanici"]["intoleranslar"] == ["laktoz"]
    uye = client.post("/api/family/add", json={
        "ad": "Ayse", "yas": 30, "cinsiyet": "kadın", "intoleranslar": ["serbest metin"],
    })
    assert uye.status_code == 422


def test_secenekler_endpointi_listeyi_dondurur(client):
    login_with_profile(client, "05001112234", "Test Kisi")
    govde = client.get("/api/profile/intolerance-options").json()
    assert [s["id"] for s in govde["secenekler"]] == ["laktoz", "gluten_hassasiyeti", "sulfit"]


# ── En sıkı karar kazanır ──

def _kontrol(profil, malzemeler):
    return RuleEngine().check_rules(profil, "Yemek", malzemeler)


def test_gluten_intoleransi_dikkat_celiac_ayrica_kacin():
    ekmek = ["buğday unu"]
    yalniz = _kontrol({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["gluten_hassasiyeti"]}, ekmek)
    assert yalniz["found_risks"] == []
    assert yalniz["found_warnings"] == [INTOLERANS_MESAJI.format(malzeme="gluten hassasiyeti")]
    celiac = _kontrol({"alerjiler": [], "hastaliklar": ["çölyak"]}, ekmek)
    assert celiac["found_risks"]
    ikisi = _kontrol({"alerjiler": [], "hastaliklar": ["çölyak"], "intoleranslar": ["gluten_hassasiyeti"]}, ekmek)
    assert ikisi["found_risks"] == celiac["found_risks"]
    assert ikisi["medical_risk_score"] == 1.0
    assert not any("İntoleransınız" in w for w in ikisi["found_warnings"])


def test_sulfit_alerjisi_ve_intoleransi_kacin():
    urun = ["kuru kayısı"]
    assert _kontrol({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["sulfit"]}, urun)["found_risks"] == []
    assert _kontrol({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["sulfit"]}, urun)["found_warnings"]
    ikisi = _kontrol({"alerjiler": ["sülfit"], "hastaliklar": [], "intoleranslar": ["sulfit"]}, urun)
    assert ikisi["found_risks"] and ikisi["medical_risk_score"] == 1.0
    assert not any("İntoleransınız" in w for w in ikisi["found_warnings"])


def test_laktoz_alerjisi_ve_intoleransi_tek_uyari_siddet_dusmez():
    sut = ["süt"]
    ikisi = _kontrol({"alerjiler": ["laktoz"], "hastaliklar": [], "intoleranslar": ["laktoz"]}, sut)
    sadece_alerji = _kontrol({"alerjiler": ["laktoz"], "hastaliklar": []}, sut)
    assert ikisi["found_risks"] == sadece_alerji["found_risks"]
    assert ikisi["found_warnings"] == sadece_alerji["found_warnings"]
    assert ikisi["medical_risk_score"] == 1.0


def test_kisit_cozucu_gluten_celiac_hard_avoid_dikkat_ile_kesismez():
    fc = resolve_food_constraints({"alerjiler": [], "hastaliklar": ["çölyak"], "intoleranslar": ["gluten_hassasiyeti"]})
    kesin = {t.casefold() for t in fc.hard_avoid_ingredients}
    assert kesin
    assert not kesin & {t.casefold() for t in fc.caution_ingredients}
    assert fc.unresolved_profile_items == ()


def test_cozulemeyen_eski_serbest_metin_fail_closed_kalir():
    fc = resolve_food_constraints({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["fruktoz"]})
    assert "fruktoz" in fc.unresolved_profile_items


# ── Göç ──

def _db(profiller):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE profiles (account_id TEXT PRIMARY KEY, profil_data TEXT)")
    for hesap, veri in profiller.items():
        conn.execute("INSERT INTO profiles VALUES (?, ?)", (hesap, json.dumps(veri, ensure_ascii=False)))
    return conn


def _oku(conn, hesap):
    return json.loads(conn.execute("SELECT profil_data FROM profiles WHERE account_id=?", (hesap,)).fetchone()[0])


def _uye(**alan):
    return {"id": "a1", "ad": "Test", "yas": 30, "cinsiyet": "kadın", **alan}


def test_goc_birebir_eslesen_id_ye_cevrilir_eslesmeyen_notlara_tasinir(tmp_path):
    conn = _db({
        "h1": {"ana_kullanici": _uye(intoleranslar=["Laktoz", "Gluten hassasiyeti"], notlar="eski not"),
               "aile_uyeleri": [_uye(id="b2", intoleranslar=["fruktoz"])]},
        "h2": {"ana_kullanici": _uye(intoleranslar=["sulfit", "histamin"])},
        "h3": {"ana_kullanici": _uye()},
    })
    kuru = goc(conn, apply=False, geri_alma=None)
    assert (kuru["eslesen"], kuru["eslesmeyen"], kuru["degisen_profil"]) == (3, 2, 2)
    assert _oku(conn, "h1")["ana_kullanici"]["intoleranslar"] == ["Laktoz", "Gluten hassasiyeti"]  # kuru: yazmaz

    geri = tmp_path / "geri.json"
    goc(conn, apply=True, geri_alma=geri)
    h1, h2 = _oku(conn, "h1"), _oku(conn, "h2")
    assert h1["ana_kullanici"]["intoleranslar"] == ["laktoz", "gluten_hassasiyeti"]
    assert h1["ana_kullanici"]["notlar"] == "eski not"
    assert h1["aile_uyeleri"][0]["intoleranslar"] == []
    assert h1["aile_uyeleri"][0]["notlar"] == f"{ONEK}fruktoz"   # kaybolmaz
    assert h2["ana_kullanici"]["intoleranslar"] == ["sulfit"]
    assert h2["ana_kullanici"]["notlar"] == f"{ONEK}histamin"
    assert goc(conn, apply=False, geri_alma=None)["degisen_profil"] == 0  # idempotent


def test_goc_geri_alinabilir(tmp_path):
    ilk = {"ana_kullanici": _uye(intoleranslar=["Laktoz", "fruktoz"])}
    conn = _db({"h1": ilk})
    ham = conn.execute("SELECT profil_data FROM profiles").fetchone()[0]
    geri = tmp_path / "geri.json"
    goc(conn, apply=True, geri_alma=geri)
    assert geri_al(conn, geri) == 1
    assert conn.execute("SELECT profil_data FROM profiles").fetchone()[0] == ham
