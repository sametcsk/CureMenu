"""Görev 48: karar izi olaylarında sıfır-PHI.

Kalıcı olay (`decision_events.metadata`), uygulama logları, KPI ve analitik çıktısında ilaç / hastalık / alerji /
intolerans adı geçmez. Kural kimliği (`matched_rule_ids`) yalnız kalıcı olayda kalır (kurucu kararı Görev 48/1);
KPI, analitik ve loglara gitmez. Bellekteki olay (kullanıcıya gösterilen engelleme gerekçesi) değişmez.
"""
from __future__ import annotations

import ast
import json
import logging
import sqlite3
from pathlib import Path

import pytest

from src.governance.events import (
    KALICI_LISTE_ANAHTARLARI, KALICI_METIN_ANAHTARLARI, KALICI_METIN_DEGERLERI, KALICI_SAYI_ANAHTARLARI,
    kalici_metadata,
)

KOK = Path(__file__).resolve().parents[1]

PROFIL = {
    "target_id": "self-48",
    "target_scope": "self",
    "diseases": ["çölyak"],
    "allergies": ["yer fıstığı"],
    "intolerances": ["laktoz"],
    "medications": ["linezolid", "warfarin", "levotiroksin"],
    "ages": [40],
    "genders": ["kadın"],
    "goals": [],
}
# Profil öğeleri + ilaçların katalog adları/takma adları (aşağıda kataloğdan genişletilir).
TEMEL_ADLAR = {"çölyak", "colyak", "yer fıstığı", "fıstık", "laktoz", "linezolid", "warfarin", "levotiroksin",
               "levothyroxine", "coumadin", "zyvox"}


def _bilinen_adlar() -> set[str]:
    from src.medical_knowledge.medication_rules import rules_for_medication

    adlar = set(TEMEL_ADLAR)
    for ilac in ("linezolid", "warfarin", "levotiroksin"):
        for kural in rules_for_medication(ilac):
            adlar.update(a.casefold() for a in [kural.medication, *kural.aliases] if len(a) >= 4)
    return adlar


def _kural_kimlikleri() -> set[str]:
    from src.medical_knowledge.medication_rules import load_high_risk_medication_rules

    return {k.rule_id for k in load_high_risk_medication_rules()["rules"]}


def _adlari_ara(metin: str, adlar: set[str]) -> list[str]:
    katlanmis = metin.casefold()
    return sorted(a for a in adlar if a in katlanmis)


# ---------------------------------------------------------------- 1. statik

OLAY_URETICILERI = {"make_event", "apply_event", "event_update", "create_governance_event", "_governance_update"}
YASAK_ANAHTARLAR = {"normalized_names", "unknown_hashes", "matched_rules", "response_preview", "message", "user_id",
                    "risk_items", "explainability"}
# `risks` YALNIZ bellekte (chat_response engelleme gerekçesi); kalıcılık sınırında düşer (aşağıdaki dinamik test).
BELLEK_IZINLI = {("src/nodes.py", "risks")}


def _metadata_anahtarlari():
    for dosya in sorted((KOK / "src").rglob("*.py")):
        agac = ast.parse(dosya.read_text(encoding="utf-8"))
        for dugum in ast.walk(agac):
            if not isinstance(dugum, ast.Call):
                continue
            ad = getattr(dugum.func, "id", None) or getattr(dugum.func, "attr", None)
            if ad not in OLAY_URETICILERI:
                continue
            for kw in dugum.keywords:
                if kw.arg == "metadata" and isinstance(kw.value, ast.Dict):
                    for k in kw.value.keys:
                        if isinstance(k, ast.Constant) and isinstance(k.value, str):
                            yield dosya.relative_to(KOK).as_posix(), dugum.lineno, k.value


def test_statik_olay_ureticileri_ad_tasiyan_anahtar_yazmaz():
    ihlaller = [
        f"{yol}:{satir} {anahtar}" for yol, satir, anahtar in _metadata_anahtarlari()
        if anahtar in YASAK_ANAHTARLAR or (anahtar == "risks" and (yol, anahtar) not in BELLEK_IZINLI)
    ]
    assert ihlaller == []


def test_statik_medication_safety_events_ad_ve_hash_uretmez():
    tam = (KOK / "src/medical_knowledge/safety_checker.py").read_text(encoding="utf-8")
    islev = next(d for d in ast.parse(tam).body if getattr(d, "name", "") == "medication_safety_events")
    kaynak = ast.get_source_segment(tam, islev)
    for yasak in ("normalized_names", "unknown_hashes", "sha256", '"matched_rules":', '"original"'):
        assert yasak not in kaynak.split('"""')[-1], yasak  # docstring hariç gövde


def test_statik_kalicilik_siniri_izin_listesinden_gecer():
    kaynak = (KOK / "src/db/clinical.py").read_text(encoding="utf-8")
    assert 'kalici_metadata(event.get("metadata"))' in kaynak
    assert kaynak.count("INSERT INTO decision_events") == 1  # tek yazım yolu
    yazanlar = [p.relative_to(KOK).as_posix() for p in (KOK / "src").rglob("*.py")
                if "INSERT INTO decision_events" in p.read_text(encoding="utf-8")]
    assert yazanlar == ["src/db/clinical.py"]


def test_izin_listesi_donduruldu():
    """Listeyi genişletmek bilinçli bir karar olmalı: bu test birlikte güncellenir."""
    assert KALICI_METIN_ANAHTARLARI == frozenset({
        "event_name", "category", "severity", "decision_effect", "source_component", "schema_version",
        "reason", "source_type", "rule_version", "rule_provenance_version", "evidence_policy",
        "clinical_review_status", "decision_id", "error_type", "source", "price_catalog_version",
        "medical_guideline_version", "next_node", "target_action",
    })
    assert set(KALICI_LISTE_ANAHTARLARI) == {"matched_rule_ids", "source_types"}
    assert not (KALICI_SAYI_ANAHTARLARI & KALICI_METIN_ANAHTARLARI)


def test_statik_uretilen_her_anahtar_izin_listesinde_ya_da_bilincli_dusurulur():
    """Yeni bir olay anahtarı eklenince bu test kırmızı olur: ya izin listesine (adsız olduğu kanıtlanarak)
    ya da BILINCLI_DUSEN'e eklenir. Böylece izin listesi koddan kopmaz."""
    # bellekte kullanıcı gerekçesi (risks) / şef engeli serbest metin gerekçesi (reasons); diske yazılmaz
    bilincli_dusen = {"risks", "reasons"}
    izinli = KALICI_SAYI_ANAHTARLARI | KALICI_METIN_ANAHTARLARI | set(KALICI_LISTE_ANAHTARLARI)
    eksik = sorted({f"{yol}:{satir} {k}" for yol, satir, k in _metadata_anahtarlari()
                    if k not in izinli and k not in bilincli_dusen})
    assert eksik == []


# ---------------------------------------------------------------- 2. birim: izin listesi

def test_tuzsuz_hash_dusurulur_6():
    """#6: tuzsuz sha256[:12] sözlükle geri çözülebilir → kalıcı kopyada yok."""
    temiz = kalici_metadata({"unknown_count": 1, "unknown_hashes": ["0123456789ab"]})
    assert "unknown_hashes" not in temiz and temiz["unknown_count"] == 1 and temiz["dropped_field_count"] == 1


def test_dis_hata_metni_dusurulur_7():
    """#7: dış servis hata metni girdiyi yankılayabilir → yalnız hata TÜRÜ kalır."""
    temiz = kalici_metadata({"error_type": "ResourceExhausted",
                             "message": "429 prompt: warfarin kullanan çölyak hastası için..."})
    assert temiz == {"error_type": "ResourceExhausted", "dropped_field_count": 1}


def test_serbest_metin_izinli_anahtarda_bile_duser():
    temiz = kalici_metadata({"reason": "Linezolid ile eski kaşar riskli", "severity": "high"})
    assert "reason" not in temiz and temiz["severity"] == "high"


def test_koddaki_olay_adi_ve_bilesen_literalleri_kapali_kumede():
    """İnceleme ORTA: event_name/source_component kapalı küme; yeni literal eklenince burada kırmızı olur."""
    ad, bilesen = set(), set()
    for yol in (KOK / "src").rglob("*.py"):
        for n in ast.walk(ast.parse(yol.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call):
                continue
            isim = getattr(n.func, "id", None) or getattr(n.func, "attr", None)
            if isim not in ("make_event", "_governance_update"):
                continue
            arg = n.args[1:] if isim == "_governance_update" else n.args
            for hedef, i in ((ad, 0), (bilesen, 1)):
                if len(arg) > i and isinstance(arg[i], ast.Constant) and isinstance(arg[i].value, str):
                    hedef.add(arg[i].value)
    assert ad and bilesen
    assert ad - KALICI_METIN_DEGERLERI["event_name"] == set()
    assert bilesen - KALICI_METIN_DEGERLERI["source_component"] == set()


@pytest.mark.parametrize("anahtar,deger", [
    ("event_name", "WarfarinIspanak"), ("event_name", "MetforminAlkol"),
    ("source_component", "warfarin.ispanak"), ("source_component", "gut_sakatat"),
    ("rule_version", "warfarin:v1"), ("rule_provenance_version", "levotiroksin_ceviz:v2"),
    ("price_catalog_version", "fistik:v1"), ("medical_guideline_version", "seker_hastaligi:v1"),
])
def test_inceleme_orta_ornekleri_duser(anahtar, deger):
    assert anahtar not in kalici_metadata({anahtar: deger})


def test_bekleyen_kaynak_incelemesi_kpi_sinyali_korunur():
    """Kuru koşu bulgusu: eski ExplainabilityLogged'da 'pending' kaynak içindeydi (46 satır); sayaçla korunur."""
    from src.governance.kpi import _contains_pending_clinical_review as bekliyor
    eski = {"explainability": {"citations_used": [{"title": "x", "clinical_review_status": "pending"}]}}
    temiz = kalici_metadata(eski)
    assert temiz["pending_review_citation_count"] == 1 and "explainability" not in temiz
    assert bekliyor(eski) and bekliyor(temiz)


def test_sef_engeli_reasons_duser_repairs_kalir():
    """nodes.py şef engeli: `reasons` malzeme adı taşıyabilen serbest metin → düşer; `repairs` sayı → kalır."""
    temiz = kalici_metadata({"reasons": ["warfarin: ıspanak K vitamini"], "repairs": 2})
    assert temiz == {"repairs": 2, "dropped_field_count": 1}


def test_ic_ice_yapi_ve_bilinmeyen_anahtar_duser_sayaclar_turetilir():
    temiz = kalici_metadata({
        "matched_rules": [{"rule_id": "linezolid-tyramine:v1", "medication": "linezolid",
                           "evidence": {"clinical_review_status": "pending"}}],
        "risks": ["linezolid: tiramin"],
        "risk_items": [{"name": "Yer fıstığı", "reason": "alerji"}],
        "normalized_names": ["warfarin"],
        "explainability": {"applied_rules": ["çölyak"]},
        "yeni_alan": "warfarin",
        "matched_rule_ids": ["Warfarin ile ıspanak", "a-b:v1"],  # uymayan öğe tek tek düşer
    })
    assert temiz["pending_review_rule_count"] == 1
    assert temiz["risk_count"] == 1 and temiz["risk_item_count"] == 1
    assert temiz["matched_rule_ids"] == ["a-b:v1"]
    assert _adlari_ara(json.dumps(temiz, ensure_ascii=False), {"linezolid", "warfarin", "fıstık", "çölyak"}) == []


@pytest.mark.parametrize("anahtar", ["reason", "source", "target_action", "next_node", "source_component",
                                     "event_name", "error_type", "decision_id", "rule_version", "severity"])
@pytest.mark.parametrize("ad", ["warfarin", "levotiroksin", "Warfarin", "WARFARIN", "fistik", "colyak"])
def test_tek_kelimelik_ad_hicbir_metin_anahtarinda_kalmaz(anahtar, ad):
    """İnceleme YÜKSEK-1: boşluksuz tek kelime ad kod biçimine benzer; sabit küme/sıkı kalıp düşürmeli."""
    assert anahtar not in kalici_metadata({anahtar: ad})


@pytest.mark.parametrize("anahtar", ["metformin", "diyabet", "fistik_alerjisi", "laktoz_intoleransi"])
def test_ad_tasiyan_anahtar_sayi_ya_da_bool_ile_de_kalmaz(anahtar):
    """İnceleme YÜKSEK-2: anahtarın kendisi ad taşıyabilir; kapalı anahtar listesi düşürmeli."""
    for deger in (True, 1, 0.5, None):
        temiz = kalici_metadata({anahtar: deger})
        assert anahtar not in temiz and temiz["dropped_field_count"] == 1


def test_izin_listesi_idempotent():
    bir = kalici_metadata({"risks": ["x"], "message": "y", "severity": "avoid"})
    assert kalici_metadata(bir) == bir


# ---------------------------------------------------------------- 3. dinamik: tüm üreticiler → kalıcı kayıt + log

def _olay_ureten_yollar() -> list[dict]:
    """Gerçek üreticilerden durumlar: düğüm (alerji/hastalık engeli ve ilaç kuralı), ilaç olayları, guardrail,
    LLM fallback, market. Her biri `build_decision_record` → `klinik_karar_kaydet` ile diske yazılır."""
    from src.agent_state import create_initial_state
    from src.grocery.capability import build_smart_grocery
    from src.grocery.profile import GroceryProfileFacts
    from src.messages import GUARDRAIL_UYARI
    from src.nodes import denetleyici_node
    from src.routers.chat import _chat_fallback_state, _guardrail_block_state

    def durum(istek: str) -> dict:
        return dict(create_initial_state(profil_ozeti="ozet", istek=istek, hafiza=[],
                                         ilaclar=list(PROFIL["medications"]), resolved_profile_snapshot=PROFIL))

    durumlar = []
    for yemek in ("Fıstık ezmeli ekmek", "Eski kaşar peyniri tabağı", "Ispanak salatası"):
        s = durum(yemek)
        s["uzman_onerisi"] = yemek
        s.update(denetleyici_node(s))
        durumlar.append(s)
    durumlar.append(_guardrail_block_state(durum("x"), GUARDRAIL_UYARI.format(sebep="Yer fıstığı alerjisi ve çölyak")))
    durumlar.append(_chat_fallback_state(durum("x"), "yedek", RuntimeError("prompt: warfarin + çölyak + laktoz")))
    _sepet, market = build_smart_grocery(
        weekly_plan=None, shopping_items=[{"name": "Yer fıstığı"}, {"name": "Süt"}],
        profile_facts=GroceryProfileFacts(summary="ozet", allergies=["yer fıstığı"], diseases=["çölyak"],
                                          medications=["warfarin"], intolerances=["laktoz"]),
        resolved_profile_snapshot=PROFIL,
    )
    durumlar.append(market)
    return durumlar


@pytest.fixture()
def kalici_kayitlar(test_db_path, caplog):
    from src.database import klinik_karar_kaydet
    from src.governance.decision import build_decision_record

    caplog.set_level(logging.DEBUG)
    durumlar = _olay_ureten_yollar()
    for s in durumlar:
        klinik_karar_kaydet(build_decision_record(s, telefon="5550000048", kimin_icin="kendim", final_answer="-"))
    conn = sqlite3.connect(test_db_path)
    try:
        satirlar = [(t, json.loads(m)) for t, m in conn.execute("SELECT event_type, metadata FROM decision_events")]
    finally:
        conn.close()
    return durumlar, satirlar


def test_dinamik_yollar_gercekten_ad_tasiyan_olay_uretir(kalici_kayitlar):
    """Kontrol: test boş geçmesin — bellekteki olaylar adları/gerekçeleri GERÇEKTEN taşıyor."""
    durumlar, satirlar = kalici_kayitlar
    bellek = json.dumps([s.get("governance_events") for s in durumlar], ensure_ascii=False, default=str)
    assert _adlari_ara(bellek, _bilinen_adlar()), "üreticiler ad üretmiyorsa test bir şey kanıtlamaz"
    turler = {t for t, _ in satirlar}
    assert {"RuleTriggered", "MedicationRuleMatched", "MedicalTermNormalized", "InputGuardrailBlocked",
            "AIFallbackActivated", "HealthComplianceChecked", "ExplainabilityLogged"} <= turler


def test_dinamik_kalici_olayda_ad_yok(kalici_kayitlar):
    _durumlar, satirlar = kalici_kayitlar
    adsiz = [{k: v for k, v in m.items() if k != "matched_rule_ids"} for _t, m in satirlar]
    assert _adlari_ara(json.dumps(adsiz, ensure_ascii=False), _bilinen_adlar()) == []
    assert "5550000048" not in json.dumps(satirlar)
    eslesen = [m for t, m in satirlar if t == "MedicationRuleMatched" and m.get("matched_count")]
    assert eslesen and all(m["matched_rule_ids"] for m in eslesen)  # kural kimliği kalır (karar 1)


def test_dinamik_loglarda_ad_ve_kural_kimligi_yok(kalici_kayitlar, caplog):
    metin = "\n".join(r.getMessage() for r in caplog.records)
    assert _adlari_ara(metin, _bilinen_adlar()) == []
    assert [k for k in _kural_kimlikleri() if k in metin] == []


def test_kural_kimligi_kpi_ve_analitige_gitmez(kalici_kayitlar, test_db_path, client, monkeypatch):
    """Karar 1(b): kural kimliği yalnız kalıcı olayda; KPI çıktısı ve analitik tablosu taşımaz.
    Analitik metadata'sına kural kimliği/ilaç adı sokulmaya çalışılır: izin listesi düşürmeli."""
    import uuid

    from src.config import settings
    from src.governance.kpi import calculate_clinical_kpis

    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_ENABLED", True)
    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_HASH_KEY", "k" * 32)
    kimlikler = _kural_kimlikleri()
    _durumlar, satirlar_olay = kalici_kayitlar
    # klinik_kpi_getir ile aynı hesap, diskten okunan olaylar üzerinde (test hesabı profilsiz → account_id yok).
    olaylar = [{"event_type": t, "status": "ok", "metadata": m} for t, m in satirlar_olay]
    kpi = json.dumps(calculate_clinical_kpis([{"confidence_score": 0.5, "risk_score": 0.5}], olaylar),
                     ensure_ascii=False)
    r = client.post("/api/analytics/event", json={
        "event_name": "screen_viewed", "session_id": str(uuid.uuid4()), "anonymous_user_id": str(uuid.uuid4()),
        "app_version": "web-v1", "research_cohort": "",
        "metadata": {"reason": sorted(kimlikler)[0], "ilac": "warfarin"},
    })
    assert r.status_code == 202
    conn = sqlite3.connect(test_db_path)
    try:
        satirlar = conn.execute("SELECT * FROM analytics_events").fetchall()
        analitik = json.dumps(satirlar, ensure_ascii=False)
    finally:
        conn.close()
    assert satirlar, "analitik olayı yazılmadıysa test bir şey kanıtlamaz"
    assert json.loads(kpi)["total_decisions"] >= 1
    assert [k for k in kimlikler if k in kpi] == []
    assert [k for k in kimlikler if k in analitik] == []
    assert _adlari_ara(kpi + analitik, _bilinen_adlar()) == []


def test_kpi_bekleyen_klinik_inceleme_sayaci_korunur():
    from src.governance.kpi import calculate_clinical_kpis

    olay = {"event_type": "MedicationRuleMatched", "status": "review",
            "metadata": kalici_metadata({"matched_rule_ids": ["a-b:v1"], "pending_review_rule_count": 2})}
    assert calculate_clinical_kpis(decisions=[], events=[olay])["pending_clinical_review_event_count"] == 1


def test_http_market_kalici_olayda_alerjen_adi_yok(client):
    from tests.test_api import login_with_profile

    login_with_profile(client, "5554448048", "Sifir Phi Test", ad="Deniz", yas=29, alerjiler=["yer fıstığı"])
    body = client.post("/api/smart-grocery", json={"shopping_items": [{"name": "Yer fıstığı"}]}).json()
    karar = client.get(f"/api/clinical-decisions/{body['decision_id']}").json()["decision"]
    assert _adlari_ara(json.dumps(karar["events"], ensure_ascii=False), {"fıstık"}) == []


# ---------------------------------------------------------------- 4. gerileme: kullanıcı metni bozulmaz

def test_engelleme_gerekcesi_kullaniciya_hala_gosterilir():
    from src.chat_response import final_response_text

    durumlar = _olay_ureten_yollar()
    fistik = durumlar[0]
    assert fistik["guvenli_mi"] is False
    # Gerekçe bellekteki `risks`'ten üretilir (kalıcı kopyada düşse de): özel engelleme metni, genel uyarı değil.
    metin = final_response_text(fistik)
    assert "açık çakışmalar bulundu" in metin and "alerjen" in metin.casefold()
    assert any(e.get("event_type") == "RuleTriggered" and e["metadata"].get("risks")
               for e in fistik["governance_events"])  # bellek olayı değişmedi


# ---------------------------------------------------------------- 5. temizlik betiği

def _kirli_db(yol: Path) -> None:
    conn = sqlite3.connect(yol)
    conn.execute("CREATE TABLE decision_events (decision_id TEXT, sequence_no INTEGER, event_type TEXT, "
                 "component TEXT, status TEXT, metadata TEXT, created_at TEXT)")
    kirli = [
        ("MedicalTermNormalized", {"normalized_names": ["warfarin"], "unknown_hashes": ["abc123abc123"],
                                   "unknown_count": 1}),
        ("MedicationRuleMatched", {"matched_rules": [{"rule_id": "warfarin-vitamin-k-consistency:v2",
                                                      "medication": "warfarin",
                                                      "evidence": {"clinical_review_status": "pending"}}]}),
        ("AIFallbackActivated", {"error_type": "X", "message": "çölyak"}),
        ("PolicyChecked", {"policies_count": 0, "severity": "medium"}),  # temiz satır: değişmez
    ]
    conn.executemany("INSERT INTO decision_events VALUES ('d', ?, ?, 'c', 'ok', ?, 't')",
                     [(i, t, json.dumps(m)) for i, (t, m) in enumerate(kirli)])
    conn.commit()
    conn.close()


def test_temizlik_kuru_kosu_yazmaz_uygula_yedeksiz_reddeder(tmp_path, capsys):
    from scripts.zero_phi_temizlik_48 import main

    db = tmp_path / "k.db"
    _kirli_db(db)
    once = db.read_bytes()
    assert main(["--db", str(db)]) == 0
    rapor = json.loads(capsys.readouterr().out)
    assert rapor["degisecek_satir"] == 3 and db.read_bytes() == once
    assert _adlari_ara(json.dumps(rapor, ensure_ascii=False), {"warfarin", "çölyak"}) == []
    assert main(["--db", str(db), "--apply"]) == 2
    assert db.read_bytes() == once


def test_temizlik_uygula_once_yedek_alir_sonra_sifir_kalir(tmp_path, capsys):
    from scripts.zero_phi_temizlik_48 import main

    db = tmp_path / "k.db"
    _kirli_db(db)
    assert main(["--db", str(db), "--apply", "--yedek-dizin", str(tmp_path / "yedek")]) == 0
    sonuc = json.loads(capsys.readouterr().out)
    assert sonuc["guncellenen_satir"] == 3 and sonuc["kalan_degisecek_satir"] == 0
    yedekler = list((tmp_path / "yedek").glob("healmenu-oncesi-gorev48-*.db"))
    assert len(yedekler) == 1 and b"warfarin" in yedekler[0].read_bytes()  # yedek eski hâli tutar
    conn = sqlite3.connect(db)
    metadatalar = [json.loads(m) for (m,) in conn.execute("SELECT metadata FROM decision_events ORDER BY sequence_no")]
    conn.close()
    assert _adlari_ara(json.dumps([{k: v for k, v in m.items() if k != "matched_rule_ids"} for m in metadatalar],
                                  ensure_ascii=False), {"warfarin", "çölyak"}) == []
    assert metadatalar[1]["matched_rule_ids"] == ["warfarin-vitamin-k-consistency:v2"]
    assert metadatalar[1]["pending_review_rule_count"] == 1
    assert metadatalar[3] == {"policies_count": 0, "severity": "medium"}  # temiz satıra dokunulmadı
    assert sonuc["bekleyen_klinik_inceleme"] == 1  # KPI sayısı korunur (iç içe "pending" → sayaç)
    assert main(["--db", str(db)]) == 0
    assert json.loads(capsys.readouterr().out)["degisecek_satir"] == 0


def test_temizlik_kpi_degisecekse_hicbir_satir_yazilmaz(tmp_path, monkeypatch):
    """İnceleme ORTA-2/3: KPI kaybı olacaksa tek işlem geri alınır; yarım yazım olmaz."""
    import scripts.zero_phi_temizlik_48 as betik

    db = tmp_path / "k.db"
    _kirli_db(db)
    once = sqlite3.connect(db).execute("SELECT metadata FROM decision_events ORDER BY rowid").fetchall()
    monkeypatch.setattr(betik, "kalici_metadata", lambda m: {"dropped_field_count": 0})  # sayacı kaybeden süzgeç
    with pytest.raises(RuntimeError, match="KPI"):
        betik.main(["--db", str(db), "--apply", "--yedek-dizin", str(tmp_path / "yedek")])
    sonra = sqlite3.connect(db).execute("SELECT metadata FROM decision_events ORDER BY rowid").fetchall()
    assert sonra == once


def test_temizlik_yedek_hatasinda_yarim_dosya_kalmaz_ve_yazilmaz(tmp_path, monkeypatch):
    """İnceleme DÜŞÜK-1: yedek sırasında hata → yarım kopya silinir, canlı DB değişmez."""
    import scripts.zero_phi_temizlik_48 as betik

    db = tmp_path / "k.db"
    _kirli_db(db)
    once = db.read_bytes()

    class BozukBaglanti:
        def __init__(self, gercek):
            self._g = gercek

        def __getattr__(self, ad):
            return getattr(self._g, ad)

        def backup(self, _hedef):
            raise sqlite3.OperationalError("disk dolu")

    gercek_connect = sqlite3.connect
    monkeypatch.setattr(betik.sqlite3, "connect",
                        lambda yol, *a, **k: BozukBaglanti(gercek_connect(yol, *a, **k))
                        if str(yol) == str(db) or db.name in str(yol)  # yedek ayrı ro bağlantıdan alınır
                        else gercek_connect(yol, *a, **k))
    with pytest.raises(sqlite3.OperationalError):
        betik.main(["--db", str(db), "--apply", "--yedek-dizin", str(tmp_path / "yedek")])
    assert list((tmp_path / "yedek").glob("*.db")) == []
    assert db.read_bytes() == once
