"""Tests for Quota (Rate Limiting 429) gates across all LLM-consuming endpoints.

Core Invariants Tested:
1. Every metered LLM endpoint returns HTTP 429 with Turkish reset detail when exhausted.
2. CRITICAL CLINICAL SAFETY INVARIANT: Clinical 422 (unresolved health conditions)
   MUST ALWAYS BEAT commercial 429 (quota exhaustion). A user with zero quota remaining
   and an unrecognized medical condition MUST receive 422 clinical safety warning,
   NEVER a 429 billing error.
3. Invalid / malformed / pre-validation requests (400, 413, 422 schema) do not consume quota.
4. Post-repair safety block (422 PLAN_SAFETY_BLOCKED) keeps quota consumed because LLM
   provider cost was actually incurred.
5. Ratchet test: All LLM-consuming routers are strictly registered in UCNOKTA_KOTA_ISLEMI.
"""

import io
import sqlite3
from unittest.mock import patch

import pytest
from test_api import login_with_profile

from src.messages import KOTA_ASILDI_YUKSELTME

# `src/messages.py:kota_asildi_metni` ile aynı sözlük. Kullanıcı ham anahtarı
# (`lab_scan`) hiçbir zaman görmez; 429 gövdesi bu okunabilir adı taşır.
OKUNABILIR_ISLEM = {"chat": "sohbet", "plan": "beslenme planı", "lab_scan": "tahlil okuma"}


def _kota_reddi_dogrula(res, islem: str) -> None:
    """429 sözleşmesi: Türkçe kota metni, yükseltme daveti, ham anahtar sızıntısı yok.

    Cümlenin tamamı buraya kopyalanmaz. Kopyalansaydı `src/messages.py` içindeki her
    metin iyileştirmesi sekiz testi birden kırmızıya çevirir ve testler ürünü korumak
    yerine ürünü dondururdu. Sabit olan sözleşmedir, cümle değil.
    """
    assert res.status_code == 429, f"beklenen 429, gelen {res.status_code}: {res.text}"
    detail = res.json()["detail"]
    assert OKUNABILIR_ISLEM[islem] in detail
    assert KOTA_ASILDI_YUKSELTME in detail
    assert "_" not in detail, f"ham kota anahtari kullaniciya sizmis: {detail}"


def _exhaust_quota_in_db(telefon: str, islem: str):
    """Directly set the user's counter to match the tier limit in DB.

    The limit is read from the account's *effective* tier rather than hardcoded to
    free: a hardcoded number silently stops exhausting anything the day a test user
    is given a paid plan, and the endpoint then answers 200 while the test still
    claims to be testing exhaustion.

    `kota_durumu_db` also creates the quota row, which is lazy: without it the UPDATE
    below would touch zero rows and the test would silently assert against a user who
    still has a full allowance.
    """
    from src.database import get_connection
    from src.db.billing import ISLEM_KOTA_ALANI, kota_durumu_db
    from src.db.profiles import account_id_cozumle

    account_id = account_id_cozumle(telefon)
    assert account_id is not None
    alan = ISLEM_KOTA_ALANI[islem]
    limit = kota_durumu_db(account_id)["limitler"][islem]  # tüketmez, satırı da var eder

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            UPDATE user_quotas
               SET {alan} = ?
             WHERE account_id = ?
            """,
            (limit, account_id),
        )
        conn.commit()


def _get_quota_counter(telefon: str, islem: str) -> int:
    from src.database import get_connection
    from src.db.billing import ISLEM_KOTA_ALANI
    from src.db.profiles import account_id_cozumle

    account_id = account_id_cozumle(telefon)
    assert account_id is not None
    alan = ISLEM_KOTA_ALANI[islem]

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT {alan} FROM user_quotas WHERE account_id = ?",
            (account_id,),
        )
        row = cursor.fetchone()
        return row[0] if row else 0


# --------------------------------------------------------------------------
# 1. 429 Quota exhaustion across all 8 metered endpoints
# --------------------------------------------------------------------------


def test_chat_endpoint_tukenme_429_uretir(client):
    telefon = "05322220001"
    login_with_profile(client, telefon=telefon, kullanici_adi="chatkotauser", ad="Ali")

    _exhaust_quota_in_db(telefon, "chat")

    res = client.post("/api/chat", json={"mesaj": "Merhaba", "kimin_icin": "kendim"})
    _kota_reddi_dogrula(res, "chat")


def test_scan_menu_endpoint_tukenme_429_uretir(client):
    telefon = "05322220002"
    login_with_profile(client, telefon=telefon, kullanici_adi="menukotauser", ad="Veli")

    _exhaust_quota_in_db(telefon, "chat")

    # Kota kapısı `scrape_menu_from_url` çağrısından önce durur; bu yüzden 429 testi
    # ağa çıkmaz ve URL'in gerçekten çözülmesi gerekmez.
    res = client.post("/api/scan-menu", json={"url": "https://ornek-restoran.test/menu"})
    _kota_reddi_dogrula(res, "chat")


def test_scan_menu_image_endpoint_tukenme_429_uretir(client):
    telefon = "05322220003"
    login_with_profile(client, telefon=telefon, kullanici_adi="imagekotauser", ad="Zeynep")

    _exhaust_quota_in_db(telefon, "chat")

    res = client.post(
        "/api/scan-menu-image",
        json={"image_base64": "/9j/4AAQSkZJRgABAQEASABIAAD"},
    )
    _kota_reddi_dogrula(res, "chat")


def test_fridge_scan_endpoint_tukenme_429_uretir(client):
    telefon = "05322220004"
    login_with_profile(client, telefon=telefon, kullanici_adi="fridgekotauser", ad="Can")

    _exhaust_quota_in_db(telefon, "chat")

    res = client.post(
        "/api/fridge-scan",
        json={"image_base64": "/9j/4AAQSkZJRgABAQEASABIAAD"},
    )
    _kota_reddi_dogrula(res, "chat")


def test_shopping_list_endpoint_tukenme_429_uretir(client):
    telefon = "05322220005"
    login_with_profile(client, telefon=telefon, kullanici_adi="shopkotauser", ad="Elif")

    _exhaust_quota_in_db(telefon, "chat")

    res = client.post(
        "/api/shopping-list",
        json={"plan_metni": "Pazartesi: Izgara tavuk salata, Salı: Mercimek çorbası"},
    )
    _kota_reddi_dogrula(res, "chat")


def test_plan_action_endpoint_tukenme_429_uretir(client):
    telefon = "05322220006"
    login_with_profile(client, telefon=telefon, kullanici_adi="actionkotauser", ad="Burak")

    _exhaust_quota_in_db(telefon, "chat")

    res = client.post(
        "/api/plan-action",
        json={"action_type": "recipe", "meal_text": "Izgara Somon"},
    )
    _kota_reddi_dogrula(res, "chat")


def test_weekly_plan_endpoint_tukenme_429_uretir(client):
    telefon = "05322220007"
    login_with_profile(client, telefon=telefon, kullanici_adi="plankotauser", ad="Cem")

    _exhaust_quota_in_db(telefon, "plan")

    res = client.post(
        "/api/weekly-plan",
        json={"gun_sayisi": 3, "ogunler": ["aksam"]},
    )
    _kota_reddi_dogrula(res, "plan")


def test_upload_health_record_endpoint_tukenme_429_uretir(client):
    telefon = "05322220008"
    login_with_profile(client, telefon=telefon, kullanici_adi="labkotauser", ad="Gökhan")

    _exhaust_quota_in_db(telefon, "lab_scan")

    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hemoglobin: 14.2 g/dL")
    pdf_bytes = doc.write()
    doc.close()

    files = {"file": ("tahlil.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    res = client.post("/api/upload-health-record", files=files)
    _kota_reddi_dogrula(res, "lab_scan")


# --------------------------------------------------------------------------
# 2. CRITICAL: 422 Clinical Safety Beats 429 Quota Exhaustion
# --------------------------------------------------------------------------


def test_klinik_422_ticari_429_kapisini_yener(client):
    """When a user has BOTH exhausted quota and an unresolved medical condition,
    the system MUST return 422 (clinical safety block), NEVER 429 (billing error).

    This guarantees clinical invariants are always visible to the user and not masked
    by quota walls.
    """
    telefon = "05322220009"
    # Profile with unrecognized/unresolvable condition
    login_with_profile(
        client,
        telefon=telefon,
        kullanici_adi="unresolvedsafeuser",
        ad="Merve",
        hastaliklar=["tedavisi_tanimsiz_sendrom_xyz123"],
    )

    # Exhaust all quotas
    _exhaust_quota_in_db(telefon, "chat")
    _exhaust_quota_in_db(telefon, "plan")

    initial_chat_count = _get_quota_counter(telefon, "chat")
    initial_plan_count = _get_quota_counter(telefon, "plan")

    def _klinik_422_dogrula(res, ucnokta: str) -> None:
        """422 yetmez: *klinik* 422 olmalı.

        Şema hatası da 422 döner. Yalnızca koda bakan bir test, gövdesi yanlış
        yazılmış bir istekle de yeşil kalır ve asıl korumak istediği sırayı --
        klinik kapı ticari kapıdan önce -- hiç sınamaz. Bu yüzden gövdenin
        çözülemeyen profil kaydından geldiğini de doğruluyoruz.
        """
        assert res.status_code == 422, f"{ucnokta}: beklenen 422, gelen {res.status_code}: {res.text}"
        assert (
            "tedavisi_tanimsiz_sendrom_xyz123" in res.text or "Güvenliğiniz için" in res.text
        ), f"{ucnokta}: 422 klinik değil, şema hatası olabilir: {res.text}"

    # 1. /api/scan-menu -> must be 422, not 429
    _klinik_422_dogrula(
        client.post("/api/scan-menu", json={"url": "https://ornek-restoran.test/menu"}),
        "/api/scan-menu",
    )

    # 2. /api/weekly-plan -> must be 422, not 429
    _klinik_422_dogrula(
        client.post("/api/weekly-plan", json={"gun_sayisi": 3, "ogunler": ["aksam"]}),
        "/api/weekly-plan",
    )

    # 3. /api/fridge-scan -> must be 422, not 429
    _klinik_422_dogrula(
        client.post("/api/fridge-scan", json={"image_base64": "/9j/4AAQSkZJRgABAQEASABIAAD"}),
        "/api/fridge-scan",
    )

    # 4. /api/plan-action -> must be 422, not 429
    _klinik_422_dogrula(
        client.post("/api/plan-action", json={"action_type": "recipe", "meal_text": "Tavuk"}),
        "/api/plan-action",
    )

    # Counters MUST NOT have been incremented beyond limit
    assert _get_quota_counter(telefon, "chat") == initial_chat_count
    assert _get_quota_counter(telefon, "plan") == initial_plan_count


# --------------------------------------------------------------------------
# 3. Pre-validation failures do not consume quota
# --------------------------------------------------------------------------


def test_gecersiz_istek_kota_tuketmez(client):
    telefon = "05322220010"
    login_with_profile(client, telefon=telefon, kullanici_adi="invalidrequser", ad="Oğuz")

    assert _get_quota_counter(telefon, "lab_scan") == 0

    # Upload invalid non-pdf text file
    files = {"file": ("not_a_report.txt", io.BytesIO(b"random text"), "text/plain")}
    res = client.post("/api/upload-health-record", files=files)
    assert res.status_code in (400, 422)

    # Quota counter MUST remain 0
    assert _get_quota_counter(telefon, "lab_scan") == 0


# --------------------------------------------------------------------------
# 4. Ratchet test: All LLM-consuming endpoints are registered
# --------------------------------------------------------------------------


def test_ratchet_tum_llm_cagiran_routerlar_kotaya_bagli():
    from src.quota_gate import UCNOKTA_KOTA_ISLEMI

    expected_endpoints = {
        "/api/chat": "chat",
        "/api/scan-menu": "chat",
        "/api/scan-menu-image": "chat",
        "/api/fridge-scan": "chat",
        "/api/shopping-list": "chat",
        "/api/plan-action": "chat",
        "/api/weekly-plan": "plan",
        "/api/upload-health-record": "lab_scan",
    }

    for path, expected_islem in expected_endpoints.items():
        assert path in UCNOKTA_KOTA_ISLEMI, f"{path} is missing from UCNOKTA_KOTA_ISLEMI"
        assert UCNOKTA_KOTA_ISLEMI[path] == expected_islem


# --------------------------------------------------------------------------
# 6. QUOTA_BYPASS test anahtarı: yalnız kota atlanır, klinik kapı aynen kalır
# --------------------------------------------------------------------------

_SAHTE_PLAN = {
    "days": [{"day": "Pazartesi", "breakfast": "Yulaf lapası", "lunch": "Mercimek çorbası",
              "dinner": "Izgara sebze", "snacks": [], "notes": []}],
    "summary": "Plan",
    "warnings": [],
    "confidence": {},
}


def test_quota_bypass_varsayilan_kapali():
    from src.config import Settings

    assert Settings.model_fields["QUOTA_BYPASS"].default is False


@patch("src.routers.tools.hafizadakini_getir", return_value=[])
@patch("src.routers.tools.haftalik_plan_olustur", return_value=_SAHTE_PLAN)
def test_quota_bypass_kapaliyken_429_aynen_doner(mock_plan, mock_hafiza, client):
    telefon = "05322220011"
    login_with_profile(client, telefon=telefon, kullanici_adi="bypasskapali", ad="Deniz")
    _exhaust_quota_in_db(telefon, "plan")

    _kota_reddi_dogrula(client.post("/api/weekly-plan", json={"kimin_icin": "kendim"}), "plan")
    mock_plan.assert_not_called()


@patch("src.routers.tools.hafizadakini_getir", return_value=[])
@patch("src.routers.tools.haftalik_plan_olustur", return_value=_SAHTE_PLAN)
def test_quota_bypass_acikken_tukenmis_ucretsiz_hesapta_plan_uretilir(mock_plan, mock_hafiza, client, monkeypatch):
    from src.config import settings

    telefon = "05322220012"
    login_with_profile(client, telefon=telefon, kullanici_adi="bypassacik", ad="Deniz")
    _exhaust_quota_in_db(telefon, "plan")
    sayac_once = _get_quota_counter(telefon, "plan")
    monkeypatch.setattr(settings, "QUOTA_BYPASS", True)

    res = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})

    assert res.status_code == 200, res.text
    assert res.json()["ok"] is True
    assert _get_quota_counter(telefon, "plan") == sayac_once  # sayaç yakılmadı


def test_quota_bypass_acikken_klinik_422_yine_kazanir(client, monkeypatch):
    """Bypass kotayı atlar, determinist klinik kapıyı asla."""
    from src.config import settings

    monkeypatch.setattr(settings, "QUOTA_BYPASS", True)
    login_with_profile(client, telefon="05322220013", kullanici_adi="bypassklinik", ad="Deniz",
                       hastaliklar=["Bilinmeyen Nadir Sendrom XYZ"])

    res = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})

    assert res.status_code == 422
    assert res.json()["error"]["code"] == "UNRESOLVED_PROFILE_HEALTH"


def test_kota_donemi_tek_saat_kaynagindan(test_db_path, sabit_saat):
    """Kota dönemi `src.saat`'ten başlar: 22:30 UTC -> İstanbul 01:30 (ertesi gün)."""
    from datetime import datetime, timezone

    from src.db.billing import kota_durumu_db
    from src.quota_gate import kota_tuket_veya_reddet

    sabit_saat.ayarla(datetime(2026, 10, 13, 22, 30, tzinfo=timezone.utc))
    fis = kota_tuket_veya_reddet("hesap-saat-1", "chat")

    assert fis is not None
    assert fis.tuketim_ani.startswith("2026-10-14T01:30")
    durum = kota_durumu_db("hesap-saat-1")
    assert durum["donem_baslangic"].startswith("2026-10-14T01:30")
    assert durum["sifirlanma_tarihi"].startswith("2026-11-13T01:30")
