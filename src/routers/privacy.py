import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from src.auth import get_current_account_id, get_current_user
from src.database import (
    account_export_db,
    account_memory_metadata_db,
    delete_account_relational_db,
    get_db,
    profil_getir_db,
    sifre_hash_getir,
)
from src.db.analytics import analytics_delete_account_db
from src.db.baglanti import kimlik_cozumle
from src.db.telemetry import llm_usage_hesap_sil_db
from src.db.privacy import account_media_export_db
from src.db.silme_defteri import silme_defteri_yaz
from src.llm_telemetry import anonymize_account
from src.db.dietitians import (
    danisan_onami_geri_al_by_consent_id,
    danisan_onami_ver,
    danisan_rizalari,
)
from src.analytics import pseudonymous_account_id
from src.logger import get_logger, log_failure
from src.memory import build_memory_namespace, delete_account_memory, export_account_memory
from src.models import AccountDeletionRequest, IletisimGuncelleRequest
from src.profile_context import resolve_profile_snapshot_from_profile
from src.rate_limit import authenticated_user_or_ip, limiter
from src.auth import create_tokens
from src.db.profiles import EpostaCakismasi, iletisim_guncelle_db, login_kimligi_by_account_id
from src.routers.auth import _set_auth_cookies, sifreyi_dogrula


router = APIRouter()
logger = get_logger(__name__)


def _historical_memory_namespaces(account_id: str, metadata_rows: list[dict]) -> set[str]:
    namespaces: set[str] = set()
    for metadata in metadata_rows:
        target_scope = str(metadata.get("target_scope") or "").strip()
        target_id = str(metadata.get("target_id") or "").strip()
        fingerprint = str(metadata.get("profile_fingerprint") or "").strip()
        if target_scope and target_id and fingerprint:
            subject = f"{target_scope}:{target_id}:profile:{fingerprint}"
            namespaces.add(build_memory_namespace(account_id, subject))
    return namespaces


def _current_memory_namespaces(account_id: str, profile) -> set[str]:
    if profile is None:
        return set()
    requested_targets = {"kendim", "tum_aile"}
    requested_targets.update(member.id for member in profile.aile_uyeleri)
    namespaces: set[str] = set()
    for target in requested_targets:
        try:
            snapshot = resolve_profile_snapshot_from_profile(account_id, profile, target)
        except HTTPException:
            continue
        namespaces.add(snapshot.memory_namespace)
    return namespaces


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/api")
    response.delete_cookie("refresh_token", path="/api/refresh")


@router.get("/api/account/export")
@limiter.limit("3/hour", key_func=authenticated_user_or_ip)
async def export_account_data(
    request: Request,
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    export = account_export_db(telefon, conn=db)
    if export is None:
        raise HTTPException(status_code=404, detail="Hesap bulunamadı.")
    # Vektör hafızası (tercih notları, tahlil özetleri) silmedeki aynı ad alanlarıyla bulunur.
    # Eksik bir dışa aktarma sessizce verilmez: hafıza okunamazsa 503.
    profile = profil_getir_db(telefon, conn=db)
    namespaces = _current_memory_namespaces(telefon, profile)
    namespaces.update(
        _historical_memory_namespaces(telefon, account_memory_metadata_db(telefon, conn=db))
    )
    try:
        export["user_memory"] = export_account_memory(telefon, namespaces)
    except Exception as exc:
        log_failure(logger, "account_memory_export", exc, component="privacy")
        raise HTTPException(status_code=503, detail="Hafıza kayıtları okunamadığı için dışa aktarma tamamlanamadı.") from exc
    return export


@router.put("/api/account/contact")
@limiter.limit("5/hour", key_func=authenticated_user_or_ip)
async def update_account_contact(
    request: Request,
    response: Response,
    req: IletisimGuncelleRequest,
    telefon: str = Depends(get_current_user),
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """E-posta ve/veya hesap adını günceller (şifre doğrulamalı). Şifre değiştirme burada YOK."""
    sifreyi_dogrula(req.sifre, telefon, db)  # Görev 72 K7a: yanlış şifre 403 sifre_hatali (401 yalnız oturum)
    # Eski `sub` anahtarlı hafıza alanları, e-posta değişmeden ÖNCE çözülür (değişince profil eski kimlikle bulunamaz).
    eski_alanlar: set[str] = set()
    alan_cozulemedi = False
    if req.email:
        try:
            eski_alanlar = _current_memory_namespaces(telefon, profil_getir_db(telefon, conn=db))
            eski_alanlar |= _historical_memory_namespaces(telefon, account_memory_metadata_db(telefon, conn=db))
        except Exception as exc:  # hesap anahtarı (account_key) silmesi yine de çalışır
            log_failure(logger, "contact_memory_namespaces", exc, component="privacy")
            eski_alanlar = set()
            alan_cozulemedi = True
    try:
        sonuc = iletisim_guncelle_db(account_id, email=req.email, kullanici_adi=req.kullanici_adi, conn=db)
    except EpostaCakismasi:
        raise HTTPException(status_code=409, detail="Bu e-posta adresi zaten kayıtlı.")
    eski_kimlik = sonuc.pop("eski_kimlik", None)
    if eski_kimlik:
        # Sayaçlar iletişim güncellemesiyle AYNI işlemde silindi; Chroma ayrı mağaza, işlem sonrası. Geri alma yok:
        # başarısızsa uyarı döner, yetim süpürme (30 gün) yakalar.
        try:
            delete_account_memory(eski_kimlik, eski_alanlar)
        except Exception as exc:
            log_failure(logger, "contact_old_memory_delete", exc, component="privacy")
            alan_cozulemedi = True
        if alan_cozulemedi:  # silme başarısız ya da ad alanları çözülemediği için eksik kalmış olabilir
            sonuc["temizlenemeyen"] = ["hafiza"]
    if sonuc["email_degisti"]:
        # Telefonsuz hesapta JWT `sub` e-postadır: yenisiyle oturumu yeniden kur, eski kimlik düşer.
        yeni_kimlik = login_kimligi_by_account_id(account_id, conn=db)
        if yeni_kimlik and yeni_kimlik != telefon:
            access_token, refresh_token = create_tokens(user_id=yeni_kimlik, sifre_hash=sifre_hash_getir(yeni_kimlik, conn=db))
            _set_auth_cookies(request, response, access_token, refresh_token)
    return {"success": True, **sonuc}


@router.get("/api/account/export/media/{media_id}")
@limiter.limit("30/hour", key_func=authenticated_user_or_ip)
async def export_account_media(
    request: Request,
    media_id: int,
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    """Dışa aktarmadaki `media_assets` üst verisinin işaret ettiği dosyanın kendisi."""
    sonuc = account_media_export_db(telefon, media_id, conn=db)
    if sonuc is None:
        raise HTTPException(status_code=404, detail="Dosya bulunamadı.")
    veri, content_type = sonuc
    return Response(
        content=veri,
        media_type=content_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="medya_{media_id}"'},
    )


@router.delete("/api/account")
@limiter.limit("3/hour", key_func=authenticated_user_or_ip)
async def delete_account(
    request: Request,
    response: Response,
    req: AccountDeletionRequest,
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    sifreyi_dogrula(req.sifre, telefon, db)

    silinen_hesap_id = kimlik_cozumle(db, telefon)  # Görev 80: silme defteri için, profil satırı gitmeden ÖNCE çözülür
    profile = profil_getir_db(telefon, conn=db)
    # Görev 81: iz iki kimlik uzayında yazılmış olabilir (değişmez account_id ve giriş kimliği). İkisi de silinir;
    # giriş kimliği SONA kalır (route'un eski davranışı ve sözleşme testleri son çağrıyı giriş kimliği sayar).
    silme_kimlikleri = list(dict.fromkeys(k for k in (silinen_hesap_id, telefon) if k))

    try:
        deleted_memory_records = 0
        for kimlik in silme_kimlikleri:
            namespaces = _current_memory_namespaces(kimlik, profile)
            namespaces.update(
                _historical_memory_namespaces(kimlik, account_memory_metadata_db(kimlik, conn=db))
            )
            deleted_memory_records += delete_account_memory(kimlik, namespaces)
    except Exception as exc:
        log_failure(logger, "account_memory_delete", exc, component="privacy")
        raise HTTPException(
            status_code=503,
            detail="Kullanıcı hafızası temizlenemediği için hesap silme işlemi başlatılmadı.",
        ) from exc

    # Analitik açık/kapalı fark etmez: silme hakkı bayrağa bağlı değildir.
    # Anahtar hiç yoksa takma kimlik üretilemez; o zaman bu hesaba bağlanmış olay da yazılamamıştır.
    try:
        anonymous_id = pseudonymous_account_id(telefon)
    except ValueError:
        anonymous_id = None
    # Görev 81: ikinci kimlik uzayının takma kimlikli satırları ilişkisel silmeden ÖNCE gider: hata olursa hesap yerinde kalır
    # (tekrar denenebilir, işlem idempotent); ilişkisel silme sonrası hata verirse hesap zaten gitmiş olurdu.
    ek_llm = ek_analitik = 0
    try:
        for kimlik in silme_kimlikleri:
            if kimlik == telefon:
                continue  # giriş kimliğinin takma kimlikleri aşağıdaki tek işlemde silinir
            ek_llm += llm_usage_hesap_sil_db(anonymize_account(kimlik), conn=db)
            try:
                ek_analitik += analytics_delete_account_db(pseudonymous_account_id(kimlik), conn=db)
            except ValueError:
                pass  # analitik anahtarı yok: bu kimliğe bağlı olay da yazılamamıştır
    except Exception as exc:
        log_failure(logger, "account_pseudonymous_delete", exc, component="privacy")
        raise HTTPException(
            status_code=503,
            detail="Kullanım kayıtları temizlenemediği için hesap silme işlemi başlatılmadı.",
        ) from exc
    # Görev 56 (D-016): ilişkisel + analitik + LLM-kullanım silmesi TEK işlem; yarım silinmiş hesap oluşmaz.
    deleted_relational = delete_account_relational_db(
        telefon, conn=db, analytics_anon_id=anonymous_id, llm_anon_id=anonymize_account(telefon),
    )
    deleted_relational["llm_usage"] += ek_llm
    deleted_relational["analytics_events"] += ek_analitik
    try:  # Görev 80: sıfır-PHI silme defteri (özet + sabit neden + tablo/sayı); defter hatası silmeyi geri almaz
        silme_defteri_yaz(db, silinen_hesap_id or telefon, "kullanici_istegi", "api", deleted_relational)
    except Exception as exc:  # noqa: BLE001
        log_failure(logger, "silme_defteri_yaz", exc, component="privacy")
    _clear_auth_cookies(response)
    return {
        "success": True,
        "deleted": {
            "user_memory_records": deleted_memory_records,
            **deleted_relational,
        },
    }


# ── KVKK Danışan Rıza Yönetimi (Faz C) ───────────────────────────────────


@router.get("/api/me/consents")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
async def list_client_consents(
    request: Request,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Danışanın bekleyen ve onaylanmış KVKK rıza kayıtlarını listeler."""
    consents = danisan_rizalari(account_id, conn=db)
    return {
        "success": True,
        "consents": consents,
    }


@router.post("/api/me/consents/{consent_id}/accept")
@limiter.limit("20/hour", key_func=authenticated_user_or_ip)
async def accept_client_consent(
    request: Request,
    consent_id: str,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Danışan, bekleyen bir KVKK rıza davetini onaylar (pending -> granted)."""
    ok = danisan_onami_ver(consent_id, account_id, conn=db)
    if not ok:
        raise HTTPException(status_code=404, detail="Rıza daveti bulunamadı veya süresi geçmiş.")
    return {
        "success": True,
        "consent_id": consent_id,
        "riza_durumu": "granted",
        "mesaj": "Rıza onaylandı.",
    }


@router.post("/api/me/consents/{consent_id}/revoke")
@limiter.limit("20/hour", key_func=authenticated_user_or_ip)
async def revoke_client_consent(
    request: Request,
    consent_id: str,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Danışan, daha önce verdiği bir rızayı anında geri alır (granted -> revoked)."""
    ok = danisan_onami_geri_al_by_consent_id(consent_id, account_id, conn=db)
    if not ok:
        raise HTTPException(status_code=404, detail="Aktif rıza bulunamadı.")
    return {
        "success": True,
        "consent_id": consent_id,
        "riza_durumu": "revoked",
        "mesaj": "Rıza geri alındı.",
    }

