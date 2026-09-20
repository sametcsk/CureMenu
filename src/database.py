"""
CureMenu — Veritabanı Katmanı Façade (Re-export)

Geriye dönük tam uyumluluk (backward compatibility) için tüm veritabanı fonksiyonlarını
ve yardımcılarını `src.db` altındaki domain modüllerinden re-export eder.
"""
from src.db import (
    _connect,
    _db_initialized,
    _ensure_db,
    _refresh_jti_hash,
    account_export_db,
    account_memory_metadata_db,
    analytics_delete_account_db,
    analytics_event_kaydet_db,
    analytics_retention_summary_db,
    artifact_getir,
    artifact_kaydet,
    artifact_sil,
    beta_curebot_metadata,
    beta_distinct_telefonlar,
    beta_interactions_ara,
    beta_konusma_kayitlari,
    beta_modul_ozet,
    beta_zaman_serisi,
    danisan_onami_geri_al,
    danisan_onami_kaydet,
    delete_account_relational_db,
    diyetisyen_danisanlari,
    diyetisyen_getir,
    diyetisyen_kaydet,
    dogrulanmis_tarifleri_getir,
    etkilesim_logla,
    get_connection,
    get_db,
    icd11_cache_get,
    icd11_cache_set,
    klinik_karar_getir,
    klinik_karar_kaydet,
    klinik_kararlari_getir,
    klinik_kpi_getir,
    llm_usage_kaydet,
    llm_usage_ozet,
    log_sayisi_getir_db,
    loglari_getir_db,
    makro_ekle_db,
    makro_ozeti_db,
    media_getir,
    media_kaydet,
    profil_getir_db,
    profil_kaydet_db,
    refresh_token_jti_consume_db,
    refresh_token_jti_is_revoked_db,
    reset_db_state,
    retention_summary_db,
    sifre_hash_getir,
    sifre_hash_kaydet,
    son_sayfa_kayitlari,
    uzman_kurallari_getir,
)

__all__ = [
    # core
    "_connect",
    "get_db",
    "get_connection",
    "_ensure_db",
    "_db_initialized",
    "reset_db_state",
    # profiles
    "profil_getir_db",
    "sifre_hash_getir",
    "sifre_hash_kaydet",
    "profil_kaydet_db",
    # tokens
    "_refresh_jti_hash",
    "refresh_token_jti_is_revoked_db",
    "refresh_token_jti_consume_db",
    # logs
    "etkilesim_logla",
    "loglari_getir_db",
    "son_sayfa_kayitlari",
    "log_sayisi_getir_db",
    # icd11
    "icd11_cache_get",
    "icd11_cache_set",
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
    "danisan_onami_kaydet",
    "danisan_onami_geri_al",
    "diyetisyen_danisanlari",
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
