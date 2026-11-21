# Veri Modelleri
from pydantic import BaseModel, BeforeValidator, Field, field_validator, model_validator
from enum import Enum   
from typing import Annotated, Literal, Optional, List, Dict
import uuid


_YAKINLIK_ALIASES = {
    "ogul": "ogul", "oğul": "ogul", "oğlu": "ogul",
    "kiz": "kiz", "kız": "kiz", "kızı": "kiz",
    "es": "es", "eş": "es", "eşim": "es",
    "anne": "anne", "annem": "anne", "baba": "baba", "babam": "baba",
    "kardes": "kardes", "kardeş": "kardes", "diger": "diger", "diğer": "diger",
    # Legacy/general child labels do not safely imply son or daughter.
    "cocuk": "diger", "çocuk": "diger",
}


def _normalize_yakinlik(value: object) -> str | None:
    if value is None or not str(value).strip():
        return None
    normalized = _YAKINLIK_ALIASES.get(str(value).strip().casefold())
    if normalized is None:
        raise ValueError("Geçersiz yakınlık değeri.")
    return normalized


Yakinlik = Annotated[Optional[str], BeforeValidator(_normalize_yakinlik)]


class Cinsiyet(str, Enum):
    ERKEK = "erkek"
    KADIN = "kadın"

class BeslenmeHedefi(str, Enum):
    GENEL = "Sağlıklı Yaşam"
    KILO_KONTROLU = "Kilo Kontrolü"
    YAG_YAKIMI = "Yağ Yakımı"
    KAS_KAZANIMI = "Kas Kazanımı"
    KALP_SAGLIGI = "Kalp Sağlığı"
    SINDIRIM = "Sindirim ve Bağırsak Sağlığı"
    ENERJI_PERFORMANS = "Enerji ve Performans"


class AktiviteDuzeyi(str, Enum):
    """Mifflin-St Jeor TDEE çarpanlarının beş standart kademesi.

    `BeslenmeHedefi` ile karıştırılmamalı: bu ne istediğin değil, ne harcadığın.
    Çarpanların kendisi `src/quality/metabolic.py` içinde adlandırılmış sabitlerde
    durur; burada yalnızca kademe adları vardır.
    """

    HAREKETSIZ = "hareketsiz"
    HAFIF = "hafif"
    ORTA = "orta"
    AKTIF = "aktif"
    COK_AKTIF = "cok_aktif"
    ASIRI_AKTIF = "asiri_aktif"


class KaloriHedefi(str, Enum):
    KILO_VER = "kilo_ver"
    KORU = "koru"
    KILO_AL = "kilo_al"
    KAS_KAZAN = "kas_kazan"


class KaloriHizi(str, Enum):
    HAFIF = "hafif"
    NORMAL = "normal"
    HIZLI = "hizli"


class KaloriFormAlanlari(BaseModel):
    """Profil formundaki kalori hesabı alanları. `aktivite_surumu=2`, seviyenin
    altı kademeli ölçekle seçildiğini söyler; yoksa eski beş kademe varsayılır."""

    aktivite_surumu: Optional[int] = Field(default=None, ge=1, le=2)
    kalori_hedefi: Optional[KaloriHedefi] = None
    kalori_hizi: Optional[KaloriHizi] = None


class SuTuketimi(str, Enum):
    """Günlük ortalama su tüketimi aralığı; yalnızca saklanır, karara girmez."""

    AZ_1L = "az_1l"
    L1_2 = "1_2l"
    L2_3 = "2_3l"
    FAZLA_3L = "fazla_3l"


class OgunDuzeni(str, Enum):
    IKI_OGUN = "2_ogun"
    UC_OGUN = "3_ogun"
    DEGISKEN = "degisken"


class YemekHazirlama(str, Enum):
    EVET = "evet"
    KISMEN = "kismen"
    HAYIR = "hayir"


_LISTE_ALAN_SINIRI = 20
_LISTE_OGE_SINIRI = 60


class YapilandirilmisProfilAlanlari(KaloriFormAlanlari):
    """Diyetisyen geri bildirimi (Görev 19): hepsi isteğe bağlı, istek modellerinde None = "gönderilmedi"
    (kayıtlı değer korunur). Takviyeler yalnız saklanır ve bağlama bilgi olarak geçer;
    intoleranslar Dikkat üretir, alerji (Kaçın) yoluna girmez."""

    takviyeler: Optional[list[str]] = None
    intoleranslar: Optional[list[str]] = None
    su_tuketimi: Optional[SuTuketimi] = None
    ogun_duzeni: Optional[OgunDuzeni] = None
    yemek_hazirlama: Optional[YemekHazirlama] = None

    @field_validator("takviyeler", "intoleranslar")
    @classmethod
    def _listeyi_temizle(cls, deger):
        if deger is None:
            return None
        temiz = [str(x).strip() for x in deger if str(x).strip()]
        if len(temiz) > _LISTE_ALAN_SINIRI or any(len(x) > _LISTE_OGE_SINIRI for x in temiz):
            raise ValueError("liste çok uzun")
        return list(dict.fromkeys(temiz))


class IstekProfilAlanlari(YapilandirilmisProfilAlanlari):
    """İstek modelleri için: intoleranslar yalnız seçim listesindeki id'leri kabul eder (Görev 20).
    Kayıtlı profil modeli (AileUyesi) bilerek gevşek kalır; eski serbest metin okunurken kırılmasın."""

    @field_validator("intoleranslar")
    @classmethod
    def _yalniz_listedeki(cls, deger):
        if deger is None:
            return None
        from src.rules.registry import load_intolerance_options
        gecerli = load_intolerance_options()
        gecersiz = [x for x in deger if x not in gecerli]
        if gecersiz:
            raise ValueError("intolerans listede yok; seçim listesinden seçin")
        return deger


class UygunlukDurumu(str, Enum):
    UYGUN = "uygun"
    DIKKATLI = "dikkatli"
    ONERILMEZ = "onerilmez"



class AileUyesi(YapilandirilmisProfilAlanlari):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    ad: str
    yas: int = Field(ge=1, le=100)
    cinsiyet: Cinsiyet
    yakinlik: Yakinlik = Field(default=None, description="Hesap sahibine göre normalize yakınlık")
    boy: int = Field(default=170, description="cm", ge=1, le=250)
    kilo: float = Field(default=70, description="kg", ge=1, le=200)
    tibbi_gecmis: Optional[str] = None
    hastaliklar: list[str] = Field(default_factory=list)
    alerjiler: list[str] = Field(default_factory=list)
    ilaclar: list[str] = Field(default_factory=list)
    hedef: str = Field(default=BeslenmeHedefi.GENEL.value, description="Beslenme amacı (Kilo verme, Kas vb.)")
    # Varsayılanı **bilerek None** — plandaki "varsayılan orta" önerisinden ayrılıyor.
    # `boy` 170'e, `kilo` 70'e düştüğü için bir varsayılan ile kullanıcının gerçekten
    # yazdığı değer birbirinden ayırt edilemez. `aktivite_duzeyi` Faz 2'de doğan tek
    # varsayılansız alan olduğundan, **dolu olması** biyometri formunun doldurulduğunun
    # tek deterministik kanıtıdır. Burada "orta" yazsaydık her eski profil kendini
    # onaylanmış sayar ve uydurma bir kalori hedefi görürdü (bkz. metabolic.py kapısı).
    aktivite_duzeyi: Optional[AktiviteDuzeyi] = Field(
        default=None, description="TDEE kademesi; boş ise hedef hesaplanmaz"
    )
    notlar: Optional[str] = None

class KullaniciProfili(BaseModel):
    ana_kullanici: Optional[AileUyesi] = None
    aile_uyeleri: list[AileUyesi] = Field(default_factory=list)

    def tum_uyeler(self) -> list[AileUyesi]:
        uyeler = []
        if self.ana_kullanici:
            uyeler.append(self.ana_kullanici)
        uyeler.extend(self.aile_uyeleri)
        return uyeler

    def aile_uyesi(self, uye_id: str) -> Optional[AileUyesi]:
        """Bu profile ait üyeyi döndürür; yoksa None (sahiplik = profilin kendi listesi)."""
        return next((u for u in self.aile_uyeleri if str(u.id) == str(uye_id)), None)


class HedefOzeti(BaseModel):
    """Metabolik hedefin istemciye dönen hâli.

    `hesaplanabilir=False` olduğunda sayı alanlarının **hepsi** None kalır; istemci
    "hesaplanamadı" ile "sıfır kalori" arasında karar vermek zorunda bırakılmaz.
    `engel_nedenleri` makine tarafından okunabilir kodlardır — kullanıcıya gösterilen
    Türkçe metin `src/messages.py` üzerinden üretilir, burada taşınmaz.
    """

    hesaplanabilir: bool
    engel_nedenleri: list[str] = Field(default_factory=list)
    bmr_kcal: Optional[float] = None
    tdee_kcal: Optional[float] = None
    hedef_kcal: Optional[float] = None
    protein_g: Optional[float] = None
    karbonhidrat_g: Optional[float] = None
    yag_g: Optional[float] = None
    aktivite_duzeyi: Optional[str] = None
    hedef_kodu: Optional[str] = None
    makro_profili: Optional[str] = None
    formul_versiyonu: Optional[str] = None
    updated_at: Optional[str] = None
    hiz_kodu: Optional[str] = None
    hedef_farki_kcal: Optional[float] = None
    alt_sinir_uygulandi: bool = False
    hiz_siniri_uygulandi: bool = False
    aktivite_kontrol_notu: bool = False
    # aktif | oneri (diyetisyen onayı bekliyor) | onaylandi
    onay_durumu: str = "aktif"
    hesap_zinciri: list[dict] = Field(default_factory=list)

class YemekUygunluk(BaseModel):
    yemek_id: str
    yemek_adi: str
    uygunluk: UygunlukDurumu
    aciklama: str
    uyari_detaylari: list[str] = Field(default_factory=list)
    skor: int = 0

# ── API İSTEK MODELLERİ ──

# Kasten gevşek bir e-posta deseni: amaç adresin teslim edilebilirliğini kanıtlamak
# değil, bariz çöpü ve enjeksiyon denemelerini sınırda kesmek. Katı RFC doğrulaması
# yeni bir bağımlılık (`email-validator`) gerektirir ve geçerli adresleri reddetmesi,
# kabul etmemesinden daha maliyetlidir.
_EMAIL_DESENI = r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"

class LoginRequest(BaseModel):
    """Giriş: telefon **veya** e-posta.

    Telefon zorunlu olmaktan çıktı ama kaybolmadı; ikisinden **biri** zorunludur.
    Hangisi gelirse gelsin `account_id_cozumle` aynı hesaba çıkar.
    """

    telefon: Optional[str] = Field(default=None, pattern=r"^(05\d{9}|5\d{9}|\+905\d{9})$", description="Türkiye standartlarında geçerli bir telefon numarası giriniz.")
    email: Optional[str] = Field(default=None, max_length=254, pattern=_EMAIL_DESENI, description="Telefon yerine kullanılabilecek e-posta adresi")
    sifre: str = Field(..., min_length=6, description="Kullanıcı şifresi")

    @model_validator(mode="after")
    def _kimlik_zorunlu(self):
        if not (self.telefon or self.email):
            raise ValueError("Giriş için telefon numarası veya e-posta adresi gereklidir.")
        return self

    @property
    def kimlik(self) -> str:
        """Kimlik çözümüne verilecek tek değer. Telefon gelmişse o önceliklidir."""
        return self.telefon or self.email or ""

class RegisterRequest(BaseModel):
    """Kayıt: telefon **veya** e-posta.

    Telefon artık zorunlu değil; ikisinden **biri** zorunludur -- `LoginRequest`
    ile aynı kural. JWT `sub` telefonu olan hesaplarda telefon olmaya devam eder,
    telefonu olmayanlarda e-postaya düşer (`login_kimligi_by_account_id`), yani
    telefonsuz hesap da oturum açabilir.

    Bu doğrulayıcı gevşerse `profil_olustur_db` hiçbir kimliğe çözülemeyen bir
    hesap açmaya çalışır; orada da ayrıca kırılır (iki kat savunma).
    """

    telefon: Optional[str] = Field(default=None, pattern=r"^(05\d{9}|5\d{9}|\+905\d{9})$", description="Türkiye standartlarında geçerli bir telefon numarası giriniz.")
    kullanici_adi: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-zÇçĞğİıÖöŞşÜü\s]+$", description="Kullanıcı adı sadece harflerden oluşmalı ve çok uzun olmamalıdır.")
    sifre: str = Field(..., min_length=6, description="Kullanıcı şifresi")
    email: Optional[str] = Field(default=None, max_length=254, pattern=_EMAIL_DESENI, description="Telefon yerine ya da onunla birlikte kullanılabilecek e-posta adresi")

    @model_validator(mode="after")
    def _kimlik_zorunlu(self):
        if not (self.telefon or self.email):
            raise ValueError("Kayıt için telefon numarası veya e-posta adresi gereklidir.")
        return self

    @property
    def kimlik(self) -> str:
        """Kimlik çözümüne verilecek tek değer. Telefon gelmişse o önceliklidir."""
        return self.telefon or self.email or ""


class IletisimGuncelleRequest(BaseModel):
    """Hesap iletişim/ad güncelleme (Görev 21b). Şifre doğrulaması zorunlu: e-posta hesap kurtarma anahtarıdır."""

    sifre: str = Field(..., min_length=6, max_length=256)
    email: Optional[str] = Field(default=None, max_length=254, pattern=_EMAIL_DESENI)
    kullanici_adi: Optional[str] = Field(default=None, min_length=2, max_length=40, pattern=r"^[A-Za-zÇçĞğİıÖöŞşÜü\s]+$")

    @model_validator(mode="after")
    def _en_az_bir_alan(self):
        if self.email is None and self.kullanici_adi is None:
            raise ValueError("E-posta veya ad gereklidir.")
        return self


class AccountDeletionRequest(BaseModel):
    sifre: str = Field(..., min_length=6, max_length=256)
    confirmation: Literal["DELETE"]

class SifreDegistirRequest(BaseModel):
    """Oturumlu şifre değiştirme: eski şifre + yeni şifre (kayıttaki politika: en az 6 karakter)."""
    eski_sifre: str = Field(..., min_length=1, max_length=256)
    yeni_sifre: str = Field(..., min_length=6, max_length=256)

    @model_validator(mode="after")
    def _farkli(self):
        if self.yeni_sifre == self.eski_sifre:
            raise ValueError("Yeni şifre eskisinden farklı olmalı.")
        return self


class SifreSifirlaRequest(BaseModel):
    """Admin destekli sıfırlama: e-posta + kod + yeni şifre (kayıttaki politika: en az 6 karakter)."""
    eposta: str = Field(..., max_length=254, pattern=_EMAIL_DESENI)
    kod: str = Field(..., min_length=8, max_length=40)
    yeni_sifre: str = Field(..., min_length=6, max_length=256)


class ProfilKaydetRequest(IstekProfilAlanlari):
    kullanici_adi: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-zÇçĞğİıÖöŞşÜü\s]+$")
    ad: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-zÇçĞğİıÖöŞşÜü\s]+$")
    yas: int = Field(..., ge=1, le=100)
    cinsiyet: Cinsiyet
    # `boy`/`kilo` varsayılanı **None** oldu: "gönderilmedi" ile "170 yazıldı" artık
    # ayırt edilebiliyor. Alanı yönetmeyen eski form (göndermiyor) kayıtlı değeri
    # korur, yeni form (gönderiyor) üzerine yazar. Varsayılan 170/70 bırakılsaydı
    # eski formun her kaydı kullanıcının gerçek boyunu sessizce ezerdi.
    boy: Optional[int] = Field(default=None, ge=1, le=250)
    kilo: Optional[float] = Field(default=None, ge=1, le=200)
    aktivite_duzeyi: Optional[AktiviteDuzeyi] = Field(
        default=None, description="TDEE kademesi; boş ise hedef hesaplanmaz"
    )
    hastaliklar: list[str] = Field(default_factory=list)
    alerjiler: list[str] = Field(default_factory=list)
    tibbi_gecmis: Optional[str] = None
    ilaclar: list[str] = Field(default_factory=list)
    hedef: str = BeslenmeHedefi.GENEL.value
    notlar: Optional[str] = Field(default=None, max_length=1000)

class AileUyesiEkleRequest(IstekProfilAlanlari):
    ad: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-zÇçĞğİıÖöŞşÜü\s]+$")
    yas: int = Field(..., ge=1, le=100)
    cinsiyet: Cinsiyet
    yakinlik: Yakinlik = Field(default=None)
    boy: Optional[int] = Field(default=None, ge=1, le=250)
    kilo: Optional[float] = Field(default=None, ge=1, le=200)
    aktivite_duzeyi: Optional[AktiviteDuzeyi] = Field(
        default=None, description="TDEE kademesi; boş ise hedef hesaplanmaz"
    )
    hastaliklar: list[str] = Field(default_factory=list)
    alerjiler: list[str] = Field(default_factory=list)
    tibbi_gecmis: Optional[str] = None
    ilaclar: list[str] = Field(default_factory=list)
    hedef: str = BeslenmeHedefi.GENEL.value
    notlar: Optional[str] = Field(default=None, max_length=1000)
    # KVKK aile beyanı (Görev 21c): yalnız /api/family/add okur; güncel sürüm kimliği gönderilir.
    aile_beyan_surumu: Optional[str] = Field(default=None, max_length=64)

class ChatRequest(BaseModel):
    mesaj: str
    kimin_icin: str = "kendim"
    history_context: Optional[str] = None
    conversation_id: Optional[str] = Field(
        default=None,
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    # A reference to an image already stored for this account, never the image
    # itself: the bytes stay server-side and are resolved by uid when a vision
    # tool runs. The pattern keeps a uid from carrying a path or a URL.
    image_uid: Optional[str] = Field(
        default=None,
        max_length=80,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    image_kind: Optional[Literal["fridge", "menu"]] = None

class HaftalikPlanRequest(BaseModel):
    kimin_icin: str = "kendim"
    is_regeneration: bool = False
    plan_style: str = Field(default="balanced", max_length=40)
    plan_preferences: list[str] = Field(default_factory=list, max_length=6)

class GeriBildirimRequest(BaseModel):
    yemek_adi: str = Field(..., min_length=1, max_length=500)
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)


class IlacTeyitRequest(BaseModel):
    """Görev 74 (T10): profildeki tanınmayan ilaç kaydını, önerilen etken maddeyle değiştirme teyidi (yalnız o üye)."""

    uye_id: str = Field(..., min_length=1, max_length=128)
    girilen_ad: str = Field(..., min_length=1, max_length=200)
    etken_madde: str = Field(..., min_length=1, max_length=200)


class OgunDurumuRequest(BaseModel):
    """Yemek adı bilerek taşınmaz: öğün plandaki yuvasıyla (gün, öğün) tanınır."""

    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    gun: int = Field(..., ge=0, le=13)
    ogun: str = Field(..., min_length=1, max_length=32, pattern=r"^[a-z_0-9]+$")
    # None → "girilmedi"ye geri al
    durum: Optional[Literal["yedim", "farkli", "yemedim"]] = None
    # "yedim" yazılırken aynı öğün için takip kaydı varsa: True = ikisi de ayrı, ikisi de sayılır.
    ek: bool = False

class OgunDegistirRequest(BaseModel):
    """Öğün içeriği bilerek taşınmaz: yalnız sunucunun ürettiği alternatifin kimliği gelir."""

    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    gun: int = Field(..., ge=0, le=13)
    ogun: str = Field(..., min_length=1, max_length=32, pattern=r"^[a-z_0-9]+$")
    alternatif_id: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ScanMenuRequest(BaseModel):
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    url: str = Field(..., min_length=4, max_length=2048)
    restoran_adi: Optional[str] = Field(default=None, max_length=120)

class ScanMenuImageRequest(BaseModel):
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    image_base64: str = Field(..., min_length=1, max_length=8_000_100)
    image_preview_base64: Optional[str] = Field(default=None, max_length=2_000_100)
    restoran_adi: Optional[str] = Field(default=None, max_length=120)

class ShoppingListRequest(BaseModel):
    plan_metni: str
    location_info: Optional[str] = None

class FridgeScanRequest(BaseModel):
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)
    image_base64: str = Field(..., min_length=1, max_length=8_000_100)
    image_preview_base64: str | None = Field(default=None, max_length=500_000)



# ── QUALITY ASSURANCE (QA) MODELLERİ ──
class StructuredCitation(BaseModel):
    source_id: str
    chunk_id: str
    title: str
    evidence_span: str
    page: Optional[int] = None

class AgentConfidence(BaseModel):
    model_confidence: float = Field(..., ge=0.0, le=1.0, description="LLM'in öznel güveni (0-1)")
    justification: str = Field(..., description="LLM'in bu güven skoruna dair gerekçesi")

class ExplainabilityLog(BaseModel):
    applied_rules: list[str] = Field(default_factory=list)
    applied_policies: list[str] = Field(default_factory=list)
    found_risks: list[str] = Field(default_factory=list)
    medical_guideline: str = "TBD"

class DenetleyiciKarari(BaseModel):
    guvenli_mi: bool
    uyari_mesaji: Optional[str] = None
    clinical_risk_level: str = Field(..., description="Low Risk, Medium Risk, High Risk, Emergency Referral")
    agent_confidence: AgentConfidence
    citations: list[StructuredCitation] = Field(default_factory=list)
    explainability: Optional[ExplainabilityLog] = None

class PlanActionRequest(BaseModel):
    action_type: Literal["recipe", "alternative", "snack"] = Field(..., description="'recipe', 'alternative' veya 'snack'")
    meal_text: str = Field(..., min_length=1, max_length=500, description="Aksiyon alınacak öğünün adı")
    plan_text: Optional[str] = Field(None, max_length=50_000, description="Mevcut haftalık plan metni (alternatif için)")
    kimin_icin: str = Field(default="kendim", min_length=1, max_length=128)


IngredientText = Annotated[str, Field(min_length=1, max_length=200)]


class StructuredMealRecommendation(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    ingredients: list[IngredientText] = Field(..., min_length=1, max_length=30)
    preparation: str = Field(default="", max_length=2000)
    portion: str = Field(default="", max_length=500)
    why_it_fits: str = Field(default="", max_length=1000)


class RecipeRecommendation(StructuredMealRecommendation):
    preparation: str = Field(..., min_length=2, max_length=2000)


class MealReplacement(BaseModel):
    eski: str = Field(..., min_length=1, max_length=500)
    yeni: str = Field(..., min_length=2, max_length=500)
    ingredients: list[IngredientText] = Field(..., min_length=1, max_length=30)


class AlternativeMealsPayload(BaseModel):
    degisen_ogunler: list[MealReplacement] = Field(..., min_length=1, max_length=8)


class SnackSuggestion(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    ingredients: list[str] = Field(..., min_length=1, max_length=20)
    preparation: str = Field(..., min_length=2, max_length=1000)
    why_it_fits: str = Field(..., min_length=2, max_length=1000)


class SnackSuggestionsPayload(BaseModel):
    snacks: list[SnackSuggestion] = Field(..., min_length=1, max_length=3)


# --- G4 menü sözleşmesi. LLM yalnız aday üretir; son sınıfı deterministik katman verir. ---
MenuSinifi = Literal["uygun", "teyit", "dikkatli", "dogrulanamadi", "kacin"]


class MenuYemegi(BaseModel):
    ad: str = Field(..., min_length=1, max_length=160, description="Yemeğin menüde yazan adı")
    malzemeler: list[str] = Field(
        default_factory=list, max_length=30,
        description="Her öğe tek malzeme, YALIN hâlde (ör. 'süt', 'tereyağı'; 'sütte' değil)",
    )
    malzeme_kaynagi: Literal["menude_yazan", "tahmin"] = Field(
        ..., description="menude_yazan: malzemeler menü metninde yazıyor; tahmin: yemek adından çıkarıldı",
    )
    sinif: Literal["uygun", "dikkatli", "kacin"]
    gerekce: str = Field(default="", max_length=300)


class MenuAnalizi(BaseModel):
    yemekler: list[MenuYemegi] = Field(default_factory=list, max_length=80)
    menu_okunamadi: bool = False


class MufettisIndirmesi(BaseModel):
    # Ada göre değil sıraya göre eşlenir: farklı yazılmış ad indirmeyi sessizce kaybettirirdi.
    sira: int = Field(..., ge=0, description="Listedeki yemeğin 'sira' değeri")
    sinif: Literal["dikkatli", "kacin"]


class MufettisKarari(BaseModel):
    """Müfettiş yalnız aşağı indirebilir: yukarı taşıma alanı şemada yoktur."""
    indirmeler: list[MufettisIndirmesi] = Field(default_factory=list, max_length=80)


class MenuSonucYemegi(BaseModel):
    ad: str
    sinif: MenuSinifi
    gerekce: str = ""
    malzemeler: list[str] = Field(default_factory=list)
    malzeme_kaynagi: Literal["menude_yazan", "tahmin"] = "tahmin"
    # Görev 62 K3 (D3, kurucu kabulü 13 Kas 2026): son seviyeyi kim BELİRLEDİ. "deterministik" = seviye deterministik
    # adayla aynı (model aynı ya da daha az temkinliyse de; "uygun" hariç); "mufettis"/"model" = LLM seviyeyi yükseltti.
    # Önceki anlam "modelin sınıfı değişti mi" idi; yükseltmeyen model kararı artık "model" değil "deterministik".
    kaynak: Literal["model", "mufettis", "deterministik"] = "model"
    garsona_sorular: list[str] = Field(default_factory=list)


class MenuSonucu(BaseModel):
    durum: Literal["tamam", "profil_dogrulanamadi", "okunamadi", "dogrulanamadi"] = "tamam"
    yemekler: list[MenuSonucYemegi] = Field(default_factory=list)
    tanimlanamayan_profil: list[str] = Field(default_factory=list)
    tanimlanamayan_ilac: list[str] = Field(default_factory=list)  # Görev 72 K3: tanimlanamayan_profil'in ilaç alt kümesi
    teknik_hata: bool = False  # Görev 74 (f): "dogrulanamadi" LLM şema hatasından mı (enjeksiyon/okunamadı beyanı değil)


class WeeklyPlanDay(BaseModel):
    day: str
    breakfast: str
    lunch: str
    dinner: str
    snacks: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    meal_details: dict[str, StructuredMealRecommendation] = Field(default_factory=dict)
    snack_details: list[StructuredMealRecommendation] = Field(default_factory=list)

class WeeklyPlan(BaseModel):
    days: list[WeeklyPlanDay]
    summary: str
    warnings: list[str] = Field(default_factory=list)
    confidence: dict = Field(default_factory=dict)


# Görev 84 A1-2: haftalık planın MODEL ÇIKTI şeması (response_schema). `WeeklyPlan`'daki serbest `dict`
# alanlar (meal_details, confidence) Gemini/EVREN şemasında ifade edilemez; burada sabit anahtarlı ve yalın
# tutulur. Model çıktısı yine `WeeklyPlan` ile doğrulanır (sıkı sınırlar orada).
class PlanOgunu(BaseModel):
    name: str
    ingredients: list[str]


class PlanOgunleri(BaseModel):
    breakfast: PlanOgunu
    lunch: PlanOgunu
    dinner: PlanOgunu


class PlanGunu(BaseModel):
    day: str
    breakfast: str
    lunch: str
    dinner: str
    snacks: list[str]
    notes: list[str]
    meal_details: PlanOgunleri
    snack_details: list[PlanOgunu]


class PlanGuveni(BaseModel):
    medical_risk: float


class PlanTaslagi(BaseModel):
    days: list[PlanGunu]
    summary: str
    warnings: list[str]
    confidence: PlanGuveni
