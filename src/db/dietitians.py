"""Dietitians and client consent database operations."""
from datetime import datetime
import logging
import sqlite3
import uuid

from src.db.core import _ensure_db, kimlik_cozumle, get_connection
from src import saat

logger = logging.getLogger("healmenu.db.dietitians")

# `dogrulama_durumu` serbest metin değildir. Kolon TEXT olduğu için veritabanı
# tek başına bunu zorlayamaz; allowlist o boşluğu kapatır.
#
# Değerlerin kendisi yalnızca burada yazılıdır. Yetki veren değeri (`DURUM_ONAYLI`)
# başka bir modülde tekrar yazmak, o modülü de yetki verebilen bir yol haline
# getirirdi; router ve betik bu sabitleri alır, kendi literalini kurmaz.
DURUM_BASVURU = "pending"
DURUM_INCELEMEDE = "pending_review"
DURUM_ONAYLI = "verified"
DURUM_REDDEDILDI = "rejected"

DOGRULAMA_DURUMLARI = frozenset(
    {DURUM_BASVURU, DURUM_INCELEMEDE, DURUM_ONAYLI, DURUM_REDDEDILDI}
)

# Yetkinin nasıl kazanıldığının tamamı bu tabloda. Burada olmayan her geçiş
# yasaktır -- özellikle `pending -> verified`: belgesi olmayan biri onaylanamaz,
# çünkü "insan onayı" bir belgeye bakmak demektir. `* -> pending_review` yeniden
# yükleme yoludur ve `verified`'dan da geçerlidir: onaylanmış belgenin
# onaylanmamış biriyle sessizce takas edilmesini engeller.
_GECERLI_GECISLER = frozenset(
    {
        (DURUM_BASVURU, DURUM_INCELEMEDE),
        (DURUM_INCELEMEDE, DURUM_INCELEMEDE),
        (DURUM_REDDEDILDI, DURUM_INCELEMEDE),
        (DURUM_ONAYLI, DURUM_INCELEMEDE),
        # Yalnızca `scripts/dietitian_verify.py` üzerinden bir insan:
        (DURUM_INCELEMEDE, DURUM_ONAYLI),
        (DURUM_INCELEMEDE, DURUM_REDDEDILDI),
    }
)


def yetkili_durum_mu(dogrulama_durumu: str) -> bool:
    """Bu durum danışan verisine erişim yetkisi veriyor mu?

    Yetkinin ne anlama geldiğinin tek tanımı. Faz C'nin rıza kapısı da, yeniden
    yüklemenin yetki düşürdüğünü kullanıcıya söyleyen router da buradan sorar --
    karşılaştırmayı kendi modülüne kopyalayan her yer, sessizce ikinci bir yetki
    tanımı üretme riski taşır.
    """
    return dogrulama_durumu == DURUM_ONAYLI


def diyetisyen_kaydet(
    dietitian_id: str,
    telefon: str,
    ad_soyad: str,
    diploma_hash: str = None,
    dogrulama_durumu: str = "pending",
    conn: sqlite3.Connection = None,
    account_id: str = None,
) -> None:
    """Upsert one B2B dietitian account."""
    _ensure_db()
    with get_connection(conn) as _conn:
        # Bir diyetisyenin tüketici profili olmayabilir; o zaman `account_id`
        # NULL kalır ve UNIQUE indeks buna izin verir. Yedi tablo içinde kimliği
        # zorunlu olmayan tek tablo budur -- satıra kendi birincil anahtarından
        # erişilir. Kimlik uydurmak, olmayan bir hesabı varmış gibi göstermek olurdu.
        resolved_acc_id = account_id or (kimlik_cozumle(_conn, telefon) if telefon else None)
        _conn.execute(
            """
            INSERT INTO dietitians (dietitian_id, account_id, ad_soyad, diploma_hash, dogrulama_durumu, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(dietitian_id)
            DO UPDATE SET account_id = excluded.account_id, ad_soyad = excluded.ad_soyad,
                          diploma_hash = excluded.diploma_hash,
                          dogrulama_durumu = excluded.dogrulama_durumu
            """,
            (
                dietitian_id,
                resolved_acc_id,
                ad_soyad,
                diploma_hash,
                dogrulama_durumu,
                datetime.now().isoformat(),
            ),
        )
        _conn.commit()


def diyetisyen_getir(dietitian_id: str, conn: sqlite3.Connection = None) -> dict | None:
    """Return one active dietitian account, or None."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            # `telefon` artık bu tabloda değil; sözleşmeyi bozmamak için tek
            # gerçek kaynağından, `profiles`'tan okunur. Tüketici profili
            # olmayan bir diyetisyen için None döner.
            # `account_id` de dönüyor: çağıranın diyetisyenin verisine erişmek için
            # telefona düşmesi gerekmemeli. Telefonsuz (e-posta ile kayıtlı) bir
            # hesapta `telefon` NULL'dur ve onunla yapılan her arama sessizce boş döner.
            "SELECT d.dietitian_id, p.telefon, d.ad_soyad, d.dogrulama_durumu, d.aktif, d.account_id "
            "FROM dietitians d LEFT JOIN profiles p ON p.account_id = d.account_id "
            "WHERE d.dietitian_id = ? AND d.aktif = 1",
            (dietitian_id,),
        )
        row = cursor.fetchone()
    if not row:
        return None
    return {
        "dietitian_id": row[0],
        "telefon": row[1],
        "ad_soyad": row[2],
        "dogrulama_durumu": row[3],
        "aktif": row[4],
        "account_id": row[5],
    }


def diyetisyen_by_account_id(
    account_id: str, conn: sqlite3.Connection = None
) -> dict | None:
    """Oturumdaki hesabın diyetisyen satırını döndürür, yoksa None.

    Rol her istekte **veritabanından** okunur, JWT'nin `role` claim'inden değil.
    İki somut sebep: `create_tokens`'ın refresh payload'ında `role` alanı hiç yok
    (`src/auth.py`), yani ilk yenilemede diyetisyen sessizce `user`'a düşerdi; ve
    askıya alınan (`aktif = 0`) bir diyetisyen token'ının ömrü boyunca yetkili
    kalırdı. DB araması her zaman tazedir.
    """
    _ensure_db()
    if not account_id:
        return None
    with get_connection(conn) as _conn:
        row = _conn.execute(
            "SELECT d.dietitian_id, p.telefon, d.ad_soyad, d.dogrulama_durumu, d.aktif "
            "FROM dietitians d LEFT JOIN profiles p ON p.account_id = d.account_id "
            "WHERE d.account_id = ? AND d.aktif = 1",
            (account_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "dietitian_id": row[0],
        "telefon": row[1],
        "ad_soyad": row[2],
        "dogrulama_durumu": row[3],
        "aktif": row[4],
    }


def diyetisyen_dogrulama_guncelle(
    dietitian_id: str,
    yeni_durum: str,
    diploma_hash: str = None,
    conn: sqlite3.Connection = None,
) -> None:
    """Diyetisyenin doğrulama durumunu geçiş tablosuna uyarak değiştirir.

    Durumu değiştirmenin **tek** yolu burasıdır ve tablo dışındaki her geçiş
    `ValueError` ile kırılır. Sessizce yok saymak, yetkinin verilip verilmediğini
    çağıranın bilemediği bir hale sokardı.

    `diploma_hash` yalnızca verildiğinde yazılır: bir insan onayladığında ya da
    reddettiğinde incelenen belgenin özeti değişmemelidir -- denetimde "hangi
    belgeye bakıldı" sorusunun cevabı odur.
    """
    if yeni_durum not in DOGRULAMA_DURUMLARI:
        raise ValueError(f"diyetisyen_dogrulama_guncelle: tanimsiz durum '{yeni_durum}'")

    _ensure_db()
    with get_connection(conn) as _conn:
        mevcut = _conn.execute(
            "SELECT dogrulama_durumu FROM dietitians WHERE dietitian_id = ? AND aktif = 1",
            (dietitian_id,),
        ).fetchone()
        if not mevcut:
            raise ValueError("diyetisyen_dogrulama_guncelle: aktif diyetisyen bulunamadi")
        if (mevcut[0], yeni_durum) not in _GECERLI_GECISLER:
            raise ValueError(
                f"diyetisyen_dogrulama_guncelle: '{mevcut[0]}' -> '{yeni_durum}' gecisi yasak"
            )
        cursor = _conn.execute(
            """
            UPDATE dietitians
            SET dogrulama_durumu = ?,
                diploma_hash = CASE WHEN ? IS NOT NULL THEN ? ELSE diploma_hash END
            WHERE dietitian_id = ? AND aktif = 1
            """,
            (yeni_durum, diploma_hash, diploma_hash, dietitian_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("diyetisyen_dogrulama_guncelle: satir guncellenemedi")
        _conn.commit()


def diyetisyen_inceleme_bekleyenler(conn: sqlite3.Connection = None) -> list[dict]:
    """İnsan incelemesi bekleyen diyetisyenler (`scripts/dietitian_verify.py` için).

    Diploma baytları **döndürülmez**; terminalde listelenen tek şey kimlik, ad ve
    belgenin özetidir. Belgeyi görmek ayrı ve bilinçli bir adımdır.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT dietitian_id, ad_soyad, diploma_hash, created_at FROM dietitians "
            "WHERE dogrulama_durumu = ? AND aktif = 1 ORDER BY created_at",
            (DURUM_INCELEMEDE,),
        ).fetchall()
    return [
        {
            "dietitian_id": row[0],
            "ad_soyad": row[1],
            "diploma_hash": row[2],
            "created_at": row[3],
        }
        for row in rows
    ]


def danisan_onami_kaydet(
    consent_id: str,
    dietitian_id: str,
    telefon: str,
    target_key: str,
    riza_kapsami_json: str,
    riza_metni_versiyonu: str,
    riza_bitis_at: str = None,
    conn: sqlite3.Connection = None,
) -> None:
    """Record an explicit KVKK consent for one dietitian over one target."""
    if target_key.startswith("multi:"):
        # Consent is per person. A multi-target key bundles several people, so one
        # signature would silently cover someone who never gave it.
        raise ValueError("Onam tek hedef icin verilir; 'multi:' hedef anahtari kabul edilmez.")
    _ensure_db()
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        # Onam bir kişiye verilir, bir telefon numarasına değil. Kimliksiz bir
        # onam satırı, numarası değişen kullanıcının rızasını sessizce başka
        # birine devrederdi; bu yüzden kimlik yoksa yazılmaz.
        account_id = kimlik_cozumle(_conn, telefon)
        if not account_id:
            raise ValueError("danisan_onami_kaydet: telefon icin profil bulunamadi")
        _conn.execute(
            """
            INSERT INTO dietitian_clients (consent_id, dietitian_id, account_id, target_key, riza_durumu,
                                           riza_kapsami_json, riza_metni_versiyonu, riza_verildi_at,
                                           riza_bitis_at, created_at)
            VALUES (?, ?, ?, ?, 'granted', ?, ?, ?, ?, ?)
            ON CONFLICT(dietitian_id, account_id, target_key)
            DO UPDATE SET riza_durumu = 'granted',
                          riza_kapsami_json = excluded.riza_kapsami_json,
                          riza_metni_versiyonu = excluded.riza_metni_versiyonu,
                          riza_verildi_at = excluded.riza_verildi_at,
                          riza_bitis_at = excluded.riza_bitis_at,
                          riza_geri_alindi_at = NULL
            """,
            (
                consent_id,
                dietitian_id,
                account_id,
                target_key,
                riza_kapsami_json,
                riza_metni_versiyonu,
                now,
                riza_bitis_at,
                now,
            ),
        )
        _conn.commit()


def danisan_onami_geri_al(
    dietitian_id: str,
    telefon: str,
    target_key: str,
    conn: sqlite3.Connection = None,
) -> int:
    """Revoke a consent by stamping it; the row is kept as the audit trail."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.execute(
            """
            UPDATE dietitian_clients
            SET riza_durumu = 'revoked', riza_geri_alindi_at = ?
            WHERE dietitian_id = ? AND account_id = ? AND target_key = ?
            """,
            (
                datetime.now().isoformat(),
                dietitian_id,
                kimlik_cozumle(_conn, telefon),
                target_key,
            ),
        )
        _conn.commit()
        return cursor.rowcount


def diyetisyen_danisanlari(dietitian_id: str, conn: sqlite3.Connection = None) -> list[dict]:
    """Return the targets one dietitian currently holds a live consent for."""
    _ensure_db()
    now = saat.simdi().isoformat()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT p.telefon, c.target_key, c.riza_kapsami_json, c.riza_verildi_at, c.riza_bitis_at,
                   c.account_id, p.kullanici_adi, c.consent_id
            FROM dietitian_clients c
            LEFT JOIN profiles p ON p.account_id = c.account_id
            WHERE c.dietitian_id = ? AND c.riza_durumu = 'granted'
              AND c.riza_geri_alindi_at IS NULL
              AND (c.riza_bitis_at IS NULL OR c.riza_bitis_at > ?)
            ORDER BY c.riza_verildi_at DESC
            """,
            (dietitian_id, now),
        )
        rows = cursor.fetchall()
    return [
        {
            "telefon": row[0],
            "target_key": row[1],
            "riza_kapsami_json": row[2],
            "riza_verildi_at": row[3],
            "riza_bitis_at": row[4],
            "account_id": row[5],
            "kullanici_adi": row[6],
            "consent_id": row[7],
        }
        for row in rows
    ]


def danisan_onami_dogrula(
    dietitian_id: str,
    client_account_id: str,
    target_key: str,
    conn: sqlite3.Connection = None,
) -> dict | None:
    """KVKK rıza kapısı — diyetisyenin danışan profiline erişimindeki TEK yol.

    Aşağıdaki 9 güvenlik kontrolünün HEPSİ sağlanmalıdır:
    1. `target_key` 'multi:' ile başlamaz ve v1'de yalnızca 'self'/'kendim' kabul edilir (aile üyesi kapsam dışı).
    2. `dietitian_id` ve `client_account_id` boş olamaz.
    3. `c.dietitian_id = ?` eşleşmeli.
    4. `c.account_id = ?` eşleşmeli.
    5. `c.target_key = ?` eşleşmeli.
    6. `c.riza_durumu = 'granted'` olmalı.
    7. `c.riza_geri_alindi_at IS NULL` olmalı (onam geri alınmamış olmalı).
    8. `c.riza_bitis_at IS NULL OR c.riza_bitis_at > ?` (süresi dolmamış olmalı).
    9. `d.aktif = 1` ve `d.dogrulama_durumu = 'verified'` (diyetisyen aktif ve onaylanmış olmalı).

    Herhangi biri tutmazsa None döner. Router None gördüğünde tek ve sabit
    bir 403 yanıtı verir.
    """
    if not target_key or target_key.startswith("multi:") or target_key not in ("self", "kendim"):
        return None

    if not dietitian_id or not client_account_id:
        return None

    _ensure_db()
    now = saat.simdi().isoformat()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT c.consent_id, c.riza_kapsami_json, c.riza_bitis_at, c.riza_metni_versiyonu
            FROM dietitian_clients c
            JOIN dietitians d ON d.dietitian_id = c.dietitian_id
            WHERE c.dietitian_id = ?
              AND c.account_id = ?
              AND c.target_key = ?
              AND c.riza_durumu = 'granted'
              AND c.riza_geri_alindi_at IS NULL
              AND (c.riza_bitis_at IS NULL OR c.riza_bitis_at > ?)
              AND d.aktif = 1
              AND d.dogrulama_durumu = 'verified'
            """,
            (dietitian_id, client_account_id, target_key, now),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "consent_id": row[0],
            "riza_kapsami_json": row[1],
            "riza_bitis_at": row[2],
            "riza_metni_versiyonu": row[3],
        }


def danisan_daveti_olustur(
    dietitian_id: str,
    account_id: str,
    target_key: str,
    riza_kapsami_json: str,
    riza_metni_versiyonu: str,
    riza_bitis_at: str = None,
    conn: sqlite3.Connection = None,
) -> str:
    """Diyetisyen için 'pending' durumunda bir danışan rıza daveti oluşturur."""
    if target_key.startswith("multi:"):
        raise ValueError("Onam tek hedef icin verilir; 'multi:' hedef anahtari kabul edilmez.")

    _ensure_db()
    consent_id = uuid.uuid4().hex
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        _conn.execute(
            """
            INSERT INTO dietitian_clients (
                consent_id, dietitian_id, account_id, target_key, riza_durumu,
                riza_kapsami_json, riza_metni_versiyonu, riza_verildi_at,
                riza_bitis_at, riza_geri_alindi_at, created_at
            )
            VALUES (?, ?, ?, ?, 'pending', ?, ?, NULL, ?, NULL, ?)
            ON CONFLICT(dietitian_id, account_id, target_key)
            DO UPDATE SET
                consent_id = excluded.consent_id,
                riza_durumu = 'pending',
                riza_kapsami_json = excluded.riza_kapsami_json,
                riza_metni_versiyonu = excluded.riza_metni_versiyonu,
                riza_verildi_at = NULL,
                riza_bitis_at = excluded.riza_bitis_at,
                riza_geri_alindi_at = NULL,
                created_at = excluded.created_at
            """,
            (
                consent_id,
                dietitian_id,
                account_id,
                target_key,
                riza_kapsami_json,
                riza_metni_versiyonu,
                riza_bitis_at,
                now,
            ),
        )
        _conn.commit()
    return consent_id


def danisan_onami_ver(
    consent_id: str,
    client_account_id: str,
    conn: sqlite3.Connection = None,
) -> bool:
    """Danışanın kendi oturumuyla bir daveti kabul edip 'granted' yapması."""
    _ensure_db()
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        cursor = _conn.execute(
            """
            UPDATE dietitian_clients
            SET riza_durumu = 'granted',
                riza_verildi_at = ?,
                riza_geri_alindi_at = NULL
            WHERE consent_id = ? AND account_id = ? AND riza_durumu = 'pending'
            """,
            (now, consent_id, client_account_id),
        )
        _conn.commit()
        return cursor.rowcount > 0


def danisan_onami_geri_al_by_consent_id(
    consent_id: str,
    client_account_id: str,
    conn: sqlite3.Connection = None,
) -> bool:
    """Danışanın kendi oturumundan bir onamı iptal etmesi (revoked)."""
    _ensure_db()
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        cursor = _conn.execute(
            """
            UPDATE dietitian_clients
            SET riza_durumu = 'revoked',
                riza_geri_alindi_at = ?
            WHERE consent_id = ? AND account_id = ? AND riza_durumu = 'granted'
            """,
            (now, consent_id, client_account_id),
        )
        _conn.commit()
        return cursor.rowcount > 0


def danisan_rizalari(
    account_id: str,
    conn: sqlite3.Connection = None,
) -> list[dict]:
    """Danışanın tüm onam geçmişini (aktif, bekleyen, iptal edilmiş) döndürür."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT c.consent_id, c.dietitian_id, d.ad_soyad, c.target_key,
                   c.riza_durumu, c.riza_kapsami_json, c.riza_metni_versiyonu,
                   c.riza_verildi_at, c.riza_bitis_at, c.riza_geri_alindi_at, c.created_at
            FROM dietitian_clients c
            JOIN dietitians d ON d.dietitian_id = c.dietitian_id
            WHERE c.account_id = ?
            ORDER BY c.created_at DESC
            """,
            (account_id,),
        )
        rows = cursor.fetchall()
    return [
        {
            "consent_id": r[0],
            "dietitian_id": r[1],
            "diyetisyen_ad_soyad": r[2],
            "target_key": r[3],
            "riza_durumu": r[4],
            "riza_kapsami_json": r[5],
            "riza_metni_versiyonu": r[6],
            "riza_verildi_at": r[7],
            "riza_bitis_at": r[8],
            "riza_geri_alindi_at": r[9],
            "created_at": r[10],
        }
        for r in rows
    ]


def diyetisyen_danisan_sil(
    dietitian_id: str,
    client_account_id: str,
    target_key: str = "self",
    conn: sqlite3.Connection = None,
) -> bool:
    """Diyetisyenin danışanı listesinden çıkarması (onamı revoked yapar)."""
    _ensure_db()
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        cursor = _conn.execute(
            """
            UPDATE dietitian_clients
            SET riza_durumu = 'revoked',
                riza_geri_alindi_at = ?
            WHERE dietitian_id = ? AND account_id = ? AND target_key = ?
            """,
            (now, dietitian_id, client_account_id, target_key),
        )
        _conn.commit()
        return cursor.rowcount > 0

