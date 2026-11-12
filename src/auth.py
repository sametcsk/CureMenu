from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
import hashlib
import hmac
import sqlite3
import jwt
from fastapi import Request, HTTPException, status
import uuid

from src.config import settings
from src.logger import get_logger, log_failure
from src.database import refresh_token_jti_consume_db, refresh_token_jti_is_revoked_db
from src.db.profiles import account_id_cozumle

logger = get_logger(__name__)
def generate_jti() -> str:
    """Benzersiz token id'si üretir (Token Blacklist/Rotation için)"""
    return str(uuid.uuid4())


def revoke_token_jti(
    jti: str | None,
    expires_at: int | float | None,
    conn: sqlite3.Connection | None = None,
) -> bool:
    return refresh_token_jti_consume_db(jti, expires_at, conn=conn)


def is_token_revoked(jti: str | None, conn: sqlite3.Connection | None = None) -> bool:
    return refresh_token_jti_is_revoked_db(jti, conn=conn)

def sifre_pv(sifre_hash: str | None) -> str:
    """Yenileme jetonunun "şifre sürümü": kayıtlı şifre özetinin HMAC'i (özetin kendisi jetona girmez).

    Şifre değişince özet değişir, eski jetonların `pv`'si eşleşmez; böylece diğer oturumların yenileme jetonları
    şema/tablo eklemeden iptal olur. Erişim jetonu 15 dk ömürlüdür ve bu denetimden geçmez."""
    return hmac.new(settings.jwt_secret_key.encode("utf-8"), (sifre_hash or "").encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def create_tokens(user_id: str, role: str = "user", sifre_hash: str | None = None) -> Tuple[str, str]:
    """
    Access ve Refresh tokenlarını oluşturur.
    Access Token: Kısa ömürlü (Örn: 15 dk)
    Refresh Token: Uzun ömürlü (Örn: 7 gün)
    """
    now = datetime.now(timezone.utc)
    
    # Access Token Payload
    access_payload = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        "jti": generate_jti(),
        "iss": "curemenu",
        "aud": "curemenu_api"
    }
    access_token = jwt.encode(access_payload, settings.jwt_secret_key, algorithm=settings.ALGORITHM)
    
    # Refresh Token Payload
    refresh_payload = {
        "sub": user_id,
        "type": "refresh",
        **({"pv": sifre_pv(sifre_hash)} if sifre_hash is not None else {}),
        "iat": now,
        "exp": now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        "jti": generate_jti(),
        "iss": "curemenu",
        "aud": "curemenu_api"
    }
    refresh_token = jwt.encode(refresh_payload, settings.jwt_secret_key, algorithm=settings.ALGORITHM)
    
    return access_token, refresh_token

def verify_token(
    token: str,
    expected_type: Optional[str] = None,
    conn: sqlite3.Connection | None = None,
) -> dict:
    """
    Verilen JWT token'ı doğrular ve payload'ı döner.
    """
    try:
        payload = jwt.decode(
            token, 
            settings.jwt_secret_key,
            algorithms=[settings.ALGORITHM],
            audience="curemenu_api",
            issuer="curemenu"
        )
        if expected_type and payload.get("type") != expected_type:
            raise jwt.InvalidTokenError("Geçersiz token tipi")
        if expected_type == "refresh" and is_token_revoked(payload.get("jti"), conn=conn):
            raise jwt.InvalidTokenError("Token revoked")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token süresi doldu",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as e:
        log_failure(logger, "token_validation", e, component="auth")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz kimlik bilgisi",
            headers={"WWW-Authenticate": "Bearer"},
        )

def get_current_user(request: Request) -> str:
    """
    FastAPI Dependency (Bağımlılık).
    Cookie içindeki 'access_token' değerini okur ve doğrular.
    Başarılı olursa `sub` iddiasındaki **giriş kimliğini** döner: telefonu olan
    hesaplarda telefon, telefonsuz (e-posta ile kayıtlı) hesaplarda e-posta.
    Bu değer bir telefon numarası olarak varsayılamaz; `account_id_cozumle`'den
    geçirilir.
    """
    token = request.cookies.get("access_token")
    if not token:
        # Belki header olarak gelmiştir (Gelecekte mobil uygulama için)
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kimlik doğrulama gereklidir (Giriş yapın)",
        )
        
    # Yalnız erişim jetonu: `type`'sız (eski) ve yenileme jetonları reddedilir (Görev 55, D-014; geçiş köprüsü yok).
    payload = verify_token(token, expected_type="access")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Geçersiz kullanıcı kimliği")

    return user_id


def get_current_account_id(request: Request) -> str:
    """FastAPI Dependency: doğrulanmış kullanıcının değişmez `account_id`'si.

    JWT'nin `sub` iddiası telefonu olan hesaplarda **telefon olarak kalır** —
    sahadaki tüm token'lar geçerli kalsın ve `src/rate_limit.py` kovaları kaymasın
    diye. Telefonsuz hesaplarda `sub` e-posta taşır; çözümleme üç kolona birden
    baktığı için bu yolun geri kalanı değişmez. Kimlikten `account_id`'ye çeviri
    tek bir yerde, burada yapılır; Faz 2 tablolarına (hedef, abonelik, kota)
    dokunan hiçbir uç noktanın iki anahtar uzayını birden bilmesi gerekmez.

    Profili silinmiş ama token'ı hâlâ elinde olan bir istek burada 401 alır: çözülemeyen
    bir kimlik asla uydurulmaz.
    """
    kimlik = get_current_user(request)
    account_id = account_id_cozumle(kimlik)
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz kullanıcı kimliği",
        )
    return account_id
