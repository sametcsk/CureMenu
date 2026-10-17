"""Ürün değişmezi (Görev 29): kullanıcı hiçbir yerde kalori/sodyum/makro/besin değeri girmez.

Kalıcı koruma: (1) kaldırılan giriş uçları 410 döner, (2) `frontend/` altında yemek/besin değeri için sayı girişi
ve bu uçlara fetch çağrısı kalmaz. Profil alanları (yaş, boy, kilo) kapsam dışıdır.
"""
from __future__ import annotations

import pytest
from test_api import login_with_profile

from src.messages import ELLE_GIRIS_KALDIRILDI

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
