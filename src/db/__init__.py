"""CureMenu Database Package.

Modular SQLite database layer organized by domain with connection management,
WAL mode, raw parameterization, and zero ORM overhead.
"""
from src.db.analytics import (
    analytics_delete_account_db,
    analytics_event_kaydet_db,
    analytics_retention_summary_db,
)
from src.db.artifacts import (
    artifact_getir,
    artifact_kaydet,
    artifact_sil,
)
from src.db.beta_admin import (
    beta_curebot_metadata,
    beta_distinct_telefonlar,
    beta_interactions_ara,
    beta_konusma_kayitlari,
    beta_modul_ozet,
    beta_zaman_serisi,
)
from src.db.billing import (
    KotaAsildi,
    abonelik_getir_db,
    abonelik_kaydet_db,
    etkin_tier,
    kota_durumu_db,
    kota_iade_et_db,
    kota_tuket_db,
    tier_limitleri,
)
from src.db.catalog import (
    dogrulanmis_tarifleri_getir,
    uzman_kurallari_getir,
)
from src.db.clinical import (
    klinik_karar_getir,
    klinik_karar_kaydet,
    klinik_kararlari_getir,
    klinik_kpi_getir,
)
from src.db.consent import (
    riza_ekle_db,
    riza_gecmisi_db,
    riza_guncel_durumlar_db,
)
from src.db.core import (
    _connect,
    _db_initialized,
    _ensure_db,
    get_connection,
    get_db,
    immediate_transaction,
    reset_db_state,
)
from src.db.dietitians import (
    danisan_daveti_olustur,
    danisan_onami_dogrula,
    danisan_onami_geri_al,
    danisan_onami_geri_al_by_consent_id,
    danisan_onami_kaydet,
    danisan_onami_ver,
    danisan_rizalari,
    diyetisyen_by_account_id,
    diyetisyen_danisan_sil,
    diyetisyen_danisanlari,
    diyetisyen_dogrulama_guncelle,
    diyetisyen_getir,
    diyetisyen_inceleme_bekleyenler,
    diyetisyen_kaydet,
    yetkili_durum_mu,
)
from src.db.goals import (
    hedef_gecersizlestir_db,
    hedef_getir_db,
    hedef_kaydet_db,
)
from src.db.logs import (
    etkilesim_logla,
    log_sayisi_getir_db,
    loglari_getir_db,
    son_sayfa_kayitlari,
)
from src.db.macros import (
    makro_ekle_db,
    makro_ozeti_db,
)
from src.db.media import (
    media_getir,
    media_kaydet,
)
from src.db.privacy import (
    account_export_db,
    account_memory_metadata_db,
    delete_account_relational_db,
    retention_summary_db,
)
from src.db.profiles import (
    account_id_cozumle,
    login_kimligi_by_account_id,
    profil_getir_by_account_db,
    profil_getir_db,
    profil_kaydet_db,
    profil_olustur_db,
    sifre_hash_getir,
    sifre_hash_kaydet,
)
from src.db.telemetry import (
    llm_usage_kaydet,
    llm_usage_ozet,
)
from src.db.tokens import (
    _refresh_jti_hash,
    refresh_token_jti_consume_db,
    refresh_token_jti_is_revoked_db,
)

__all__ = [
    # core
    "_connect",
    "get_db",
    "get_connection",
    "immediate_transaction",
    "_ensure_db",
    "_db_initialized",
    "reset_db_state",
    # profiles
    "profil_getir_db",
    "sifre_hash_getir",
    "sifre_hash_kaydet",
    "profil_kaydet_db",
    "profil_olustur_db",
    "account_id_cozumle",
    "login_kimligi_by_account_id",
    "profil_getir_by_account_db",
    # consent (Görev 21c)
    "riza_ekle_db",
    "riza_gecmisi_db",
    "riza_guncel_durumlar_db",
    # goals (Faz 2)
    "hedef_kaydet_db",
    "hedef_getir_db",
    "hedef_gecersizlestir_db",
    # billing (Faz 2)
    "KotaAsildi",
    "abonelik_getir_db",
    "abonelik_kaydet_db",
    "etkin_tier",
    "tier_limitleri",
    "kota_tuket_db",
    "kota_iade_et_db",
    "kota_durumu_db",
    # tokens
    "_refresh_jti_hash",
    "refresh_token_jti_is_revoked_db",
    "refresh_token_jti_consume_db",
    # logs
    "etkilesim_logla",
    "loglari_getir_db",
    "son_sayfa_kayitlari",
    "log_sayisi_getir_db",
    # analytics
    "analytics_event_kaydet_db",
    "analytics_delete_account_db",
    "analytics_retention_summary_db",
    # beta_admin
    "beta_modul_ozet",
    "beta_zaman_serisi",
    "beta_curebot_metadata",
    "beta_distinct_telefonlar",
    "beta_interactions_ara",
    "beta_konusma_kayitlari",
    # telemetry
    "llm_usage_kaydet",
    "llm_usage_ozet",
    # artifacts
    "artifact_kaydet",
    "artifact_getir",
    "artifact_sil",
    # dietitians
    "diyetisyen_kaydet",
    "diyetisyen_getir",
    "diyetisyen_by_account_id",
    "diyetisyen_dogrulama_guncelle",
    "diyetisyen_inceleme_bekleyenler",
    "danisan_onami_kaydet",
    "danisan_onami_geri_al",
    "danisan_onami_geri_al_by_consent_id",
    "danisan_onami_ver",
    "danisan_daveti_olustur",
    "danisan_onami_dogrula",
    "danisan_rizalari",
    "diyetisyen_danisanlari",
    "diyetisyen_danisan_sil",
    "yetkili_durum_mu",
    # catalog
    "uzman_kurallari_getir",
    "dogrulanmis_tarifleri_getir",
    # macros
    "makro_ekle_db",
    "makro_ozeti_db",
    # media
    "media_kaydet",
    "media_getir",
    # clinical
    "klinik_karar_kaydet",
    "klinik_karar_getir",
    "klinik_kararlari_getir",
    "klinik_kpi_getir",
    # privacy
    "account_export_db",
    "account_memory_metadata_db",
    "delete_account_relational_db",
    "retention_summary_db",
]
