"""Haftalık plan öğün durumu: girilmedi / yedim / farkli / yemedim.

Temel sözleşme: "girilmedi" bir satır değil, satırın yokluğudur ve asla "yemedim"
sayılmaz. Uyum = yedim / (yedim + farkli + yemedim); girilmedi ayrı sayaçtır.
Tarif detayında sayı (porsiyon/kalori) yalnız doğrulanmış tariften gelir.
"""
import json
import sqlite3
from datetime import datetime

import pytest

from src.auth import create_tokens
from src.db.artifacts import artifact_kaydet
from src.db.core import _ensure_db, get_connection
from src.db.meal_status import (
    ogun_durumlari_getir_db,
    ogun_durumu_kaydet_db,
    plan_ogun_yuvalari,
    plan_ref,
    uyum_ozeti,
)
from test_api import login_with_profile

PLAN = {
    "days": [
        {
            "day": "Pazartesi",
            "breakfast": "Menemen",
            "lunch": "Mercimek Çorbası",
            "dinner": "Fırında Tavuk",
            "snacks": ["Elma"],
            "meal_details": {
                "breakfast": {"name": "Menemen", "ingredients": ["yumurta", "domates"]},
                "lunch": {"name": "Mercimek Çorbası", "ingredients": ["kırmızı mercimek"]},
                "dinner": {"name": "Fırında Tavuk", "ingredients": ["tavuk"]},
            },
            "snack_details": [{"name": "Elma", "ingredients": ["elma"]}],
        },
        {"day": "Salı", "breakfast": "Yulaf", "lunch": "Salata", "dinner": "Balık"},
    ],
    "summary": "test",
}


# ── Saf fonksiyonlar ──


def test_girilmedi_yemedim_sayilmaz_ve_uyum_paydasina_girmez():
    ozet = uyum_ozeti([{"durum": "yedim"}, {"durum": "farkli"}, {"durum": "yemedim"}], toplam_ogun=10)

    assert ozet == {"yedim": 1, "farkli": 1, "yemedim": 1, "girilmedi": 7, "uyum": pytest.approx(0.333)}


def test_hic_giris_yoksa_uyum_sifir_degil_none():
    ozet = uyum_ozeti([], toplam_ogun=21)

    assert ozet["uyum"] is None
    assert ozet["girilmedi"] == 21
    assert ozet["yemedim"] == 0


def test_ogun_yuvalari_plandan_okunur_ara_ogun_dahil():
    yuvalar = plan_ogun_yuvalari(PLAN)

    assert [(y["gun"], y["ogun"]) for y in yuvalar] == [
        (0, "breakfast"), (0, "lunch"), (0, "dinner"), (0, "snack_0"),
        (1, "breakfast"), (1, "lunch"), (1, "dinner"),
    ]
    assert yuvalar[3]["ad"] == "Elma"


def test_meal_details_anahtarlari_sabit_uc_ogun_degildir():
    plan = {"days": [{"meal_details": {"breakfast": {"name": "A"}, "ogle_ara": {"name": "B"}}}]}

    assert [y["ogun"] for y in plan_ogun_yuvalari(plan)] == ["breakfast", "ogle_ara"]


# ── Kalıcılık ──


@pytest.fixture()
def db(test_db_path):
    _ensure_db()
    return test_db_path


def test_durum_kalici_ve_upsert_tek_satir(db):
    ogun_durumu_kaydet_db("acc-1", "kendim", "ref1", 0, "lunch", "yedim", "2026-10-12")
    ogun_durumu_kaydet_db("acc-1", "kendim", "ref1", 0, "lunch", "farkli", "2026-10-12")

    assert [d["durum"] for d in ogun_durumlari_getir_db("acc-1", "kendim", "ref1")] == ["farkli"]


def test_none_ogunu_girilmedi_durumuna_geri_dondurur(db):
    ogun_durumu_kaydet_db("acc-1", "kendim", "ref1", 0, "lunch", "yemedim", "2026-10-12")
    ogun_durumu_kaydet_db("acc-1", "kendim", "ref1", 0, "lunch", None, "2026-10-12")

    assert ogun_durumlari_getir_db("acc-1", "kendim", "ref1") == []


def test_gecersiz_durum_python_da_reddedilir(db):
    with pytest.raises(ValueError):
        ogun_durumu_kaydet_db("acc-1", "kendim", "ref1", 0, "lunch", "girilmedi", "2026-10-12")


def test_check_kisiti_veritabaninda_da_gecersiz_durumu_reddeder(db):
    with get_connection() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO meal_status (account_id, target_key, plan_ref, gun, ogun, durum, updated_at) "
            "VALUES ('a', 'kendim', 'r', 0, 'lunch', 'girilmedi', ?)",
            (datetime.now().isoformat(),),
        )


def test_plan_yenilenince_eski_durumlar_tasinmaz(db):
    ogun_durumu_kaydet_db("acc-1", "kendim", plan_ref(PLAN), 0, "lunch", "yedim", "2026-10-12")
    yeni_plan = {**PLAN, "days": PLAN["days"][:1]}

    assert ogun_durumlari_getir_db("acc-1", "kendim", plan_ref(yeni_plan)) == []


def test_hesaplar_birbirinin_durumunu_gormez(db):
    ogun_durumu_kaydet_db("acc-1", "kendim", "ref1", 0, "lunch", "yedim", "2026-10-12")

    assert ogun_durumlari_getir_db("acc-2", "kendim", "ref1") == []


# ── Uçlar ──


def _plan_kaydet(telefon: str, plan: dict = PLAN) -> None:
    artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False))


def _tarif_ekle(recipe_id: str, ad: str, malzemeler: list[str], kalori: float = 250.0) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, "
            "porsiyon, kalori, protein_g, karbonhidrat_g, yag_g, created_at) "
            "VALUES (?, ?, 'çorba', ?, 'Adım 1. Adım 2.', '1 kase', ?, 12, 30, 5, ?)",
            (recipe_id, ad, json.dumps(malzemeler, ensure_ascii=False), kalori, datetime.now().isoformat()),
        )
        conn.commit()


def test_uc_durumu_yazar_ve_dort_sayaci_doner(client):
    login_with_profile(client, "5553330001", "Ogun Durum")
    _plan_kaydet("5553330001")

    r = client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "snack_0", "durum": "yedim"})
    assert r.status_code == 200
    r = client.put("/api/weekly-plan/meal-status", json={"gun": 1, "ogun": "dinner", "durum": "yemedim"})

    ozet = r.json()["ozet"]
    assert ozet == {"yedim": 1, "farkli": 0, "yemedim": 1, "girilmedi": 5, "uyum": 0.5}
    durumlar = {(o["gun"], o["ogun"]): o["durum"] for o in client.get("/api/weekly-plan/meal-status").json()["ogunler"]}
    assert durumlar[(0, "snack_0")] == "yedim"
    assert durumlar[(0, "lunch")] is None


def test_uc_plan_disi_ogunu_reddeder(client):
    login_with_profile(client, "5553330002", "Ogun Disi")
    _plan_kaydet("5553330002")

    r = client.put("/api/weekly-plan/meal-status", json={"gun": 5, "ogun": "lunch", "durum": "yedim"})

    assert r.status_code == 422


def test_uc_girilmedi_degerini_durum_olarak_kabul_etmez(client):
    login_with_profile(client, "5553330003", "Ogun Gecersiz")
    _plan_kaydet("5553330003")

    r = client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "lunch", "durum": "girilmedi"})

    assert r.status_code == 422


def test_kayitli_plan_yoksa_404(client):
    login_with_profile(client, "5553330004", "Plansiz")

    assert client.get("/api/weekly-plan/meal-status").status_code == 404


def test_tarif_detayi_eslesme_yoksa_hicbir_sayi_donmez(client):
    login_with_profile(client, "5553330005", "Detay Yok")
    _plan_kaydet("5553330005")

    veri = client.get("/api/weekly-plan/meal-detail", params={"gun": 0, "ogun": "dinner"}).json()

    assert veri["dogrulanmis_tarif"] is None
    assert veri["plan_malzemeleri"] == ["tavuk"]
    assert veri["mesaj"]
    assert not any(k in veri for k in ("kalori", "porsiyon", "protein_g"))


def test_tarif_detayi_sayilari_dogrulanmis_tablodan_alir(client):
    login_with_profile(client, "5553330006", "Detay Var")
    _plan_kaydet("5553330006")
    _tarif_ekle("rec_mercimek", "Mercimek Çorbası", ["kırmızı mercimek", "soğan", "havuç"], kalori=210.0)

    tarif = client.get("/api/weekly-plan/meal-detail", params={"gun": 0, "ogun": "lunch"}).json()["dogrulanmis_tarif"]

    assert tarif["recipe_id"] == "rec_mercimek"
    assert tarif["kalori"] == 210.0
    assert tarif["porsiyon"] == "1 kase"
    assert tarif["hazirlanis"] == "Adım 1. Adım 2."


def test_alerjene_carpan_dogrulanmis_tarif_eslesmez(client):
    """Ad eşleşse bile profilin alerjenini içeren tarif detay olarak gösterilmez."""
    login_with_profile(client, "5553330007", "Alerjik", alerjiler=["süt"])
    _plan_kaydet("5553330007")
    _tarif_ekle("rec_sutlu", "Mercimek Çorbası", ["kırmızı mercimek", "süt", "tereyağı"])

    veri = client.get("/api/weekly-plan/meal-detail", params={"gun": 0, "ogun": "lunch"}).json()

    assert veri["dogrulanmis_tarif"] is None

    # Kontrol: alerjisi olmayan kullanıcı aynı tarifle eşleşir, yani ret alerjen yüzünden.
    login_with_profile(client, "5553330017", "Alerjisiz")
    _plan_kaydet("5553330017")
    kontrol = client.get("/api/weekly-plan/meal-detail", params={"gun": 0, "ogun": "lunch"}).json()
    assert kontrol["dogrulanmis_tarif"]["recipe_id"] == "rec_sutlu"


def test_eski_compliance_ucu_kaldirildi(client):
    login_with_profile(client, "5553330008", "Eski Uc")

    r = client.post("/api/compliance", json={"meal": "Mercimek", "status": "consumed"})

    assert r.status_code in (404, 405)


# ── Diyetisyen: dört ayrı sayaç ve hedef onayı ──


def _diyetisyenli_danisan(client, danisan_tel: str, dyt_tel: str):
    from src.db.dietitians import DURUM_ONAYLI, danisan_daveti_olustur, danisan_onami_ver, diyetisyen_kaydet
    from src.db.profiles import account_id_cozumle

    login_with_profile(client, dyt_tel, "Dyt Test")
    dyt_acc = account_id_cozumle(dyt_tel)
    diyetisyen_kaydet(dietitian_id="dyt_t1", telefon=dyt_tel, ad_soyad="Dyt. Test",
                      dogrulama_durumu=DURUM_ONAYLI, account_id=dyt_acc)
    login_with_profile(client, danisan_tel, "Danisan Test", yas=30, cinsiyet="kadın")
    cid = account_id_cozumle(danisan_tel)
    consent = danisan_daveti_olustur("dyt_t1", cid, "self", json.dumps({"alanlar": ["kilo", "hedef"]}), "v1")
    danisan_onami_ver(consent, cid)
    return cid, dyt_tel


def _biyometri(client, kilo=60):
    r = client.post("/api/profile/save", json={
        "kullanici_adi": "Danisan Test", "ad": "Danisan", "yas": 30, "cinsiyet": "kadın",
        "boy": 165, "kilo": kilo, "aktivite_duzeyi": "orta", "aktivite_surumu": 2,
        "kalori_hedefi": "kilo_ver", "kalori_hizi": "normal",
    })
    assert r.status_code == 200


def _dyt_olarak(client, telefon):
    client.cookies.set("access_token", create_tokens(telefon)[0])


def test_hedef_kapsami_yoksa_fail_closed_ve_paylasmadi_mesaji(client):
    """Eski rızada `hedef` yok: veri kapalı kalır, ama mesaj nedenini söyler."""
    from src.db.dietitians import danisan_daveti_olustur, danisan_onami_ver
    from src.db.profiles import account_id_cozumle

    cid, dyt_tel = _diyetisyenli_danisan(client, "5554440003", "5554449003")
    danisan_tel = "5554440003"
    consent = danisan_daveti_olustur("dyt_t1", cid, "self", json.dumps({"alanlar": ["kilo"]}), "v2")
    danisan_onami_ver(consent, cid)
    assert account_id_cozumle(danisan_tel) == cid

    _dyt_olarak(client, dyt_tel)
    r = client.get(f"/api/dietitians/clients/{cid}/goal")

    assert r.status_code == 403
    assert r.json()["detail"] == "Danışan bu bilgiyi paylaşmadı."


def test_diyetisyene_bagli_danisanda_hedef_onaya_kadar_oneridir(client):
    cid, dyt_tel = _diyetisyenli_danisan(client, "5554440001", "5554449001")
    _biyometri(client)

    assert client.get("/api/profile/goals").json()["hedefler"][0]["onay_durumu"] == "oneri"

    danisan_cookie = client.cookies.get("access_token")
    _dyt_olarak(client, dyt_tel)
    gorulen = client.get(f"/api/dietitians/clients/{cid}/goal").json()["hedef"]["hedef_kcal"]
    r = client.post(f"/api/dietitians/clients/{cid}/goal/approve", json={"beklenen_hedef_kcal": gorulen})
    assert r.status_code == 200

    client.cookies.set("access_token", danisan_cookie)
    onayli = client.get("/api/profile/goals").json()["hedefler"][0]
    assert onayli["onay_durumu"] == "onaylandi"
    assert onayli["onay_dustu"] is False

    _biyometri(client, kilo=70)
    dusmus = client.get("/api/profile/goals").json()["hedefler"][0]
    assert dusmus["onay_durumu"] == "oneri", "sayı değişince eski onay yeni sayıyı aktifleştirmemeli"
    assert dusmus["onay_dustu"] is True, "kart onayın düştüğünü açıkça yazabilmeli"


def test_diyetisyeni_olmayan_kullanicida_hedef_dogrudan_aktiftir(client):
    login_with_profile(client, "5554440002", "Danisan Test", yas=30, cinsiyet="kadın")
    _biyometri(client)

    hedef = client.get("/api/profile/goals").json()["hedefler"][0]
    assert hedef["onay_durumu"] == "aktif"
    assert [a["adim"] for a in hedef["hesap_zinciri"]] == ["bazal_enerji", "hareket", "hedef_farki", "gunluk_hedef"]


def test_diyetisyen_dort_ayri_sayaci_gorur_yemek_adi_gormez(client):
    cid, dyt_tel = _diyetisyenli_danisan(client, "5554440003", "5554449003")
    _plan_kaydet("5554440003")
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "lunch", "durum": "farkli"})

    _dyt_olarak(client, dyt_tel)
    veri = client.get(f"/api/dietitians/clients/{cid}/meal-status").json()

    assert veri["ozet"] == {"yedim": 0, "farkli": 1, "yemedim": 0, "girilmedi": 6, "uyum": 0.0}
    assert "Mercimek" not in json.dumps(veri, ensure_ascii=False)


def test_rizasiz_diyetisyen_onaylayamaz(client):
    from src.db.dietitians import DURUM_ONAYLI, diyetisyen_kaydet
    from src.db.profiles import account_id_cozumle

    login_with_profile(client, "5554440004", "Danisan Test", yas=30, cinsiyet="kadın")
    cid = account_id_cozumle("5554440004")
    login_with_profile(client, "5554449004", "Dyt Yabanci")
    diyetisyen_kaydet(dietitian_id="dyt_t4", telefon="5554449004", ad_soyad="Dyt. Yabancı",
                      dogrulama_durumu=DURUM_ONAYLI, account_id=account_id_cozumle("5554449004"))

    r = client.post(f"/api/dietitians/clients/{cid}/goal/approve", json={"beklenen_hedef_kcal": 1500})
    assert r.status_code == 403


def test_diyetisyen_gormedigi_sayiyi_onaylayamaz(client):
    """Diyetisyen okuduktan sonra danışan kilosunu değiştirirse eski sayıyla onay 409."""
    cid, dyt_tel = _diyetisyenli_danisan(client, "5554440005", "5554449005")
    _biyometri(client)
    client.get("/api/profile/goals")
    danisan_cookie = client.cookies.get("access_token")

    _dyt_olarak(client, dyt_tel)
    eski = client.get(f"/api/dietitians/clients/{cid}/goal").json()["hedef"]["hedef_kcal"]
    client.cookies.set("access_token", danisan_cookie)
    _biyometri(client, kilo=72)
    client.get("/api/profile/goals")

    _dyt_olarak(client, dyt_tel)
    r = client.post(f"/api/dietitians/clients/{cid}/goal/approve", json={"beklenen_hedef_kcal": eski})
    assert r.status_code == 409


def test_diyetisyen_kendi_hedefini_onaylayamaz(client):
    from src.db.dietitians import DURUM_ONAYLI, diyetisyen_kaydet
    from src.db.profiles import account_id_cozumle

    login_with_profile(client, "5554449006", "Dyt Kendi")
    acc = account_id_cozumle("5554449006")
    diyetisyen_kaydet(dietitian_id="dyt_t6", telefon="5554449006", ad_soyad="Dyt. Kendi",
                      dogrulama_durumu=DURUM_ONAYLI, account_id=acc)

    r = client.post(f"/api/dietitians/clients/{acc}/goal/approve", json={"beklenen_hedef_kcal": 1500})
    assert r.status_code == 403


def test_plan_malzemelerindeki_llm_miktarlari_gosterilmez(client):
    login_with_profile(client, "5553330012", "Miktar Test")
    plan = {"days": [{"meal_details": {"lunch": {"name": "Izgara Tavuk", "ingredients": [
        "150 g tavuk göğsü", "1 su bardağı bulgur", "zeytinyağı (1 yemek kaşığı)", "2-3 adet domates"]}}}]}
    _plan_kaydet("5553330012", plan)

    veri = client.get("/api/weekly-plan/meal-detail", params={"gun": 0, "ogun": "lunch"}).json()

    assert veri["plan_malzemeleri"] == ["tavuk göğsü", "bulgur", "zeytinyağı", "domates"]
    assert not any(ch.isdigit() for ch in json.dumps(veri, ensure_ascii=False).replace('"gun": 0', ""))


def test_aktivite_surumunu_sunucu_damgalar_istemci_degil(client):
    """Sürümsüz gönderilen 'orta' yeni ölçekte 1.465 sayılır, eski 1.55 değil."""
    login_with_profile(client, "5553330013", "Surum Test", yas=30, cinsiyet="erkek")
    client.post("/api/profile/save", json={
        "kullanici_adi": "Surum Test", "ad": "Surum", "yas": 30, "cinsiyet": "erkek",
        "boy": 180, "kilo": 80, "aktivite_duzeyi": "orta", "kalori_hedefi": "koru",
    })

    hedef = client.get("/api/profile/goals").json()["hedefler"][0]
    assert hedef["tdee_kcal"] == pytest.approx(2607.7)
    assert hedef["aktivite_kontrol_notu"] is False


# ── İsteğe bağlı öğün fotoğrafı ──

_PNG_1PX = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_ogun_fotografi_yuva_bazinda_kaydedilir_ve_okunur(client):
    login_with_profile(client, "5553330009", "Foto Test")

    r = client.post("/api/media", json={"media_type": "og_0_lunch", "image_base64": _PNG_1PX})
    assert r.status_code == 200

    media = client.get("/api/media", params={"media_type": "og_0_lunch"}).json()["media"]
    assert media["content_type"] == "image/png"
    assert client.get("/api/media", params={"media_type": "og_0_dinner"}).json()["media"] is None


@pytest.mark.parametrize("tur", ["og_0", "og_x_lunch", "og_0_LUNCH", "diploma", "og_100_lunch"])
def test_gecersiz_ogun_foto_turu_reddedilir(client, tur):
    login_with_profile(client, "5553330010", "Foto Tur")

    assert client.post("/api/media", json={"media_type": tur, "image_base64": _PNG_1PX}).status_code == 400


def test_ogun_fotografi_gorsel_olmayan_icerik_turunu_reddeder(client):
    login_with_profile(client, "5553330011", "Foto Html")
    html = "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg=="

    assert client.post("/api/media", json={"media_type": "og_0_lunch", "image_base64": html}).status_code == 422
