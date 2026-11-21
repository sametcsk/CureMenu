"""Görev 84 A1-2: WEEKLY_PLAN_FAILED 503 → plan kotası iade edilir (kota koduna dokunulmaz; bu test mevcut davranışı kilitler)."""

from unittest.mock import patch

from test_api import login_with_profile
from test_quota_gates import _get_quota_counter


@patch("src.routers.tools.hafizadakini_getir", return_value=[])
@patch("src.routers.tools.haftalik_plan_olustur", side_effect=RuntimeError("Plan format validation failed"))
def test_plan_503_kotayi_iade_eder(mock_plan, mock_hafiza, client):
    telefon = "05322220091"
    login_with_profile(client, telefon=telefon, kullanici_adi="planiadeuser", ad="Deniz")
    sayac_once = _get_quota_counter(telefon, "plan")

    res = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})

    assert res.status_code == 503, res.text
    assert res.json()["error"]["code"] == "WEEKLY_PLAN_FAILED"
    assert mock_plan.called
    assert _get_quota_counter(telefon, "plan") == sayac_once  # hak geri verildi
