from fastapi import APIRouter, Request, Response, BackgroundTasks, Depends, HTTPException
import sqlite3

from src.models import LoginRequest, RegisterRequest, KullaniciProfili, SifreDegistirRequest, SifreSifirlaRequest
from src.database import get_db, profil_getir_db, profil_kaydet_db, etkilesim_logla, sifre_hash_getir, sifre_hash_kaydet
from src.db.profiles import (
    sifirlama_dene_db,
    account_id_cozumle,
    login_kimligi_by_account_id,
    profil_olustur_db,
)
from src.auth import create_tokens, get_current_user, sifre_pv, verify_token, revoke_token_jti
import hashlib
import hmac
import os
from src.rate_limit import authenticated_user_or_ip, limiter

router = APIRouter()

from src.config import settings
from src.messages import CIKIS_TAMAMLANAMADI, GIRIS_HATALI, KAYIT_DAVET_GEREKLI, SIFIRLAMA_GECERSIZ
from src.db.dialect import VeritabaniMesgul

PASSWORD_HASH_SCHEME = "pbkdf2_sha256"
DEFAULT_PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_HASH_ITERATIONS = DEFAULT_PASSWORD_HASH_ITERATIONS
LEGACY_PASSWORD_HASH_ITERATIONS = 100_000

def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PASSWORD_HASH_ITERATIONS,
    ).hex()
    return f"{PASSWORD_HASH_SCHEME}${PASSWORD_HASH_ITERATIONS}${salt}${key}"

def verify_password(password: str, hashed: str) -> bool:
    if not hashed or "$" not in hashed:
        return False
    try:
        parts = hashed.split("$")
        if len(parts) == 4 and parts[0] == PASSWORD_HASH_SCHEME:
            iterations = int(parts[1])
            salt, key = parts[2], parts[3]
        elif len(parts) == 2:
            iterations = LEGACY_PASSWORD_HASH_ITERATIONS
            salt, key = parts
        else:
            return False
        if iterations < LEGACY_PASSWORD_HASH_ITERATIONS or iterations > 2_000_000:
            return False
    except (TypeError, ValueError):
        return False
    new_key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(key, new_key)


class SifreHatali(Exception):
    """Oturum geçerli, şifre yanlış. `api.py` 403 + `{"code": "sifre_hatali"}` gövdesine çevirir (Görev 72 K7a)."""


def sifreyi_dogrula(sifre: str, telefon: str, db) -> None:
    """Oturumlu uçlarda şifre onayı (Görev 72 K7a): yanlış şifre 403 + `code: sifre_hatali`. 401 yalnız oturum/jeton
    anlamındadır; istemci 401'de yenileyip tekrarlar, 403'te tekrarlamaz (hız sınırı hakkı yanmaz)."""
    if not verify_password(sifre, sifre_hash_getir(telefon, conn=db) or ""):
        raise SifreHatali()


def password_needs_rehash(hashed: str | None) -> bool:
    if not hashed:
        return True
    parts = hashed.split("$")
    if len(parts) != 4 or parts[0] != PASSWORD_HASH_SCHEME:
        return True
    try:
        return int(parts[1]) < PASSWORD_HASH_ITERATIONS
    except ValueError:
        return True




def _secure_cookie_enabled(request: Request) -> bool:
    if settings.CUREMENU_COOKIE_SECURE is not None:
        return bool(settings.CUREMENU_COOKIE_SECURE)
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    if forwarded_proto:
        return forwarded_proto.lower() == "https"
    return request.url.scheme == "https"

def _set_auth_cookies(request: Request, response: Response, access_token: str, refresh_token: str):
    is_secure = _secure_cookie_enabled(request)
    
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        max_age=15 * 60
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        path="/api",
        max_age=7 * 24 * 60 * 60
    )

@router.post("/api/register")
@limiter.limit("8/minute")
async def register(request: Request, response: Response, req: RegisterRequest, bg_tasks: BackgroundTasks, db: sqlite3.Connection = Depends(get_db)):
    """Yeni kullanıcı kaydı oluştur: telefon **veya** e-posta ile.

    Çakışma kontrolü iki kimlik için de `account_id_cozumle` üzerinden yapılır.
    Eski sürüm telefonu `profil_getir_db` ile arıyordu; telefon `None` olduğunda
    o sorgu hiçbir zaman eşleşmez (SQLite'ta `telefon = NULL` eşleşmez), yani
    e-posta-sadece kayıtta koruma sessizce devre dışı kalırdı.

    Kayıt akışında numaralandırma kaygısı yok -- kimliğin alındığını söylemek
    zaten kaydın çalışması için gerekli bilgi. (Giriş yolu bunun tersidir ve
    orada tek bir 401 döner.)
    """
    # Kapalı beta: davet denetimi çakışma (409) denetiminden ÖNCE; listede olmayan kimse hesabın var olup olmadığını öğrenemez.
    davetliler = settings.beta_davetli_epostalar
    if davetliler and (req.email or "").strip().lower() not in davetliler:
        raise HTTPException(status_code=403, detail=KAYIT_DAVET_GEREKLI)

    if req.telefon and account_id_cozumle(req.telefon, conn=db):
        raise HTTPException(status_code=409, detail="Bu telefon numarası zaten kayıtlı.")

    # E-posta benzersiz: `profiles.email` üzerindeki UNIQUE indeks aynı adresi
    # ikinci kez kabul etmez. Çakışmayı burada yakalamazsak kullanıcı ham bir
    # IntegrityError (500) görürdü.
    if req.email and account_id_cozumle(req.email, conn=db):
        raise HTTPException(status_code=409, detail="Bu e-posta adresi zaten kayıtlı.")

    profil = KullaniciProfili()
    # Kayıt saf INSERT'tir: upsert olsaydı 409 kontrolüyle yazma arasındaki
    # yarışta var olan bir profilin üzerine sessizce yazabilirdi.
    #
    # Yukarıdaki iki kontrol ile bu INSERT arasında dar bir TOCTOU penceresi var:
    # aynı kimlikle eşzamanlı iki kayıt isteğinde ikincisi UNIQUE indekse çarpar.
    # Doğru sonuç yine 409'dur -- kullanıcıya ham bir 500 göstermek, çakışmayı
    # bir sunucu hatası gibi sunmak olurdu. Veri bütünlüğünü koruyan indeksin
    # kendisidir; burası yalnızca onun cevabını tercüme ediyor.
    try:
        account_id = profil_olustur_db(
            req.kullanici_adi, profil, telefon=req.telefon, email=req.email, conn=db
        )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Bu kimlik zaten kayıtlı.")
    # Kimliğe yazılır, ham telefona değil: telefonsuz hesapta `WHERE telefon = ?`
    # sıfır satır günceller ve hesap şifresiz kalırdı.
    ilk_hash = hash_password(req.sifre)
    sifre_hash_kaydet(account_id, ilk_hash, conn=db)

    access_token, refresh_token = create_tokens(user_id=req.kimlik, sifre_hash=ilk_hash)
    _set_auth_cookies(request, response, access_token, refresh_token)

    bg_tasks.add_task(etkilesim_logla, req.kimlik, req.kullanici_adi, "Kayıt", "Register", "Başarılı", None)

    return {
        "success": True,
        "is_new_user": True,
        "kullanici_adi": req.kullanici_adi,
        "has_profile": False,
        "kimlik": req.kimlik,
    }

@router.post("/api/login")
@limiter.limit("10/minute")
async def login(request: Request, response: Response, req: LoginRequest, bg_tasks: BackgroundTasks, db: sqlite3.Connection = Depends(get_db)):
    """Giriş yap: telefon **veya** e-posta ile.

    Kimlik tek bir yerde çözülür (`account_id_cozumle`). JWT `sub`'ına yazılacak
    değer `login_kimligi_by_account_id`'den gelir: telefonu olan hesaplarda telefon
    (yani sahadaki tüm token'lar ve `src/rate_limit.py` kovaları birebir aynı
    kalır), telefonu olmayanlarda e-posta.

    Çözülemeyen bir kimlik, yanlış şifreyle **birebir aynı** 401'i alır -- e-postanın
    kayıtlı olup olmadığı dışarıdan anlaşılamaz (kullanıcı numaralandırma sızıntısı yok).
    """
    account_id = account_id_cozumle(req.kimlik, conn=db)
    # Adı `telefon` değil: telefonu olmayan bir hesapta bu değer e-postadır.
    # Yanlış ad, sonraki okuyucunun burada bir telefon garantisi olduğunu
    # sanmasına yol açardı.
    oturum_kimligi = login_kimligi_by_account_id(account_id, conn=db) if account_id else None

    profil = profil_getir_db(oturum_kimligi, conn=db) if oturum_kimligi else None
    stored_hash = sifre_hash_getir(oturum_kimligi, conn=db) if oturum_kimligi else None
    if stored_hash is None:
        hash_password(req.sifre)
        password_valid = False
    else:
        password_valid = verify_password(req.sifre, stored_hash)
    if profil is None or not password_valid:
        raise HTTPException(status_code=401, detail=GIRIS_HATALI)
    if password_needs_rehash(stored_hash):
        stored_hash = hash_password(req.sifre)
        sifre_hash_kaydet(oturum_kimligi, stored_hash, conn=db)

    access_token, refresh_token = create_tokens(user_id=oturum_kimligi, sifre_hash=stored_hash)
    _set_auth_cookies(request, response, access_token, refresh_token)

    # Kullanıcı adını interaction logs tablosundan veya başka yerden çekebiliriz,
    # Ancak profil.ana_kullanici varsa ondan alalım:
    kullanici_adi = profil.ana_kullanici.ad if profil.ana_kullanici else ""

    bg_tasks.add_task(etkilesim_logla, oturum_kimligi, kullanici_adi, "Giriş", "Login", "Başarılı", None)
    
    return {
        "success": True,
        "is_new_user": False,
        "kullanici_adi": kullanici_adi,
        "has_profile": profil.ana_kullanici is not None,
        "kimlik": oturum_kimligi,
    }

@router.post("/api/logout")
async def logout(request: Request, response: Response, db: sqlite3.Connection = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if token:
        try:
            payload = verify_token(token, expected_type="refresh", conn=db)
            revoke_token_jti(payload.get("jti"), payload.get("exp"), conn=db)
        except HTTPException:
            pass  # zaten geçersiz/iptal jeton: çıkış yine tamamlanır
        except VeritabaniMesgul:
            # İptal yazılamadı: çerez SİLİNMEZ (jeton canlı kalıp çıkış yapılmış görünmesin); istemci tekrar dener (Görev 55).
            raise HTTPException(status_code=503, detail=CIKIS_TAMAMLANAMADI, headers={"Retry-After": "2"})
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/api")
    # Remove refresh cookies issued by older CureMenu versions as well.
    response.delete_cookie("refresh_token", path="/api/refresh")
    return {"success": True}

@router.post("/api/refresh")
@limiter.limit("20/minute")
async def refresh_token(request: Request, response: Response, db: sqlite3.Connection = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status_code=401, detail="Refresh token eksik")
    
    payload = verify_token(token, expected_type="refresh", conn=db)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Geçersiz refresh token")
        
    # Şifre değişmişse (ya da jeton `pv`'siz eski sürümse) bu jeton artık geçerli değil: diğer oturumlar düşer.
    guncel_hash = sifre_hash_getir(user_id, conn=db)
    if not guncel_hash or not hmac.compare_digest(str(payload.get("pv") or ""), sifre_pv(guncel_hash)):
        raise HTTPException(status_code=401, detail="Geçersiz refresh token")
    if not revoke_token_jti(payload.get("jti"), payload.get("exp"), conn=db):
        raise HTTPException(status_code=401, detail="Geçersiz refresh token")
    access_token, new_refresh_token = create_tokens(user_id=user_id, sifre_hash=guncel_hash)
    _set_auth_cookies(request, response, access_token, new_refresh_token)
    return {"success": True}


@router.post("/api/sifre-sifirla")
@limiter.limit("10/hour", key_func=authenticated_user_or_ip)
async def reset_password(request: Request, response: Response, req: SifreSifirlaRequest, db: sqlite3.Connection = Depends(get_db)):
    """Admin destekli sıfırlama (Görev 28-3): `scripts/admin_sifre_sifirla.py` kodunu üretir, kullanıcı burada yeni şifre belirler.

    Bilinmeyen e-posta, yanlış kod, süresi dolmuş/kullanılmış kod, kod başına deneme sınırı ve HESAP başına saatlik sınır
    (IP'den bağımsız: X-Forwarded-For taklidiyle aşılamaz) hep AYNI 400'ü verir; hesabın var olup olmadığı sızmaz.
    Başarıda şifre özeti değişir -> `pv` uyuşmazlığıyla tüm oturumların yenileme jetonu iptal olur. Kod/e-posta/şifre loglanmaz.
    """
    yeni_hash = hash_password(req.yeni_sifre)  # her istekte (hesap var/yok, kod doğru/yanlış): zamanlama farkı oluşmaz
    account_id = account_id_cozumle(req.eposta, conn=db)
    if account_id is None:
        sifirlama_dene_db("-", req.kod, conn=db)
        raise HTTPException(status_code=400, detail=SIFIRLAMA_GECERSIZ)
    if not sifirlama_dene_db(account_id, req.kod, yeni_sifre_hash=yeni_hash, conn=db):  # kod tüketimi + şifre yazımı tek işlem
        raise HTTPException(status_code=400, detail=SIFIRLAMA_GECERSIZ)
    return {"success": True}


@router.post("/api/account/password")
@limiter.limit("5/hour", key_func=authenticated_user_or_ip)
async def change_password(
    request: Request, response: Response, req: SifreDegistirRequest,
    telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db),
):
    """Oturumlu şifre değiştirme (Görev 28-3). Eski şifre doğrulanır; başarıda bu cihazın oturumu yenilenir,
    diğer tüm oturumların yenileme jetonları `pv` uyuşmazlığıyla iptal olur. Şifreler loglanmaz."""
    sifreyi_dogrula(req.eski_sifre, telefon, db)
    yeni_hash = hash_password(req.yeni_sifre)
    sifre_hash_kaydet(telefon, yeni_hash, conn=db)
    eski_refresh = request.cookies.get("refresh_token")
    if eski_refresh:
        try:
            eski = verify_token(eski_refresh, expected_type="refresh", conn=db)
            revoke_token_jti(eski.get("jti"), eski.get("exp"), conn=db)
        except (HTTPException, VeritabaniMesgul):
            pass  # şifre yazıldı; eski jeton `pv` uyuşmazlığıyla zaten geçersiz (kilit alınamasa da oturum açık kalmaz)
    access_token, refresh_token = create_tokens(user_id=telefon, sifre_hash=yeni_hash)
    _set_auth_cookies(request, response, access_token, refresh_token)
    return {"success": True}
