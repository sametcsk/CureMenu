"""Görev 75 (Antigravity): Haftalık plan hızı + 146 doğrulanmış tarifle tam eşleşme sözleşmesi."""
from __future__ import annotations

import json
import sqlite3
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from tests.test_api import login_with_profile


def _snap(hastaliklar=(), alerjiler=(), ilaclar=()):
    uye = AileUyesi(
        id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.KADIN,
        hastaliklar=list(hastaliklar), alerjiler=list(alerjiler), ilaclar=list(ilaclar),
    )
    return resolve_profile_snapshot_from_profile("acct75", KullaniciProfili(ana_kullanici=uye), "kendim")


def _tarifleri_tohumla(test_db_path) -> list[dict]:
    import src.database as db

    db._ensure_db()
    tarifler = [
        ("r_k1", "Yulaflı Muz Kasesi", "kahvaltı", ["yulaf", "muz", "badem sütü"], 290.0),
        ("r_k2", "Zeytinli Domates Tabağı", "kahvaltı", ["zeytin", "domates", "salatalık"], 210.0),
        ("r_a1", "Fırında Sebzeli Tavuk", "ana yemek", ["tavuk göğsü", "kabak", "zeytinyağı"], 360.0),
        ("r_a2", "Mercimek Çorbası", "çorba", ["kırmızı mercimek", "soğan", "zeytinyağı"], 220.0),
        ("r_a3", "Zeytinyağlı Kabak", "ana yemek", ["kabak", "domates", "zeytinyağı"], 195.0),
        ("r_a4", "Eski Kaşarlı Tost", "ana yemek", ["eski kaşar", "buğday ekmeği"], 340.0),  # Linezolid tyramine block!
        ("r_s1", "Fit Kakao Topları", "ara öğün", ["hurma", "kakao", "hindistan cevizi"], 140.0),
        ("r_s2", "Fırın Elma", "tatlı", ["elma", "tarçın"], 110.0),
    ]
    conn = sqlite3.connect(test_db_path)
    for rid, ad, kat, malz, kcal in tarifler:
        m_json = json.dumps([{"ham_ad": m, "ad": m} for m in malz], ensure_ascii=False)
        conn.execute(
            "INSERT OR REPLACE INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, porsiyon, hazirlanis, kalori, aktif, onaylayan_uzman, created_at) "
            "VALUES (?, ?, ?, ?, '1 porsiyon', 'Örnek hazırlanış adımı.', ?, 1, 'dyt-test', '2026-10-01T00:00:00Z')",
            (rid, ad, kat, m_json, kcal),
        )
    conn.commit()
    conn.close()
    return tarifler


def test_b1_plan_tarif_havuzu_ilac_engelini_duser_guvenli_tarifleri_tutar(test_db_path):
    from src.verified_recipes import plan_tarif_havuzu

    _tarifleri_tohumla(test_db_path)
    snap = _snap(ilaclar=["Linezolid"])
    havuz = plan_tarif_havuzu(snap)
    adlar = {r["ad"] for r in havuz}
    assert "Eski Kaşarlı Tost" not in adlar
    assert "Fırında Sebzeli Tavuk" in adlar and "Yulaflı Muz Kasesi" in adlar


def test_b2_secim_semasi_bilinmeyen_kimligi_reddeder_ve_sablon_28_oge_doldurur(test_db_path):
    from src.verified_recipes import plan_sablonla, plan_secim_semasi, plan_tarif_havuzu

    _tarifleri_tohumla(test_db_path)
    snap = _snap(hastaliklar=["Hipertansiyon"])
    havuz = plan_tarif_havuzu(snap)
    sema = plan_secim_semasi(havuz)

    k_id = next(r["kimlik"] for r in havuz if r["kategori"] == "kahvaltı")
    a_id = next(r["kimlik"] for r in havuz if r["kategori"] == "ana yemek")
    o_id = next(r["kimlik"] for r in havuz if r["kategori"] in {"ara öğün", "tatlı"})
    gunler = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

    with pytest.raises(ValidationError):
        sema.model_validate({
            "days": [{"gun": g, "kahvalti": "uydurma_id", "ogle": a_id, "aksam": a_id, "ara_ogun": o_id, "notlar": []} for g in gunler],
            "summary": "Dengeli hafta.",
            "warnings": [],
        })

    secim = sema.model_validate({
        "days": [{"gun": g, "kahvalti": k_id, "ogle": a_id, "aksam": a_id, "ara_ogun": o_id, "notlar": []} for g in gunler],
        "summary": "Profilinize uygun dengeli 7 günlük plan.",
        "warnings": [],
    })
    plan = plan_sablonla(secim, havuz)
    assert len(plan["days"]) == 7
    assert "kcal" not in json.dumps(plan, ensure_ascii=False).lower()
    for d in plan["days"]:
        assert d["meal_details"]["breakfast"]["name"] == d["breakfast"]
        assert d["meal_details"]["breakfast"]["ingredients"]
        assert d["snack_details"][0]["name"] == d["snacks"][0]


def test_b3_api_weekly_plan_dogrulanmis_tarifle_28_de_28_eslesir_ve_tek_cagri_yapar(client, test_db_path):
    from src.verified_recipes import plan_secim_semasi, plan_tarif_havuzu

    _tarifleri_tohumla(test_db_path)
    login_with_profile(client, "5555075001", "Plan Havuz Test", hastaliklar=["Hipertansiyon"])
    snap = _snap(hastaliklar=["Hipertansiyon"])
    havuz = plan_tarif_havuzu(snap)
    k_id = next(r["kimlik"] for r in havuz if r["kategori"] == "kahvaltı")
    a_id = next(r["kimlik"] for r in havuz if r["kategori"] == "ana yemek")
    o_id = next(r["kimlik"] for r in havuz if r["kategori"] in {"ara öğün", "tatlı"})
    gunler = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

    def sahte_invoke(prompt, *, temperature=0.7, response_schema=None, **_kw):
        assert response_schema is not None
        assert "Fırında Sebzeli Tavuk" in prompt
        return response_schema.model_validate({
            "days": [{"gun": g, "kahvalti": k_id, "ogle": a_id, "aksam": a_id, "ara_ogun": o_id, "notlar": []} for g in gunler],
            "summary": "Haftalık plan hazırlandı.",
            "warnings": [],
        })

    with patch("src.nodes.invoke_with_model_fallback", side_effect=sahte_invoke) as mock_llm:
        r = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})
    assert r.status_code == 200, r.text
    assert mock_llm.call_count == 1

    plan = r.json()["plan"]
    eslesen = 0
    for gun_idx in range(7):
        for ogun in ("breakfast", "lunch", "dinner", "snack_0"):
            det = client.get("/api/weekly-plan/meal-detail", params={"gun": gun_idx, "ogun": ogun, "kimin_icin": "kendim"})
            assert det.status_code == 200
            if det.json().get("dogrulanmis_tarif") is not None:
                eslesen += 1
    assert eslesen == 28, f"28/28 tarif eşleşmesi beklenirdi, eşleşen={eslesen}"
    assert plan["days"][0]["breakfast"] == next(r["ad"] for r in havuz if r["kimlik"] == k_id)


def test_b4_gemini_semasi_uretilir_ve_sut_yumurta_havuzu_yeterli(test_db_path):
    from src.llm import gemini_semasi
    from src.verified_recipes import plan_havuzu_yeterli_mi, plan_secim_semasi, plan_tarif_havuzu

    _tarifleri_tohumla(test_db_path)
    havuz = plan_tarif_havuzu(_snap(hastaliklar=["Hipertansiyon"]))
    duz_sema = gemini_semasi(plan_secim_semasi(havuz))
    metin = json.dumps(duz_sema, ensure_ascii=False)
    assert "$defs" not in metin and "$ref" not in metin
    gun_props = duz_sema["properties"]["days"]["items"]["properties"]
    assert len(gun_props["gun"]["enum"]) == 7
    assert len(gun_props["kahvalti"]["enum"]) >= 1
    assert len(gun_props["ogle"]["enum"]) >= 2

    sut_yumurta_sekli = (
        [{"kimlik": "k0", "kategori": "kahvaltı"}]
        + [{"kimlik": f"a{i}", "kategori": "ana yemek"} for i in range(4)]
        + [{"kimlik": f"o{i}", "kategori": "ara öğün"} for i in range(4)]
        + [{"kimlik": f"t{i}", "kategori": "tatlı"} for i in range(5)]
        + [{"kimlik": f"i{i}", "kategori": "içecek"} for i in range(3)]
    )
    assert plan_havuzu_yeterli_mi(sut_yumurta_sekli) is True
    assert plan_havuzu_yeterli_mi([r for r in sut_yumurta_sekli if r["kategori"] != "kahvaltı"]) is False
    assert plan_havuzu_yeterli_mi(sut_yumurta_sekli[:5]) is False


def test_b5_plan_tarif_havuzu_onbellek_ve_is_regeneration(test_db_path):
    from src.nodes import haftalik_plan_olustur
    from src.verified_recipes import _plan_havuzu_onbellek_temizle, plan_tarif_havuzu

    _plan_havuzu_onbellek_temizle()
    _tarifleri_tohumla(test_db_path)
    snap = _snap(hastaliklar=["Hipertansiyon"])

    with patch("src.routers.tools._check_tool_output_safety", return_value={"blocked": False, "warnings": [], "evidence_findings": []}) as mock_sec:
        h1 = plan_tarif_havuzu(snap)
        h2 = plan_tarif_havuzu(snap)
        ilk_cagri = mock_sec.call_count
        assert ilk_cagri == len(h1) and len(h1) == len(h2)
        assert mock_sec.call_count == ilk_cagri  # 2. çağrı önbellekten geldi

        conn = sqlite3.connect(test_db_path)
        conn.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, porsiyon, hazirlanis, kalori, aktif, onaylayan_uzman, created_at) "
            "VALUES ('r_yeni', 'Izgara Somon', 'ana yemek', ?, '1 porsiyon', 'Fırında pişirin.', 380.0, 1, 'dyt-test', '2026-10-02T00:00:00Z')",
            (json.dumps([{"ham_ad": "somon", "ad": "somon"}], ensure_ascii=False),),
        )
        conn.commit()
        conn.close()
        h3 = plan_tarif_havuzu(snap)
        assert len(h3) == len(h1) + 1
        assert mock_sec.call_count == ilk_cagri + len(h3)

    gunler = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    k_id = next(r["kimlik"] for r in h3 if r["kategori"] == "kahvaltı")
    a_id = next(r["kimlik"] for r in h3 if r["kategori"] == "ana yemek")
    o_id = next(r["kimlik"] for r in h3 if r["kategori"] in {"ara öğün", "tatlı"})
    veriler = []

    def sahte_regen(prompt, *, temperature=0.7, response_schema=None, **_kw):
        veriler.append((temperature, "CRITICAL REGENERATION" in prompt))
        return response_schema.model_validate({
            "days": [{"gun": g, "kahvalti": k_id, "ogle": a_id, "aksam": a_id, "ara_ogun": o_id, "notlar": []} for g in gunler],
            "summary": "Yenilenmiş haftalık plan.",
            "warnings": [],
        })

    with patch("src.nodes.invoke_with_model_fallback", side_effect=sahte_regen):
        plan = haftalik_plan_olustur("Kısıt", "Yok", is_regeneration=True, aday_tarifler=h3)
    assert veriler == [(0.8, True)]
    assert len(plan["days"]) == 7
