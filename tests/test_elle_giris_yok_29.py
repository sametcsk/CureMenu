"""Ürün değişmezi (Görev 29): kullanıcı hiçbir yerde kalori/sodyum/makro/besin değeri girmez.

Kalıcı koruma: (1) kaldırılan giriş uçları 410 döner, (2) `frontend/` altında yemek/besin değeri için sayı girişi
ve bu uçlara fetch çağrısı kalmaz. Profil alanları (yaş, boy, kilo) kapsam dışıdır.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from test_api import login_with_profile

from src.messages import ELLE_GIRIS_KALDIRILDI

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
KAYNAKLAR = [p for p in FRONTEND.rglob("*") if p.suffix in {".js", ".html"} and "vendor" not in p.parts]

# Sayı girişi: HTML `type="number"` ya da JS `type: 'number'` — aynı satırda besin değeri sözcüğü geçerse yasak.
SAYI_GIRISI = re.compile(r"""type\s*[=:]\s*["']number["']""", re.I)
BESIN_SOZCUGU = re.compile(r"kalori|sodyum|makro|protein|karbonhidrat|yag_g|snack|atistirmalik|alisk|habit|besin", re.I)
# 410 dönen uçlar: `macros/entry/{id}` (DELETE) serbest; `macros/entry` yalın ve `macros/summary` yasak.
KALDIRILAN_UC = re.compile(r"snack-preview|apply-suggestion|budget/habits|[\"'`]habits[\"'`/?]|macros/summary|macros/entry(?![/\w$])")


def test_frontend_kaynaklari_bulundu():
    assert any(p.name == "budget-ui.js" for p in KAYNAKLAR)


@pytest.mark.parametrize("yol", KAYNAKLAR, ids=lambda p: str(p.relative_to(FRONTEND)))
def test_frontendde_besin_degeri_sayi_girisi_yok(yol):
    for no, satir in enumerate(yol.read_text(encoding="utf-8").splitlines(), 1):
        assert not (SAYI_GIRISI.search(satir) and BESIN_SOZCUGU.search(satir)), f"{yol.name}:{no} besin değeri sayı girişi"


@pytest.mark.parametrize("yol", KAYNAKLAR, ids=lambda p: str(p.relative_to(FRONTEND)))
def test_frontend_kaldirilan_uclari_cagirmaz(yol):
    for no, satir in enumerate(yol.read_text(encoding="utf-8").splitlines(), 1):
        assert not KALDIRILAN_UC.search(satir), f"{yol.name}:{no} kaldırılan uca çağrı"


@pytest.mark.parametrize("yontem,yol", [
    ("post", "/api/budget/snack-preview"),
    ("post", "/api/budget/apply-suggestion"),
    ("get", "/api/budget/habits"),
    ("post", "/api/budget/habits"),
    ("delete", "/api/budget/habits/abc"),
    ("post", "/api/macros/entry"),
    ("get", "/api/macros/summary"),
])
def test_kaldirilan_uclar_410(client, yontem, yol):
    login_with_profile(client, "+905550002901", "Elle Giris")
    r = getattr(client, yontem)(yol, **({"json": {"ad": "x", "kalori": 100}} if yontem == "post" else {}))
    assert r.status_code == 410, r.text
    assert r.json()["detail"] == ELLE_GIRIS_KALDIRILDI
    assert "yedim" in ELLE_GIRIS_KALDIRILDI and "CureBot" in ELLE_GIRIS_KALDIRILDI


def test_eski_aliskanlik_kayitlari_butce_hesabina_girmez(client):
    """Görev 29: `budget_habits` satırı durur (dışa aktarma/silme) ama günlük bütçeye ASLA girmez."""
    from test_budget_api import _hazirla

    from src.db.budget import aliskanlik_ekle_db, aliskanliklar_getir_db
    from src.db.profiles import account_id_cozumle

    telefon = "5554440029"
    _hazirla(client, telefon, "Eski Alisk")
    aid = account_id_cozumle(telefon)
    aliskanlik_ekle_db(aid, "kendim", "sabah kahvesi", 500.0, 300.0, "sabah", "her_gun")
    assert len(aliskanliklar_getir_db(aid, "kendim")) == 1  # tablo satırı duruyor

    d = client.get("/api/budget/today").json()

    assert d["tuketilen"]["kalori"] == 0 and d["tuketilen"]["sodyum_mg"] == 0
    assert "aliskanlik" not in {k["kaynak"] for k in d["tuketilen"]["kalemler"]}
    assert d["reddedilen_aliskanliklar"] == []
    export = client.get("/api/account/export").json()
    assert "sabah kahvesi" in str(export)  # dışa aktarma kapsamı değişmedi


def test_410_uclari_dondurulmus_oneri_koduna_hic_ulasmaz(client, monkeypatch):
    from src.budget import oneri, servis

    cagrilar = []
    for modul, ad in ((servis, "atistirmalik_onizle"), (servis, "oneriyi_uygula"), (oneri, "atistirmalik_etkisi"),
                      (servis, "atistirmalik_etkisi")):
        monkeypatch.setattr(modul, ad, lambda *a, _ad=ad, **k: cagrilar.append(_ad), raising=False)
    login_with_profile(client, "+905550002902", "Dondurulmus")
    for yontem, yol in (("post", "/api/budget/snack-preview"), ("post", "/api/budget/apply-suggestion"),
                        ("get", "/api/budget/habits"), ("post", "/api/budget/habits"), ("post", "/api/macros/entry")):
        r = getattr(client, yontem)(yol, **({"json": {"ad": "x", "oneri_id": "abcdefgh1"}} if yontem == "post" else {}))
        assert r.status_code == 410, yol
    assert cagrilar == []
