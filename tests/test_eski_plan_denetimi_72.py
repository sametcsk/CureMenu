"""Görev 72 K5: kayıtlı eski plan okunurken kural motoruyla yeniden denetlenir (LLM yok).

- Uygunluğu değişen öğün → `hucre_uyarilari` (rozet) + `yeniden_olustur=True` (düğme).
- "Değişti" ölçütü kayıttaki uyumluluk durumundan türetilir: kayıt "ok" iken artık Kaçın/Emin değilim olan hücre;
  kayıt zaten "caution" ise yalnız Kaçın/engel hücre (Emin değilim üretimde zaten uyarıydı).
- Kayıt ASLA otomatik değişmez (DB satırı aynı kalır).
"""
from __future__ import annotations

import json
from unittest.mock import patch

from src.quality.besin_karari import KACIN, kayitli_plan_denetimi
from src.quality.food_constraints import resolve_food_constraints

GUN = {"day": "Pazartesi", "breakfast": "Yulaf, süt ve muz", "lunch": "Izgara tavuk ve salata", "dinner": "Sebzeli bulgur pilavı",
       "snacks": []}


def _kayit(durum="ok"):
    return {"plan": {"days": [dict(GUN)], "compatibility": {"status": durum}}, "compatibility": {"status": durum}}


def test_uygunlugu_degisen_hucre_isaretlenir_digerleri_isaretlenmez():
    fc = resolve_food_constraints({"alerjiler": ["süt alerjisi"]})
    kayit = _kayit()
    once = json.dumps(kayit, sort_keys=True)
    sonuc = kayitli_plan_denetimi(fc, [], [], kayit)
    assert sonuc["yeniden_olustur"] is True
    hucreler = {(h["gun"], h["ogun"]): h for h in sonuc["hucre_uyarilari"]}
    assert set(hucreler) == {(0, "breakfast")}
    assert hucreler[(0, "breakfast")]["karar"] == KACIN and hucreler[(0, "breakfast")]["gerekce"]
    assert json.dumps(kayit, sort_keys=True) == once  # kayıt değişmez


def test_kisitsiz_profilde_uyari_yok():
    sonuc = kayitli_plan_denetimi(resolve_food_constraints({}), [], [], _kayit())
    assert sonuc == {"hucre_uyarilari": [], "yeniden_olustur": False, "denetlenemedi": False}


def test_kbh_profilinde_kayitli_plan_evre_bilinmeden_degismis_sayilir():
    # Görev 83 (kurucu onaylı): böbrek profilinde evre alanı yok → üretim durur; kayıt "caution" olsa da her hücre
    # artık engel alır ve plan yeniden oluşturulmalıdır (eski beklenti: caution kayıtta uyarı yok).
    fc = resolve_food_constraints({"hastaliklar": ["kronik böbrek hastalığı"]})
    hast = ["kronik böbrek hastalığı"]
    for durum in ("caution", "ok"):
        sonuc = kayitli_plan_denetimi(fc, [], hast, _kayit(durum))
        assert sonuc["yeniden_olustur"] is True and len(sonuc["hucre_uyarilari"]) == 3


def test_profil_simdi_cozumsuzse_kayit_dikkatli_olsa_da_isaretlenir():
    """İnceleme ORTA-2: tanınmayan ilaç eklendi → plan artık 422; "caution" kayıtta da her hücre değişmiş sayılır."""
    fc = resolve_food_constraints({"ilaclar": ["zzzilacxyz"]})
    sonuc = kayitli_plan_denetimi(fc, ["zzzilacxyz"], [], _kayit("caution"))
    assert sonuc["yeniden_olustur"] is True and len(sonuc["hucre_uyarilari"]) == 3


def test_malzemeler_ve_atistirmaliklar_da_denetlenir():
    """İnceleme ORTA-1: üretimle aynı ölçüt — yapılandırılmış malzeme (meal_details) ve atıştırmalık hücreleri."""
    fc = resolve_food_constraints({"alerjiler": ["süt alerjisi"]})
    gun = {"day": "Salı", "breakfast": "Elma", "lunch": "Izgara tavuk ve salata", "dinner": "Fırın sebze",
           "meal_details": {"dinner": {"name": "Fırın sebze", "ingredients": ["patlıcan", "yoğurt"]}},
           "snacks": ["Elma", "Yoğurt"]}
    sonuc = kayitli_plan_denetimi(fc, [], [], {"plan": {"days": [gun]}, "compatibility": {"status": "ok"}})
    assert {(h["gun"], h["ogun"]) for h in sonuc["hucre_uyarilari"]} == {(0, "dinner"), (0, "snack_1")}


def test_bozuk_kayit_sessizce_kisit_yok_sayilmaz():
    """Gün listesi okunamayan kayıt: hücre denetlenemez → yeniden oluşturma önerilir (fail-closed), istisna atılmaz."""
    fc = resolve_food_constraints({"alerjiler": ["süt alerjisi"]})
    sonuc = kayitli_plan_denetimi(fc, [], [], {"plan": {"days": "bozuk"}})
    assert sonuc["yeniden_olustur"] is True and sonuc["denetlenemedi"] is True


def test_denetim_hatasi_sessizce_uyari_yok_olmaz(monkeypatch, caplog):
    """İnceleme ORTA-3: denetim sırasında hata → `denetlenemedi` + yeniden oluşturma önerisi; hata türü loglanır."""
    import logging

    def _patla(*_a, **_k):
        raise RuntimeError("kural tabanı okunamadı")

    monkeypatch.setattr("src.quality.besin_karari.uretim_karari", _patla)
    with caplog.at_level(logging.WARNING):
        sonuc = kayitli_plan_denetimi(resolve_food_constraints({}), [], [], _kayit())
    assert sonuc["yeniden_olustur"] is True and sonuc["denetlenemedi"] is True
    assert "kayitli_plan_denetimi_hatasi" in caplog.text


def test_kisit_cozumu_hatasi_denetlenemedi_doner(monkeypatch):
    """2. tur inceleme ORTA-B: kısıt çözümü patlarsa uç 500 değil `denetlenemedi` döner (ön yüz bant gösterir)."""
    from types import SimpleNamespace

    from src.quality.besin_karari import kayitli_plan_denetimi_profil

    def _patla(_snap):
        raise RuntimeError("kayıt defteri okunamadı")

    monkeypatch.setattr("src.quality.food_constraints.resolve_food_constraints_from_snapshot", _patla)
    sonuc = kayitli_plan_denetimi_profil(SimpleNamespace(medications=(), diseases=()), _kayit())
    assert sonuc == {"hucre_uyarilari": [], "yeniden_olustur": True, "denetlenemedi": True}


def test_gun_kaydi_sozluk_degilse_denetlenemedi():
    sonuc = kayitli_plan_denetimi(resolve_food_constraints({}), [], [], {"plan": {"days": ["bozuk gün"]}})
    assert sonuc["denetlenemedi"] is True and sonuc["yeniden_olustur"] is True


def test_onbellek_ve_gecmisten_cizilen_plan_denetlenmedi_bandi_alir():
    from pathlib import Path

    kaynak = Path("frontend/modules/weekly-plan-manager.js").read_text(encoding="utf-8")
    yukle = kaynak.split("async loadExistingPlan() {", 1)[1].split("\n    },", 1)[0]
    assert yukle.count("this.renderPlan(plan, [], true)") == 2  # localStorage + geçmiş yolları
    assert "this.renderPlan(plan)" not in yukle


def test_kayitli_plan_ucu_denetler_kaydi_degistirmez_llm_cagirmaz(client):
    from src.database import get_connection
    from src.db.artifacts import artifact_getir, artifact_kaydet
    from src.profile_context import resolve_profile_snapshot
    from tests.test_api import login_with_profile

    telefon = "5557272501"
    login_with_profile(client, telefon, "Plan Test")
    with get_connection() as conn:
        snap = resolve_profile_snapshot(telefon, "kendim", db=conn)
        artifact_kaydet(telefon, snap.target_key, "weekly_plan", json.dumps(_kayit(), ensure_ascii=False),
                        ref_id=snap.profile_fingerprint, conn=conn)
        once = artifact_getir(telefon, snap.target_key, "weekly_plan", conn=conn)["data_json"]
    assert client.post("/api/profile/save", json={
        "kullanici_adi": "Plan Test", "ad": "Ali", "yas": 31, "cinsiyet": "erkek",
        "hastaliklar": [], "alerjiler": ["süt alerjisi"], "ilaclar": [],
    }).status_code == 200
    with patch("src.llm.invoke_with_model_fallback", side_effect=AssertionError("LLM çağrılmamalı")):
        res = client.get("/api/weekly-plan/saved?kimin_icin=kendim")
    govde = res.json()
    assert res.status_code == 200 and govde["yeniden_olustur"] is True and govde["profile_changed"] is True
    assert [(h["gun"], h["ogun"]) for h in govde["hucre_uyarilari"]] == [(0, "breakfast")]
    with get_connection() as conn:
        assert artifact_getir(telefon, snap.target_key, "weekly_plan", conn=conn)["data_json"] == once


def test_arayuz_rozet_ve_yeniden_olustur_dugmesi_kacisli():
    from pathlib import Path

    kaynak = Path("frontend/modules/weekly-plan-manager.js").read_text(encoding="utf-8")
    assert "savedData.hucre_uyarilari" in kaynak and "data-plan-yeniden" in kaynak
    govde = kaynak.split("planHucreRozeti(rowIndex, mealType) {", 1)[1].split("\n    },", 1)[0]
    assert "escapeHtml(" in govde  # gerekçe kullanıcıya gösterilir: HTML olarak yorumlanmaz
