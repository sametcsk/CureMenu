"""Görev 20: intolerans seçim listesi (katalog eşlemeli), 422, göç ve en sıkı karar. Yalnız sentetik profiller."""
import copy
import json
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError

from scripts.intolerans_goc import ONEK, TMP_DIZINI, geri_al, goc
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

@pytest.fixture()
def geri_dosyasi():
    """Geri alma dosyası PHI içerir: yalnız .tmp/ altında üretilir ve test sonunda silinir."""
    klasor = TMP_DIZINI / "test_goc"
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"{uuid.uuid4().hex}.json"
    yield yol
    yol.unlink(missing_ok=True)


GRUPLAR = load_food_constraint_registry()["ingredient_groups"]


def _secenek(**ek):
    return {"id": "x", "etiket": "X", "ingredient_groups": ["gluten"], **ek}


def _ham(*secenekler):
    return {"schema_version": 1, "options": list(secenekler)}


def test_liste_yalniz_dogrulanmis_uc_secenek():
    assert list(load_intolerance_options()) == ["laktoz", "gluten_hassasiyeti", "sulfit", "fruktoz_kalitsal", "fruktoz_emilim", "fruktoz", "histamin", "fodmap", "kafein"]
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
        AileUyesiEkleRequest(ad="Ayse", yas=30, cinsiyet="kadın", intoleranslar=["kimyon_hassasiyeti"])
    assert AileUyesiEkleRequest(ad="Ayse", yas=30, cinsiyet="kadın", intoleranslar=["laktoz"]).intoleranslar == ["laktoz"]


def test_liste_disi_deger_api_422_kayit_aninda(client):
    login_with_profile(client, "05001112233", "Test Kisi")
    kotu = client.post("/api/profile/save", json={
        "kullanici_adi": "Test Kisi", "ad": "Ali", "yas": 31, "cinsiyet": "erkek", "intoleranslar": ["kimyon_hassasiyeti"],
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
    assert [s["id"] for s in govde["secenekler"]] == ["laktoz", "gluten_hassasiyeti", "sulfit", "fruktoz_kalitsal", "fruktoz_emilim", "fruktoz", "histamin", "fodmap", "kafein"]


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
    fc = resolve_food_constraints({"alerjiler": [], "hastaliklar": [], "intoleranslar": ["kimyon_hassasiyeti"]})
    assert "kimyon_hassasiyeti" in fc.unresolved_profile_items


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


def test_goc_birebir_eslesen_id_ye_cevrilir_eslesmeyen_notlara_tasinir(geri_dosyasi):
    conn = _db({
        "h1": {"ana_kullanici": _uye(intoleranslar=["Laktoz", "Gluten hassasiyeti"], notlar="eski not"),
               "aile_uyeleri": [_uye(id="b2", intoleranslar=["kimyon_hassasiyeti"])]},
        "h2": {"ana_kullanici": _uye(intoleranslar=["sulfit", "ananas_hassasiyeti"])},
        "h3": {"ana_kullanici": _uye()},
    })
    kuru = goc(conn, apply=False, geri_alma=None)
    assert (kuru["eslesen"], kuru["eslesmeyen"], kuru["degisen_profil"]) == (3, 2, 2)
    assert _oku(conn, "h1")["ana_kullanici"]["intoleranslar"] == ["Laktoz", "Gluten hassasiyeti"]  # kuru: yazmaz

    geri = geri_dosyasi
    goc(conn, apply=True, geri_alma=geri)
    h1, h2 = _oku(conn, "h1"), _oku(conn, "h2")
    assert h1["ana_kullanici"]["intoleranslar"] == ["laktoz", "gluten_hassasiyeti"]
    assert h1["ana_kullanici"]["notlar"] == "eski not"
    assert h1["aile_uyeleri"][0]["intoleranslar"] == []
    assert h1["aile_uyeleri"][0]["notlar"] == f"{ONEK}kimyon_hassasiyeti"   # kaybolmaz
    assert h2["ana_kullanici"]["intoleranslar"] == ["sulfit"]
    assert h2["ana_kullanici"]["notlar"] == f"{ONEK}ananas_hassasiyeti"
    assert goc(conn, apply=False, geri_alma=None)["degisen_profil"] == 0  # idempotent


def test_goc_geri_alinabilir(geri_dosyasi):
    ilk = {"ana_kullanici": _uye(intoleranslar=["Laktoz", "kimyon_hassasiyeti"])}
    conn = _db({"h1": ilk})
    ham = conn.execute("SELECT profil_data FROM profiles").fetchone()[0]
    geri = geri_dosyasi
    goc(conn, apply=True, geri_alma=geri)
    assert geri_al(conn, geri) == 1
    assert conn.execute("SELECT profil_data FROM profiles").fetchone()[0] == ham


def test_goc_bozuk_json_sayilir_ve_dokunulmaz():
    conn = _db({"h1": {"ana_kullanici": _uye(intoleranslar=["Laktoz"])}})
    conn.execute("INSERT INTO profiles VALUES ('bozuk', '{bozuk json')")
    kuru = goc(conn, apply=False, geri_alma=None)
    assert kuru["bozuk_json"] == 1 and kuru["degisen_profil"] == 1
    assert conn.execute("SELECT profil_data FROM profiles WHERE account_id='bozuk'").fetchone()[0] == "{bozuk json"


def test_geri_alma_dosyasi_tmp_disina_yazilmaz(tmp_path, monkeypatch):
    # `--basetemp=.tmp/...` (CI) ile tmp_path zaten `.tmp/` altında kalır; izinli dizin test içinde ayrı bir alt dizine
    # kurulur, böylece "dışarıda" olma koşulu pytest'in geçici dizin konumundan bağımsızdır.
    monkeypatch.setattr("scripts.intolerans_goc.TMP_DIZINI", (tmp_path / "izinli").resolve())
    conn = _db({"h1": {"ana_kullanici": _uye(intoleranslar=["Laktoz"])}})
    with pytest.raises(SystemExit):
        goc(conn, apply=True, geri_alma=tmp_path / "geri.json")
    assert _oku(conn, "h1")["ana_kullanici"]["intoleranslar"] == ["Laktoz"]  # hiçbir şey yazılmadı
    assert not (tmp_path / "geri.json").exists()


def test_always_review_kurali_intolerans_kararini_dusurmez(monkeypatch):
    """Kanıtsız always_review tetiği aynı gruptaki intolerans Dikkat'ini bastırmaz; karar en az Dikkat kalır."""
    import src.quality.rule_engine as motor

    kayit = copy.deepcopy(load_food_constraint_registry())
    kayit["profile_rules"].append({
        "rule_id": "test-review-gluten:v1", "profile_field": "hastaliklar", "profile_aliases": ["testhastalik"],
        "ingredient_group": "gluten", "catalog_conditions": [], "outcome": "caution", "always_review": True,
        "message": "Test inceleme uyarısı.", "cross_field_aliases": {}, "cross_field_message": "",
    })
    monkeypatch.setattr(motor, "load_food_constraint_registry", lambda: kayit)
    profil = {"alerjiler": [], "hastaliklar": ["testhastalik"], "intoleranslar": ["gluten_hassasiyeti"]}
    ekmek = RuleEngine().check_rules(profil, "Ekmek", ["buğday unu"])
    assert ekmek["found_risks"] == [] and ekmek["found_warnings"]
    assert ekmek["medical_risk_score"] >= 0.4
    # kanıt var: grup kuralın kendi uyarısıyla karşılanır (metin tekilleşir), karar Dikkat'te kalır
    assert "Test inceleme uyarısı." in ekmek["found_warnings"]
    # içerik gluten içermiyorsa always_review uyarısı yine de çıkar (karar Dikkat'in altına düşmez)
    pirinc = RuleEngine().check_rules(profil, "Pilav", ["pirinç"])
    assert pirinc["found_warnings"] and pirinc["medical_risk_score"] >= 0.4


_BASLANGIC = """
import sys
from pathlib import Path
import src.rules.registry as r
r.INTOLERANCE_OPTIONS_PATH = Path(sys.argv[1])
r.load_intolerance_options.cache_clear()
import api
"""


def _api_ac(dosya, tmp_path):
    env = {**__import__("os").environ, "CUREMENU_DB_PATH": str(tmp_path / "t.db")}
    return subprocess.run([sys.executable, "-c", _BASLANGIC, str(dosya)], capture_output=True, text=True,
                          env=env, timeout=120, cwd=Path(__file__).resolve().parents[1])


def test_bozuk_secenek_dosyasiyla_uygulama_acilmaz(tmp_path):
    bozuk = tmp_path / "bozuk.json"
    bozuk.write_text(json.dumps(_ham(_secenek(ingredient_groups=[]))), encoding="utf-8")
    sonuc = _api_ac(bozuk, tmp_path)
    assert sonuc.returncode != 0 and "RuleRegistryError" in sonuc.stderr


def test_gecerli_secenek_dosyasiyla_uygulama_acilir(tmp_path):
    gecerli = Path(__file__).resolve().parents[1] / "src" / "rules" / "intolerance_options.json"
    sonuc = _api_ac(gecerli, tmp_path)
    assert sonuc.returncode == 0, sonuc.stderr[-500:]
