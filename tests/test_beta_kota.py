"""Kapalı beta kota katmanı (Görev 28-2): CUREMENU_VARSAYILAN_TIER=beta → 30 günde 600 CureBot hakkı."""
from src.config import settings
from src.db.billing import etkin_tier, kota_durumu_db, tier_limitleri


def test_beta_katmani_configde_600_chat_10_plan_tarama_sifir():
    assert tier_limitleri("beta") == {"chat": 600, "plan": 10, "lab_scan": 0}


def test_ticari_merdiven_bozulmadi():
    assert tier_limitleri("free")["chat"] == 20


def test_varsayilan_tier_ayari_aboneliksiz_hesabi_betaya_alir(monkeypatch):
    monkeypatch.setattr(settings, "CUREMENU_VARSAYILAN_TIER", "beta")
    assert etkin_tier(None) == "beta"
    assert etkin_tier({"abonelik_durumu": "expired", "tier": "pro"}) == "beta"


def test_ayar_bos_ya_da_taniimsizsa_free(monkeypatch):
    monkeypatch.setattr(settings, "CUREMENU_VARSAYILAN_TIER", "")
    assert etkin_tier(None) == "free"
    monkeypatch.setattr(settings, "CUREMENU_VARSAYILAN_TIER", "yok_boyle_bir_katman")
    assert etkin_tier(None) == "free"


def test_aktif_abonelik_varsayilandan_once_gelir(monkeypatch):
    monkeypatch.setattr(settings, "CUREMENU_VARSAYILAN_TIER", "beta")
    assert etkin_tier({"abonelik_durumu": "active", "tier": "pro", "bitis_at": None}) == "pro"


def test_kota_durumu_betada_600_limit_gosterir(test_db_path, monkeypatch):
    monkeypatch.setattr(settings, "CUREMENU_VARSAYILAN_TIER", "beta")
    durum = kota_durumu_db("acc-beta-1")
    assert durum["tier"] == "beta" and durum["limitler"]["chat"] == 600
