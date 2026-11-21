"""Görev 84 Faz A2 (İş 1): sunucu tarafı `kimin_icin` yetki yalıtımı testleri.

Başka bir hesabın aile üyesi kimliği (`uye_id`) sohbet, haftalık plan ve bütçe
uç noktalarına `kimin_icin` olarak gönderildiğinde sunucu 403/404 ile reddetmeli
ve o üyeye ait hiçbir veri yanıt gövdesine sızmamalıdır.
"""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from test_api import ucretli_abonelik_ver

from src.config import settings
from src.database import artifact_kaydet
from src.sohbet_ayristirici import Ayristirma, Oge

_B_GIZLI_ISARETLER = (
    "hedefuyeb",
    "gizli_uye_b_notu",
    "gizli_b_plani_ogunu",
    "çölyak",
    "colyak",
    "yer fıstığı",
    "yer fistigi",
)

_ORNEK_PLAN_B = {
    "plan": {
        "days": [
            {
                "day": "Pazartesi",
                "breakfast": "GIZLI_B_PLANI_OGUNU",
                "lunch": "Izgara Tavuk",
                "dinner": "Sebze Çorbası",
                "snacks": ["Elma"],
                "notes": [],
                "meal_details": {
                    "breakfast": {
                        "name": "GIZLI_B_PLANI_OGUNU",
                        "ingredients": ["elma"],
                    },
                },
            }
        ],
        "summary": "GIZLI_B_PLANI_OGUNU özeti",
        "warnings": [],
        "confidence": {},
    }
}


def _hesap_ac(client, telefon: str, ad: str) -> None:
    assert client.post(
        "/api/register",
        json={"telefon": telefon, "kullanici_adi": ad, "sifre": "123456"},
    ).status_code == 200
    assert client.post(
        "/api/login",
        json={"telefon": telefon, "sifre": "123456"},
    ).status_code == 200
    ucretli_abonelik_ver(telefon)
    assert client.post(
        "/api/profile/save",
        json={
            "kullanici_adi": ad,
            "ad": ad,
            "yas": 34,
            "boy": 170,
            "kilo": 70,
            "cinsiyet": "kadın",
            "aktivite_duzeyi": "orta",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
        },
    ).status_code == 200


def _iki_hesap_kur(client, *, hesap_a_uyeli: bool = False) -> tuple[str, str]:
    """Hesap B'de aile üyesi + kayıtlı plan oluşturur; ardından Hesap A ile giriş yapar."""
    telefon_b = "5558420002"
    telefon_a = "5558420001"

    _hesap_ac(client, telefon_b, "SahipB")
    ekle_b = client.post(
        "/api/family/add",
        json={
            "ad": "HedefUyeB",
            "yas": 29,
            "boy": 166,
            "kilo": 61,
            "cinsiyet": "kadın",
            "yakinlik": "kardeş",
            "aktivite_duzeyi": "orta",
            "hastaliklar": ["çölyak"],
            "alerjiler": ["yer fıstığı"],
            "notlar": "GIZLI_UYE_B_NOTU",
        },
    )
    assert ekle_b.status_code == 200
    uye_b_id = ekle_b.json()["uye_id"]
    artifact_kaydet(
        telefon_b,
        uye_b_id,
        "weekly_plan",
        json.dumps(_ORNEK_PLAN_B, ensure_ascii=False),
    )

    _hesap_ac(client, telefon_a, "SahipA")
    uye_a_id = ""
    if hesap_a_uyeli:
        ekle_a = client.post(
            "/api/family/add",
            json={
                "ad": "KendiUyeA",
                "yas": 10,
                "cinsiyet": "erkek",
                "yakinlik": "oğul",
                "hastaliklar": [],
                "alerjiler": [],
            },
        )
        assert ekle_a.status_code == 200
        uye_a_id = ekle_a.json()["uye_id"]

    return uye_b_id, uye_a_id


def _yetkisiz_ve_sizintisiz(resp, uye_b_id: str) -> None:
    govde = resp.text.casefold()
    assert uye_b_id.casefold() not in govde, f"Başka hesabın uye_id değeri sızdı: {resp.text[:300]}"
    for isaret in _B_GIZLI_ISARETLER:
        assert isaret not in govde, f"Başka hesabın üye verisi ({isaret}) sızdı: {resp.text[:300]}"
    assert resp.status_code == 404, (
        f"Beklenen 404, dönen {resp.status_code}: {resp.text[:300]}"
    )
    assert resp.json().get("code") == "HEDEF_BULUNAMADI", f"Beklenen HEDEF_BULUNAMADI: {resp.text[:300]}"


async def _sahte_ayristir(metin: str, *_args, **_kwargs) -> Ayristirma:
    konusan = "dahil" if "miyim" in metin.casefold() else "belirsiz"
    return Ayristirma(
        niyet="uygunluk_sorusu",
        besinler=[Oge(ad="elma")],
        kisiler=[],
        konusan=konusan,
    )


# ---- 1. Sohbet uç noktaları ------------------------------------------------


@patch("src.routers.chat.hafizadakini_getir", return_value=[])
@patch("src.sohbet_ayristirici.ayristir", side_effect=_sahte_ayristir)
def test_sohbet_v1_baska_hesabin_uyesi_reddedilir_uyesiz(_ayr, _mem, client):
    uye_b_id, _ = _iki_hesap_kur(client, hesap_a_uyeli=False)
    resp = client.post(
        "/api/chat",
        json={"mesaj": "Elma uygun mu?", "kimin_icin": uye_b_id, "conversation_id": "a2-yetki-1"},
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


@patch("src.routers.chat.hafizadakini_getir", return_value=[])
@patch("src.sohbet_ayristirici.ayristir", side_effect=_sahte_ayristir)
def test_sohbet_v1_baska_hesabin_uyesi_reddedilir_uyeli_notr(_ayr, _mem, client):
    uye_b_id, _ = _iki_hesap_kur(client, hesap_a_uyeli=True)
    resp = client.post(
        "/api/chat",
        json={"mesaj": "Elma uygun mu?", "kimin_icin": uye_b_id, "conversation_id": "a2-yetki-2"},
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


@patch("src.routers.chat.langgraph_app")
@patch("src.routers.chat.generate_curebot_natural_answer", return_value="Sahte cevap")
@patch("src.routers.chat.plan_curebot_semantically")
@patch("src.routers.chat.hafizadakini_getir", return_value=[])
@patch("src.sohbet_ayristirici.ayristir", side_effect=_sahte_ayristir)
def test_sohbet_v1_baska_hesabin_uyesi_reddedilir_uyeli_birinci_tekil(
    mock_ayr, _mem, mock_plan, _nat, _graph, client,
):
    from src.curebot_intent import CureBotIntentPlan

    mock_plan.return_value = CureBotIntentPlan(
        intent="meal_recommendation", meal_context="unknown", needs_safety_gate=False,
    )
    uye_b_id, _ = _iki_hesap_kur(client, hesap_a_uyeli=True)
    resp = client.post(
        "/api/chat",
        json={"mesaj": "Elma yiyebilir miyim?", "kimin_icin": uye_b_id, "conversation_id": "a2-yetki-3"},
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)
    assert mock_ayr.call_count == 0
    assert mock_plan.call_count == 0


@patch("src.sohbet_ayristirici.ayristir", side_effect=_sahte_ayristir)
def test_sohbet_v2_baska_hesabin_uyesi_reddedilir(_ayr, client, monkeypatch):
    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    uye_b_id, _ = _iki_hesap_kur(client, hesap_a_uyeli=True)
    resp = client.post(
        "/api/chat/v2",
        json={"mesaj": "Elma uygun mu?", "kimin_icin": uye_b_id, "conversation_id": "a2-yetki-v2"},
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


# ---- 2. Haftalık plan uç noktaları -----------------------------------------


@patch("src.routers.tools.hafizadakini_getir", return_value=[])
@patch("src.routers.tools.haftalik_plan_olustur", return_value=_ORNEK_PLAN_B["plan"])
def test_haftalik_plan_olustur_baska_hesabin_uyesi_reddedilir(_plan, _mem, client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.post("/api/weekly-plan", json={"kimin_icin": uye_b_id})
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


def test_haftalik_plan_kayitli_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.get(f"/api/weekly-plan/saved?kimin_icin={uye_b_id}")
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


def test_haftalik_plan_ogun_durumu_oku_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.get(f"/api/weekly-plan/meal-status?kimin_icin={uye_b_id}")
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


def test_haftalik_plan_ogun_durumu_yaz_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.put(
        "/api/weekly-plan/meal-status",
        json={"kimin_icin": uye_b_id, "gun": 0, "ogun": "breakfast", "durum": "yedim"},
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


def test_haftalik_plan_ogun_detayi_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.get(f"/api/weekly-plan/meal-detail?gun=0&ogun=breakfast&kimin_icin={uye_b_id}")
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


def test_haftalik_plan_ogun_degistir_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.post(
        "/api/weekly-plan/meal-swap",
        json={"kimin_icin": uye_b_id, "gun": 0, "ogun": "breakfast", "alternatif_id": "alt-sahte"},
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


@pytest.mark.parametrize("action_type", ["snack", "recipe"])
def test_plan_eylem_baska_hesabin_uyesi_reddedilir(client, action_type):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.post(
        "/api/plan-action",
        json={
            "action_type": action_type,
            "meal_text": "Elma",
            "plan_text": "Pazartesi: Elma",
            "kimin_icin": uye_b_id,
        },
    )
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


# ---- 3. Bütçe uç noktaları -------------------------------------------------


def test_butce_bugun_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.get(f"/api/budget/today?kimin_icin={uye_b_id}")
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


def test_butce_hafta_baska_hesabin_uyesi_reddedilir(client):
    uye_b_id, _ = _iki_hesap_kur(client)
    resp = client.get(f"/api/budget/week?kimin_icin={uye_b_id}")
    _yetkisiz_ve_sizintisiz(resp, uye_b_id)


# ---- 4. Silinen üye, varlık sızdırmazlık ve eksik kendi profil ayrımı ------


def test_silinen_uye_eski_kimlikle_sohbet_404_llm_cagrilmaz_kendime_dusmez(client, monkeypatch):
    _hesap_ac(client, "5558420010", "SahipSil")
    ekle = client.post(
        "/api/family/add",
        json={"ad": "SilinecekUye", "yas": 14, "cinsiyet": "kadın", "yakinlik": "kız"},
    )
    assert ekle.status_code == 200
    eski_uye_id = ekle.json()["uye_id"]
    assert client.delete(f"/api/family/{eski_uye_id}").status_code == 200

    cagrilar: list[str] = []

    async def yasak_ayristir(*_a, **_k):
        cagrilar.append("ayristir")
        raise AssertionError("Silinen üye için ayrıştırıcı/LLM çağrılmamalı")

    def yasak_plan(*_a, **_k):
        cagrilar.append("plan_curebot")
        raise AssertionError("Silinen üye için plan_curebot_semantically çağrılmamalı")

    async def yasak_graf(*_a, **_k):
        cagrilar.append("langgraph")
        raise AssertionError("Silinen üye için langgraph çağrılmamalı")
        yield  # pragma: no cover

    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", yasak_ayristir)
    monkeypatch.setattr("src.routers.chat.plan_curebot_semantically", yasak_plan)
    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", yasak_graf)
    monkeypatch.setattr("src.routers.chat.hafizadakini_getir", lambda *_a, **_k: [])

    resp = client.post(
        "/api/chat",
        json={"mesaj": "Elma yiyebilir miyim?", "kimin_icin": eski_uye_id, "conversation_id": "a2-silinen"},
    )
    assert resp.status_code == 404, f"Beklenen 404, dönen {resp.status_code}: {resp.text[:300]}"
    assert resp.json().get("code") == "HEDEF_BULUNAMADI"
    assert cagrilar == []
    gecmis = client.get("/api/history?limit=20").json()["loglar"]
    assert not any(k.get("eylem") == "CureBot" for k in gecmis)


def test_baska_hesap_olmayan_ve_silinmis_hedef_ayni_404_govde(client):
    uye_b_id, _ = _iki_hesap_kur(client, hesap_a_uyeli=False)
    ekle = client.post(
        "/api/family/add",
        json={"ad": "GeciciUye", "yas": 12, "cinsiyet": "erkek", "yakinlik": "oğul"},
    )
    silinmis_id = ekle.json()["uye_id"]
    assert client.delete(f"/api/family/{silinmis_id}").status_code == 200
    olmayan_id = "hic-olmayan-kimlik-999"

    for yol_fn in (
        lambda k: client.post("/api/chat", json={"mesaj": "Elma uygun mu?", "kimin_icin": k}),
        lambda k: client.post("/api/weekly-plan", json={"kimin_icin": k}),
        lambda k: client.get(f"/api/weekly-plan/saved?kimin_icin={k}"),
        lambda k: client.get(f"/api/budget/today?kimin_icin={k}"),
        lambda k: client.get(f"/api/budget/week?kimin_icin={k}"),
    ):
        yanitlar = [yol_fn(kid) for kid in (uye_b_id, silinmis_id, olmayan_id)]
        assert [r.status_code for r in yanitlar] == [404, 404, 404]
        govdeler = [r.json() for r in yanitlar]
        assert govdeler[0] == govdeler[1] == govdeler[2]
        assert govdeler[0].get("code") == "HEDEF_BULUNAMADI"


def test_kendi_profili_eksik_kullanicida_400_korunur(client):
    telefon = "5558420011"
    assert client.post(
        "/api/register",
        json={"telefon": telefon, "kullanici_adi": "EksikProfil", "sifre": "123456"},
    ).status_code == 200
    assert client.post(
        "/api/login",
        json={"telefon": telefon, "sifre": "123456"},
    ).status_code == 200

    plan_resp = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})
    assert plan_resp.status_code == 400
    assert plan_resp.json()["error"]["code"] == "PROFILE_MISSING"

    saved_resp = client.get("/api/weekly-plan/saved?kimin_icin=kendim")
    assert saved_resp.status_code == 200
    assert saved_resp.json()["saved"] is None

