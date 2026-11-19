"""Antigravity MVP P0: guvenli_tarif_cozucu önbellek + doğrulanmış snack + 1-çağrılı shopping-list."""
from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

from tests.test_api import login_with_profile


def _seed_snacks_and_meals(db_path: str) -> None:
    import src.database as db

    db._ensure_db()
    rows = [
        ("p0_k1", "Yulaflı Muz Kasesi", "kahvaltı", ["yulaf", "muz", "badem sütü"], 290.0),
        ("p0_a1", "Fırında Sebzeli Tavuk", "ana yemek", ["tavuk göğsü", "kabak", "zeytinyağı"], 360.0),
        ("p0_s1", "Avokadolu Smoothie", "içecek", ["avokado", "salatalık", "limon"], 160.0),
        ("p0_s2", "Fırın Elma", "tatlı", ["elma", "tarçın"], 110.0),
        ("p0_s3", "Havuçlu Yoğurt", "ara öğün", ["havuç", "yoğurt", "dereotu"], 125.0),
        ("p0_s4", "Fıstıklı Bar", "ara öğün", ["yer fıstığı", "hurma"], 240.0),
    ]
    conn = sqlite3.connect(db_path)
    for rid, ad, kat, malz, kcal in rows:
        conn.execute(
            "INSERT OR REPLACE INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, porsiyon, hazirlanis, kalori, aktif, onaylayan_uzman, created_at) "
            "VALUES (?, ?, ?, ?, '1 porsiyon', 'Karıştırıp servis edin.', ?, 1, 'dyt-test', '2026-10-01T00:00:00Z')",
            (rid, ad, kat, json.dumps([{"ham_ad": m, "ad": m} for m in malz], ensure_ascii=False), kcal),
        )
    conn.commit()
    conn.close()


def test_guvenli_tarif_cozucu_tekrar_cagrilarda_onbellekten_doner(test_db_path):
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile
    from src.verified_recipes import _plan_havuzu_onbellek_temizle, guvenli_tarif_cozucu

    _plan_havuzu_onbellek_temizle()
    _seed_snacks_and_meals(test_db_path)
    snap = resolve_profile_snapshot_from_profile(
        "p0acct", KullaniciProfili(ana_kullanici=AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.KADIN)), "kendim"
    )
    with patch("src.routers.tools._check_tool_output_safety", return_value={"blocked": False, "warnings": [], "evidence_findings": []}) as mock_sec:
        c1 = guvenli_tarif_cozucu(snap)
        c2 = guvenli_tarif_cozucu(snap)
        for _ in range(7):
            assert c1("Yulaflı Muz Kasesi") is not None
            assert c2("Yulaflı Muz Kasesi") is not None
        assert mock_sec.call_count == 1


def test_plan_action_snack_dogrulanmis_havuzdan_llmsiz_onerir(client, test_db_path):
    _seed_snacks_and_meals(test_db_path)
    login_with_profile(client, "5555088001", "Snack Test", alerjiler=["yer fıstığı"])

    with patch("src.routers.tools.invoke_with_model_fallback", side_effect=AssertionError("LLM çağrılmamalı")):
        r = client.post("/api/plan-action", json={"action_type": "snack", "meal_text": "Atıştırmalık", "plan_text": "Havuçlu Yoğurt", "kimin_icin": "kendim"})
    assert r.status_code == 200, r.text
    govde = r.json()
    assert govde["kaynak"] == "dogrulanmis"
    metin = govde["result"]["snack_onerileri"]
    assert "Fıstıklı Bar" not in metin
    assert "Fırın Elma" in metin and "Avokadolu Smoothie" in metin


def test_shopping_list_kayitli_plandan_hazir_malzemeyle_tek_llm_cagrisi_yapar(client):
    from src.database import artifact_kaydet

    login_with_profile(client, "5555088002", "Shop Test")
    plan = {
        "days": [{
            "day": "Pazartesi",
            "breakfast": "Yulaf", "lunch": "Tavuk", "dinner": "Çorba", "snacks": ["Elma"],
            "meal_details": {
                "breakfast": {"name": "Yulaf", "ingredients": ["yulaf", "badem sütü"]},
                "lunch": {"name": "Tavuk", "ingredients": ["tavuk göğsü", "kabak"]},
                "dinner": {"name": "Çorba", "ingredients": ["mercimek", "zeytinyağı"]},
            },
            "snack_details": [{"name": "Elma", "ingredients": ["elma", "tarçın"]}],
        }],
        "summary": "Test plan", "warnings": [],
    }
    artifact_kaydet("5555088002", "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False), ref_id="fp1")

    with patch("src.economist_agent.invoke_with_model_fallback", return_value=SimpleNamespace(content="| Yulaf | Market | 50 ₺ |\n**Tahmini Toplam:** 300 ₺")) as mock_llm:
        r = client.post("/api/shopping-list", json={"plan_metni": "Pazartesi planı", "kimin_icin": "kendim"})
    assert r.status_code == 200, r.text
    assert mock_llm.call_count == 1
    assert "yulaf" in mock_llm.call_args.args[0].lower() and "tavuk göğsü" in mock_llm.call_args.args[0].lower()


def test_shopping_list_evren_zaman_asimi_yerse_deterministik_liste_doner(client):
    from src.database import artifact_kaydet

    login_with_profile(client, "5555088003", "Shop Timeout Test")
    plan = {
        "days": [{
            "day": "Pazartesi",
            "breakfast": "Yulaf", "lunch": "Tavuk", "dinner": "Çorba", "snacks": ["Elma"],
            "meal_details": {
                "breakfast": {"name": "Yulaf", "ingredients": ["yulaf", "yoğurt"]},
                "lunch": {"name": "Tavuk", "ingredients": ["tavuk göğsü", "kabak"]},
                "dinner": {"name": "Çorba", "ingredients": ["mercimek", "zeytinyağı"]},
            },
            "snack_details": [{"name": "Elma", "ingredients": ["elma", "tarçın"]}],
        }],
        "summary": "Test plan", "warnings": [],
    }
    artifact_kaydet("5555088003", "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False), ref_id="fp2")

    with patch("src.economist_agent.invoke_with_model_fallback", side_effect=TimeoutError("EVREN ReadTimeout")):
        r = client.post("/api/shopping-list", json={"plan_metni": "Pazartesi planı", "kimin_icin": "kendim"})
    assert r.status_code == 200, r.text
    rapor = r.json()["rapor"]
    assert "tavuk göğsü" in rapor.lower() and "mercimek" in rapor.lower()
    assert "₺" not in rapor  # fiyat tahmini servisi yanıt vermediğinde sahte TL fiyatı uydurulmaz


def test_shopping_list_riza_gerekli_hatasini_yutmaz():
    import pytest
    from src.economist_agent import alisveris_ve_butce_hesapla
    from src.privacy.consent import RizaGerekli

    with patch("src.economist_agent.invoke_with_model_fallback", side_effect=RizaGerekli("yurtdisi")):
        with pytest.raises(RizaGerekli):
            alisveris_ve_butce_hesapla("Pazartesi", hazir_malzemeler="yulaf, yoğurt, domates, tavuk")
