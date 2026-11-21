import os

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import ClassVar, List, Optional


_TRUTHY_VALUES = {"1", "true", "yes", "on"}
_REAL_USER_ENVIRONMENTS = {
    "prod",
    "production",
    "staging",
    "beta",
    "closed-beta",
    "closed_beta",
    "pilot",
}
# Görev 79: diyetisyen pilotu. Production ile AYNI doğrulama kapıları; tek fark EVREN yasağının kalkması
# ve davet listesinin zorunlu olması (`validate_startup_security`).
_PRODUCTION_BENZERI_ORTAMLAR = {"prod", "production", "staging", "pilot"}


def yayinci_izinli_mi(authority: str, izinli: str) -> bool:
    """`KAYNAK_YAYINCI_IZINLI` süzgeci: boş liste = hepsi; doluysa kaydın `authority` ilk sözcüğü listede olmalı."""
    izinli_kumesi = {parca.strip().casefold() for parca in (izinli or "").split(",") if parca.strip()}
    if not izinli_kumesi:
        return True
    sozcukler = str(authority or "").strip().casefold().split()
    return bool(sozcukler) and sozcukler[0] in izinli_kumesi
_LANGSMITH_ENABLE_ENV_KEYS = (
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
)
_LANGSMITH_HIDE_ENV_KEYS = (
    "LANGCHAIN_HIDE_INPUTS",
    "LANGCHAIN_HIDE_OUTPUTS",
    "LANGCHAIN_HIDE_METADATA",
    "LANGSMITH_HIDE_INPUTS",
    "LANGSMITH_HIDE_OUTPUTS",
    "LANGSMITH_HIDE_METADATA",
)


# RUNS_ENDPOINTS: replika yazımı, JSON içinde kendi API anahtarını taşır.
_LANGSMITH_KEY_ENV_KEYS = ("LANGCHAIN_API_KEY", "LANGSMITH_API_KEY", "LANGSMITH_RUNS_ENDPOINTS")
# `load_dotenv` çağıran dosyadan yukarı arar; kontrol cwd'ye değil proje köküne bakar.
_PROJE_ENV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def _is_truthy(value: object) -> bool:
    return str(value or "").strip().lower() in _TRUTHY_VALUES


def langsmith_kapali_dogrula(env_file: str = _PROJE_ENV) -> None:
    """LangSmith Görev 59'da kaldırıldı: tracing PHI'yi yurt dışı sunucuya kopyalar.

    `langsmith` langchain-core'un zorunlu alt bağımlılığıdır (kaldırılamaz); bu yüzden izleme
    bayrağı ya da API anahtarı gelirse başlatma REDDEDİLİR, hangi ortam olursa olsun.
    Öncelik pydantic-settings ile aynı: ortamda tanımlı değer (boş da olsa) `.env`'den önce gelir;
    `api.py` `.env`'i `load_dotenv` ile ortama yüklediği için dosyadaki değer de sayılır.
    Mesajda yalnız değişken ADI geçer, değer asla.
    """
    from dotenv import dotenv_values

    dosya = dotenv_values(env_file) if os.path.isfile(env_file) else {}

    def _deger(ad: str) -> str:
        return os.environ[ad] if ad in os.environ else (dosya.get(ad) or "")

    yasakli = [ad for ad in _LANGSMITH_ENABLE_ENV_KEYS if _is_truthy(_deger(ad))]
    yasakli += [ad for ad in _LANGSMITH_KEY_ENV_KEYS if _deger(ad).strip()]
    if yasakli:
        raise RuntimeError(
            "LangSmith Görev 59'da kaldırıldı (tracing sağlık verisini yurt dışı sunucuya kopyalar); "
            f"başlatma reddedildi. Ortamdan ve .env'den silin: {', '.join(yasakli)}"
        )
    # Paket yüklü kaldığı için ek önlem: sağlayıcı bayrakları kapalı, gövdeler gizli.
    for ad in _LANGSMITH_ENABLE_ENV_KEYS:
        os.environ[ad] = "false"
    for ad in _LANGSMITH_HIDE_ENV_KEYS:
        os.environ[ad] = "true"
    # langsmith ortam okumasını lru_cache'ler; daha önce yüklendiyse eski 'true' önbellekte kalmasın.
    import sys

    ls_utils = sys.modules.get("langsmith.utils")
    if ls_utils is not None:
        ls_utils.get_env_var.cache_clear()

class Settings(BaseSettings):
    """
    Uygulama genelindeki tüm ayarları ve ortam değişkenlerini (environment variables) yöneten sınıf.
    Uygulama başlarken Pydantic bu sınıfı ayağa kaldırır, eğer zorunlu olan değişkenler .env içinde yoksa
    uygulama patlar ve geliştiriciyi uyarır. Bu da canlıda (production) sürpriz hataları engeller.
    """
    # Veritabanı
    APP_ENV: str = "development"
    CUREMENU_DB_PATH: str = "healmenu.db"
    CUREMENU_DB_TIMEOUT: int = 30
    CUREMENU_DATABASE_URL: Optional[str] = None
    CUREMENU_DB_POOL_MIN: int = 2
    CUREMENU_DB_POOL_MAX: int = 10
    CUREMENU_DB_SSLMODE: Optional[str] = None
    CUREMENU_DB_SSLROOTCERT: Optional[str] = None
    CUREMENU_INSTANCE_COUNT: int = 1
    RATE_LIMIT_STORAGE_URI: Optional[str] = None
    DEBUG: bool = False
    ALLOWED_HOSTS: str = "localhost,127.0.0.1,testserver"
    TRUST_PROXY_HEADERS: bool = False
    # Test aşaması anahtarı: açıkken yalnız kota/tier limiti uygulanmaz.
    # config/tiers.json değişmez; anahtar kapanınca limitler aynen geri gelir.
    QUOTA_BYPASS: bool = False
    # "Bugün" bu saat diliminde hesaplanır (src/saat.py). Sunucu UTC'de koşsa da gün Türkiye'ye göre döner.
    APP_TZ: str = "Europe/Istanbul"

    # API Key'ler (canlıda .env ile doldurulmalı)
    GOOGLE_API_KEY: str
    # Geliştirme/sentetik test sağlayıcısı (Görev 76a): "auto" | "gemini" | "evren".
    # "auto": geliştirme ortamında EVREN_API_KEY doluysa EVREN, gerçek kullanıcı ortamında (prod/staging/beta) her zaman Gemini.
    LLM_PROVIDER: str = "auto"
    EVREN_API_KEY: Optional[str] = None
    EVREN_BASE_URL: str = "https://evren-llmapi.ssyz.org.tr/v1"
    EVREN_TEXT_MODEL: str = "gemma-4-31b"
    EVREN_FAST_MODEL: str = "gemma-4-31b"
    EVREN_MODEL_FALLBACKS: str = "qwen3.8-flash-next"
    # Backward compatible override. Leave empty to use role-specific model settings.
    GOOGLE_MODEL: Optional[str] = None
    GEMINI_TEXT_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_VISION_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_FAST_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_EVAL_MODEL: str = "gemini-3.5-flash"
    GEMINI_MODEL_FALLBACKS: str = "gemini-3.5-flash,gemini-2.5-flash"

    # Sağlayıcı çağrısının üst sınırları. İkisi de istemci kütüphanesinin
    # varsayılanını (`timeout=None`, `max_retries=6`) bilinçli olarak daraltır.
    #
    # Sınırsız zaman aşımı tek bir asılı bağlantıyı donmuş bir sunucuya çevirir:
    # dağıtım `--workers 1` ile koşuyor ve ölçülen uçlar `async def` içinden
    # senkron `invoke` çağırıyor, yani asılı çağrı olay döngüsünü bloke eder.
    # Altı yeniden deneme ise bir sağlayıcı kesintisini altıya katlayıp kesintinin
    # üzerine yük bindirir; iki deneme geçici bir hatayı toparlamaya yeter.
    LLM_TIMEOUT_SECONDS: int = 45
    LLM_MAX_RETRIES: int = 2
    # Görev 25c: /api/chat isteğinin toplam üst süresi (sn). Aşımda niyete uygun nötr cevap döner.
    CHAT_TOPLAM_SURE_SN: float = 30.0
    # Görev 84 A1-3: üretim (grafik/doğal yol/araç döngüsü) bu kadar süreyi çıkış denetimine bırakır; denetim son tarihe
    # sığmazsa metin istemciye gitmez (fail-closed). Çıkış denetimi ayrıştırma + ≤2 yeniden yazım çağrısı yapabilir.
    CHAT_CIKIS_REZERV_SN: float = 6.0
    # Görev 50b: sohbet mesajı/taslağı yapılandırılmış ayrıştırma çağrısının üst süresi (sn); aşım = ayrıştırılamadı.
    # Gemini istemcisinin asgari zaman aşımı 10 sn (llm.ASGARI_ZAMAN_ASIMI_SN): daha kısa bekleme, arka planda süren
    # çağrıyı durdurmaz. Ölçüm (20 mesaj): p50 1,3 sn, p95 3,1 sn; soğuk başlangıç ~6 sn.
    SOHBET_AYRISTIRMA_SURE_SN: float = 10.0
    TAVILY_API_KEY: Optional[str] = None
    # LangSmith alanları yok (Görev 59): bkz. `langsmith_kapali_dogrula`.

    # CORS Ayarları
    CORS_ORIGINS: str = "*"

    # JWT Güvenlik Ayarları
    JWT_SECRET_KEY: Optional[str] = None
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CUREMENU_COOKIE_SECURE: Optional[bool] = None

    # Chroma / log
    CHROMA_PERSIST_DIR: str = "./chroma_db"
    CUREMENU_RETENTION_DAYS: int = 365
    # Product analytics is first-party, opt-in, and isolated from clinical logs.
    CUREMENU_ANALYTICS_ENABLED: bool = False
    CUREMENU_ANALYTICS_RETENTION_DAYS: int = 365  # 12 ay (Görev 21b)
    # Günlük saklama işi uygulama içinde koşar (Render cron diske erişemez). Varsayılan kapalı: testler/yerel.
    CUREMENU_RETENTION_SCHEDULER: bool = False
    # Günlük SQLite kopyası (son 7 gün, `<db dizini>/backups`). Varsayılan kapalı: testler/yerel; canlıda render.yaml açar.
    CUREMENU_DB_BACKUP_SCHEDULER: bool = False
    CUREMENU_ANALYTICS_HASH_KEY: Optional[str] = None
    CUREMENU_ANALYTICS_ADMIN_TOKEN: Optional[str] = None
    # Kapalı beta (Görev 28-2): doluysa yalnız bu e-postalar kayıt olabilir (virgüllü). Boşsa kayıt açık (dev).
    BETA_DAVETLI_EPOSTALAR: str = ""
    # Resmî kanıt kurulumunda yalnız bu yayıncıların kaynakları indirilir/kurulur (virgüllü, `authority` ilk sözcüğü; Görev 79).
    # Boş = hepsi (bugünkü davranış). Pilot sunucusunda "FDA"; lisans netleşince boşaltılır.
    KAYNAK_YAYINCI_IZINLI: str = ""
    # Genel günlük LLM harcama tavanı (USD, APP_TZ günü; Görev 28-2). 0 = tavan yok (dev/test); canlıda render.yaml 2.0 verir.
    GUNLUK_LLM_TAVAN_USD: float = 0.0
    # Aboneliği olmayan hesabın kota katmanı (config/tiers.json). Boş/tanımsız = "free". Kapalı betada render.yaml "beta" verir.
    CUREMENU_VARSAYILAN_TIER: str = ""
    # Hukuki metinlerdeki {{ALAN}} yer tutucuları (docs/legal/*.md). Geliştirmede köşeli parantezli
    # yer tutucu görünür; gerçek kullanıcı ortamında boş/yer tutucu değerle uygulama AÇILMAZ.
    LEGAL_CONTROLLER_NAME: str = "[VERİ SORUMLUSU ADI]"
    LEGAL_CONTROLLER_ADDRESS: str = "[VERİ SORUMLUSU ADRESİ]"
    LEGAL_CONTACT_EMAIL: str = "[İLETİŞİM E-POSTASI]"
    # Giriş sayfasındaki "Şifreni mi unuttun? Bize yaz: ..." metni (Görev 28-3); yasal alanlarla AYNI kapı: üretimde boş/yer tutucu olamaz.
    DESTEK_ILETISIM: str = "[DESTEK İLETİŞİMİ]"
    HOSTING_PROVIDER: str = "[BARINDIRMA SAĞLAYICISI]"
    HOSTING_COUNTRY: str = "[BARINDIRMA ÜLKESİ]"
    AI_TRANSFER_REGION: str = "[YAPAY ZEKÂ AKTARIM ÜLKE/BÖLGESİ]"
    AI_TRANSFER_BASIS: str = "[GEMİNİ AKTARIM DAYANAĞI]"
    # Saklama süreleri (avukat onayı bekler); aydınlatma metnine yazılır.
    LEGAL_ACCOUNT_DELETE_DAYS: int = 30
    LEGAL_LOG_RETENTION_DAYS: int = 90
    LEGAL_ANALYTICS_RETENTION_MONTHS: int = 12
    CLINICAL_RAG_COLLECTION: str = "klinik_kutuphane_v2"
    CLINICAL_OFFICIAL_RAG_COLLECTION: str = "clinical_official_evidence_v1"
    EMBEDDINGS_LOCAL_ONLY: bool = True
    LOG_LEVEL: str = "INFO"
    ENABLE_NEMO_GUARDRAILS: bool = False
    # CureBot v2 (Görev 25d): varsayılan KAPALI; kapalıyken /api/chat/v2 404 döner. v1 merdiveni bayraktan etkilenmez.
    CUREBOT_V2: bool = False
    CUREBOT_V2_MAX_ARAC_ADIMI: int = 4
    # Görev 74 Aşama 1 (kurucu kararı 15 Kas 2026): hibrit karar katmanı, varsayılan AÇIK. Kapalıyken `src/hibrit` hiç
    # çağrılmaz ve davranış Aşama 0 ile birebir aynı (tests/test_hibrit_74.py T1). Tek anahtar, kısmi aç/kapa yok.
    HIBRIT_KATMAN: bool = True

    # Kalori hesabı güvenlik sınırları. GEÇİCİ varsayılanlar — diyetisyen onayına kadar.
    KALORI_ALT_SINIR_KADIN_KCAL: float = 1200.0
    KALORI_ALT_SINIR_ERKEK_KCAL: float = 1500.0
    HAFTALIK_KILO_DEGISIM_SINIRI_KG: float = 1.0
    KILO_AL_FAZLASI_HAFIF_KCAL: float = 250.0
    KILO_AL_FAZLASI_NORMAL_KCAL: float = 500.0
    KILO_AL_FAZLASI_HIZLI_KCAL: float = 750.0
    KAS_KAZAN_FAZLASI_HAFIF_KCAL: float = 150.0
    KAS_KAZAN_FAZLASI_NORMAL_KCAL: float = 250.0
    KAS_KAZAN_FAZLASI_HIZLI_KCAL: float = 400.0

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins_list(self) -> List[str]:
        """CORS stringini listeye çeviren yardımcı özellik"""
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_hosts_list(self) -> List[str]:
        return [host.strip() for host in self.ALLOWED_HOSTS.split(",") if host.strip()]

    @property
    def beta_davetli_epostalar(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.BETA_DAVETLI_EPOSTALAR.split(",") if e.strip())

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() in _PRODUCTION_BENZERI_ORTAMLAR

    @property
    def is_real_user_environment(self) -> bool:
        return self.APP_ENV.strip().lower() in _REAL_USER_ENVIRONMENTS

    @property
    def evren_yasak(self) -> bool:
        """EVREN gerçek kullanıcı ortamında yasaktır; tek istisna `pilot` (kurgu veri, Görev 79)."""
        return self.is_real_user_environment and self.APP_ENV.strip().lower() != "pilot"

    LEGAL_TEXT_FIELDS: ClassVar[tuple[str, ...]] = (
        "LEGAL_CONTROLLER_NAME",
        "LEGAL_CONTROLLER_ADDRESS",
        "LEGAL_CONTACT_EMAIL",
        "DESTEK_ILETISIM",
        "HOSTING_PROVIDER",
        "HOSTING_COUNTRY",
        "AI_TRANSFER_REGION",
        "AI_TRANSFER_BASIS",
    )

    def legal_placeholder_fields(self) -> list[str]:
        """Boş ya da köşeli parantezli yer tutucu kalmış hukuki alanların adları."""
        eksik = []
        for ad in self.LEGAL_TEXT_FIELDS:
            deger = str(getattr(self, ad, "") or "").strip()
            if not deger or "[" in deger or "]" in deger or "{{" in deger:
                eksik.append(ad)
        return eksik

    @property
    def jwt_secret_key(self) -> str:
        if self.JWT_SECRET_KEY:
            return self.JWT_SECRET_KEY
        if self.is_production:
            raise ValueError("JWT_SECRET_KEY must be set in production.")
        return "curemenu_local_dev_secret_do_not_use_in_production"

    def __repr_args__(self):
        """Bağlantı dizesi (parola içerebilir) repr/log çıktısına girmez."""
        return [(ad, deger) for ad, deger in super().__repr_args__() if ad != "CUREMENU_DATABASE_URL"]

    def validate_startup_security(self) -> None:
        """Fail fast for unsafe production configuration."""
        langsmith_kapali_dogrula()
        if not self.GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY must be set.")
        if self.CUREMENU_INSTANCE_COUNT < 1:
            raise ValueError("CUREMENU_INSTANCE_COUNT must be at least 1.")
        if self.CUREMENU_RETENTION_DAYS < 1:
            raise ValueError("CUREMENU_RETENTION_DAYS must be at least 1.")
        if self.CUREMENU_ANALYTICS_RETENTION_DAYS < 1:
            raise ValueError("CUREMENU_ANALYTICS_RETENTION_DAYS must be at least 1.")
        if self.CUREMENU_DATABASE_URL is not None and self.CUREMENU_DATABASE_URL.strip():
            if not self.CUREMENU_DATABASE_URL.strip().lower().startswith(
                ("postgresql://", "postgres://", "postgresql+psycopg://")
            ):
                raise ValueError("CUREMENU_DATABASE_URL must be a postgresql:// URL.")
        if not 1 <= self.CUREMENU_DB_POOL_MIN <= self.CUREMENU_DB_POOL_MAX:
            raise ValueError("CUREMENU_DB_POOL_MIN/MAX must satisfy 1 <= min <= max.")
        if self.CUREMENU_DB_SSLMODE not in {None, "disable", "allow", "prefer", "require", "verify-ca", "verify-full"}:
            raise ValueError("CUREMENU_DB_SSLMODE is not a valid libpq sslmode.")
        if self.CUREMENU_ANALYTICS_ENABLED and not self.CUREMENU_ANALYTICS_HASH_KEY:
            raise ValueError("CUREMENU_ANALYTICS_HASH_KEY must be set when analytics is enabled.")
        if self.is_production:
            if not self.JWT_SECRET_KEY:
                raise ValueError("JWT_SECRET_KEY must be set in production.")
            if self.JWT_SECRET_KEY == "curemenu_local_dev_secret_do_not_use_in_production":
                raise ValueError("JWT_SECRET_KEY must not use the development default in production.")
            if "*" in self.cors_origins_list:
                raise ValueError("CORS_ORIGINS must be explicit in production.")
            if self.CUREMENU_COOKIE_SECURE is not True:
                raise ValueError("CUREMENU_COOKIE_SECURE must be true in production.")
            if self.DEBUG:
                raise ValueError("DEBUG must be false in production.")
            if not self.allowed_hosts_list or "*" in self.allowed_hosts_list:
                raise ValueError("ALLOWED_HOSTS must be explicit in production.")
            if set(self.allowed_hosts_list) == {"localhost", "127.0.0.1", "testserver"}:
                raise ValueError("ALLOWED_HOSTS must be configured for production hosts.")
            if self.postgres_kullaniliyor:
                if self.CUREMENU_DB_SSLMODE not in {"verify-full", "verify-ca"}:
                    raise ValueError("CUREMENU_DB_SSLMODE must be verify-full or verify-ca in production.")
            elif self.CUREMENU_DB_PATH.strip() in {"", "healmenu.db"}:
                raise ValueError("CUREMENU_DB_PATH must be explicit in production.")
            if self.CUREMENU_INSTANCE_COUNT > 1:
                if not str(self.RATE_LIMIT_STORAGE_URI or "").strip():
                    raise ValueError(
                        "RATE_LIMIT_STORAGE_URI is required for multi-instance production deployments."
                    )
                if not self.postgres_kullaniliyor:
                    raise ValueError(
                        "Multi-instance production is not supported while CureMenu uses SQLite."
                    )
        if self.APP_ENV.strip().lower() == "pilot" and not self.beta_davetli_epostalar:
            raise ValueError("Pilot modunda BETA_DAVETLI_EPOSTALAR dolu olmalı; boşsa kayıt herkese açık kalır.")
        if self.is_real_user_environment:
            if self.evren_yasak and self.LLM_PROVIDER.strip().lower() == "evren":
                raise ValueError("Gerçek kullanıcı ortamında EVREN sağlayıcısı kullanılamaz; ücretli Gemini gereklidir.")
            eksik = self.legal_placeholder_fields()
            if eksik:
                raise ValueError(
                    "Hukuki metin alanları doldurulmadan gerçek kullanıcı ortamı açılamaz: "
                    + ", ".join(eksik)
                )

    @property
    def postgres_kullaniliyor(self) -> bool:
        return bool((self.CUREMENU_DATABASE_URL or "").strip())

    @property
    def evren_aktif(self) -> bool:
        """Yalnız geliştirme/sentetik test ortamında açık; gerçek kullanıcı ortamında asla EVREN çalışmaz."""
        if self.evren_yasak:
            return False
        secim = self.LLM_PROVIDER.strip().lower()
        has_key = bool((self.EVREN_API_KEY or "").strip())
        return secim == "evren" or (secim == "auto" and has_key)

    @property
    def fast_model_name(self) -> str:
        return self.EVREN_FAST_MODEL if self.evren_aktif else self.GEMINI_FAST_MODEL

    @property
    def text_model_name(self) -> str:
        """Primary text model with old GOOGLE_MODEL override support."""
        if self.evren_aktif:
            return self.EVREN_TEXT_MODEL
        return self.GOOGLE_MODEL or self.GEMINI_TEXT_MODEL

    @property
    def plan_model_secimi(self) -> dict:
        """Haftalık plan görevinin model seçimi (Görev 84 A1-2).

        EVREN açıkken (yalnız geliştirme/pilot) plan 80-150 sn sürüyor ve uç noktanın 55 sn sınırına sığmıyor;
        o zaman plan yalnız Gemini zincirine gider (EVREN'e düşmez). Sohbet gibi kısa işler `LLM_PROVIDER`'a göre
        kalır. EVREN kapalıysa (prod/staging/beta ya da Gemini seçili) boş döner: davranış değişmez.
        """
        if not self.evren_aktif:
            return {}
        zincir: list[str] = []
        for model in (self.GOOGLE_MODEL or self.GEMINI_TEXT_MODEL, *(m.strip() for m in (self.GEMINI_MODEL_FALLBACKS or "").split(","))):
            if model and model not in zincir:
                zincir.append(model)
        return {"preferred_model": zincir[0], "fallback_models": zincir}

    @property
    def model_fallback_list(self) -> List[str]:
        """Deduplicated active provider fallback chain."""
        if self.evren_aktif:
            candidates = [
                self.EVREN_TEXT_MODEL,
                self.EVREN_FAST_MODEL,
                *(item.strip() for item in (self.EVREN_MODEL_FALLBACKS or "").split(",") if item.strip()),
            ]
        else:
            candidates = [
                self.text_model_name,
                self.GEMINI_VISION_MODEL,
                self.GEMINI_FAST_MODEL,
                self.GEMINI_EVAL_MODEL,
                *(item.strip() for item in (self.GEMINI_MODEL_FALLBACKS or "").split(",") if item.strip()),
            ]

        result: list[str] = []
        for candidate in candidates:
            if candidate and candidate not in result:
                result.append(candidate)
        return result

    @property
    def fast_model_fallback_list(self) -> List[str]:
        """Ayrıştırıcı yedek zinciri (Görev 76a B.3): pahalı eval modeline çıkmadan hızlı yedek dener."""
        if self.evren_aktif:
            candidates = [self.EVREN_FAST_MODEL, *self.model_fallback_list]
        else:
            candidates = [
                self.GEMINI_FAST_MODEL,
                *(m for m in self.model_fallback_list if m != self.GEMINI_EVAL_MODEL),
            ]
        result: list[str] = []
        for candidate in candidates:
            if candidate and candidate not in result:
                result.append(candidate)
        return result

# Uygulama ayağa kalkarken konfigürasyon bir kez oluşturulur (Singleton).
settings = Settings()
langsmith_kapali_dogrula()
