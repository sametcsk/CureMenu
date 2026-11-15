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


# ── Adım 2: tablolar (T8 önbellek tutarlılığı, T9 sıfır-PHI sayaç, T13 migration paritesi) ──

_KISISEL_KOLON_IZLERI = ("account", "hesap", "profil", "telefon", "email", "mesaj", "kullanici", "ilac")


def _kolonlar(tablo: str) -> list[str]:
    from src.db.core import _ensure_db, get_connection

    _ensure_db()
    with get_connection() as conn:
        return [r[1] for r in conn.execute(f"PRAGMA table_info({tablo})").fetchall()]


@pytest.mark.parametrize("tablo", ["bilgi_onbellegi", "bosluk_sayaci"])
def test_t8_t9_tablolarda_kisisel_kolon_yok(tablo) -> None:
    kolonlar = _kolonlar(tablo)
    assert kolonlar, f"{tablo} _ensure_db ile yaratılmalı (alembic 0022 paritesi: test_migration_parity)"
    assert not [k for k in kolonlar if any(iz in k.casefold() for iz in _KISISEL_KOLON_IZLERI)]


def test_t8_ayni_anahtar_ayni_icerik_ilk_yazan_kazanir_surum_ayri() -> None:
    from src.hibrit import depo

    ilk = depo.onbellek_yaz("tipik_icerik", "borek", "i1|k1", {"malzemeler": [{"ad": "yufka", "rol": "temel"}]},
                            "canli_aday", "model-a")
    ikinci = depo.onbellek_yaz("tipik_icerik", "borek", "i1|k1", {"malzemeler": [{"ad": "baska", "rol": "temel"}]},
                               "canli_aday", "model-b")
    assert ikinci == ilk  # aynı ad herkese aynı içerik: sonraki yazım öncekini ezmez
    assert depo.onbellek_oku("tipik_icerik", "borek", "i1|k1")["icerik"]["malzemeler"][0]["ad"] == "yufka"
    assert depo.onbellek_oku("tipik_icerik", "borek", "i2|k1") is None  # istem/katalog sürümü değişince yeniden üretilir
    with pytest.raises(ValueError):
        depo.onbellek_yaz("tipik_icerik", "x", "s", {}, "onayli", "m")  # bilinmeyen durum


def test_t9_bosluk_sayaci_ilac_yalniz_skaler_besin_adi_sayilir() -> None:
    import sqlite3

    from src.db.core import get_connection
    from src.hibrit import depo

    depo.bosluk_besin("icerik", "Mercimekli Börek", ay="2026-11")
    depo.bosluk_besin("icerik", "mercimekli börek", ay="2026-11")
    depo.bosluk_kuralsiz_ilac(ay="2026-11")
    depo.bosluk_kuralsiz_ilac(ay="2026-11")
    with get_connection() as conn:
        satirlar = conn.execute("SELECT tur, anahtar, sayi FROM bosluk_sayaci WHERE ay = '2026-11' ORDER BY tur").fetchall()
        assert [tuple(s) for s in satirlar] == [("icerik", depo.besin_anahtari("Mercimekli Börek"), 2), ("kuralsiz_ilac", "-", 2)]
        with pytest.raises(sqlite3.IntegrityError):  # DUR-2 DB düzeyinde: ilaç satırına ad yazılamaz
            conn.execute("INSERT INTO bosluk_sayaci (ay, tur, anahtar, sayi) VALUES ('2026-11', 'kuralsiz_ilac', 'amlodipin', 1)")


def test_t9_bosluk_sayaci_best_effort_hata_urun_istegini_bozmaz(monkeypatch) -> None:
    from src.hibrit import depo

    def patla(*a, **k):
        raise RuntimeError("db yok")

    monkeypatch.setattr(depo, "get_connection", patla)
    depo.bosluk_besin("icerik", "börek")  # istisna fırlatmaz
    depo.bosluk_kuralsiz_ilac()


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
