"""User profiles and password hashes database operations."""
from datetime import datetime
import logging
import sqlite3
import uuid

from src.db.core import _ensure_db, get_connection, kimlik_cozumle
from src.logger import log_failure
from src.models import KullaniciProfili

logger = logging.getLogger("healmenu.db.profiles")


def _eposta_normalize(email: str | None) -> str | None:
    """Saklanacak e-posta biçimi: kırpılmış ve küçük harf. Boşsa None.

    Küçük harfe indirmek kozmetik değil: `idx_profiles_email` UNIQUE indeksi
    büyük/küçük harfe **duyarlıdır**, çözümleme ise `LOWER(email)` ile eşleşir.
    Adres yazıldığı gibi saklansaydı `Ali@x.com` ve `ali@x.com` iki ayrı satır
    açabilir, sonra tek bir adres **iki hesaba birden** çözülürdü. Normalize
    ederek indeksin, kodun zaten varsaydığı kuralı fiilen uygulamasını sağlıyoruz.

    None kalması da önemli: UNIQUE indeks çok sayıda NULL'a izin verir, böylece
    e-postasız hesaplar birbirine çarpmaz.
    """
    return (email or "").strip().lower() or None


def account_id_cozumle(kimlik: str | None, conn: sqlite3.Connection = None) -> str | None:
    """Resolve an email, phone number or account id to the immutable account id.

    The single translation point between what a user types at the login screen and
    the key everything built after Faz 2 uses. Auth calls this once; nothing
    downstream needs to know which of the three it was handed.

    İmza ve davranış sabittir; SQL'in kendisi `src.db.core.kimlik_cozumle`'de
    tek kopya olarak durur -- veri katmanındaki yazıcılar da aynı çözümlemeyi
    kullanır ve iki kopyanın birbirinden ayrı düşmesi mümkün olmaz.

    Returns None when the identity resolves to no account -- an unresolvable
    identity is never invented into one.
    """
    if not kimlik or not str(kimlik).strip():
        return None

    _ensure_db()
    with get_connection(conn) as _conn:
        return kimlik_cozumle(_conn, kimlik)


def login_kimligi_by_account_id(
    account_id: str, conn: sqlite3.Connection = None
) -> str | None:
    """`account_id` -> JWT `sub`'a yazılacak kimlik: telefon, yoksa e-posta.

    Telefon **öncelikli** olmak zorunda: sahadaki her token'ın `sub`'ı telefon ve
    `src/rate_limit.py` anahtarını oradan türetiyor. Telefonu olan bir hesap için
    bu fonksiyon bugünküyle birebir aynı değeri döndürür, yani mevcut oturumlar
    ve hız sınırı kovaları hiç kaymaz.

    E-posta yalnızca telefonu olmayan hesaplar için devreye girer; ikisi de yoksa
    `None` döner ve çağıran 401'e düşer -- `sub: null` taşıyan, hiçbir hesaba
    çözülemeyen bir token asla üretilmez.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        row = _conn.execute(
            "SELECT telefon, email FROM profiles WHERE account_id = ?", (account_id,)
        ).fetchone()
    if not row:
        return None
    return row[0] or row[1] or None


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


def profil_getir_db(kimlik: str, conn: sqlite3.Connection = None) -> KullaniciProfili:
    """Kimliğe (telefon, e-posta veya `account_id`) göre profili çekip Pydantic objesine çeviriyoruz.

    Parametre adı `telefon` değil `kimlik`: çağıranların çoğu hâlâ telefon veriyor
    ama artık tek kabul edilen değer o değil. Telefonu olmayan bir hesap eski
    sürümde burada sessizce `None` dönerdi ve çağıran bunu "profil yok" sanardı.
    """
    _ensure_db()

    with get_connection(conn) as _conn:
        account_id = kimlik_cozumle(_conn, kimlik)
        if not account_id:
            return None
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT profil_data FROM profiles WHERE account_id = ?", (account_id,)
        )
        row = cursor.fetchone()

        if row:
            try:
                return KullaniciProfili.model_validate_json(row[0])
            except Exception as e:
                log_failure(logger, "profile_json_parse", e, component="database")
                return None
        return None


def sifre_hash_getir(kimlik: str, conn: sqlite3.Connection = None) -> str | None:
    _ensure_db()
    with get_connection(conn) as _conn:
        account_id = kimlik_cozumle(_conn, kimlik)
        if not account_id:
            return None
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT sifre_hash FROM profiles WHERE account_id = ?", (account_id,)
        )
        row = cursor.fetchone()
        return row[0] if row else None


def sifre_hash_kaydet(kimlik: str, sifre_hash: str, conn: sqlite3.Connection = None):
    """Şifre özetini kimliğin sahibi olan hesaba yazar.

    Hiçbir satır güncellenmezse `ValueError` yükselir. Eski sürüm bu durumu
    sessizce geçiyordu: `WHERE telefon = ?` eşleşmez, `rowcount` okunmaz,
    `commit()` yine de çağrılırdı. Kayıt akışında bunun karşılığı **şifresiz bir
    hesaptır** -- kullanıcıya kayıt başarılı görünür, şifre hiçbir yere yazılmamıştır
    ve hesaba bir daha girilemez. Sessiz başarı, gürültülü başarısızlıktan çok
    daha pahalıdır; bu yüzden kırılıyor.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        account_id = kimlik_cozumle(_conn, kimlik)
        if not account_id:
            raise ValueError("sifre_hash_kaydet: kimlik icin hesap bulunamadi")
        cursor = _conn.cursor()
        cursor.execute(
            "UPDATE profiles SET sifre_hash = ? WHERE account_id = ?",
            (sifre_hash, account_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("sifre_hash_kaydet: hesap guncellenemedi")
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


def profil_olustur_db(
    kullanici_adi: str,
    profil: KullaniciProfili,
    telefon: str | None = None,
    email: str | None = None,
    conn: sqlite3.Connection = None,
) -> str:
    """Yeni bir hesap açar ve `account_id`'sini döndürür. Yalnızca kayıt akışı içindir.

    Saf INSERT olması bilinçli: hesap açmak ile profil güncellemek iki ayrı niyettir
    ve tek bir upsert altında birleştirildiklerinde ayırt edilemez hale gelirler.
    Var olan bir hesaba ikinci kez kayıt denenirse UNIQUE indeks kırılır ve bu
    **doğru** davranıştır -- sessizce üzerine yazmaktansa patlaması gerekir.
    Çağıran (`/api/register`) çakışmayı zaten öncesinde 409 ile karşılar.

    Telefon ve e-postanın ikisi birden boş olamaz: hiçbir kimliğe çözülemeyen bir
    hesap, sahibinin bir daha erişemeyeceği bir satırdır.
    """
    if not (telefon or _eposta_normalize(email)):
        raise ValueError("profil_olustur_db: telefon veya e-posta zorunludur")

    _ensure_db()
    account_id = str(uuid.uuid4())
    simdi = datetime.now().isoformat()

    with get_connection(conn) as _conn:
        _conn.execute(
            """
            INSERT INTO profiles (telefon, kullanici_adi, profil_data, kayit_tarihi,
                                  son_guncelleme, account_id, email)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                telefon,
                kullanici_adi,
                profil.model_dump_json(),
                simdi,
                simdi,
                account_id,
                _eposta_normalize(email),
            ),
        )
        _conn.commit()
    return account_id


def profil_kaydet_db(
    kimlik: str,
    kullanici_adi: str,
    profil: KullaniciProfili,
    conn: sqlite3.Connection = None,
    email: str | None = None,
):
    """Kullanıcı profilini Upsert (Var ise güncelle, yoksa ekle) mantığıyla kaydediyoruz.

    Güncelleme dalı artık **kimliğe** gidiyor, `ON CONFLICT(telefon)` dalına değil.
    Sebep SQLite'ın UNIQUE davranışı: indeks çok sayıda NULL'a izin verdiği için
    telefonu olmayan bir hesapta çakışma **hiç ateşlemez** ve eski sürüm her profil
    güncellemesinde yeni bir `account_id` ile yeni bir satır açardı. Kullanıcının
    hedefi, aboneliği ve kotası eski satırda kalır, kendisi yeni satıra taşınırdı --
    hata vermeyen, geri dönüşü olmayan veri kaybı.

    `account_id` yalnızca INSERT'te üretilir; güncelleme onu asla döndürmez, çünkü
    kimliğin dönmesi ona bağlı tüm Faz 2 satırlarını (hedef/abonelik/kota) yetim
    bırakırdı. `email` de aynı gerekçeyle yalnızca INSERT'te yazılır: alternatif
    giriş kimliği bir profil kaydının yan etkisi olarak sessizce değişemez.
    """
    _ensure_db()
    profil_json = profil.model_dump_json()
    simdi = datetime.now().isoformat()

    with get_connection(conn) as _conn:
        account_id = kimlik_cozumle(_conn, kimlik)

        if not account_id:
            # Hesap yok: kimlik yeni satırın **hangi** kolonuna yazılacağına şekle
            # bakarak karar verilir. Eskiden kimlik ne olursa olsun `telefon`
            # kolonuna giderdi; bir e-posta bu yoldan geçtiğinde telefon kolonunda
            # e-posta taşıyan, `idx_profiles_email` tarafından korunmayan ve ikinci
            # bir kez kaydolunabilen bir hesap kalırdı.
            eposta_mi = "@" in str(kimlik)
            profil_olustur_db(
                kullanici_adi,
                profil,
                telefon=None if eposta_mi else kimlik,
                email=kimlik if eposta_mi else email,
                conn=_conn,
            )
            return

        cursor = _conn.cursor()
        # Yazmadan **önce** okunur: eski biyometriyi karşılaştırabileceğimiz tek an bu.
        cursor.execute(
            "SELECT profil_data FROM profiles WHERE account_id = ?", (account_id,)
        )
        onceki = cursor.fetchone()
        cursor.execute(
            """
            UPDATE profiles SET
                kullanici_adi = CASE WHEN ? != '' THEN ? ELSE kullanici_adi END,
                profil_data = ?,
                son_guncelleme = ?
            WHERE account_id = ?
            """,
            (kullanici_adi, kullanici_adi, profil_json, simdi, account_id),
        )
        # Kimlik çözüldüyse satır vardır; yoksa aradaki bir silme yarışını
        # sessizce yutup `commit()` etmek, çağırana profilin yazıldığını söylemek
        # olurdu. `sifre_hash_kaydet` ile aynı sözleşme: sessiz başarı yok.
        if cursor.rowcount == 0:
            raise ValueError("profil_kaydet_db: hesap guncellenemedi")
        # Plan §6.3 sözleşmesi: türetilmiş hedef, girdisi değiştiğinde yaşamaya devam
        # edemez. Yeni bir hesapta (onceki yok) geçersizleştirilecek bir şey de yok.
        if onceki:
            _bayatlayan_hedefleri_gecersizlestir(_conn, account_id, onceki[0], profil)
        _conn.commit()


class EpostaCakismasi(ValueError):
    """Yeni e-posta başka bir hesapta kayıtlı."""


def iletisim_guncelle_db(
    account_id: str,
    *,
    email: str | None = None,
    kullanici_adi: str | None = None,
    conn: sqlite3.Connection = None,
) -> dict:
    """E-posta ve/veya hesap adını günceller. Boş (None) alan değişmez; e-posta SİLİNEMEZ.

    Döner: `{"email_degisti": bool}`. E-posta başka hesaptaysa `EpostaCakismasi`.
    """
    _ensure_db()
    yeni_eposta = _eposta_normalize(email)
    with get_connection(conn) as _conn:
        if yeni_eposta:
            sahibi = kimlik_cozumle(_conn, yeni_eposta)
            if sahibi and sahibi != account_id:
                raise EpostaCakismasi("Bu e-posta adresi zaten kayıtlı.")
        mevcut = _conn.execute("SELECT email FROM profiles WHERE account_id = ?", (account_id,)).fetchone()
        if mevcut is None:
            raise ValueError("hesap bulunamadı")
        try:
            if yeni_eposta:
                _conn.execute("UPDATE profiles SET email = ? WHERE account_id = ?", (yeni_eposta, account_id))
            if kullanici_adi:
                _conn.execute("UPDATE profiles SET kullanici_adi = ? WHERE account_id = ?", (kullanici_adi, account_id))
            _conn.commit()
        except sqlite3.IntegrityError as exc:  # yarış: UNIQUE indeks
            _conn.rollback()
            raise EpostaCakismasi("Bu e-posta adresi zaten kayıtlı.") from exc
    return {"email_degisti": bool(yeni_eposta) and yeni_eposta != (mevcut[0] or "").lower()}
