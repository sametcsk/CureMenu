"""Çift sayım engeli (Görev 23b): planda "yedim" olan öğün takip kartından, takip kartında kayıtlı öğün
plandan tekrar eklenemez; kullanıcı "EK olarak" derse (ek=true) ayrı sayılır.

Öğün sözlüğü: kahvalti↔breakfast, ogle↔lunch, aksam↔dinner, ara_ogun↔HERHANGİ bir snack_N.
"""
import json

import pytest
from conftest import SABIT_GUN

from src.budget.durum import gunluk_durum
from src.db.artifacts import artifact_kaydet
from src.db.meal_status import makro_plan_ogunu_mu
from src.saat import simdi
from test_api import login_with_profile

pytestmark = pytest.mark.usefixtures("sabit_saat")

_GUN = {"breakfast": "Menemen", "lunch": "Mercimek Çorbası", "dinner": "Fırında Tavuk", "snacks": ["Elma", "Ceviz"]}
PLAN = {"days": [{"day": f"G{i}", **_GUN} for i in range(7)], "summary": "test"}
BUGUN_GUN = SABIT_GUN.weekday()  # gün adı eşleşmezse gun_indeksi haftanın günü sırasına düşer


def _plan(telefon: str) -> None:
    artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": PLAN}, ensure_ascii=False))


def _yedim(client, ogun: str):
    return client.put("/api/weekly-plan/meal-status", json={"gun": BUGUN_GUN, "ogun": ogun, "durum": "yedim"})


def _makro(client, ogun: str, **ek):
    return client.post("/api/macros/entry", json={"ogun": ogun, "kalori": 200, **ek})


@pytest.mark.parametrize("makro,plan_ogun,beklenen", [
    ("kahvalti", "breakfast", True), ("ogle", "lunch", True), ("aksam", "dinner", True),
    ("ara_ogun", "snack_0", True), ("ara_ogun", "snack_1", True),
    ("kahvalti", "lunch", False), ("aksam", "snack_0", False), ("ara_ogun", "dinner", False),
])
def test_ogun_sozlugu_eslemesi(makro, plan_ogun, beklenen):
    assert makro_plan_ogunu_mu(makro, plan_ogun) is beklenen


def test_plan_yedim_iken_ayni_ogun_takip_kaydi_409(client):
    login_with_profile(client, "5554440001", "Cift Sayim A")
    _plan("5554440001")
    assert _yedim(client, "lunch").status_code == 200

    r = _makro(client, "ogle")

    assert r.status_code == 409 and r.json()["detail"]["code"] == "ogun_zaten_yedim"
    assert client.get("/api/macros/summary").json()["ozet"]["kayit_sayisi"] == 0


def test_ek_true_kabul_edilir_ve_toplamda_sayilir(client):
    login_with_profile(client, "5554440002", "Cift Sayim B")
    _plan("5554440002")
    _yedim(client, "dinner")

    r = _makro(client, "aksam", ek=True)

    assert r.status_code == 200
    ozet = client.get("/api/macros/summary").json()["ozet"]
    assert ozet["kayit_sayisi"] == 1 and ozet["ogunler"][0]["ek"] is True


def test_farkli_ogun_serbest(client):
    login_with_profile(client, "5554440003", "Cift Sayim C")
    _plan("5554440003")
    _yedim(client, "lunch")

    assert _makro(client, "kahvalti").status_code == 200


def test_ara_ogun_herhangi_snack_yedim_ise_409(client):
    login_with_profile(client, "5554440004", "Cift Sayim D")
    _plan("5554440004")
    _yedim(client, "snack_1")

    r = _makro(client, "ara_ogun")

    assert r.status_code == 409 and r.json()["detail"]["code"] == "ogun_zaten_yedim"


def test_takip_kaydi_varken_plana_yedim_409(client):
    login_with_profile(client, "5554440005", "Cift Sayim E")
    _plan("5554440005")
    assert _makro(client, "ogle").status_code == 200

    r = _yedim(client, "lunch")

    assert r.status_code == 409 and r.json()["detail"]["code"] == "ogun_zaten_kayitli"
    durumlar = client.get("/api/weekly-plan/meal-status").json()["ogunler"]
    assert all(o["durum"] is None for o in durumlar)


def test_ek_kayit_plana_yedim_i_engellemez(client):
    login_with_profile(client, "5554440006", "Cift Sayim F")
    _plan("5554440006")
    assert _makro(client, "ogle", ek=True).status_code == 200

    assert _yedim(client, "lunch").status_code == 200


def test_plan_yoksa_engel_yok(client):
    login_with_profile(client, "5554440007", "Cift Sayim G")

    assert _makro(client, "ogle").status_code == 200


def test_yemedim_ve_farkli_cakisma_sayilmaz(client):
    login_with_profile(client, "5554440008", "Cift Sayim H")
    _plan("5554440008")
    client.put("/api/weekly-plan/meal-status", json={"gun": BUGUN_GUN, "ogun": "lunch", "durum": "yemedim"})

    assert _makro(client, "ogle").status_code == 200


def test_aile_uyesi_ayri_kisi_sayilir(client):
    login_with_profile(client, "5554440009", "Cift Sayim I")
    _plan("5554440009")
    _yedim(client, "lunch")  # ana kullanıcı

    ekle = client.post("/api/family/add", json={"ad": "Veli", "yas": 30, "cinsiyet": "erkek"})
    assert ekle.status_code == 200, ekle.text
    uye_id = client.get("/api/profile/me").json()["profil"]["aile_uyeleri"][0]["id"]

    r = client.post("/api/macros/entry", json={"ogun": "ogle", "kalori": 300, "target_key": uye_id})

    assert r.status_code == 200  # üyenin planı/durumu ayrı; ana kullanıcının "yedim"i onu engellemez


# ── gunluk_durum: eski çakışma sessizce silinmez, plan değeri sayılır ──


def _ogun(durum):
    return {"gun": 0, "ogun": "lunch", "ad": "Çorba", "durum": durum, "porsiyon_orani": 1.0,
            "kalori": 300.0, "sodyum_mg": 400.0, "yaklasik": False}


def _hedef():
    return {"kcal": 2000, "sodyum_mg_ust": {"deger": 2300}}


def _ozet(*satirlar):
    return {"kayit_sayisi": len(satirlar), "ogunler": [
        {"ogun": o, "aciklama": "", "kalori": k, "ek": ek} for o, k, ek in satirlar]}


def test_eski_cakisma_plan_sayilir_takip_kaydi_cakisma_olarak_raporlanir():
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun("yedim")], _ozet(("ogle", 250.0, False)), [], [])

    assert d["tuketilen"]["kalori"] == 300.0
    assert d["cakisan_takip_kayitlari"] == [{"ogun": "ogle", "aciklama": "", "kalori": 250.0}]


def test_ek_kayit_ve_farkli_ogun_toplanir():
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun("yedim")],
                     _ozet(("ogle", 100.0, True), ("kahvalti", 50.0, False)), [], [])

    assert d["tuketilen"]["kalori"] == 450.0
    assert d["cakisan_takip_kayitlari"] == []


def test_plan_yedim_degilse_takip_kaydi_cakisma_degil():
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun(None)], _ozet(("ogle", 250.0, False)), [], [])

    assert d["tuketilen"]["kalori"] == 250.0 and d["cakisan_takip_kayitlari"] == []


def test_cakismada_plandan_fazla_takip_kalorisi_dusulmez():
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun("yedim")], _ozet(("ogle", 700.0, False)), [], [])

    assert d["tuketilen"]["kalori"] == 700.0  # plan 300, takip 700: eskisinden (1000) az, ama 700'den az DEĞİL


def test_kalorisi_bilinmeyen_takip_satiri_cakisma_sayilmaz_bilinmeyen_kalir():
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun("yedim")], _ozet(("ogle", None, False)), [], [])

    assert d["cakisan_takip_kayitlari"] == [] and d["tuketilen"]["kalori_bilinmeyen_kalem"] == 1


def test_curebot_aracinin_takip_disi_kaydi_plana_yedimi_engellemez(client):
    from src.db.macros import makro_ekle_db

    login_with_profile(client, "05554440010", "Cift Sayim J")
    _plan("05554440010")
    makro_ekle_db("05554440010", "self", SABIT_GUN.isoformat(), "ogle", "x", None, kaynak="hesaplanamadi")

    assert _yedim(client, "lunch").status_code == 200


def _durum_tarihini_gerilet(telefon_hesap_icin_gun: int, ogun: str, gun_once: int) -> None:
    from datetime import timedelta
    from src.db.core import get_connection
    with get_connection() as c:
        c.execute("UPDATE meal_status SET updated_at = ? WHERE gun = ? AND ogun = ?",
                  ((simdi() - timedelta(days=gun_once)).isoformat(), telefon_hesap_icin_gun, ogun))
        c.commit()


def test_gecen_haftanin_yedimi_bugunku_takip_kaydini_engellemez(client):
    login_with_profile(client, "05554440011", "Cift Sayim K")
    _plan("05554440011")
    assert _yedim(client, "lunch").status_code == 200
    _durum_tarihini_gerilet(BUGUN_GUN, "lunch", 8)  # geçen haftanın aynı gün indeksi

    assert _makro(client, "ogle").status_code == 200  # 409 YOK


def test_bugunku_yedim_hala_engeller(client):
    login_with_profile(client, "05554440012", "Cift Sayim L")
    _plan("05554440012")
    _yedim(client, "lunch")

    assert _makro(client, "ogle").status_code == 409


def test_ters_yonde_ek_true_takip_kaydini_ek_yapar_ikisi_de_sayilir(client):
    login_with_profile(client, "05554440013", "Cift Sayim M")
    _plan("05554440013")
    assert _makro(client, "ogle").status_code == 200

    r = _yedim(client, "lunch")
    assert r.status_code == 409 and len(r.json()["detail"]["kayit_idleri"]) == 1

    r = client.put("/api/weekly-plan/meal-status",
                   json={"gun": BUGUN_GUN, "ogun": "lunch", "durum": "yedim", "ek": True})
    assert r.status_code == 200
    kayit = client.get("/api/macros/summary").json()["ozet"]["ogunler"][0]
    assert kayit["ek"] is True
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun("yedim")], _ozet(("ogle", 200.0, True)), [], [])
    assert d["tuketilen"]["kalori"] == 500.0  # plan 300 + ek 200


def test_silip_isaretle_akisi_ve_butceden_duser(client):
    login_with_profile(client, "05554440014", "Cift Sayim N")
    _plan("05554440014")
    _makro(client, "ogle")
    kid = client.get("/api/macros/summary").json()["ozet"]["ogunler"][0]["id"]

    assert client.delete(f"/api/macros/entry/{kid}").status_code == 200
    assert client.get("/api/macros/summary").json()["ozet"]["kayit_sayisi"] == 0
    assert _yedim(client, "lunch").status_code == 200


def test_baskasinin_kaydi_silinemez_404(client):
    login_with_profile(client, "05554440015", "Cift Sayim O")
    _makro(client, "ogle")
    kid = client.get("/api/macros/summary").json()["ozet"]["ogunler"][0]["id"]
    client.post("/api/logout")
    login_with_profile(client, "05554440016", "Cift Sayim P")

    assert client.delete(f"/api/macros/entry/{kid}").status_code == 404
    assert client.delete("/api/macros/entry/999999").status_code == 404


def test_yedim_bu_tarih_icin_mi_sinirlari():
    from datetime import datetime, timedelta
    from src.db.meal_status import yedim_bu_tarih_icin_mi
    t = SABIT_GUN
    an = datetime(2026, 10, 14, 12, 0)
    assert yedim_bu_tarih_icin_mi(an.isoformat(), t) is True
    assert yedim_bu_tarih_icin_mi((an - timedelta(days=8)).isoformat(), t) is False
    assert yedim_bu_tarih_icin_mi((an + timedelta(days=3)).isoformat(), t) is True  # t'den sonra işaretlendi
    assert yedim_bu_tarih_icin_mi((an - timedelta(days=1)).isoformat(), t) is False  # t'den ÖNCE işaretlendi
    assert yedim_bu_tarih_icin_mi(None, t) is True and yedim_bu_tarih_icin_mi("bozuk", t) is True
