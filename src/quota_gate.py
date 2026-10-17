"""Kota kapısı: `bool` dönen veri katmanı ile HTTP 429 arasındaki ince çeviri katmanı.

`src/db/billing.py` bir **veritabanı** modülüdür: `kota_tuket_db` tek ifadelik atomik bir
UPDATE çalıştırır ve `rowcount == 1` sonucunu `bool` olarak döner. HTTP kavramları (durum
kodu, Türkçe gövde metni) oraya girmez. Bu dosya o `bool`'u ürün davranışına çevirir.

**Sıralama sözleşmesi (Operasyon 3.5 §3.1) — bu dosyanın var oluş nedeni:**

Kota tüketimi bir `Depends` değildir. Saf bir `Depends` handler gövdesinden **önce** çalışır;
yani kotası dolmuş bir kullanıcı, profilinde tanınmayan bir sağlık durumu varsa kendisine
gösterilmesi gereken klinik güvenlik mesajı (422) yerine bir fatura mesajı (429) görürdü.
Bu yüzden tüketim, çağrı yerinde **görünür tek bir satır** olarak durur:

    # 1) determinist klinik kapı (bedava)  -> 422
    # 2) kota kapısı (bu dosya)            -> 429
    # 3) LLM çağrısı (para burada harcanır)

Kapı, parası harcanmamış hiçbir isteğin kota yakmamasını sağlar.

**İade, kapının kapsamadığı yarıdır (Operasyon 4 §3).** Bu başlık bir zamanlar
kapının "tüm iade makinesini gereksiz kıldığını" söylüyordu; bu doğru değildi.
Kapı yalnızca sıranın *önünü* korur: LLM'e hiç gidilmeyen determinist bir yanıt
kota yakmaz. Sıranın *arkası* açıktı — kota commit edildikten sonra sağlayıcı 503
verirse ya da zaman aşımına uğrarsa kullanıcı bir hakkını ödemiş, karşılığında
hiçbir şey almamış olur.

İadenin tetikleyicisi istisna tipi değil, **yanıt durum kodudur**. Router'lar
sağlayıcı hatasını kendi gövdelerinde `except Exception` ile yakalayıp 503'ü
kendileri döndürüyor, dolayısıyla uygulama seviyesinde bir `exception_handler`
hiç ateşlenmezdi. 5xx, "kullanıcı hiçbir şey almadı" demenin uçlar arasında tek
biçimli ve gözlemlenebilir yoludur.

422 iade etmez ve bu ticari bir karardır: fail-closed bir 422, üretim artı en
fazla iki onarım denemesi demektir; para gerçekten harcanmıştır.
"""
import sqlite3
from contextvars import ContextVar
from dataclasses import dataclass

from src import saat
from src.llm_telemetry import gunluk_tavan_asildi_mi
from src.config import settings
from src.db.billing import (
    ISLEM_KOTA_ALANI,
    KotaAsildi,
    kota_durumu_db,
    kota_iade_et_db,
    kota_tuket_db,
)

# Uç nokta yolu -> kota işlemi. Tek doğruluk kaynağı: hangi ucun hangi hakkı yaktığı
# router gövdelerine dağılmış string'lerden değil, buradan okunur.
#
# Altı ucun `chat`'e bağlanması bir üründür, teknik bir kısayol değil: kullanıcının
# gözünde botla yazışmak da, bota menü okutmak da "asistanı kullanmak"tır.
UCNOKTA_KOTA_ISLEMI: dict[str, str] = {
    "/api/chat": "chat",
    "/api/scan-menu": "chat",
    "/api/scan-menu-image": "chat",
    "/api/fridge-scan": "chat",
    "/api/shopping-list": "chat",
    "/api/plan-action": "chat",
    "/api/weekly-plan": "plan",
    "/api/upload-health-record": "lab_scan",
}


@dataclass(frozen=True)
class KotaFisi:
    """Tüketilmiş tek bir kota biriminin makbuzu.

    `tuketim_ani` iadeyi kendi dönemine çiviler: araya dönem devri girdiyse
    `kota_iade_et_db` eşleşme bulamaz ve iade yapılmaz.
    """

    account_id: str
    islem: str
    tuketim_ani: str


# İstek başına fiş defteri. ContextVar'ın taşıdığı şey **değiştirilebilir bir
# listedir**, fişin kendisi değil: ara katman listeyi isteğin başında kurar, kapı
# uç nokta gövdesinin içinden ona ekleme yapar. Bağlam (context) kopyalansa bile
# kopya aynı liste nesnesini gösterdiği için ekleme ara katmandan görülür —
# ContextVar'a doğrudan `set` etmek bu garantiyi vermezdi.
_istek_fisleri: ContextVar[list[KotaFisi] | None] = ContextVar("kota_fisleri", default=None)


def istek_fis_defteri_ac() -> list[KotaFisi]:
    """İstek için boş bir fiş defteri kurar ve döner (ara katman çağırır)."""
    defter: list[KotaFisi] = []
    _istek_fisleri.set(defter)
    return defter


def iade_gerekir_mi(durum_kodu: int) -> bool:
    """Bu yanıt kullanıcıya hiçbir şey vermediyse True.

    Yalnızca 5xx. 4xx iade etmez: 422 fail-closed'dır (LLM çalıştı, para
    harcandı), 429 zaten kotanın kendisidir, 401/400 kapıya hiç ulaşmaz.
    """
    return durum_kodu >= 500


def kota_iade_et(fis: KotaFisi, conn: sqlite3.Connection = None) -> bool:
    """Fişteki birimi geri verir. Asla istisna fırlatmaz.

    İade bir telafi işlemidir: başarısız olması kullanıcının gördüğü hatayı
    ikinci bir hataya çeviremez. Sessiz kalması kabul edilebilir, ürün isteğini
    bozması değil.
    """
    try:
        return kota_iade_et_db(fis.account_id, fis.islem, fis.tuketim_ani, conn=conn)
    except Exception:
        return False


def istek_kotasini_iade_et() -> int:
    """Bu isteğin defterindeki tüm fişleri iade eder ve defteri boşaltır (ara katman aynı fişi ikinci kez iade etmez)."""
    defter = _istek_fisleri.get()
    if not defter:
        return 0
    iade = sum(1 for fis in list(defter) if kota_iade_et(fis))
    defter.clear()
    return iade


def tavan_hatasinda_iade_et() -> bool:
    """Hata günlük LLM harcama tavanındansa (Görev 28-2) kullanıcı hiçbir şey almamıştır: kota hakkını geri verir.

    Tavan cevabı 200 döner; ara katman yalnız 5xx'te iade ettiğinden iade burada, cevabı kuran yerde yapılır.
    """
    if not gunluk_tavan_asildi_mi():
        return False
    istek_kotasini_iade_et()
    return True


def kota_tuket_veya_reddet(
    account_id: str | None,
    islem: str,
    conn: sqlite3.Connection = None,
) -> KotaFisi | None:
    """Bir kota birimi tüketir; hak kalmadıysa `KotaAsildi` fırlatır.

    Dönen fiş iade içindir ve çağıranın onu kullanması **gerekmez** — ara katman
    fişi defterden okur. Sessizce dönmek yine "izin verildi" demektir, tek
    alternatif istisnadır; çağıranın bir `bool` kontrolünü unutup LLM'i yine de
    çağırması yapısal olarak imkânsız kalır.

    `account_id` çözülemediyse (None) kota **tüketilmez ve reddedilmez**. Kimlik sorunu
    kotanın işi değildir; kimlik kapısı `get_current_account_id` içinde 401 olarak kapanır.
    Burada sessizce geçmek, ölçülemeyen bir isteğe kapı açmaz: kimliksiz istek zaten
    dependency katmanında durdurulmuştur.
    """
    if islem not in ISLEM_KOTA_ALANI:
        # Yanlış yazılmış bir işlem adı sessizce "sınırsız hak" anlamına gelemez.
        raise ValueError(f"bilinmeyen kota islemi: {islem}")

    if not account_id:
        return None

    # Test modu: sayaç ne okunur ne yakılır, fiş yok (iade edilecek bir şey yok).
    # Yalnız kota atlanır; klinik kapı ve rate limit bu fonksiyonun dışındadır.
    if settings.QUOTA_BYPASS:
        return None

    an = saat.simdi()
    if kota_tuket_db(account_id, islem, conn=conn, simdi=an):
        fis = KotaFisi(account_id=account_id, islem=islem, tuketim_ani=an.isoformat())
        defter = _istek_fisleri.get()
        if defter is not None:
            defter.append(fis)
        return fis

    # Yalnızca reddedilen yolda ikinci bir okuma yapılır: kullanıcıya "ne zaman
    # yenilenecek" diyebilmek için gereken tarih başka yerde yok. Normal istek bu
    # maliyeti ödemez.
    durum = kota_durumu_db(account_id, conn=conn)
    raise KotaAsildi(
        islem=islem,
        limit=int(durum.get("limitler", {}).get(islem, 0)),
        tier=str(durum.get("tier", "")),
        sifirlanma_tarihi=durum.get("sifirlanma_tarihi"),
    )


def ucnokta_kotasi(yol: str) -> str | None:
    """Uç nokta yolunun bağlı olduğu kota işlemi; ölçülmeyen uçlar için None."""
    return UCNOKTA_KOTA_ISLEMI.get(yol)
