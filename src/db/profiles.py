"""User profiles and password hashes database operations."""
from datetime import datetime
import logging
import sqlite3
import uuid

from src.db.core import _ensure_db, get_connection
from src.logger import log_failure
from src.models import KullaniciProfili

logger = logging.getLogger("healmenu.db.profiles")


def account_id_cozumle(kimlik: str | None, conn: sqlite3.Connection = None) -> str | None:
    """Resolve an email, phone number or account id to the immutable account id.

    The single translation point between what a user types at the login screen and
    the key everything built after Faz 2 uses. Auth calls this once; nothing
    downstream needs to know which of the three it was handed.

    Returns None when the identity resolves to no account -- an unresolvable
    identity is never invented into one.
    """
    if not kimlik or not str(kimlik).strip():
        return None

    _ensure_db()
    aday = str(kimlik).strip()

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        # Email is matched case-insensitively because an address is not case
        # sensitive to the user, whatever the column stores.
        cursor.execute(
            """
            SELECT account_id FROM profiles
            WHERE account_id = ? OR telefon = ? OR LOWER(email) = LOWER(?)
            LIMIT 1
            """,
            (aday, aday, aday),
        )
        row = cursor.fetchone()
        return row[0] if row and row[0] else None


def telefon_by_account_id(account_id: str, conn: sqlite3.Connection = None) -> str | None:
    """`account_id` -> telefon. 0007 sonrası yalnızca oturum açma yolu için kaldı.

    Veri tabloları artık `account_id` ile anahtarlı; bu çeviriye ihtiyaç duyan tek
    yer JWT `sub`'ı, o da hâlâ telefon (`src/routers/auth.py`). Token biçimini
    değiştirmek sahadaki tüm access token'ları ve `src/rate_limit.py`'nin anahtarını
    kaydırır -- ayrı bir adım.

    Telefonu olmayan bir hesap (e-posta ile kayıt) için `None` döner; çağıran bunu
    kimlik doğrulanamamış sayar ve 401'e düşer. `sub: null` taşıyan bir token asla
    üretilmez.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        row = _conn.execute(
            "SELECT telefon FROM profiles WHERE account_id = ?", (account_id,)
        ).fetchone()
        return row[0] if row else None


def profil_getir_by_account_db(
    account_id: str, conn: sqlite3.Connection = None
) -> KullaniciProfili | None:
    """Fetch a profile by the immutable account id rather than by phone number."""
    _ensure_db()

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute("SELECT profil_data FROM profiles WHERE account_id = ?", (account_id,))
        row = cursor.fetchone()

        if row:
            try:
                return KullaniciProfili.model_validate_json(row[0])
            except Exception as e:
                log_failure(logger, "profile_json_parse", e, component="database")
                return None
        return None


def profil_getir_db(telefon: str, conn: sqlite3.Connection = None) -> KullaniciProfili:
    """Telefon numarasına göre kullanıcının profilini çekip Pydantic objesine çeviriyoruz."""
    _ensure_db()

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute("SELECT profil_data FROM profiles WHERE telefon = ?", (telefon,))
        row = cursor.fetchone()

        if row:
            try:
                return KullaniciProfili.model_validate_json(row[0])
            except Exception as e:
                log_failure(logger, "profile_json_parse", e, component="database")
                return None
        return None


def sifre_hash_getir(telefon: str, conn: sqlite3.Connection = None) -> str | None:
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute("SELECT sifre_hash FROM profiles WHERE telefon = ?", (telefon,))
        row = cursor.fetchone()
        return row[0] if row else None


def sifre_hash_kaydet(telefon: str, sifre_hash: str, conn: sqlite3.Connection = None):
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            UPDATE profiles SET sifre_hash = ? WHERE telefon = ?
        """,
            (sifre_hash, telefon),
        )
        _conn.commit()


# Metabolik hedefin girdileri. Bunlardan biri değiştiğinde saklanan bmr/tdee/makro
# değerleri artık o kullanıcıya ait değildir. `hastaliklar` da burada: makro dağılımını
# etkilediği için (düşük glisemik profil) değişimi hedefi bayatlatır.
_BIYOMETRI_ALANLARI = ("yas", "boy", "kilo", "cinsiyet", "hedef", "aktivite_duzeyi")


def _biyometri_parmak_izleri(profil: KullaniciProfili) -> dict[str, tuple]:
    """target_key -> hedefi belirleyen girdilerin karşılaştırılabilir özeti."""
    izler: dict[str, tuple] = {}
    uyeler = profil.tum_uyeler()
    for sira, uye in enumerate(uyeler):
        anahtar = "self" if sira == 0 and profil.ana_kullanici else uye.id
        izler[anahtar] = tuple(
            str(getattr(uye, alan, None)) for alan in _BIYOMETRI_ALANLARI
        ) + (tuple(sorted(uye.hastaliklar or [])),)
    return izler


def _bayatlayan_hedefleri_gecersizlestir(
    conn: sqlite3.Connection, account_id: str, eski_json: str | None, yeni: KullaniciProfili
) -> None:
    """Kilo/boy/yaş/hedef değiştiyse o profile ait saklı hedefi geçersizleştir.

    Bu bir tutarlılık temizliği değil, klinik bir gerekliliktir: bir ay önceki kiloyla
    hesaplanmış kalori hedefini göstermeye devam etmek yanlış bir sayı göstermektir.

    Eski profil okunamazsa hesabın **tamamı** geçersizleştirilir. Karşılaştıramadığımız
    bir durumda "değişmemiştir" varsaymak, bayat sayıyı ekranda bırakmak demek olurdu.
    """
    from src.db.goals import hedef_gecersizlestir_db

    try:
        eski = KullaniciProfili.model_validate_json(eski_json or "{}")
    except Exception:
        hedef_gecersizlestir_db(account_id, conn=conn)
        return

    eski_izler = _biyometri_parmak_izleri(eski)
    yeni_izler = _biyometri_parmak_izleri(yeni)

    for anahtar, iz in yeni_izler.items():
        if anahtar in eski_izler and eski_izler[anahtar] != iz:
            hedef_gecersizlestir_db(account_id, anahtar, conn=conn)


def profil_kaydet_db(
    telefon: str,
    kullanici_adi: str,
    profil: KullaniciProfili,
    conn: sqlite3.Connection = None,
    email: str | None = None,
):
    """Kullanıcı profilini Upsert (Var ise güncelle, yoksa ekle) mantığıyla kaydediyoruz.

    `email` yalnızca INSERT'te yazılır ve yalnızca kayıt akışından gelir. `account_id`
    ile aynı gerekçe: alternatif giriş kimliği bir profil güncellemesinin yan etkisi
    olarak sessizce değişemez. Boş/None e-posta NULL olarak kalır -- UNIQUE indeks
    böylece e-postasız hesapları birbirine çarptırmaz.
    """
    _ensure_db()
    profil_json = profil.model_dump_json()
    simdi = datetime.now().isoformat()
    normal_email = (email or "").strip() or None

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        # Yazmadan **önce** okunur: eski biyometriyi karşılaştırabileceğimiz tek an bu.
        cursor.execute(
            "SELECT account_id, profil_data FROM profiles WHERE telefon = ?", (telefon,)
        )
        onceki = cursor.fetchone()
        # `account_id` is supplied on INSERT only. The conflict branch deliberately
        # leaves it alone: the identity is immutable, so updating a profile must
        # never rotate it and orphan the goal/subscription/quota rows keyed to it.
        cursor.execute(
            """
            INSERT INTO profiles (telefon, kullanici_adi, profil_data, kayit_tarihi, son_guncelleme, account_id, email)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(telefon) DO UPDATE SET
                kullanici_adi = CASE
                    WHEN excluded.kullanici_adi != '' THEN excluded.kullanici_adi
                    ELSE profiles.kullanici_adi
                END,
                profil_data = excluded.profil_data,
                son_guncelleme = ?
        """,
            (
                telefon,
                kullanici_adi,
                profil_json,
                simdi,
                simdi,
                str(uuid.uuid4()),
                normal_email,
                simdi,
            ),
        )
        # Plan §6.3 sözleşmesi: türetilmiş hedef, girdisi değiştiğinde yaşamaya devam
        # edemez. Yeni bir hesapta (onceki yok) geçersizleştirilecek bir şey de yok.
        if onceki and onceki[0]:
            _bayatlayan_hedefleri_gecersizlestir(_conn, onceki[0], onceki[1], profil)
        _conn.commit()
