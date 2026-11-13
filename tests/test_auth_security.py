import sqlite3
import hashlib

import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.database import refresh_token_jti_is_revoked_db
from src.database import sifre_hash_getir, sifre_hash_kaydet
from src.routers.auth import (
    DEFAULT_PASSWORD_HASH_ITERATIONS,
    PASSWORD_HASH_ITERATIONS,
    hash_password,
    verify_password,
)


def test_runtime_password_hash_default_is_hardened():
    assert DEFAULT_PASSWORD_HASH_ITERATIONS == 600_000


def _register(client, telefon="5557000001", password="123456"):
    return client.post(
        "/api/register",
        json={"telefon": telefon, "kullanici_adi": "Guvenlik Test", "sifre": password},
    )


def test_login_enumeration_same_status_and_response(client):
    _register(client)

    unknown = client.post("/api/login", json={"telefon": "5557000099", "sifre": "wrong-password"})
    wrong_password = client.post("/api/login", json={"telefon": "5557000001", "sifre": "wrong-password"})

    assert unknown.status_code == wrong_password.status_code == 401
    # Görev 62: giriş e-posta ya da telefonla; metin ikisini de söyler, iki durumda aynı (numaralandırma sızıntısı yok).
    assert unknown.json() == wrong_password.json() == {"detail": "E-posta/telefon veya şifre hatalı."}


def test_telefonsuz_hesap_eposta_ile_giris_yapabilir(client, test_db_path):
    """Telefonu olmayan hesap e-postasıyla girer ve token'ın `sub`'ı o e-postadır.

    0007 `profiles.telefon`'u NULL edilebilir yaptı; Faz A ise e-postayı telefonla
    eşdeğer bir kimlik haline getirdi. Bu testin sınadığı şey giriş kolaylığı değil,
    `login_kimligi_by_account_id`'nin **telefon yoksa e-postaya** düşmesi: aksi halde
    bu hesap için `sub` `None` olur ve fark edilmeden `sub: null` taşıyan bir token
    üretilirdi.
    """
    _register(client, telefon="5557000050")
    client.post("/api/logout")

    with sqlite3.connect(test_db_path) as connection:
        connection.execute(
            "UPDATE profiles SET telefon = NULL, email = ? WHERE telefon = ?",
            ("telefonsuz@ornek.com", "5557000050"),
        )

    from src.db.profiles import account_id_cozumle, login_kimligi_by_account_id

    account_id = account_id_cozumle("telefonsuz@ornek.com")
    assert account_id, "e-posta bir hesaba çözülemedi"
    # JWT `sub`'ına yazılacak değer: telefon yok, e-posta var.
    assert login_kimligi_by_account_id(account_id) == "telefonsuz@ornek.com"

    response = client.post(
        "/api/login", json={"email": "telefonsuz@ornek.com", "sifre": "123456"}
    )

    assert response.status_code == 200
    assert "access_token" in response.headers.get("set-cookie", "")


def test_kimliksiz_hesaba_giris_yolu_yok_ve_sub_null_token_uretilmez(client, test_db_path):
    """Ne telefonu ne e-postası olan bir satıra hiçbir girdiyle girilemez.

    `profil_olustur_db` böyle bir hesabı açtırmaz, ama 0007 öncesinden kalan veya
    elle bozulmuş bir satır bu duruma düşebilir. Kritik nokta `sub`: kimlik
    çözülemediğinde token üretimine **hiç girilmemeli**; `sub: null` taşıyan bir
    oturum hiçbir hesaba geri çözülemez ve yetkilendirmeyi sessizce boşa düşürür.
    """
    _register(client, telefon="5557000051")
    client.post("/api/logout")

    from src.db.profiles import account_id_cozumle, login_kimligi_by_account_id

    account_id = account_id_cozumle("5557000051")
    assert account_id

    with sqlite3.connect(test_db_path) as connection:
        connection.execute(
            "UPDATE profiles SET telefon = NULL, email = NULL WHERE account_id = ?",
            (account_id,),
        )

    assert login_kimligi_by_account_id(account_id) is None

    for govde in (
        {"telefon": "5557000051", "sifre": "123456"},
        {"email": "telefonsuz@ornek.com", "sifre": "123456"},
    ):
        response = client.post("/api/login", json=govde)
        assert response.status_code == 401
        assert "access_token" not in response.headers.get("set-cookie", "")


def test_successful_login_cookie_security_contract(client):
    _register(client, telefon="5557000002")

    response = client.post("/api/login", json={"telefon": "5557000002", "sifre": "123456"})

    assert response.status_code == 200
    cookie_header = response.headers.get("set-cookie", "")
    assert "HttpOnly" in cookie_header
    assert "SameSite=lax" in cookie_header
    assert "Secure" in cookie_header


def test_password_hash_is_versioned_and_wrong_password_is_rejected():
    password_hash = hash_password("123456")

    assert password_hash.startswith(f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}$")
    assert verify_password("123456", password_hash) is True
    assert verify_password("wrong-password", password_hash) is False


def test_legacy_password_hash_is_upgraded_after_successful_login(client):
    telefon = "5557000005"
    _register(client, telefon=telefon)
    salt = "legacy-test-salt"
    legacy_key = hashlib.pbkdf2_hmac(
        "sha256", b"123456", salt.encode("utf-8"), 100_000
    ).hex()
    sifre_hash_kaydet(telefon, f"{salt}${legacy_key}")

    response = client.post("/api/login", json={"telefon": telefon, "sifre": "123456"})

    assert response.status_code == 200
    upgraded_hash = sifre_hash_getir(telefon)
    assert upgraded_hash.startswith(f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}$")
    assert verify_password("123456", upgraded_hash) is True


def test_login_rate_limit_returns_429(client):
    payload = {"telefon": "5557000098", "sifre": "wrong-password"}

    responses = [client.post("/api/login", json=payload) for _ in range(11)]

    assert all(response.status_code == 401 for response in responses[:10])
    assert responses[10].status_code == 429


def test_logout_revokes_refresh_token(client):
    _register(client, telefon="5557000003")
    login = client.post("/api/login", json={"telefon": "5557000003", "sifre": "123456"})
    refresh_token = login.cookies.get("refresh_token")
    assert refresh_token

    logout = client.post("/api/logout")
    assert logout.status_code == 200

    # Çıkış yapılmış oturumun çerezi ayrı bir kavanozdan tekrar oynatılıyor.
    from api import app
    from src.rate_limit import limiter

    limiter.reset()
    with TestClient(app, base_url="https://testserver") as replay_client:  # yalitim-istisnasi: ayrı çerez kavanozu
        replay_client.cookies.set("refresh_token", refresh_token, domain="testserver.local", path="/api/refresh")
        assert replay_client.post("/api/refresh").status_code == 401


def test_refresh_revocation_persists_in_database(client, test_db_path):
    _register(client, telefon="5557000004")
    login = client.post("/api/login", json={"telefon": "5557000004", "sifre": "123456"})
    old_refresh = login.cookies.get("refresh_token")
    assert old_refresh

    assert client.post("/api/refresh").status_code == 200

    import jwt

    payload = jwt.decode(
        old_refresh,
        settings.jwt_secret_key,
        algorithms=[settings.ALGORITHM],
        audience="curemenu_api",
        issuer="curemenu",
    )
    with sqlite3.connect(test_db_path) as connection:
        assert refresh_token_jti_is_revoked_db(payload["jti"], conn=connection) is True


def test_production_requires_secure_cookie(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "configured-for-test")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "configured-for-test")
    monkeypatch.setattr(settings, "CORS_ORIGINS", "https://example.test")
    monkeypatch.setattr(settings, "CUREMENU_COOKIE_SECURE", False)

    with pytest.raises(ValueError, match="CUREMENU_COOKIE_SECURE"):
        settings.validate_startup_security()


def test_development_allows_automatic_cookie_mode(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "configured-for-test")
    monkeypatch.setattr(settings, "CUREMENU_COOKIE_SECURE", None)

    settings.validate_startup_security()
