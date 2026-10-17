"""Çift sayım engeli (Görev 23b), Görev 29 sonrası: takip kartı girişi (POST /api/macros/entry) kalktı; ESKİ takip kaydı
olan öğün plandan tekrar "yedim" işaretlenemez (409); kullanıcı "EK olarak" derse (ek=true) ayrı sayılır.

Öğün sözlüğü: kahvalti↔breakfast, ogle↔lunch, aksam↔dinner, ara_ogun↔HERHANGİ bir snack_N.
"""
import json

import pytest
from conftest import SABIT_GUN

from src.budget.durum import gunluk_durum
from src.db.artifacts import artifact_kaydet
from src.db.macros import makro_ekle_db, makro_ozeti_db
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


def _eski_kayit(telefon: str, ogun: str, ek: bool = False) -> None:
    """Görev 29: POST /api/macros/entry kalktı; ESKİ takip kartı kaydı doğrudan DB'ye yazılır (eski veri hesaba girmeye devam eder)."""
    makro_ekle_db(telefon, "self", SABIT_GUN.isoformat(), ogun, "", 200.0, kaynak="takip_karti", ek=ek)


def _db_ozet(telefon: str) -> dict:
    return makro_ozeti_db(telefon, "self", SABIT_GUN.isoformat())


@pytest.mark.parametrize("makro,plan_ogun,beklenen", [
    ("kahvalti", "breakfast", True), ("ogle", "lunch", True), ("aksam", "dinner", True),
    ("ara_ogun", "snack_0", True), ("ara_ogun", "snack_1", True),
    ("kahvalti", "lunch", False), ("aksam", "snack_0", False), ("ara_ogun", "dinner", False),
])
def test_ogun_sozlugu_eslemesi(makro, plan_ogun, beklenen):
    assert makro_plan_ogunu_mu(makro, plan_ogun) is beklenen










def test_takip_kaydi_varken_plana_yedim_409(client):
    login_with_profile(client, "5554440005", "Cift Sayim E")
    _plan("5554440005")
    _eski_kayit("5554440005", "ogle")

    r = _yedim(client, "lunch")

    assert r.status_code == 409 and r.json()["detail"]["code"] == "ogun_zaten_kayitli"
    durumlar = client.get("/api/weekly-plan/meal-status").json()["ogunler"]
    assert all(o["durum"] is None for o in durumlar)


def test_ek_kayit_plana_yedim_i_engellemez(client):
    login_with_profile(client, "5554440006", "Cift Sayim F")
    _plan("5554440006")
    _eski_kayit("5554440006", "ogle", ek=True)

    assert _yedim(client, "lunch").status_code == 200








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
        c.execute("UPDATE meal_status SET updated_at = ?, tarih = date(tarih, ?) WHERE gun = ? AND ogun = ?",
                  ((simdi() - timedelta(days=gun_once)).isoformat(), f"-{gun_once} days", telefon_hesap_icin_gun, ogun))
        c.commit()






def test_ters_yonde_ek_true_takip_kaydini_ek_yapar_ikisi_de_sayilir(client):
    login_with_profile(client, "05554440013", "Cift Sayim M")
    _plan("05554440013")
    _eski_kayit("05554440013", "ogle")

    r = _yedim(client, "lunch")
    assert r.status_code == 409 and len(r.json()["detail"]["kayit_idleri"]) == 1

    r = client.put("/api/weekly-plan/meal-status",
                   json={"gun": BUGUN_GUN, "ogun": "lunch", "durum": "yedim", "ek": True})
    assert r.status_code == 200
    kayit = _db_ozet("05554440013")["ogunler"][0]
    assert kayit["ek"] is True
    d = gunluk_durum("2026-10-07", _hedef(), [_ogun("yedim")], _ozet(("ogle", 200.0, True)), [], [])
    assert d["tuketilen"]["kalori"] == 500.0  # plan 300 + ek 200


def test_silip_isaretle_akisi_ve_butceden_duser(client):
    login_with_profile(client, "05554440014", "Cift Sayim N")
    _plan("05554440014")
    _eski_kayit("05554440014", "ogle")
    kid = _db_ozet("05554440014")["ogunler"][0]["id"]

    assert client.delete(f"/api/macros/entry/{kid}").status_code == 200
    assert _db_ozet("05554440014")["kayit_sayisi"] == 0
    assert _yedim(client, "lunch").status_code == 200


def test_baskasinin_kaydi_silinemez_404(client):
    login_with_profile(client, "05554440015", "Cift Sayim O")
    _eski_kayit("05554440015", "ogle")
    kid = _db_ozet("05554440015")["ogunler"][0]["id"]
    client.post("/api/logout")
    login_with_profile(client, "05554440016", "Cift Sayim P")

    assert client.delete(f"/api/macros/entry/{kid}").status_code == 404
    assert client.delete("/api/macros/entry/999999").status_code == 404


def test_dongu_tarihi_son_yedi_gunde_tek_tarih():
    from datetime import date
    from src.budget.durum import dongu_tarihi
    adlar = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    plan = {"days": [{"day": a} for a in adlar]}
    bugun = date(2026, 10, 14)  # Çarşamba
    assert dongu_tarihi(plan, 2, bugun) == bugun
    assert dongu_tarihi(plan, 0, bugun) == date(2026, 10, 12)  # bu haftanın Pazartesisi
    assert dongu_tarihi(plan, 4, bugun) == date(2026, 10, 9)  # Cuma henüz gelmedi: geçen Cuma
    assert dongu_tarihi(plan, 9, bugun) is None  # plana sığmayan gün
