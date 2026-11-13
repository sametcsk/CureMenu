"""Görev 55 (D-014): yalnız erişim jetonu `/api/*` kimliği olur; yenileme / type'sız jeton Bearer olarak reddedilir."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from test_api import login_with_profile

from src.auth import create_tokens
from src.config import settings

ME = "/api/profile/me"


def _cerez(client, ad: str) -> str:
    return [c.value for c in client.cookies.jar if c.name == ad][-1]


def _jeton(sub: str, **ek) -> str:
    simdi = datetime.now(timezone.utc)
    yuk = {"sub": sub, "role": "user", "iat": simdi, "exp": simdi + timedelta(minutes=15),
           "jti": "x", "iss": "curemenu", "aud": "curemenu_api", **ek}
    return jwt.encode(yuk, settings.jwt_secret_key, algorithm=settings.ALGORITHM)


def test_erisim_jetonunda_type_access_var():
    erisim, yenileme = create_tokens("5550000001")
    kos = dict(algorithms=[settings.ALGORITHM], audience="curemenu_api", issuer="curemenu")
    # Anahtar `assert` ifadesinin dışında: kırmızıda pytest ifadedeki değerleri (anahtar dahil) basar.
    erisim_turu = jwt.decode(erisim, settings.jwt_secret_key, **kos)["type"]
    yenileme_turu = jwt.decode(yenileme, settings.jwt_secret_key, **kos)["type"]
    assert erisim_turu == "access"
    assert yenileme_turu == "refresh"


def test_yenileme_jetonu_bearer_olarak_reddedilir(client):
    login_with_profile(client, "5559955001", "Jeton Bir")
    yenileme = _cerez(client, "refresh_token")
    erisim = _cerez(client, "access_token")
    client.cookies.clear()
    assert client.get(ME, headers={"Authorization": f"Bearer {erisim}"}).status_code == 200  # kontrol: erişim jetonu çalışır
    assert client.get(ME, headers={"Authorization": f"Bearer {yenileme}"}).status_code == 401


def test_yenileme_jetonu_access_cerezine_konulsa_da_reddedilir(client):
    login_with_profile(client, "5559955002", "Jeton Iki")
    yenileme = _cerez(client, "refresh_token")
    client.cookies.clear()
    client.cookies.set("access_token", yenileme)
    assert client.get(ME).status_code == 401


def test_typesiz_eski_erisim_jetonu_reddedilir(client):
    login_with_profile(client, "5559955003", "Jeton Uc")
    client.cookies.clear()
    assert client.get(ME, headers={"Authorization": f"Bearer {_jeton('5559955003')}"}).status_code == 401


def test_logout_sonrasi_yenileme_jetonu_bearer_olarak_da_calismaz(client):
    login_with_profile(client, "5559955004", "Jeton Dort")
    yenileme = _cerez(client, "refresh_token")
    assert client.post("/api/logout").status_code == 200
    client.cookies.clear()
    assert client.get(ME, headers={"Authorization": f"Bearer {yenileme}"}).status_code == 401


def test_istemci_401de_sessiz_yenileyebilir_sunucu_tarafi(client):
    """frontend/modules/api-client.js: 401 -> POST /api/refresh -> aynı isteği yeniden dener.
    Sunucu yarısı: type'sız erişim çerezi 401 alır, geçerli yenileme çerezi yeni (type'lı) erişim çerezi verir."""
    login_with_profile(client, "5559955005", "Jeton Bes")
    yenileme = _cerez(client, "refresh_token")
    client.cookies.clear()
    client.cookies.set("access_token", _jeton("5559955005"))  # eski tip erişim çerezi
    client.cookies.set("refresh_token", yenileme, path="/api")
    assert client.get(ME).status_code == 401
    assert client.post("/api/refresh").status_code == 200
    assert client.get(ME).status_code == 200


def test_istemci_401_yenileme_mantigi_kaynakta_var():
    """Sunucu dışı yarı (davranış değil, kaynak denetimi): safeFetchJson/safeFetchStream 401'de refresh dener."""
    from pathlib import Path

    js = Path(__file__).resolve().parents[1].joinpath("frontend/modules/api-client.js").read_text(encoding="utf-8")
    assert js.count("res.status === 401") >= 2 and "refreshAccessToken()" in js and "'/api/refresh'" in js


def test_rate_limit_kovasi_yenileme_jetonunu_kimlik_saymaz():
    from starlette.requests import Request

    from src.rate_limit import authenticated_user_or_ip

    erisim, yenileme = create_tokens("5550000002")

    def istek(jeton):
        return Request({"type": "http", "method": "GET", "path": "/", "query_string": b"",
                        "headers": [(b"authorization", f"Bearer {jeton}".encode())], "client": ("1.2.3.4", 1)})

    assert authenticated_user_or_ip(istek(erisim)).startswith("user:")
    assert authenticated_user_or_ip(istek(yenileme)).startswith("ip:")


@pytest.mark.parametrize("yol", ["/api/refresh"])
def test_yenileme_ucu_erisim_jetonunu_yenileme_diye_kabul_etmez(client, yol):
    login_with_profile(client, "5559955006", "Jeton Alti")
    erisim = _cerez(client, "access_token")
    client.cookies.clear()
    client.cookies.set("refresh_token", erisim, path="/api")
    assert client.post(yol).status_code == 401
