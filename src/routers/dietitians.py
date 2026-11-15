"""B2B diyetisyen uçları — Faz B (diploma) ve Faz C (B2B rıza ve danışan yönetimi).

Bu router bir belgeyi kayda geçirir ve diyetisyeni **incelemeye** koyar. Yetkiyi
vermez ve veremez: durum değeri hiçbir zaman istek gövdesinden okunmaz, her
zaman `src/db/dietitians.py`'deki sabitten gelir. Yetki veren değeri yazabilen
tek yol `scripts/dietitian_verify.py`'dir ve onu bir insan terminalde çalıştırır.
`tests/test_dietitian_diploma.py` bu iddiayı hem davranışsal hem de yapısal
olarak (bu dosyanın kaynağını okuyarak) ölçer.

Rol her istekte veritabanından okunur, JWT'nin `role` iddiasından değil:
`create_tokens`'ın refresh yükünde `role` alanı yoktur ve askıya alınan bir
hesap token'ının ömrü boyunca yetkili kalırdı.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta
import hashlib
import json
import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from src import messages
from src.auth import get_current_account_id
from src.db.core import get_db, kimlik_cozumle
from src.db.dietitians import (
    DURUM_BASVURU,
    DURUM_INCELEMEDE,
    danisan_daveti_olustur,
    danisan_onami_dogrula,
    diyetisyen_by_account_id,
    diyetisyen_danisan_sil,
    diyetisyen_danisanlari,
    diyetisyen_dogrulama_guncelle,
    diyetisyen_kaydet,
    yetkili_durum_mu,
)
from src.db.artifacts import artifact_getir
from src.db.goals import hedef_getir_db, hedef_onayla_db
from src.db.meal_status import ogun_durumlari_getir_db, plan_ogun_yuvalari, plan_ref, uyum_ozeti
from src.budget.durum import dongu_durumlari
from src import saat
from src.db.media import media_kaydet
from src.db.profiles import profil_getir_by_account_db
from src.logger import get_logger, log_failure
from src.rate_limit import authenticated_user_or_ip, limiter
from src.scanner import ImageValidationError, _validate_base64_image

router = APIRouter()
logger = get_logger(__name__)

# Ürünün kendi sınırı, `scanner`'ın 5 MB'ından bilinçli olarak dardır: diploma
# bir belge fotoğrafıdır ve BLOB'lar veritabanında durur (plan §2: ~200 MB tavan).
MAX_DIPLOMA_BYTES = 2_000_000
DIPLOMA_MEDIA_TYPE = "diploma"
# Base64 gövde tavanı `scanner`'ın kendi tavanıyla hizalı; asıl reddi ürün sınırı
# verir, bu alan yalnızca sunucuyu devasa gövdeleri çözmekten korur.
MAX_DIPLOMA_BASE64_LEN = 8_000_100


class DietitianRegisterRequest(BaseModel):
    """B2B diyetisyen kayıt başvurusu."""

    ad_soyad: str = Field(..., min_length=2, max_length=100)


class DiplomaUploadRequest(BaseModel):
    """Yalnızca belge. Durum alanı **yoktur** ve bilerek yoktur.

    Gövdeye `dogrulama_durumu` benzeri bir alan eklemek, yetkiyi HTTP'den
    yazılabilir hale getirmenin en kolay yoludur; model onu tanımadığı için
    böyle bir alan sessizce yok sayılır.
    """

    diploma_base64: str = Field(..., max_length=MAX_DIPLOMA_BASE64_LEN)


class ClientInviteRequest(BaseModel):
    """Danışan KVKK rıza daveti isteği."""

    kimlik: str = Field(..., min_length=3, max_length=100)
    target_key: str = Field("self", max_length=50)
    alanlar: list[str] = Field(...)
    riza_metni_versiyonu: str = Field("kvkk_v1", max_length=20)
    sure_gun: int = Field(90, ge=1, le=365)


class HedefOnayRequest(BaseModel):
    """Diyetisyenin ekranda gördüğü sayı; yalnız bu sayı onaylanabilir."""

    beklenen_hedef_kcal: float = Field(..., gt=0, le=10000)


# ── Rıza kapsamı izin listesi ─────────────────────────────────────────────
# Diyetisyen uçlarının danışan verisi içeren her yanıtı bu iki sabit ve
# `_kapsama_gore` ile üretilir. Yanıt, kaynak kayıttan alan silinerek değil, izin
# listesinden **kurularak** oluşur: yeni bir kolon eklenirse varsayılan olarak
# dönmez. `telefon` hiçbir kapsam teriminin karşılığı değildir; bu yüzden hiçbir
# diyetisyen yanıtında yer almaz.
LISTE_SABIT_ALANLAR = (
    "consent_id", "account_id", "target_key", "riza_verildi_at", "riza_bitis_at",
)
# yanıt alanı -> o alanı açan rıza kapsamı terimi
LISTE_KAPSAMLI_ALANLAR = {"kullanici_adi": "ad"}
# Sayısal hedef ve öğün uyumu uçları: danışan "hedef" kapsamını vermediyse kapalı.
HEDEF_KAPSAMI = "hedef"


def _kapsam_terimleri(riza_kapsami_json: str | None) -> set[str]:
    try:
        return {str(a) for a in json.loads(riza_kapsami_json or "{}").get("alanlar", [])}
    except (TypeError, ValueError, AttributeError):
        return set()


def _kapsama_gore(kayit: dict, kapsam: set[str]) -> dict:
    """Kaynak kayıttan yalnız sabit + kapsamı verilmiş alanlardan yanıt kurar."""
    yanit = {a: kayit.get(a) for a in LISTE_SABIT_ALANLAR}
    for alan, terim in LISTE_KAPSAMLI_ALANLAR.items():
        if terim in kapsam:
            yanit[alan] = kayit.get(alan)
    yanit["kapsam"] = sorted(kapsam)
    return yanit


def _diploma_hedefi(dietitian_id: str) -> str:
    """Diplomayı hesabın diğer medyasından ayıran hedef anahtarı.

    `media_assets` UNIQUE anahtarı `(account_id, target_key, media_type)`. Diploma
    `self` hedefini kullansaydı, aynı hesabın bir menü fotoğrafı diplomayı
    sessizce ezebilirdi. `scripts/dietitian_verify.py` aynı anahtarı üretir;
    ikisi ayrışırsa belge inceleyenin gözünden kaybolur.
    """
    return f"dietitian:{dietitian_id}"


@router.post("/api/dietitians/register")
@limiter.limit("5/hour", key_func=authenticated_user_or_ip)
async def diyetisyen_kayit(
    request: Request,
    req: DietitianRegisterRequest,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Diyetisyen hesabı başvurusu oluşturur."""
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if diyetisyen:
        raise HTTPException(
            status_code=409, detail="Bu hesap zaten diyetisyen olarak kayıtlı."
        )

    dietitian_id = f"dyt_{uuid.uuid4().hex[:12]}"
    diyetisyen_kaydet(
        dietitian_id=dietitian_id,
        telefon=account_id,
        ad_soyad=req.ad_soyad,
        dogrulama_durumu=DURUM_BASVURU,
        account_id=account_id,
        conn=db,
    )
    return {
        "success": True,
        "dietitian_id": dietitian_id,
        "ad_soyad": req.ad_soyad,
        "dogrulama_durumu": DURUM_BASVURU,
        "mesaj": "Diyetisyen başvurunuz alındı. Lütfen diplomanızı yükleyin.",
    }


@router.get("/api/dietitians/me")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
async def diyetisyen_ben(
    request: Request,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Giriş yapmış diyetisyenin hesap ve yetki durumunu döndürür."""
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen:
        raise HTTPException(status_code=403, detail=messages.DIYETISYEN_DEGIL)

    return {
        "dietitian_id": diyetisyen["dietitian_id"],
        "ad_soyad": diyetisyen["ad_soyad"],
        "dogrulama_durumu": diyetisyen["dogrulama_durumu"],
        "yetkili": yetkili_durum_mu(diyetisyen["dogrulama_durumu"]),
        "aktif": bool(diyetisyen["aktif"]),
    }


@router.post("/api/dietitians/diploma-upload")
@limiter.limit("3/hour", key_func=authenticated_user_or_ip)
async def diploma_yukle(
    request: Request,
    req: DiplomaUploadRequest,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Diploma belgesini kaydeder ve diyetisyeni insan incelemesine alır."""
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen:
        # Oturum tek başına yetmez: `dietitians` satırı olmayan bir hesap bu
        # uçtan hiçbir şey yazamaz.
        raise HTTPException(status_code=403, detail=messages.DIYETISYEN_DEGIL)

    try:
        temiz_base64, gercek_mime = _validate_base64_image(req.diploma_base64)
    except ImageValidationError as exc:
        # Sıkı yol: sihirli baytlar, beyan/gerçek tür uyumu, piksel ve boyut
        # sınırı, `cv2` ile çözülebilirlik. Ayrıntı kullanıcıya sızdırılmaz.
        logger.info("diploma_reddedildi: gecersiz gorsel")
        raise HTTPException(status_code=422, detail=messages.DIPLOMA_GECERSIZ) from exc

    data = base64.b64decode(temiz_base64)
    if len(data) > MAX_DIPLOMA_BYTES:
        # Boyut reddi hiçbir şey yazmadan önce gelir: reddedilen bir yük ne
        # BLOB bırakır ne de durumu değiştirir.
        raise HTTPException(status_code=422, detail=messages.DIPLOMA_COK_BUYUK)

    diploma_hash = hashlib.sha256(data).hexdigest()
    dietitian_id = diyetisyen["dietitian_id"]
    # Yeniden yükleme yetkiyi düşürür; kullanıcıya bunu söyleyip söylemeyeceğimizi
    # önceki duruma bakarak belirliyoruz -- karşılaştırmanın kendisi veri
    # katmanında, bu dosyada değil.
    yetki_dusecek = yetkili_durum_mu(diyetisyen["dogrulama_durumu"])

    try:
        media_kaydet(
            account_id,
            _diploma_hedefi(dietitian_id),
            DIPLOMA_MEDIA_TYPE,
            data,
            content_type=gercek_mime,
            conn=db,
        )
        # Durum yalnızca belge gerçekten saklandıktan sonra değişir: sırada
        # görünüp incelenecek belgesi olmayan bir kayıt bırakmaz.
        diyetisyen_dogrulama_guncelle(
            dietitian_id, DURUM_INCELEMEDE, diploma_hash, conn=db
        )
    except ValueError as exc:
        # Geçiş tablosu dışı bir istek (ör. askıya alınmış hesap) sessizce
        # yutulmaz; kullanıcı belgesinin alınmadığını bilmelidir.
        log_failure(logger, "diploma_durum", exc, component="dietitians")
        raise HTTPException(status_code=422, detail=messages.DIPLOMA_GECERSIZ) from exc
    except Exception as exc:
        log_failure(logger, "diploma_persist", exc, component="dietitians")
        raise HTTPException(
            status_code=503, detail=messages.DIPLOMA_KAYDEDILEMEDI
        ) from exc

    return {
        "success": True,
        "dogrulama_durumu": DURUM_INCELEMEDE,
        "diploma_hash": diploma_hash,
        "byte_size": len(data),
        "mesaj": (
            messages.DIPLOMA_YENIDEN_YUKLEME_UYARISI
            if yetki_dusecek
            else messages.DIPLOMA_ALINDI
        ),
    }


@router.post("/api/dietitians/clients/invite", status_code=202)
@limiter.limit("20/hour", key_func=authenticated_user_or_ip)
async def danisan_daveti(
    request: Request,
    req: ClientInviteRequest,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Danışana KVKK rıza daveti oluşturur (pending)."""
    if not req.target_key or req.target_key not in ("self", "kendim"):
        raise HTTPException(
            status_code=422,
            detail="v1'de yalnızca ana kullanıcı ('self') için rıza daveti oluşturulabilir.",
        )

    if not req.alanlar or any(a == "*" or not str(a).strip() for a in req.alanlar):
        raise HTTPException(status_code=422, detail="Geçersiz rıza kapsam alanı.")

    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen or not diyetisyen["aktif"]:
        raise HTTPException(status_code=403, detail=messages.DIYETISYEN_DEGIL)

    if not yetkili_durum_mu(diyetisyen["dogrulama_durumu"]):
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    client_account_id = kimlik_cozumle(db, req.kimlik)
    if not client_account_id:
        # Anti-enumeration: kimlik çözülemezse de aynı 202 yanıtı döner
        return {
            "success": True,
            "consent_id": uuid.uuid4().hex,
            "mesaj": "Danışan rıza daveti oluşturuldu.",
        }

    riza_bitis = (saat.simdi() + timedelta(days=req.sure_gun)).isoformat()
    temiz_alanlar = [str(a).strip() for a in req.alanlar if str(a).strip()]
    riza_kapsami_json = json.dumps({"alanlar": temiz_alanlar})
    consent_id = danisan_daveti_olustur(
        dietitian_id=diyetisyen["dietitian_id"],
        account_id=client_account_id,
        target_key=req.target_key,
        riza_kapsami_json=riza_kapsami_json,
        riza_metni_versiyonu=req.riza_metni_versiyonu,
        riza_bitis_at=riza_bitis,
        conn=db,
    )
    return {
        "success": True,
        "consent_id": consent_id,
        "mesaj": "Danışan rıza daveti oluşturuldu.",
    }


@router.get("/api/dietitians/clients")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
async def danisan_listesi(
    request: Request,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Yetkili diyetisyenin aktif danışan listesini döndürür."""
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen or not diyetisyen["aktif"]:
        raise HTTPException(status_code=403, detail=messages.DIYETISYEN_DEGIL)

    if not yetkili_durum_mu(diyetisyen["dogrulama_durumu"]):
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    clients = [
        _kapsama_gore(c, _kapsam_terimleri(c["riza_kapsami_json"]))
        for c in diyetisyen_danisanlari(diyetisyen["dietitian_id"], conn=db)
    ]
    return {
        "success": True,
        "clients": clients,
    }


@router.get("/api/dietitians/clients/{client_account_id}/profile")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
async def danisan_profili(
    request: Request,
    client_account_id: str,
    target_key: str = "self",
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """KVKK rızası doğrulanmış danışanın kapsam filtreli profilini döndürür."""
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen or not diyetisyen["aktif"] or not yetkili_durum_mu(diyetisyen["dogrulama_durumu"]):
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    onam = danisan_onami_dogrula(
        dietitian_id=diyetisyen["dietitian_id"],
        client_account_id=client_account_id,
        target_key=target_key,
        conn=db,
    )
    if not onam:
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    profil = profil_getir_by_account_db(client_account_id, conn=db)
    if not profil:
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    if target_key not in ("self", "kendim"):
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    member = profil.ana_kullanici
    if not member:
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)

    izinli_alanlar = _kapsam_terimleri(onam["riza_kapsami_json"])

    filtered_profile: dict = {}
    tum_alanlar = [
        "ad",
        "yas",
        "cinsiyet",
        "boy",
        "kilo",
        "hareket_seviyesi",
        "hedef",
        "hastaliklar",
        "alerjiler",
        "ilaclar",
        "tahlil_notlari",
        "ozel_durumlar",
        "hard_avoid_override",
        "ek_notlar",
    ]
    for alan in tum_alanlar:
        if alan in izinli_alanlar and hasattr(member, alan):
            val = getattr(member, alan)
            if val is not None:
                if hasattr(val, "value"):
                    val = val.value
                filtered_profile[alan] = val

    return {
        "success": True,
        "client_account_id": client_account_id,
        "target_key": target_key,
        "profile": filtered_profile,
        "riza_bitis_at": onam.get("riza_bitis_at"),
    }


def _onamli_danisan(account_id: str, client_account_id: str, db: sqlite3.Connection) -> dict:
    """Yetkili diyetisyen + geçerli rıza + `hedef` kapsamı; v1'de yalnız self.

    Bu yardımcıyı yalnız hedef ve öğün uyumu uçları kullanır; ikisi de sayısal
    sağlık verisi döndürdüğü için `hedef` kapsamı verilmemişse kapalıdır.
    """
    if client_account_id == account_id:
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen or not diyetisyen["aktif"] or not yetkili_durum_mu(diyetisyen["dogrulama_durumu"]):
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)
    onam = danisan_onami_dogrula(
        dietitian_id=diyetisyen["dietitian_id"],
        client_account_id=client_account_id,
        target_key="self",
        conn=db,
    )
    if not onam:
        raise HTTPException(status_code=403, detail=messages.DANISAN_ERISIMI_YOK)
    if HEDEF_KAPSAMI not in _kapsam_terimleri(onam["riza_kapsami_json"]):
        # Rıza geçerli, yalnız bu kapsam yok: panel boş tablo yerine nedenini gösterir.
        raise HTTPException(status_code=403, detail=messages.DANISAN_BILGI_PAYLASMADI)
    return diyetisyen


@router.get("/api/dietitians/clients/{client_account_id}/goal")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
async def danisan_hedefi(
    request: Request,
    client_account_id: str,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Danışanın son hesaplanan kalori hedefi ve onay durumu."""
    _onamli_danisan(account_id, client_account_id, db)
    hedef = hedef_getir_db(client_account_id, "self", conn=db)
    if hedef is None or not hedef["hesaplanabilir"]:
        return {"success": True, "hedef": None}
    return {
        "success": True,
        "hedef": {
            "hedef_kcal": hedef["hedef_kcal"],
            "bmr_kcal": hedef["bmr_kcal"],
            "tdee_kcal": hedef["tdee_kcal"],
            "onay_durumu": hedef["onay_durumu"],
            "onaylanan_hedef_kcal": hedef["onaylanan_hedef_kcal"],
            "formul_versiyonu": hedef["formul_versiyonu"],
        },
    }


@router.post("/api/dietitians/clients/{client_account_id}/goal/approve")
@limiter.limit("20/hour", key_func=authenticated_user_or_ip)
async def danisan_hedefini_onayla(
    request: Request,
    client_account_id: str,
    req: HedefOnayRequest,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Diyetisyenin gördüğü sayıyı onaylar. Arada sayı değiştiyse 409 döner; danışanın
    biyometrisi sonradan değişirse onay kendiliğinden düşer."""
    diyetisyen = _onamli_danisan(account_id, client_account_id, db)
    onaylanan = hedef_onayla_db(
        client_account_id, "self", diyetisyen["dietitian_id"], req.beklenen_hedef_kcal, conn=db
    )
    if onaylanan is None:
        raise HTTPException(status_code=409, detail=messages.ONAYLANACAK_HEDEF_YOK)
    return {"success": True, "onaylanan_hedef_kcal": onaylanan}


@router.get("/api/dietitians/clients/{client_account_id}/meal-status")
@limiter.limit("60/minute", key_func=authenticated_user_or_ip)
async def danisan_ogun_durumu(
    request: Request,
    client_account_id: str,
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Güncel planda dört ayrı sayaç: yedim / farkli / yemedim / girilmedi.
    Yemek adı dönmez; diyetisyen yalnız sayıları görür."""
    _onamli_danisan(account_id, client_account_id, db)
    kayit = artifact_getir(client_account_id, "kendim", "weekly_plan", conn=db)
    try:
        plan = json.loads(kayit["data_json"])["plan"] if kayit else None
    except (TypeError, ValueError, KeyError):
        plan = None
    if not isinstance(plan, dict):
        return {"success": True, "ozet": None}
    # Uyum AKTİF DÖNGÜ üzerinden: geçmiş haftaların işaretleri paya/paydaya karışmaz.
    durumlar = dongu_durumlari(plan, ogun_durumlari_getir_db(client_account_id, "kendim", plan_ref(plan), conn=db), saat.bugun())
    return {"success": True, "ozet": uyum_ozeti(durumlar, len(plan_ogun_yuvalari(plan)))}


@router.delete("/api/dietitians/clients/{client_account_id}")
@limiter.limit("20/hour", key_func=authenticated_user_or_ip)
async def danisan_sil(
    request: Request,
    client_account_id: str,
    target_key: str = "self",
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Diyetisyen danışanı listesinden çıkarır (rızayı revoked yapar)."""
    diyetisyen = diyetisyen_by_account_id(account_id, conn=db)
    if not diyetisyen or not diyetisyen["aktif"]:
        raise HTTPException(status_code=403, detail=messages.DIYETISYEN_DEGIL)

    silindi = diyetisyen_danisan_sil(
        dietitian_id=diyetisyen["dietitian_id"],
        client_account_id=client_account_id,
        target_key=target_key,
        conn=db,
    )
    if not silindi:
        raise HTTPException(status_code=404, detail=messages.DANISAN_BULUNAMADI)
    return {"success": True}
