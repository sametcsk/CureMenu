"""Görev 84 Faz A2 (İş 2): bütçe/hafta N+1 sabitlik, favicon ve /kayit link testleri."""
from __future__ import annotations

from datetime import date, timedelta
import json
import sqlite3
from unittest.mock import patch

from src.budget import baglam as butce_baglam, servis as butce_servis
from src.database import artifact_kaydet
from src.db.meal_status import ogun_durumu_kaydet_db, plan_ref
from src.db.profiles import account_id_cozumle
from src.verified_recipes import _plan_havuzu_onbellek_temizle
from test_api import login_with_profile


def _baglan(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _yedi_gun_tarif_ve_plan_ekle(db_path: str, telefon: str) -> tuple[dict, str]:
    """7 gün × 4 farklı doğrulanmış tarif (28 benzersiz öğün) ve kayıtlı plan oluşturur."""
    gunler = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
    plan_gunleri = []
    with _baglan(db_path) as conn:
        for i, gun_adi in enumerate(gunler):
            adlar = {
                "breakfast": f"A2B Kahvalti {i}",
                "lunch": f"A2B Ogle {i}",
                "dinner": f"A2B Aksam {i}",
                "snack_0": f"A2B Ara {i}",
            }
            for ogun, ad in adlar.items():
                kat = "kahvaltı" if ogun == "breakfast" else ("ara öğün" if ogun == "snack_0" else "ana yemek")
                conn.execute(
                    "INSERT OR REPLACE INTO verified_recipes "
                    "(recipe_id, ad, kategori, malzemeler_json, porsiyon, hazirlanis, kalori, protein_g, "
                    "karbonhidrat_g, yag_g, sodyum_mg, besin_kaynagi, aktif, onaylayan_uzman, created_at) "
                    "VALUES (?, ?, ?, ?, '1 porsiyon', 'Karıştır.', 320.0, 14.0, 42.0, 8.0, 180.0, "
                    "'usda_sr_legacy_v1', 1, 'dyt-test', '2026-10-01T00:00:00Z')",
                    (f"a2b_r_{i}_{ogun}", ad, kat, json.dumps([{"ham_ad": "yulaf", "ad": "50 g yulaf"}], ensure_ascii=False)),
                )
            plan_gunleri.append({
                "day": gun_adi,
                "breakfast": adlar["breakfast"],
                "lunch": adlar["lunch"],
                "dinner": adlar["dinner"],
                "snacks": [adlar["snack_0"]],
                "notes": [],
            })
        plan = {"days": plan_gunleri, "summary": "7 günlük test planı", "warnings": []}
        artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False), conn=conn)
        conn.commit()
    return plan, plan_ref(plan)


def test_butce_hafta_tarif_havuzu_cagri_sayisi_gun_sayisindan_bagimsiz_sabit(client, test_db_path):
    """hafta() içinde suz_tarifleri (tarif_havuzu) çağrısı gün sayısıyla (N) büyümez: sabit <= 1."""
    telefon = "5558422001"
    login_with_profile(client, telefon, "Butce Hafta Test")
    _plan, _ref = _yedi_gun_tarif_ve_plan_ekle(test_db_path, telefon)

    import src.verified_recipes as vr

    asil_suz = vr.suz_tarifleri
    cagri_sayilari: list[int] = []
    acc_id = account_id_cozumle(telefon)
    for gun_sayisi in (1, 7):
        _plan_havuzu_onbellek_temizle()
        sayac = {"n": 0}

        def sayan_suz(*args, **kwargs):
            sayac["n"] += 1
            return asil_suz(*args, **kwargs)

        with patch.object(vr, "suz_tarifleri", side_effect=sayan_suz):
            with _baglan(test_db_path) as db:
                b = butce_baglam.kur(telefon, acc_id, "kendim", db)
                butce_servis.hafta(b, date(2026, 11, 22), gun_sayisi=gun_sayisi)
        cagri_sayilari.append(sayac["n"])

    assert cagri_sayilari[0] == cagri_sayilari[1], f"Gün sayısıyla arttı: 1 gün={cagri_sayilari[0]}, 7 gün={cagri_sayilari[1]}"
    assert cagri_sayilari[1] <= 1, f"7 günlük hafta() için tarif_havuzu <= 1 olmalı, oldu: {cagri_sayilari[1]}"


def test_butce_hafta_eski_kopyasiz_yedim_kayitlarinda_da_sabit(client, test_db_path):
    """Kopyasız eski 'yedim' satırları 7 güne yayılsa bile suz_tarifleri <= 1 kez çalışır."""
    telefon = "5558422002"
    login_with_profile(client, telefon, "Butce Eski Yedim")
    _plan, ref = _yedi_gun_tarif_ve_plan_ekle(test_db_path, telefon)
    bugun = date(2026, 11, 22)
    acc_id = account_id_cozumle(telefon)

    with _baglan(test_db_path) as db:
        for i in range(7):
            t = bugun - timedelta(days=i)
            gun_idx = t.weekday()
            ogun_durumu_kaydet_db(acc_id, "kendim", ref, gun_idx, "breakfast", "yedim", t.isoformat(), None, conn=db)
            ogun_durumu_kaydet_db(acc_id, "kendim", ref, gun_idx, "lunch", "yedim", t.isoformat(), None, conn=db)
        db.commit()

    import src.verified_recipes as vr

    asil_suz = vr.suz_tarifleri
    cagri_sayilari: list[int] = []
    for gun_sayisi in (1, 7):
        _plan_havuzu_onbellek_temizle()
        sayac = {"n": 0}

        def sayan_suz(*args, **kwargs):
            sayac["n"] += 1
            return asil_suz(*args, **kwargs)

        with patch.object(vr, "suz_tarifleri", side_effect=sayan_suz):
            with _baglan(test_db_path) as db:
                b = butce_baglam.kur(telefon, acc_id, "kendim", db)
                ozet = butce_servis.hafta(b, bugun, gun_sayisi=gun_sayisi)
        assert ozet["gunler"][-1]["kalori"] == 640.0
        cagri_sayilari.append(sayac["n"])

    assert cagri_sayilari[0] == cagri_sayilari[1] == 1, f"Sabit 1 bekleniyordu: {cagri_sayilari}"


def test_favicon_200_doner(client):
    assert client.get("/favicon.ico").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200


def test_kayit_sayfasi_guven_linki_guven_sayfasina_gider(client):
    html = client.get("/kayit").text
    assert 'href="/guven"' in html
    assert '>Güven &amp; Hakkında<' in html or '>Güven & Hakkında<' in html
    assert 'href="/giris" class="text-sm font-bold text-muted hover:text-primary">Güven' not in html
