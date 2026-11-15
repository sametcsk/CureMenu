"""Görev 74 Aşama 1: hibrit karar katmanı (`src/hibrit`, `HIBRIT_KATMAN`).

T1 — ayar KAPALI = bugün: Aşama 0 sonrası dondurulmuş referans (`tests/fixtures/hibrit_kapali_referans.json`,
`scripts/hibrit_kapali_referans.py` ile üretilir) ayar kapalıyken birebir aynı kalır. Referans elle düzenlenmez.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

REFERANS = Path(__file__).parent / "fixtures" / "hibrit_kapali_referans.json"


def _referans() -> dict:
    return json.loads(REFERANS.read_text(encoding="utf-8"))


def test_ayar_varsayilan_acik_ve_paket_tek_anahtardan_okur(monkeypatch) -> None:
    from src import hibrit
    from src.config import Settings, settings

    assert Settings.model_fields["HIBRIT_KATMAN"].default is True  # kurucu kararı 15 Kas 2026
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    assert hibrit.acik() is False
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    assert hibrit.acik() is True


@pytest.mark.parametrize("vaka", _referans()["vakalar"], ids=lambda v: v["profil_adi"])
def test_t1_ayar_kapali_kartlar_referansla_birebir(vaka, monkeypatch) -> None:
    from src.config import settings
    from src.quality.besin_karari import karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    profil = vaka["profil"]
    kartlar = karar_kartlari(resolve_food_constraints(profil), profil.get("ilaclar", []),
                             profil.get("hastaliklar", []), _referans()["besinler"])
    assert [k.sozluk() for k in kartlar] == vaka["kartlar"]
