"""Tests for GET /api/profile/goals and activity level / biometry persistence.

Requirements:
- Activity level persistence across profile save and family member management.
- Deterministic calculation via metabolic engine on read.
- Underage (<18) accounts return clinical referral text without calorie numbers.
- Incomplete biometry returns biyometri_onaylanmadi status cleanly.
- Partial profile updates preserve existing biometry (boy, kilo, aktivite_duzeyi) when omitted.
- user_goals table records audit trail.
"""

import pytest
from test_api import login_with_profile


def test_profil_kaydi_ile_aktivite_duzeyi_kaydedilir_ve_hedef_hesaplanir(client):
    telefon = "05321112233"
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="metabolikuser",
        ad="Ayşe",
        yas=30,
        cinsiyet="kadın",
    )

    # Save full biometry including aktivite_duzeyi
    save_resp = client.post(
        "/api/profile/save",
        json={
            "kullanici_adi": "metabolikuser",
            "ad": "Ayşe",
            "yas": 30,
            "cinsiyet": "kadın",
            "boy": 165,
            "kilo": 60,
            "aktivite_duzeyi": "orta",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
        },
    )
    assert save_resp.status_code == 200

    # Read goals
    goals_resp = client.get("/api/profile/goals")
    assert goals_resp.status_code == 200
    data = goals_resp.json()

    assert data["success"] is True
    assert len(data["hedefler"]) == 1
    hedef = data["hedefler"][0]

    assert hedef["hesaplanabilir"] is True
    assert isinstance(hedef["hesaplanabilir"], bool)
    assert isinstance(hedef["engel_nedenleri"], list)
    assert hedef["engel_nedenleri"] == []
    assert hedef["hedef_kcal"] > 1000
    assert hedef["protein_g"] > 0
    assert hedef["karbonhidrat_g"] > 0
    assert hedef["yag_g"] > 0
    assert "tedavi" in data["tibbi_feragat"].lower() or "doktor" in data["tibbi_feragat"].lower() or "tıbbi" in data["tibbi_feragat"].lower()


def test_18_yas_alti_profil_icin_sayi_yok_yonlendirme_metni_var(client):
    telefon = "05321112234"
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="gencuser",
        ad="Ali",
        yas=16,
        cinsiyet="erkek",
    )

    client.post(
        "/api/profile/save",
        json={
            "kullanici_adi": "gencuser",
            "ad": "Ali",
            "yas": 16,
            "cinsiyet": "erkek",
            "boy": 175,
            "kilo": 65,
            "aktivite_duzeyi": "aktif",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
        },
    )

    goals_resp = client.get("/api/profile/goals")
    assert goals_resp.status_code == 200
    data = goals_resp.json()

    assert data["success"] is True
    assert len(data["hedefler"]) == 1
    hedef = data["hedefler"][0]

    # Clinical safety invariant: no numbers for pediatric / adolescent profiles
    assert hedef["hesaplanabilir"] is False
    assert isinstance(hedef["hesaplanabilir"], bool)
    assert isinstance(hedef["engel_nedenleri"], list)
    assert "pediatrik_yas" in hedef["engel_nedenleri"]
    assert hedef["hedef_kcal"] is None
    assert hedef["protein_g"] is None
    assert hedef["karbonhidrat_g"] is None
    assert hedef["yag_g"] is None
    assert hedef["mesaj"] is not None
    assert "pediatri" in hedef["mesaj"].lower() or "büyüme" in hedef["mesaj"].lower() or "uzman" in hedef["mesaj"].lower() or "ergen" in hedef["mesaj"].lower() or "18" in hedef["mesaj"]


def test_biyometri_eksik_ise_biyometri_onaylanmadi_doner(client):
    telefon = "05321112235"
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="eksikbiyometri",
        ad="Can",
        yas=28,
        cinsiyet="erkek",
    )

    # Saved without boy, kilo, aktivite_duzeyi
    goals_resp = client.get("/api/profile/goals")
    assert goals_resp.status_code == 200
    data = goals_resp.json()

    assert data["success"] is True
    assert len(data["hedefler"]) == 1
    hedef = data["hedefler"][0]

    assert hedef["hesaplanabilir"] is False
    assert isinstance(hedef["hesaplanabilir"], bool)
    assert isinstance(hedef["engel_nedenleri"], list)
    assert "biyometri_onaylanmadi" in hedef["engel_nedenleri"]
    assert hedef["hedef_kcal"] is None


def test_boy_kilo_gonderilmezse_kayitli_degerler_korunur(client):
    telefon = "05321112236"
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="korumauser",
        ad="Zeynep",
        yas=32,
        cinsiyet="kadın",
    )

    # First save: full biometry
    client.post(
        "/api/profile/save",
        json={
            "kullanici_adi": "korumauser",
            "ad": "Zeynep",
            "yas": 32,
            "cinsiyet": "kadın",
            "boy": 168,
            "kilo": 58,
            "aktivite_duzeyi": "orta",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
        },
    )

    # Second save: update diseases only, omit boy/kilo/aktivite_duzeyi
    update_resp = client.post(
        "/api/profile/save",
        json={
            "kullanici_adi": "korumauser",
            "ad": "Zeynep",
            "yas": 32,
            "cinsiyet": "kadın",
            "hastaliklar": ["gastrit"],
            "alerjiler": [],
            "ilaclar": [],
        },
    )
    assert update_resp.status_code == 200

    # Profile read: biometry was preserved
    prof_resp = client.get("/api/profile/me")
    assert prof_resp.status_code == 200
    prof_data = prof_resp.json()["profil"]
    assert prof_data["ana_kullanici"]["boy"] == 168
    assert prof_data["ana_kullanici"]["kilo"] == 58
    assert prof_data["ana_kullanici"]["aktivite_duzeyi"] == "orta"
    assert "gastrit" in prof_data["ana_kullanici"]["hastaliklar"]

    # Goals still calculate successfully
    goals_resp = client.get("/api/profile/goals")
    assert goals_resp.status_code == 200
    hedef = goals_resp.json()["hedefler"][0]
    assert hedef["hesaplanabilir"] is True
    assert isinstance(hedef["hesaplanabilir"], bool)
    assert isinstance(hedef["engel_nedenleri"], list)


def test_aile_uyesi_icin_hedef_hesaplanir(client):
    telefon = "05321112237"
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="ailebaba",
        ad="Murat",
        yas=45,
        cinsiyet="erkek",
    )

    # Add a family member with full biometry
    add_resp = client.post(
        "/api/family/add",
        json={
            "ad": "Deniz",
            "yakinlik": "es",
            "yas": 42,
            "cinsiyet": "kadın",
            "boy": 162,
            "kilo": 55,
            "aktivite_duzeyi": "hafif",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
        },
    )
    assert add_resp.status_code == 200
    uye_id = add_resp.json()["uye_id"]

    # Request goal for account
    goals_resp = client.get("/api/profile/goals")
    assert goals_resp.status_code == 200
    data = goals_resp.json()
    assert data["success"] is True
    assert len(data["hedefler"]) == 2

    uye_hedef = next((h for h in data["hedefler"] if h["target_key"] == uye_id or h["ad"] == "Deniz"), None)
    assert uye_hedef is not None
    assert uye_hedef["hesaplanabilir"] is True
    assert isinstance(uye_hedef["hesaplanabilir"], bool)
    assert isinstance(uye_hedef["engel_nedenleri"], list)
    assert uye_hedef["hedef_kcal"] > 1000


def test_user_goals_veritabanina_denetim_izi_yazilir(client):
    from src.db.goals import hedef_getir_db
    from src.db.profiles import account_id_cozumle

    telefon = "05321112238"
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="audituser",
        ad="Selin",
        yas=26,
        cinsiyet="kadın",
    )

    client.post(
        "/api/profile/save",
        json={
            "kullanici_adi": "audituser",
            "ad": "Selin",
            "yas": 26,
            "cinsiyet": "kadın",
            "boy": 170,
            "kilo": 62,
            "aktivite_duzeyi": "orta",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
        },
    )

    # Call endpoint
    resp = client.get("/api/profile/goals")
    assert resp.status_code == 200
    resp_data = resp.json()
    hedef = resp_data["hedefler"][0]

    # Check database persistence
    account_id = account_id_cozumle(telefon)
    assert account_id is not None
    db_hedef = hedef_getir_db(account_id, "self")
    assert db_hedef is not None
    assert db_hedef["hedef_kcal"] == hedef["hedef_kcal"]
    assert db_hedef["formul_versiyonu"] == "mifflin-st-jeor@1"
    assert db_hedef["hesaplanabilir"] is True
    assert isinstance(db_hedef["hesaplanabilir"], bool)
