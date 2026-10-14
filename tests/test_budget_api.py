"""Günlük bütçe uç noktaları (Görev 23a ADIM 4). Sentetik profiller; LLM çağrılırsa test kırılır."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from conftest import SABIT_GUN
from test_api import login_with_profile

from src.db.artifacts import artifact_getir, artifact_kaydet
from src.db.core import get_connection

pytestmark = pytest.mark.usefixtures("sabit_saat")

HAFTA = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
BUGUN = SABIT_GUN
GUN = BUGUN.weekday()


def _plan() -> dict:
    ogunler = {"breakfast": "Menemen", "lunch": "Tavuk Pilav", "dinner": "Fırın Tavuk"}
    return {
        "days": [
            {"day": g, **ogunler, "meal_details": {k: {"name": v, "ingredients": ["x"]} for k, v in ogunler.items()}}
            for g in HAFTA
        ],
        "summary": "test",
    }


def _tarif(recipe_id: str, ad: str, kategori: str, malzemeler: list[str], kalori: float, sodyum: float | None,
           icerik_kaynagi: str = "uzman") -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, protein_g, "
            "karbonhidrat_g, yag_g, sodyum_mg, icerik_kaynagi, created_at) VALUES (?, ?, ?, ?, 'Adım 1.', '1 porsiyon', ?, 10, 20, 5, ?, ?, ?)",
            (recipe_id, ad, kategori, json.dumps(malzemeler, ensure_ascii=False), kalori, sodyum, icerik_kaynagi, datetime.now().isoformat()),
        )
        conn.commit()


def _hazirla(client, telefon: str, ad: str, **profil) -> None:
    login_with_profile(client, telefon, ad, ad=ad, yas=30, cinsiyet="kadın", **profil)
    kayit = client.post("/api/profile/save", json={
        "kullanici_adi": ad, "ad": ad, "yas": 30, "cinsiyet": "kadın", "boy": 165, "kilo": 60, "aktivite_duzeyi": "orta",
        "hastaliklar": profil.get("hastaliklar") or [], "alerjiler": profil.get("alerjiler") or [], "ilaclar": profil.get("ilaclar") or [],
    })
    assert kayit.status_code == 200, kayit.text
    artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": _plan()}, ensure_ascii=False))
    _tarif("r_kahvalti", "Menemen", "kahvaltı", ["yumurta", "domates"], 500.0, None)
    _tarif("r_ogle", "Tavuk Pilav", "ana yemek", ["tavuk", "pirinç"], 700.0, 600.0)
    _tarif("r_aksam", "Fırın Tavuk", "ana yemek", ["tavuk", "patates"], 600.0, 800.0)


def _yedim(client, ogun: str) -> None:
    r = client.put("/api/weekly-plan/meal-status", json={"gun": GUN, "ogun": ogun, "durum": "yedim"})
    assert r.status_code == 200, r.text


def _hedef_kcal(client) -> float:
    return client.get("/api/budget/today").json()["hedef"]["kcal"]


@pytest.fixture(autouse=True)
def _llm_yasak(monkeypatch):
    """Bütçe motoru LLM çağırmaz: model istemcisi kurulursa test kırılır."""
    def _yasak(*a, **k):
        raise AssertionError("bütçe motoru LLM'e gitti")

    monkeypatch.setattr("src.llm.build_llm", _yasak)
    monkeypatch.setattr("src.llm.invoke_with_model_fallback", _yasak)


# ── Bugün ──


def test_bugun_hedef_tuketim_ve_bilinmeyen_sodyum(client):
    _hazirla(client, "5554440001", "Butce Bir")
    _yedim(client, "breakfast")  # Menemen: sodyum bilinmiyor
    _yedim(client, "lunch")  # Tavuk Pilav: 700 kcal, 600 mg
    d = client.get("/api/budget/today").json()
    assert d["hedef"]["kcal"] > 1000 and d["hedef"]["sodyum_mg_ust"]["deger"] == 2000
    assert d["tuketilen"]["kalori"] == 1200 and d["tuketilen"]["sodyum_mg"] == 600
    assert d["tuketilen"]["sodyum_bilinmeyen_kalem"] == 1 and d["tuketilen"]["alt_sinir"] is True
    assert d["planlanan_kalan"]["kalori"] == 600
    assert d["potasyum"]["durum"] == "bilinmiyor" and d["eklenmis_seker"]["durum"] == "bilinmiyor"
    assert d["hedef"]["tablo_durumu"].startswith("taslak") and d["hedef"]["sodyum_mg_ust"]["taslak"] is True


def test_kbh_kalori_hedefi_yok_sodyum_siniri_var_ve_onizleme_yalniz_bilgi(client):
    _hazirla(client, "5554440002", "Butce KBH", hastaliklar=["kronik böbrek hastalığı"])
    d = client.get("/api/budget/today").json()
    assert d["hedef"]["kcal"] is None and "hekim/diyetisyen" in d["hedef"]["kcal_mesaj"]
    assert d["hedef"]["sodyum_mg_ust"]["deger"] == 2000 and d["hedef"]["potasyum_mg_ust"]["deger"] is None
    s = client.post("/api/budget/snack-preview", json={"ad": "Cips", "kalori": 300, "sodyum_mg": 600}).json()
    assert s["tur"] == "bilgi" and s["neden"] == "kalori_hedefi_yok" and s["degisiklikler"] == []


# ── Önizleme / uygulama ──


def _plani_oku(telefon: str) -> str:
    return artifact_getir(telefon, "kendim", "weekly_plan")["data_json"]


def test_onizleme_plani_degistirmez_onayla_porsiyon_kuculur_bir_kez_uygulanir(client):
    telefon = "5554440003"
    _hazirla(client, telefon, "Butce Uc")
    _yedim(client, "breakfast")
    _yedim(client, "lunch")
    k = _hedef_kcal(client)
    plan_once = _plani_oku(telefon)
    s = client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": k - 1800 + 100, "sodyum_mg": 50}).json()
    assert s["tur"] == "porsiyon_kucult" and 0.70 <= s["degisiklikler"][0]["yeni_oran"] < 1.0
    # Onaysız hiçbir şey değişmez.
    assert _plani_oku(telefon) == plan_once
    d = client.get("/api/budget/today").json()
    assert d["tuketilen"]["kalori"] == 1200 and d["planlanan_kalan"]["kalori"] == 600
    # Onay: porsiyon küçülür, kalem eklenir; ikinci uygulama reddedilir.
    r = client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]})
    assert r.status_code == 200 and r.json()["uygulandi"] is True
    d2 = client.get("/api/budget/today").json()
    assert d2["planlanan_kalan"]["kalori"] < 600 and d2["tuketilen"]["kalori"] == pytest.approx(1200 + (k - 1800 + 100))
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 409


def test_suresi_dolan_oneri_reddedilir(client):
    _hazirla(client, "5554440004", "Butce Dort")
    dun = (BUGUN - timedelta(days=1)).isoformat()
    s = client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": 100, "sodyum_mg": 10, "tarih": dun}).json()
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 410


def test_baska_hesabin_onerisi_uygulanamaz(client):
    _hazirla(client, "5554440005", "Butce Bes A")
    s = client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": 100, "sodyum_mg": 10}).json()
    _hazirla(client, "5554440006", "Butce Bes B")
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 404


def test_plan_degisirse_oneri_gecersiz(client):
    telefon = "5554440007"
    _hazirla(client, telefon, "Butce Yedi")
    _yedim(client, "breakfast")
    _yedim(client, "lunch")
    k = _hedef_kcal(client)
    s = client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": k - 1800 + 100, "sodyum_mg": 50}).json()
    plan = _plan()
    plan["days"][GUN]["dinner"] = "Başka Akşam"
    plan["days"][GUN]["meal_details"]["dinner"] = {"name": "Başka Akşam", "ingredients": ["x"]}
    artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False))
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 409


def test_asim_ertesi_gun_hedefini_degistirmez(client):
    _hazirla(client, "5554440008", "Butce Sekiz")
    k = _hedef_kcal(client)
    s = client.post("/api/budget/snack-preview", json={"ad": "Pasta", "kalori": k + 900, "sodyum_mg": 10}).json()
    assert s["tur"] == "bilgi" and s["degisiklikler"] == [] and s["telafi_onerilmez"] is True
    client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]})  # yalnız kaydeder
    yarin = (BUGUN + timedelta(days=1)).isoformat()
    d = client.get("/api/budget/today", params={"tarih": yarin}).json()
    assert d["hedef"]["kcal"] == k and d["tuketilen"]["kalori"] == 0
    assert client.get("/api/budget/today").json()["asim"]["kalori"] > 0  # bugünün aşımı yalnız bilgi


def _yemek_degistirme_senaryosu(client, telefon: str, ad: str, **profil) -> tuple[float, dict]:
    _hazirla(client, telefon, ad, **profil)
    # Daha hafif adaylar: biri güvenli, biri statin ile greyfurt içeriyor (ilaç-besin kuralı).
    _tarif("r_hafif", "Sebze Yemeği", "ana yemek", ["kabak", "havuç"], 250.0, 100.0)
    _tarif("r_greyfurt", "Greyfurtlu Tavuk", "ana yemek", ["tavuk", "greyfurt"], 300.0, 100.0)
    _yedim(client, "breakfast")
    _yedim(client, "lunch")
    k = _hedef_kcal(client)
    return k, client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": k - 1800 + 300, "sodyum_mg": 10}).json()


def test_hafif_yemek_onerilir_onayla_plan_degisir(client):
    telefon = "5554440009"
    _, s = _yemek_degistirme_senaryosu(client, telefon, "Butce Dokuz")
    assert s["tur"] == "yemek_degistir"
    assert s["degisiklikler"][0]["yeni_recipe_id"] == "r_greyfurt"  # ilaçsız profilde en büyük sığan aday
    assert "Fırın Tavuk" in _plani_oku(telefon)
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 200
    gun = json.loads(_plani_oku(telefon))["plan"]["days"][GUN]
    assert gun["meal_details"]["dinner"]["name"] == "Greyfurtlu Tavuk"


def test_ilac_kuralina_takilan_yemek_asla_onerilmez(client):
    _, s = _yemek_degistirme_senaryosu(client, "5554440010", "Butce On", ilaclar=["atorvastatin"])
    assert s["tur"] == "yemek_degistir"
    assert s["degisiklikler"][0]["yeni_recipe_id"] == "r_hafif"  # greyfurtlu aday elendi, güvenli olan kaldı


def test_guvenlik_kontrolu_kapatilirsa_greyfurtlu_yemek_onerilir_mutasyon(client, monkeypatch):
    """Duyarlılık kanıtı: denetim etkisizleşince aynı senaryoda ilaç kuralına takılan yemek ÖNERİLİR (yani test gerçek bir kapıyı ölçüyor)."""
    monkeypatch.setattr(
        "src.routers.budget._denetim_sonucu",
        lambda snapshot, model: {"blocked": False, "takildi": False, "kural_idleri": [], "nedenler": [], "uyari": ""},
    )
    _, s = _yemek_degistirme_senaryosu(client, "5554440011", "Butce OnBir", ilaclar=["atorvastatin"])
    assert s["degisiklikler"][0]["yeni_recipe_id"] == "r_greyfurt"


def _profil_kaydet(client, ad: str, **ek) -> None:
    r = client.post("/api/profile/save", json={"kullanici_adi": ad, "ad": ad, "yas": 30, "cinsiyet": "kadın", "boy": 165, "kilo": 60,
                                               "aktivite_duzeyi": "orta", "hastaliklar": [], "alerjiler": [], "ilaclar": [], **ek})
    assert r.status_code == 200, r.text


def test_onizleme_sonrasi_alerji_eklenirse_kalem_yazilmaz(client):
    _hazirla(client, "5554440020", "Butce Yirmi")
    s = client.post("/api/budget/snack-preview", json={"ad": "Fıstık ezmesi", "kalori": 100, "sodyum_mg": 10}).json()
    assert s["oneri_id"]
    _profil_kaydet(client, "Butce Yirmi", alerjiler=["fıstık"])
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 422
    assert client.get("/api/budget/today").json()["tuketilen"]["kalemler"] == []


def test_onizleme_sonrasi_ogun_isaretlenirse_porsiyon_onerisi_gecersiz(client):
    _hazirla(client, "5554440021", "Butce YirmiBir")
    _yedim(client, "breakfast")
    _yedim(client, "lunch")
    k = _hedef_kcal(client)
    s = client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": k - 1800 + 100, "sodyum_mg": 50}).json()
    assert s["tur"] == "porsiyon_kucult"
    _yedim(client, "dinner")  # hedef öğün bu arada yenmiş olarak işaretlendi
    assert client.post("/api/budget/apply-suggestion", json={"oneri_id": s["oneri_id"]}).status_code == 409
    assert client.get("/api/budget/today").json()["tuketilen"]["kalemler"][-1]["kaynak"] == "plan"  # kalem eklenmedi


def test_uye_silinince_butce_verisi_de_gider(test_db_path):
    from src.db.budget import butce_uye_verisini_sil_db, kalem_ekle_db, kalemler_getir_db, aliskanlik_ekle_db, aliskanliklar_getir_db

    kalem_ekle_db("acc", "uye1", "2026-10-07", "kek", 100, None, False, "atistirmalik")
    kalem_ekle_db("acc", "kendim", "2026-10-07", "kek", 100, None, False, "atistirmalik")
    aliskanlik_ekle_db("acc", "uye1", "kahve", 10, None, "sabah", "her_gun")
    butce_uye_verisini_sil_db("acc", "uye1")
    assert kalemler_getir_db("acc", "uye1", "2026-10-07") == [] and aliskanliklar_getir_db("acc", "uye1") == []
    assert len(kalemler_getir_db("acc", "kendim", "2026-10-07")) == 1  # ana kullanıcı etkilenmez


def test_hipoglisemi_riskli_ilacli_diyabette_oneri_yalniz_bilgi(client):
    _hazirla(client, "5554440022", "Butce YirmiIki", hastaliklar=["tip 2 diyabet"], ilaclar=["insülin"])
    _yedim(client, "breakfast")
    _yedim(client, "lunch")
    k = _hedef_kcal(client)
    s = client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": k - 1800 + 100, "sodyum_mg": 50}).json()
    assert s["tur"] == "bilgi" and s["neden"] == "hipoglisemi_riskli_ilac"


# ── Alışkanlıklar ──


def test_aliskanlik_onaysiz_kaydedilmez_onayla_kaydolur_ve_gune_yerlesir(client):
    _hazirla(client, "5554440012", "Butce OnIki")
    govde = {"ad": "sabah kahvesi", "kalori": 40, "sodyum_mg": 5, "saat_dilimi": "sabah", "siklik": "her_gun"}
    assert client.post("/api/budget/habits", json=govde).status_code == 422  # onay yok
    assert client.get("/api/budget/habits").json()["aliskanliklar"] == []
    r = client.post("/api/budget/habits", json={**govde, "onay": True})
    assert r.status_code == 200
    d = client.get("/api/budget/today").json()
    assert d["tuketilen"]["kalori"] == 40 and any(k["kaynak"] == "aliskanlik" for k in d["tuketilen"]["kalemler"])
    assert client.delete(f"/api/budget/habits/{r.json()['habit_id']}").status_code == 200
    assert client.get("/api/budget/today").json()["tuketilen"]["kalori"] == 0


def test_statin_profili_greyfurt_aliskanligi_yerlestirilmez_kural_id_doner(client):
    _hazirla(client, "5554440013", "Butce OnUc", ilaclar=["atorvastatin"])
    r = client.post("/api/budget/habits", json={"ad": "greyfurt suyu", "kalori": 90, "sodyum_mg": 5,
                                                "saat_dilimi": "sabah", "siklik": "her_gun", "onay": True})
    assert r.status_code == 422
    detay = r.json()["detail"]
    assert any("atorvastatin" in kural for kural in detay["kural_idleri"]), detay
    assert client.get("/api/budget/habits").json()["aliskanliklar"] == []


def test_sonradan_eklenen_ilac_eski_aliskanligi_gunden_cikarir(client):
    telefon = "5554440014"
    _hazirla(client, telefon, "Butce OnDort")
    client.post("/api/budget/habits", json={"ad": "greyfurt suyu", "kalori": 90, "sodyum_mg": 5,
                                            "saat_dilimi": "sabah", "siklik": "her_gun", "onay": True})
    assert client.get("/api/budget/today").json()["tuketilen"]["kalori"] == 90
    client.post("/api/profile/save", json={"kullanici_adi": "Butce OnDort", "ad": "Butce OnDort", "yas": 30, "cinsiyet": "kadın",
                                           "boy": 165, "kilo": 60, "aktivite_duzeyi": "orta", "hastaliklar": [], "alerjiler": [],
                                           "ilaclar": ["atorvastatin"]})
    d = client.get("/api/budget/today").json()
    assert d["tuketilen"]["kalori"] == 0
    assert d["reddedilen_aliskanliklar"][0]["ad"] == "greyfurt suyu"
    assert any("atorvastatin" in k for k in d["reddedilen_aliskanliklar"][0]["kural_idleri"])


# ── Hafta ve rıza ──


def test_hafta_ozeti_sinyal_var_mesaj_yok(client):
    _hazirla(client, "5554440015", "Butce OnBes")
    o = client.get("/api/budget/week").json()
    assert o["gun_sayisi"] == 7 and o["sinyal"]["tekrarlayan_asim"] is False
    assert o["sinyal"]["dilim"]["kalori"] == {"asim_gunu": 0, "pay": dict.fromkeys(["sabah", "ogle", "aksam", "ara", "bilinmiyor"]), "yogun_dilim": None}
    assert "mesaj" not in o


@pytest.mark.rizasiz
def test_saglik_rizasi_yoksa_butce_403(client):
    client.post("/api/register", json={"telefon": "5554440016", "kullanici_adi": "Rizasiz", "sifre": "123456"})
    client.post("/api/login", json={"telefon": "5554440016", "sifre": "123456"})
    for yontem, yol in (("get", "/api/budget/today"), ("get", "/api/budget/week"), ("get", "/api/budget/habits")):
        r = getattr(client, yontem)(yol)
        assert r.status_code == 403 and r.json()["code"] == "consent_required", yol
    assert client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": 1}).status_code == 403
