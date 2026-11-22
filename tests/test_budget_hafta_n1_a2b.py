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


# ---- N+1 Eşdeğerlik ve Profil Yalıtımı Testleri ----------------------------

_ESDEGERLIK_TARIFLERI = (
    ("eq_guvenli", "A2B Sulu Tavuk", "ana yemek", ["tavuk göğsü", "kabak", "zeytinyağı"], 340.0, 210.0),
    ("eq_fistik", "A2B Fıstıklı Bar", "ara öğün", ["yer fıstığı", "yulaf"], 260.0, 40.0),
    ("eq_sut", "A2B Sütlü Yulaf", "kahvaltı", ["süt", "yulaf", "elma"], 290.0, 95.0),
    ("eq_greyfurt", "A2B Greyfurt Suyu", "içecek", ["greyfurt"], 90.0, 5.0),
    ("eq_ispanak", "A2B Ispanaklı Omlet", "kahvaltı", ["ıspanak", "yumurta", "zeytinyağı"], 310.0, 180.0),
    ("eq_tuzlu", "A2B Aşırı Tuzlu Cips", "ara öğün", ["patates", "tuz"], 300.0, 2500.0),
)


def _esdegerlik_tariflerini_ekle(db_path: str) -> list[str]:
    with _baglan(db_path) as conn:
        for rid, ad, kat, malz, kcal, na in _ESDEGERLIK_TARIFLERI:
            conn.execute(
                "INSERT OR REPLACE INTO verified_recipes "
                "(recipe_id, ad, kategori, malzemeler_json, porsiyon, hazirlanis, kalori, protein_g, "
                "karbonhidrat_g, yag_g, sodyum_mg, besin_kaynagi, aktif, onaylayan_uzman, created_at) "
                "VALUES (?, ?, ?, ?, '1 porsiyon', 'Karıştır.', ?, 18.0, 30.0, 9.0, ?, "
                "'usda_sr_legacy_v1', 1, 'dyt-test', '2026-10-01T00:00:00Z')",
                (rid, ad, kat, json.dumps([{"ham_ad": m, "ad": m} for m in malz], ensure_ascii=False), kcal, na),
            )
        conn.commit()
    return [t[1] for t in _ESDEGERLIK_TARIFLERI]


def _snap_kur(acct: str, *, hastaliklar=(), alerjiler=(), ilaclar=()):
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile

    uye = AileUyesi(
        id=f"u_{acct}",
        ad="Sentetik",
        yas=42,
        boy=170,
        kilo=70,
        cinsiyet=Cinsiyet.KADIN,
        hastaliklar=list(hastaliklar),
        alerjiler=list(alerjiler),
        ilaclar=list(ilaclar),
    )
    return resolve_profile_snapshot_from_profile(acct, KullaniciProfili(ana_kullanici=uye), "kendim")


def _ozetle(sonuc: dict | None):
    if sonuc is None:
        return None
    return (
        sonuc["recipe_id"],
        sonuc["ad"],
        sonuc["kalori"],
        sonuc["sodyum_mg"],
        tuple(sonuc.get("uyarilar") or ()),
    )


def test_suz_tarifleri_toplu_ve_tek_tek_esdeger_dort_profil(test_db_path):
    """Toplu önyükleme (on_yukle) eski tek tek çözücüyle 4 farklı profilde birebir aynı güvenli kümeyi verir."""
    import src.database as db_mod
    from src.verified_recipes import guvenli_tarif_cozucu

    db_mod._ensure_db()
    adlar = _esdegerlik_tariflerini_ekle(test_db_path)

    profiller = {
        "alerjik": _snap_kur("eq_al", alerjiler=["yer fıstığı", "süt"]),
        "kbh": _snap_kur("eq_kbh", hastaliklar=["kronik böbrek hastalığı"]),
        "ilacli": _snap_kur("eq_ilac", ilaclar=["warfarin", "atorvastatin"]),
        "kisitsiz": _snap_kur("eq_bos"),
    }

    with _baglan(test_db_path) as conn:
        for ad_p, snap in profiller.items():
            _plan_havuzu_onbellek_temizle()
            tekil_coz = guvenli_tarif_cozucu(snap, conn=conn)
            tekil_sonuc = {ad: _ozetle(tekil_coz(ad)) for ad in adlar}

            _plan_havuzu_onbellek_temizle()
            toplu_coz = guvenli_tarif_cozucu(snap, conn=conn)
            toplu_coz.on_yukle(adlar)
            toplu_sonuc = {ad: _ozetle(toplu_coz(ad)) for ad in adlar}

            assert toplu_sonuc == tekil_sonuc, f"{ad_p} profilinde eşdeğerlik bozuldu: {toplu_sonuc} != {tekil_sonuc}"


def test_onyukleme_farkli_profiller_arasinda_sizmaz(test_db_path):
    """Önbellek temizlenmeden arka arkaya iki farklı profilde önyükleme: birinin sonucu ötekine taşınmaz."""
    import src.database as db_mod
    from src.verified_recipes import guvenli_tarif_cozucu

    db_mod._ensure_db()
    adlar = _esdegerlik_tariflerini_ekle(test_db_path)
    kisitsiz = _snap_kur("iso_a")
    alerjik = _snap_kur("iso_b", alerjiler=["yer fıstığı", "süt"])

    _plan_havuzu_onbellek_temizle()
    with _baglan(test_db_path) as conn:
        coz_a = guvenli_tarif_cozucu(kisitsiz, conn=conn)
        coz_a.on_yukle(adlar)
        assert coz_a("A2B Fıstıklı Bar") is not None
        assert coz_a("A2B Sütlü Yulaf") is not None

        # Önbellek temizlenmeden hemen alerjik profil çalıştırılır: fıstık ve süt KESİNLİKLE None olmalı.
        coz_b = guvenli_tarif_cozucu(alerjik, conn=conn)
        coz_b.on_yukle(adlar)
        assert coz_b("A2B Fıstıklı Bar") is None
        assert coz_b("A2B Sütlü Yulaf") is None
        assert coz_b("A2B Sulu Tavuk") is not None

        # Ters sıra: alerjik sonrası kısıtsız profilde tekrar erişilebilir olmalı.
        coz_a2 = guvenli_tarif_cozucu(kisitsiz, conn=conn)
        coz_a2.on_yukle(adlar)
        assert coz_a2("A2B Fıstıklı Bar") is not None


def test_budget_week_altin_cikti_eski_ve_yeni_birebir_ayni(client, test_db_path):
    """Sentetik 7 günlük karmada yeni hafta() çıktısı, eski tek-tek gun_durumu() altın çıktısıyla birebir aynıdır."""
    from src.budget.haftalik import haftalik_ozet
    from src.db.budget import kalem_ekle_db
    from src.db.macros import makro_ekle_db

    telefon = "5558422003"
    login_with_profile(client, telefon, "Altin Cikti Test")
    _plan, ref = _yedi_gun_tarif_ve_plan_ekle(test_db_path, telefon)
    bugun = date(2026, 11, 22)
    acc_id = account_id_cozumle(telefon)

    with _baglan(test_db_path) as db:
        # Gün 0 ve 2: modern besin kopyalı "yedim"
        for d_off in (0, 2):
            t = bugun - timedelta(days=d_off)
            kopya = {
                "kalori": 333.0, "sodyum_mg": 175.0, "sodyum_alt_sinir_mg": None,
                "potasyum_mg": None, "fosfor_mg": None, "yaklasik": False,
                "kalori_bilinmiyor": False, "sodyum_bilinmiyor": False,
                "potasyum_bilinmiyor": True, "fosfor_bilinmiyor": True,
                "besin_kaynagi": "usda_sr_legacy_v1",
            }
            ogun_durumu_kaydet_db(acc_id, "kendim", ref, t.weekday(), "breakfast", "yedim", t.isoformat(), kopya, conn=db)
        # Gün 1 ve 3: eski kopyasız "yedim"
        for d_off in (1, 3):
            t = bugun - timedelta(days=d_off)
            ogun_durumu_kaydet_db(acc_id, "kendim", ref, t.weekday(), "lunch", "yedim", t.isoformat(), None, conn=db)
        # Gün 4: "farkli" ve "yemedim" + ek kalem + makro kaydı
        t4 = bugun - timedelta(days=4)
        ogun_durumu_kaydet_db(acc_id, "kendim", ref, t4.weekday(), "dinner", "yemedim", t4.isoformat(), None, conn=db)
        kalem_ekle_db(acc_id, "kendim", t4.isoformat(), "Elma", 95.0, 2.0, False, "atistirmalik", conn=db)
        makro_ekle_db(telefon, "self", t4.isoformat(), "ogle", "Ek ogun", 410, kaynak="takip_karti", conn=db)
        db.commit()

    _plan_havuzu_onbellek_temizle()
    with _baglan(test_db_path) as db:
        b_eski = butce_baglam.kur(telefon, acc_id, "kendim", db)
        altin = haftalik_ozet([
            butce_servis.gun_durumu(b_eski, bugun - timedelta(days=i), planlanan_gerekli=True)
            for i in range(6, -1, -1)
        ])

    _plan_havuzu_onbellek_temizle()
    with _baglan(test_db_path) as db:
        b_yeni = butce_baglam.kur(telefon, acc_id, "kendim", db)
        yeni = butce_servis.hafta(b_yeni, bugun)

    assert yeni == altin, f"Altın çıktı eşleşmedi:\nYENI={yeni}\nALTIN={altin}"

