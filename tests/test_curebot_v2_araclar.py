"""CureBot v2 salt-okuma araçları (Görev 25d-2). Sentetik profiller; LLM ve ağ yok."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest
from test_budget_api import _hazirla, _tarif
from test_api import login_with_profile  # noqa: F401  (conftest yolu)

from src.curebot_v2 import araclar
from src.curebot_v2.baglam import TurBaglami
from src.db.core import _connect, kimlik_cozumle
from src.profile_context import resolve_profile_snapshot

pytestmark = pytest.mark.usefixtures("sabit_saat")
KOK = Path(__file__).resolve().parent.parent
ALTI_ARAC = {"besin_karar", "yemek_ara", "butce_durum", "plan_oku", "tarif_ara", "butce_ekle_onizle"}


@pytest.fixture(autouse=True)
def _llm_yasak(monkeypatch):
    def _yasak(*a, **k):
        raise AssertionError("v2 araçları LLM çağırmaz")

    monkeypatch.setattr("src.llm.build_llm", _yasak)
    monkeypatch.setattr("src.llm.invoke_with_model_fallback", _yasak)


_ACIK: list = []


@pytest.fixture(autouse=True)
def _baglantilari_kapat():
    yield
    while _ACIK:
        _ACIK.pop().close()


def _tb(client, telefon: str, ad: str, **profil) -> TurBaglami:
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle
    from src.config import settings

    _hazirla(client, telefon, ad, **profil)
    core_foods_yukle(VARSAYILAN_CIKTI, settings.CUREMENU_DB_PATH)  # USDA çekirdek besinler (test DB'sine)
    db = _connect()
    _ACIK.append(db)
    return TurBaglami(kimlik=telefon, account_id=kimlik_cozumle(db, telefon),
                      snapshot=resolve_profile_snapshot(telefon, "kendim", db=db), db=db)


def _satir_sayilari(db) -> dict[str, int]:
    tablolar = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tablolar}


def test_kayit_alti_arac_ve_hicbiri_yazmaz():
    assert set(araclar.kayitli()) == ALTI_ARAC


def test_girdi_semalarinda_kimlik_ya_da_hedef_alani_yok(client):
    yasak = {"kisi", "telefon", "kimlik", "account_id", "target_key", "kimin_icin", "hedef"}
    for ad, arac in araclar.kayitli().items():
        assert not (set(arac.girdi.model_fields) & yasak), ad
    tb = _tb(client, "5556660001", "Vee Bir")
    # model uydurma alan gönderirse reddedilir (kişi seçemez)
    assert araclar.calistir("besin_karar", {"adlar": ["süt"], "kisi": "başkası"}, tb) == {"ok": False, "hata_kodu": "gecersiz_arguman"}
    assert araclar.calistir("yok_boyle_arac", {}, tb)["hata_kodu"] == "bilinmeyen_arac"


def test_besin_karar_kart_ve_kisit_yok_onay_degil(client):
    tb = _tb(client, "5556660002", "Vee Iki", alerjiler=["fıstık"])
    s = araclar.calistir("besin_karar", {"adlar": ["fıstık ezmesi", "elma"]}, tb)
    assert s["ok"] and s["kaynak"] == "kural_motoru"
    kartlar = {k["yemek"]: k["karar"] for k in s["veri"]["kartlar"]}
    assert kartlar["fıstık ezmesi"] == "Kaçın"
    assert kartlar["elma"] != "Kaçın"
    assert "elma" in s["veri"]["onay_degil"] or kartlar["elma"] != "Kayıtlı kısıt bulunmadı"


def test_yemek_ara_bilinmeyen_none_ve_sonuc_yok_bos(client):
    tb = _tb(client, "5556660003", "Vee Uc")
    s = araclar.calistir("yemek_ara", {"sorgu": "zzzqqq bulunmaz"}, tb)
    assert s["ok"] and s["veri"]["sonuclar"] == []
    y = araclar.calistir("yemek_ara", {"sorgu": "2 adet haşlanmış yumurta"}, tb)["veri"]["sonuclar"][0]
    assert (y["kalori"], y["sodyum_mg"], y["kaynak"]) == (155.0, 124.0, "usda_sr_legacy_v1")  # araç sayıyı motordan aynen taşır
    # sodyumu bilinmeyen sonuç (salça) None — 0 değil — ve bilinmiyor listesinde
    r = araclar.calistir("yemek_ara", {"sorgu": "salça"}, tb)
    salca = r["veri"]["sonuclar"][0]
    assert salca["sodyum_mg"] is None and "sodyum_mg" in salca["bilinmeyen"] and any(b.endswith(":sodyum_mg") for b in r["bilinmiyor"])
    assert araclar.calistir("yemek_ara", {"sorgu": "a"}, tb)["hata_kodu"] == "gecersiz_arguman"


def test_butce_durum_ekrandaki_motorla_ayni_sayi(client):
    tb = _tb(client, "5556660004", "Vee Dort")
    s = araclar.calistir("butce_durum", {"tarih": "bugun"}, tb)
    api = client.get("/api/budget/today").json()
    assert s["ok"] and s["veri"]["hedef"] == api["hedef"] and s["veri"]["tuketilen"] == api["tuketilen"]
    assert araclar.calistir("butce_durum", {"tarih": "bilinmez"}, tb)["hata_kodu"] == "gecersiz_tarih"


def test_plan_oku_gun_ve_plan_yok(client):
    tb = _tb(client, "5556660005", "Vee Bes")
    s = araclar.calistir("plan_oku", {"gun": "bugun"}, tb)
    assert s["ok"] and len(s["veri"]["plan"]) == 1 and s["veri"]["plan"][0]["ogunler"]["lunch"] == "Tavuk Pilav"
    assert "kalori" in s["bilinmiyor"]  # sayı yok: butce_durum'a yönlendirilir
    assert araclar.calistir("plan_oku", {"gun": "Salı"}, tb)["veri"]["plan"][0]["gun"] == "Salı"
    assert araclar.calistir("plan_oku", {"gun": "Zzz"}, tb)["hata_kodu"] == "gun_bulunamadi"


def test_tarif_ara_kalori_bilinmiyorsa_none(client):
    tb = _tb(client, "5556660007", "Vee Yedi")
    _tarif("r_ara_v2", "Salatalık Dilimi", "ara öğün", ["salatalık"], None, None)
    s = araclar.calistir("tarif_ara", {"kategori": "ara öğün", "limit": 5}, tb)
    satir = next(t for t in s["veri"]["tarifler"] if t["recipe_id"] == "r_ara_v2")
    assert satir["kalori"] is None and "Salatalık Dilimi:kalori" in s["bilinmiyor"]
    assert araclar.calistir("tarif_ara", {"kategori": "tatlı"}, tb)["hata_kodu"] == "gecersiz_arguman"


def test_tarif_ara_alerjik_tarif_listelenmez(client):
    tb = _tb(client, "5556660008", "Vee Sekiz", alerjiler=["fıstık"])
    _tarif("r_fistik_v2", "Fıstıklı Atıştırmalık", "ara öğün", ["fıstık"], 200.0, 10.0)
    s = araclar.calistir("tarif_ara", {"kategori": "ara öğün", "limit": 5}, tb)
    assert all(t["recipe_id"] != "r_fistik_v2" for t in s["veri"]["tarifler"])


def test_butce_ekle_onizle_hicbir_tabloya_yazmaz(client):
    tb = _tb(client, "5556660009", "Vee Dokuz")
    once = _satir_sayilari(tb.db)
    s = araclar.calistir("butce_ekle_onizle", {"yemek": "2 adet haşlanmış yumurta"}, tb)
    assert s["ok"] and s["veri"]["eslesme"]["kalori"] == 155.0  # eşleşme VAR: etki + onay kartı döner, kaydedilmez
    assert s["veri"]["onay_gerekli"] is True and s["veri"]["etki"]["durum_sonrasi"]["kalori"] is not None
    assert _satir_sayilari(tb.db) == once  # öneri tablosu (budget_suggestions) dahil HİÇBİR tabloda satır farkı yok


def test_butce_ekle_onizle_eslesme_yoksa_sayi_uretmez(client):
    tb = _tb(client, "5556660010", "Vee On")
    s = araclar.calistir("butce_ekle_onizle", {"yemek": "zzzqqq bulunmaz"}, tb)
    assert s["ok"] and s["veri"]["eslesme"] is None and s["veri"]["onay_gerekli"] is False


def test_butce_ekle_onizle_alerjik_kalem_engellenir(client):
    tb = _tb(client, "5556660011", "Vee OnBir", alerjiler=["fıstık"])
    once = _satir_sayilari(tb.db)
    s = araclar.calistir("butce_ekle_onizle", {"yemek": "fıstık"}, tb)
    assert s["ok"] and s["veri"]["eslesme"] is not None, s  # eşleşme yoksa test boşa geçmesin
    assert s["veri"]["guvenlik"]["blocked"] and s["veri"]["onay_gerekli"] is False and s["veri"]["etki"] is None
    assert _satir_sayilari(tb.db) == once


YAZMA = re.compile(
    r"(_ekle_db|_kaydet(_db)?$|_yaz_db|_sil(_db)?$|_isaretle_db|isaretini_geri_al|ogun_durumu_kaydet|plan_ogun_degistir|alternatif_sakla"
    r"|_tasi_db|_yap_db|atistirmalik_onizle|oneriyi_uygula|^aliskanlik_(kaydet|sil)|^override_yaz)"
)


def test_araclar_modulleri_db_yazma_fonksiyonu_import_etmez():
    """Statik koruma: araç modülleri yazan fonksiyonu ne import eder ne çağırır (yazma araçları ayrı görevdir)."""
    ihlal = []
    for dosya in sorted((KOK / "src/curebot_v2/araclar").glob("*.py")):
        for n in ast.walk(ast.parse(dosya.read_text(encoding="utf-8"))):
            adlar = []
            if isinstance(n, (ast.ImportFrom, ast.Import)):
                adlar = [a.name.split(".")[-1] for a in n.names]
            elif isinstance(n, ast.Name):
                adlar = [n.id]
            elif isinstance(n, ast.Attribute):
                adlar = [n.attr]
            ihlal += [f"{dosya.name}: {a}" for a in adlar if YAZMA.search(a)]
    assert not ihlal, ihlal


def test_statik_koruma_gercekten_yakalar():
    for ad in ("oneri_kaydet_db", "kalem_ekle_db", "artifact_kaydet", "atistirmalik_onizle", "porsiyon_yaz_db", "makro_ekle_db"):
        assert YAZMA.search(ad), ad
    for ad in ("artifact_getir", "kalem_denetle", "gun_durumu", "atistirmalik_etkisi", "kalemler_getir_db"):
        assert not YAZMA.search(ad), ad


def test_araclar_commit_cagirmaz_ve_execute_insert_icermez():
    for dosya in sorted((KOK / "src/curebot_v2").rglob("*.py")):
        metin = dosya.read_text(encoding="utf-8").upper()
        for yasak in ("INSERT INTO", "UPDATE ", "DELETE FROM", ".COMMIT("):
            assert yasak not in metin, f"{dosya.name}: {yasak}"


def test_arac_hatasi_istisna_sizdirmaz(client, monkeypatch):
    tb = _tb(client, "5556660012", "Vee OnIki")

    def patla(*a, **k):
        raise RuntimeError("PHI-içerebilir ayrıntı")

    monkeypatch.setattr("src.curebot_v2.araclar.yemek_ara.ara", patla)
    s = araclar.calistir("yemek_ara", {"sorgu": "simit"}, tb)
    assert s == {"ok": False, "hata_kodu": "arac_hatasi"} and "PHI" not in json.dumps(s)
