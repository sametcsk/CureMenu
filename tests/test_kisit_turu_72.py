"""Görev 72 K4: kısıtın türü (alerji/intolerans/hastalık) kural verisinde açık bir alandır (`kisit_turu`).

Kart metni bu alandan okunur; değerin hangi profil alanına yazıldığından tahmin edilmez. Seviye DEĞİŞMEZ.
Laktoz intoleransının alerji alanına yazılınca hangi seviyeyi alması gerektiği Hüsna'ya soruldu
(docs/klinik/husna_sorular_2.md).
"""
from __future__ import annotations

from src.quality.besin_karari import KACIN, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.rules.registry import load_food_constraint_registry


def _kart(alerjiler, ad):
    fc = resolve_food_constraints({"alerjiler": alerjiler})
    return fc, besin_karari(fc, [], [], ad)


def test_her_kuralin_kisit_turu_var_ve_gecerli():
    kurallar = load_food_constraint_registry()["profile_rules"]
    assert all(k["kisit_turu"] in {"alerji", "intolerans", "hastalik"} for k in kurallar)
    tur = {k["rule_id"]: k["kisit_turu"] for k in kurallar}
    assert tur["sensitivity-lactose-dairy:v1"] == "intolerans"
    assert tur["allergy-cow-milk:v1"] == "alerji"
    assert all(k["kisit_turu"] == "hastalik" for k in kurallar if k["profile_field"] == "hastaliklar")


def test_laktoz_intoleransi_alerji_metni_almaz_seviye_ayni():
    fc, kart = _kart(["laktoz intoleransı"], "krema")
    assert any(e.get("rule_id") == "sensitivity-lactose-dairy:v1" for e in fc.evidence)
    assert kart.karar == KACIN  # seviye değişmez (Hüsna sorusu açık)
    metin = " ".join(kart.gerekce).casefold()
    assert "alerji" not in metin and "intolerans" in metin


def test_sut_alerjisi_alerji_metni_ic_etiket_yok():
    _, kart = _kart(["süt alerjisi"], "krema")
    metin = " ".join(kart.gerekce)
    assert kart.karar == KACIN and "alerji" in metin.casefold() and "Kesin İhlal" not in metin


def test_husna_sorusu_kaydedildi():
    from pathlib import Path

    metin = Path("docs/klinik/husna_sorular_2.md").read_text(encoding="utf-8")
    assert "laktoz" in metin.casefold() and "intolerans" in metin.casefold()
