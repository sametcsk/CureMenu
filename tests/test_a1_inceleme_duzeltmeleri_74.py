"""Görev 74 A1 bağımsız inceleme düzeltmeleri: O1 (kanıt kimliği), D1 (yeniden kurma kurtarma), D3 (uzun besin adı)."""
import sqlite3

import pytest

from src.config import settings
from src.db.sema_ek import _FAZ0022_HIBRIT_DDL, _faz0022_hibrit
from src.hibrit import ilac_besin
from src.quality.food_constraints import resolve_food_constraints

ESKI_DDL = _FAZ0022_HIBRIT_DDL[0].replace(", 'ilac_besin_taslak'", "")


def _satir(cur, tur="tipik_icerik"):
    cur.execute("INSERT INTO bilgi_onbellegi VALUES (?, 'k', 'v1', '{}', 'tohum', NULL, '2026-11-16')", (tur,))


def test_o1_besin_haritasi_alerjisi_kanit_kimligi_tasir(monkeypatch):
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    fc = resolve_food_constraints({"alerjiler": ["limon"]})
    kanit = [e for e in fc.evidence if e.get("source_type") == "besin_haritasi"]
    assert kanit and kanit[0]["rule_id"] == "allergy-besin-haritasi:v1" and kanit[0]["terms"] == ["limon"]


def test_d1_eski_semali_db_acilista_veriyi_korur_ve_yeni_turu_kabul_eder():
    cur = sqlite3.connect(":memory:").cursor()
    cur.execute(ESKI_DDL)
    _satir(cur)
    _faz0022_hibrit(cur)
    assert cur.execute("SELECT count(*) FROM bilgi_onbellegi").fetchone()[0] == 1
    _satir(cur, "ilac_besin_taslak")  # eski CHECK reddederdi
    assert cur.execute("SELECT name FROM sqlite_master WHERE name LIKE 'bilgi_onbellegi_%'").fetchall() == []
    _faz0022_hibrit(cur)  # idempotent
    assert cur.execute("SELECT count(*) FROM bilgi_onbellegi").fetchone()[0] == 2


def test_d1_yarim_kalan_yeniden_kurma_kurtarilir():
    """DROP ile RENAME arasında çökme: yalnız `bilgi_onbellegi_yeni` var. Açılış onu geri adlandırır, veri kaybolmaz."""
    cur = sqlite3.connect(":memory:").cursor()
    cur.execute(_FAZ0022_HIBRIT_DDL[0].replace("EXISTS bilgi_onbellegi (", "EXISTS bilgi_onbellegi_yeni (", 1))
    cur.execute("INSERT INTO bilgi_onbellegi_yeni VALUES ('tipik_icerik', 'k', 'v1', '{}', 'tohum', NULL, '2026-11-16')")
    _faz0022_hibrit(cur)
    assert cur.execute("SELECT count(*) FROM bilgi_onbellegi").fetchone()[0] == 1


@pytest.mark.parametrize("besin,gecerli", [("greyfurt", True), ("x" * 41, False)])
def test_d3_uzun_besin_adi_semayi_bozar(besin, gecerli):
    sonuc = ilac_besin.liste_gecerli({"etkilesimler": [{"besin": besin, "seviye": "dikkat"}]})
    assert (sonuc is not None) is gecerli


# ── Görev 74 A1 kurucu kararı (17 Kas): malzeme satırı tohuma gitmez; teyit başlığı "Emin değilim" yazmaz ──────────────

def test_malzeme_satiri_tohuma_gitmez_yemek_adi_gider(monkeypatch):
    from src.hibrit import tipik_icerik
    from src.quality import besin_karari as bk

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    sorulan = []
    monkeypatch.setattr(tipik_icerik, "baglam", lambda ad: sorulan.append(ad) or None)
    fc = resolve_food_constraints({"alerjiler": ["Süt alerjisi"]})
    bk.besin_karari(fc, [], [], "ayşe hanım çorbası", malzeme_satiri=True)
    assert sorulan == []  # tarif malzeme satırı: tohum yok
    bk.besin_karari(fc, [], [], "ayşe hanım çorbası")
    assert sorulan == ["ayşe hanım çorbası"]  # yemek adı: tohum yolu açık


def test_hazir_tarif_yolu_malzeme_satiri_isaretler(monkeypatch):
    from src import verified_recipes as vr

    cagrilar = []
    gercek = vr.uretim_karari
    monkeypatch.setattr(vr, "uretim_karari", lambda *a, **k: cagrilar.append(k) or gercek(*a, **k))
    vr._kart_uretim_karari(__import__("tests.safety_gate.profiles", fromlist=["x"]).snapshot(alerjiler=["süt"]),
                           vr.grocery_profile_facts(__import__("tests.safety_gate.profiles", fromlist=["x"]).snapshot(alerjiler=["süt"])), ["tuz"])
    assert cagrilar and cagrilar[0].get("malzeme_satiri") is True


def test_teyit_karti_baslikta_emin_degilim_yazmaz(monkeypatch):
    from src.messages import TEYIT_BASLIGI, karar_kisa_cevabi
    from src.quality import besin_karari as bk

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    fc = resolve_food_constraints({"alerjiler": ["Süt alerjisi"]})
    kart = bk.besin_karari(fc, [], [], "tavuk göğsü")  # food_constraints:teyit kaynaklı
    assert kart.karar == bk.EMIN_DEGIL and set(kart.kural_kimlikleri) == {"food_constraints:teyit"}
    assert kart.baslik == TEYIT_BASLIGI and "Emin değilim" not in kart.baslik
    assert kart.sozluk()["baslik"] == TEYIT_BASLIGI and "Emin değilim" not in karar_kisa_cevabi([kart.sozluk()]).split("—")[0]


def test_baska_emin_degilim_nedeni_basligi_degistirmez(monkeypatch):
    from src.quality import besin_karari as bk

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    fc = resolve_food_constraints({"alerjiler": ["Fıstık alerjisi"]})
    kart = bk.besin_karari(fc, [], [], "tuz")  # allergy:icerik_bilinmiyor
    assert kart.karar == bk.EMIN_DEGIL and kart.baslik == bk.EMIN_DEGIL
