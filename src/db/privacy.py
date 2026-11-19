"""KVKK / privacy lifecycle, export, deletion, and retention operations."""
from datetime import datetime
import json
import logging
import sqlite3

from src.db.core import _ensure_db, kimlik_cozumle, get_connection
from src.db.logs import loglari_getir_db
from src.db.telemetry import geri_bildirim_export_db, geri_bildirim_hesap_sil
from src.llm_telemetry import anonymize_account

logger = logging.getLogger("healmenu.db.privacy")

# KVKK sınıflandırma kaydı: şemadaki HER tablo burada bir sınıfa bağlanır.
# `tests/test_kvkk_siniflandirma.py` şemayı tarar; kaydı olmayan tablo testi
# kırmızıya çevirir. Yeni tablo ekleyen kişi böylece "bu veri dışa aktarılıp
# silinecek mi?" sorusunu cevaplamadan geçemez.
#   export_sil  : dışa aktarmada `anahtar` altında yer alır ve hesap silinince gider
#   sadece_sil  : dışa aktarılmaz (gerekçesi yazılı) ama hesap silinince gider
#   haric       : hesaba bağlı kişisel veri değil; gerekçesi yazılı
EXPORT_SIL, SADECE_SIL, HARIC = "export_sil", "sadece_sil", "haric"
KVKK_TABLO_SINIFI: dict[str, tuple[str, str | None, str]] = {
    "profiles": (EXPORT_SIL, "profile", "Hesabın kendisi: profil, hastalık, alerji, ilaç."),
    "interaction_logs": (EXPORT_SIL, "interactions", "Kullanıcının sohbet ve istek geçmişi."),
    "clinical_decisions": (EXPORT_SIL, "clinical_decisions", "Kullanıcıya verilen karar kayıtları."),
    "decision_events": (EXPORT_SIL, "decision_events", "Karar kayıtlarının olay izi; `decision_id` üzerinden hesaba bağlı."),
    "daily_macros": (EXPORT_SIL, "daily_macros", "Kullanıcının günlük makro kayıtları."),
    "saved_artifacts": (EXPORT_SIL, "saved_artifacts", "Kullanıcının kayıtlı planı ve raporları."),
    "media_assets": (EXPORT_SIL, "media_assets", "Kullanıcının yüklediği görüntüler (menü fotoğrafı, lab raporu, diploma)."),
    "user_goals": (EXPORT_SIL, "user_goals", "Hesaplanan kalori ve makro hedefi."),
    "meal_status": (EXPORT_SIL, "meal_status", "Öğün yedim/yemedim işaretleri."),
    "budget_items": (EXPORT_SIL, "budget_items", "Kullanıcının günlük bütçeye eklediği atıştırmalık/plan dışı kalemler."),
    "budget_suggestions": (EXPORT_SIL, "budget_suggestions", "Kullanıcıya sunulan porsiyon/yemek önerileri ve uygulanma durumu."),
    "budget_portions": (EXPORT_SIL, "budget_portions", "Onaylanan porsiyon küçültme oranları (plan slotuna bağlı)."),
    "budget_habits": (EXPORT_SIL, "budget_habits", "Kullanıcının onayladığı alışkanlıklar (ör. sabah kahvesi)."),
    "budget_overrides": (EXPORT_SIL, "budget_overrides", "Diyetisyenin hesaba özel günlük besin sınırı değerleri."),
    "users_premium": (EXPORT_SIL, "subscription", "Abonelik durumu; ödeme sağlayıcı referansları bilerek dışarıda."),
    "user_quotas": (EXPORT_SIL, "quotas", "Kullanım kotası sayaçları."),
    "dietitian_clients": (EXPORT_SIL, "dietitian_consents", "Danışan olarak verilen rıza kayıtları; diyetisyen olarak alınanlar diyetisyen kaydıyla birlikte silinir."),
    "dietitians": (EXPORT_SIL, "dietitian_profile", "Hesap bir diyetisyen kaydıysa ad, durum ve diploma özeti."),
    "consent_records": (EXPORT_SIL, "consent_history", "KVKK rıza geçmişi (tür, sürüm, verildi/geri alındı, zaman). Hesap silinince gider; ispat yükü için saklama avukata sorulacak (Görev 21c)."),
    "mesaj_geri_bildirim": (EXPORT_SIL, "message_feedback", "Cevap başına 👍/👎 ve sabit neden (serbest metin YOK); kimlik HMAC ile takma adlı, hesap silinince gider, 12 ay saklanır."),
    "sifre_sifirlama": (SADECE_SIL, None, "Admin destekli şifre sıfırlama kodunun HMAC'i, süresi ve deneme sayacı (kodun kendisi saklanmaz). Dışa aktarılmaz; hesap silinince gider, süresi dolan satırlar saklama işiyle temizlenir."),
    "analytics_events": (SADECE_SIL, None, "Takma kimlikli ürün analitiği; hesap silinirken `analytics_delete_account_db` siler. Dışa aktarma ham takma kimliği çoğaltırdı."),
    "llm_usage": (SADECE_SIL, None, "Yalnız sayaç ve metrik (sıfır-PHI telemetri); kimlik HMAC ile TAKMA ADLIDIR (anonim değil, anahtar sunucuda). Hesap silinirken `llm_usage_hesap_sil_db` siler, 12 ay saklanır."),
    "revoked_refresh_tokens": (HARIC, None, "Yalnız token özeti ve son kullanma anı; hesap kimliği içermez, süresi dolunca temizlenir."),
    "core_foods": (HARIC, None, "Besin kataloğu; kullanıcı verisi değil."),
    "verified_recipes": (HARIC, None, "Doğrulanmış tarif kataloğu; kullanıcı verisi değil."),
    "expert_rules": (HARIC, None, "Uzman kural kataloğu; kullanıcı verisi değil."),
    "icd11_cache": (HARIC, None, "Dış sözlük önbelleği; kullanıcı verisi değil."),
    "bilgi_onbellegi": (HARIC, None, "Görev 74: yemek adı/etken madde anahtarlı genel içerik önbelleği; hesaba bağlı değil."),
    "bosluk_sayaci": (HARIC, None, "Görev 74: aylık kural boşluğu sayacı; yalnız besin adı ve skaler, hesaba bağlı değil."),
    "silme_defteri": (HARIC, None, "Görev 80: silme ispatı; hesap kimliği yalnız HMAC özeti, sabit neden ve tablo adı/sayı. Kişi verisi yok, hesap silinince kalması amaçtır."),
}


_BUTCE_TABLOLARI: tuple[str, ...] = (
    "budget_items", "budget_suggestions", "budget_portions", "budget_habits", "budget_overrides",
)


def _account_id_of(conn: sqlite3.Connection, telefon: str) -> str | None:
    """Translate the phone key these entry points still take into the Faz 2 identity.

    Export and deletion are addressed by `telefon` because that is what the auth
    layer hands them, while `user_goals`, `users_premium` and `user_quotas` are keyed
    on `account_id`. Resolving it here -- once, inside the caller's transaction --
    keeps the two key spaces from leaking into every query below.

    0006 gave the same translation to every writer, so this is now one thin local
    name over `kimlik_cozumle`. Two copies of an identity lookup is how the
    two of them drift apart.
    """
    return kimlik_cozumle(conn, telefon)


def _satirlar(conn: sqlite3.Connection, sql: str, account_id: str, atla: tuple[str, ...] = ()) -> list[dict]:
    cursor = conn.execute(sql, (account_id,))
    kolonlar = [c[0] for c in cursor.description]
    return [
        {k: v for k, v in zip(kolonlar, row) if k not in atla}
        for row in cursor.fetchall()
    ]


def _json_ya_da_ham(deger: str | None):
    try:
        return json.loads(deger or "null")
    except json.JSONDecodeError:
        return deger


def account_export_db(telefon: str, conn: sqlite3.Connection = None) -> dict | None:
    """Return one account's persisted data without password material."""
    _ensure_db()
    with get_connection(conn) as _conn:
        # Profil de `account_id` ile aranır. `WHERE telefon = ?` bırakmak, telefonu
        # olmayan (e-posta ile kayıtlı) bir hesapta hiçbir zaman eşleşmez: uç nokta
        # gerçekten var olan bir hesap için 404 döner ve veri sahibi KVKK erişim
        # hakkını hiç kullanamaz. Kimlik bir kez çözülür, aşağıdaki tüm sorgular
        # aynı değeri kullanır.
        account_id = _account_id_of(_conn, telefon)
        if not account_id:
            return None
        profile_row = _conn.execute(
            """
            SELECT telefon, email, kullanici_adi, profil_data, kayit_tarihi, son_guncelleme
            FROM profiles WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()
        if not profile_row:
            return None

        profile_columns = ["telefon", "email", "kullanici_adi", "profil_data", "kayit_tarihi", "son_guncelleme"]
        profile = dict(zip(profile_columns, profile_row))
        try:
            profile["profil_data"] = json.loads(profile["profil_data"] or "{}")
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error (profiles.profil_data in export): {e}")
            profile["profil_data"] = {}

        interactions = loglari_getir_db(telefon, limit=100_000, offset=0, conn=_conn)
        for interaction in interactions:
            try:
                interaction["metadata"] = json.loads(interaction.get("metadata") or "{}")
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode error (interaction_logs.metadata in export): {e}")
                interaction["metadata"] = {}

        decision_cursor = _conn.execute(
            """
            SELECT decision_id, kimin_icin, istek, final_answer, final_action,
                   risk_score, confidence_score, confidence_data, component_versions,
                   citations, created_at, completed_at
            FROM clinical_decisions WHERE account_id = ? ORDER BY completed_at DESC
            """,
            (account_id,),
        )
        decision_columns = [column[0] for column in decision_cursor.description]
        decisions = [dict(zip(decision_columns, row)) for row in decision_cursor.fetchall()]
        decision_ids = [decision["decision_id"] for decision in decisions]
        events: list[dict] = []
        if decision_ids:
            placeholders = ",".join("?" for _ in decision_ids)
            event_cursor = _conn.execute(
                f"""
                SELECT decision_id, sequence_no, event_type, component, status, metadata, created_at
                FROM decision_events WHERE decision_id IN ({placeholders})
                ORDER BY decision_id, sequence_no
                """,
                decision_ids,
            )
            event_columns = [column[0] for column in event_cursor.description]
            events = [dict(zip(event_columns, row)) for row in event_cursor.fetchall()]

        # Faz 2 tabloları account_id ile anahtarlı. Bir KVKK ihracı eksik olamaz:
        # hesabın verisi neredeyse oradan da gelir.
        account_id = _account_id_of(_conn, telefon)
        goals: list[dict] = []
        meal_statuses: list[dict] = []
        subscription: dict | None = None
        quotas: dict | None = None
        macros: list[dict] = []
        artifacts: list[dict] = []
        media: list[dict] = []
        consents: list[dict] = []
        dietitian_profile: dict | None = None
        consent_history: list[dict] = []
        butce: dict[str, list[dict]] = {t: [] for t in _BUTCE_TABLOLARI}
        if account_id:
            for tablo in _BUTCE_TABLOLARI:
                butce[tablo] = _satirlar(
                    _conn, f"SELECT * FROM {tablo} WHERE account_id = ?", account_id, atla=("id", "account_id"),
                )
            goal_cursor = _conn.execute(
                """
                SELECT target_key, hedef_kodu, aktivite_duzeyi, bmr_kcal, tdee_kcal,
                       hedef_kcal, protein_g, karbonhidrat_g, yag_g, makro_profili,
                       hesaplanabilir, engel_nedeni_json, formul_versiyonu, updated_at
                FROM user_goals WHERE account_id = ? ORDER BY target_key
                """,
                (account_id,),
            )
            goal_columns = [column[0] for column in goal_cursor.description]
            goals = [dict(zip(goal_columns, row)) for row in goal_cursor.fetchall()]
            meal_statuses = [
                dict(zip(["target_key", "plan_ref", "gun", "ogun", "durum", "updated_at", "tarih", "tarih_kaynagi",
                          "ogun_adi", "kcal", "sodyum_mg", "potasyum_mg", "fosfor_mg"], row))
                for row in _conn.execute(
                    "SELECT target_key, plan_ref, gun, ogun, durum, updated_at, tarih, tarih_kaynagi, "
                    "ogun_adi, kcal, sodyum_mg, potasyum_mg, fosfor_mg FROM meal_status "
                    "WHERE account_id = ? ORDER BY updated_at",
                    (account_id,),
                ).fetchall()
            ]

            # Ödeme sağlayıcısının opak referansları (`iyzico_*_ref`) **bilerek
            # dışarıda**: kullanıcının kendi verisi abonelik durumu ve tarihleridir,
            # harici sistemdeki takma kimliği değil. İndirilebilir bir dosyaya
            # koymak o kimliği gereksiz yere çoğaltır.
            subscription_row = _conn.execute(
                """
                SELECT tier, abonelik_durumu, baslangic_at, bitis_at, iptal_at, updated_at
                FROM users_premium WHERE account_id = ?
                """,
                (account_id,),
            ).fetchone()
            if subscription_row:
                subscription = dict(
                    zip(
                        ["tier", "abonelik_durumu", "baslangic_at", "bitis_at", "iptal_at", "updated_at"],
                        subscription_row,
                    )
                )

            quota_row = _conn.execute(
                """
                SELECT donem_baslangic, sifirlanma_tarihi, chat_sayaci,
                       plan_sayaci, lab_scan_sayaci, updated_at
                FROM user_quotas WHERE account_id = ?
                """,
                (account_id,),
            ).fetchone()
            if quota_row:
                quotas = dict(
                    zip(
                        ["donem_baslangic", "sifirlanma_tarihi", "chat_sayaci",
                         "plan_sayaci", "lab_scan_sayaci", "updated_at"],
                        quota_row,
                    )
                )

            macros = _satirlar(
                _conn, "SELECT * FROM daily_macros WHERE account_id = ? ORDER BY id", account_id,
                atla=("id", "account_id"),
            )
            artifacts = _satirlar(
                _conn,
                "SELECT target_key, artifact_type, ref_id, data_json, updated_at "
                "FROM saved_artifacts WHERE account_id = ? ORDER BY id",
                account_id,
            )
            for artifact in artifacts:
                artifact["data"] = _json_ya_da_ham(artifact.pop("data_json"))
            # Dosyanın kendisi değil **üst verisi**; içerik `indirme_yolu`'ndaki ayrı,
            # kimlik doğrulamalı uçtan alınır (JSON'a BLOB gömmek yanıtı şişirir).
            media = _satirlar(
                _conn,
                "SELECT id, target_key, media_type, content_type, byte_size, created_at "
                "FROM media_assets WHERE account_id = ? ORDER BY id",
                account_id,
            )
            for item in media:
                item["indirme_yolu"] = f"/api/account/export/media/{item['id']}"
            consents = _satirlar(
                _conn,
                "SELECT consent_id, dietitian_id, target_key, riza_durumu, riza_kapsami_json, "
                "riza_metni_versiyonu, riza_verildi_at, riza_bitis_at, riza_geri_alindi_at, created_at "
                "FROM dietitian_clients WHERE account_id = ? ORDER BY created_at",
                account_id,
            )
            for consent in consents:
                consent["riza_kapsami"] = _json_ya_da_ham(consent.pop("riza_kapsami_json"))
            dietitian_row = _satirlar(
                _conn,
                "SELECT dietitian_id, ad_soyad, dogrulama_durumu, aktif, diploma_hash, created_at "
                "FROM dietitians WHERE account_id = ?",
                account_id,
            )
            dietitian_profile = dietitian_row[0] if dietitian_row else None
            consent_history = _satirlar(
                _conn,
                "SELECT id, consent_type, version, granted, created_at, member_id, source "
                "FROM consent_records WHERE user_id = ? ORDER BY id",
                account_id,
            )
            for kayit in consent_history:
                kayit["granted"] = bool(kayit["granted"])
        message_feedback = geri_bildirim_export_db(anonymize_account(account_id), conn=_conn) if account_id else []

        return {
            "schema_version": "5",
            "exported_at": datetime.now().isoformat(),
            "profile": profile,
            "interactions": interactions,
            "clinical_decisions": decisions,
            "decision_events": events,
            "user_goals": goals,
            "meal_status": meal_statuses,
            "subscription": subscription,
            "quotas": quotas,
            "daily_macros": macros,
            "saved_artifacts": artifacts,
            "media_assets": media,
            "dietitian_consents": consents,
            "dietitian_profile": dietitian_profile,
            "consent_history": consent_history,
            "message_feedback": message_feedback,
            **butce,
        }


def account_media_export_db(telefon: str, media_id: int, conn: sqlite3.Connection = None) -> tuple[bytes, str | None] | None:
    """Hesabın kendi medya dosyası: (bayt, content_type). Başkasının satırı None döner."""
    _ensure_db()
    with get_connection(conn) as _conn:
        account_id = _account_id_of(_conn, telefon)
        if not account_id:
            return None
        row = _conn.execute(
            "SELECT data, content_type FROM media_assets WHERE id = ? AND account_id = ?",
            (media_id, account_id),
        ).fetchone()
    return (bytes(row[0]), row[1]) if row else None


def account_memory_metadata_db(telefon: str, conn: sqlite3.Connection = None) -> list[dict]:
    """Return lifecycle metadata needed to remove historical user-memory namespaces."""
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT metadata FROM interaction_logs WHERE account_id = ? AND metadata IS NOT NULL",
            (kimlik_cozumle(_conn, telefon),),
        ).fetchall()
    result: list[dict] = []
    for (raw_metadata,) in rows:
        try:
            metadata = json.loads(raw_metadata or "{}")
        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error (account_memory_metadata_db): {e}")
            continue
        if isinstance(metadata, dict):
            result.append(metadata)
    return result


def delete_account_relational_db(
    telefon: str,
    conn: sqlite3.Connection = None,
    *,
    analytics_anon_id: str | None = None,
    llm_anon_id: str | None = None,
) -> dict[str, int]:
    """Delete one account's relational records in a single SQLite transaction.

    Takma kimlikli sayaç tabloları (`analytics_events`, `llm_usage`) AYNI işlemde silinir (D-016): sonraki bir adım
    hata verirse profil de geri gelir, "yarım silinmiş hesap" oluşmaz. Kimlik verilmezse o tablo atlanır."""
    _ensure_db()
    with get_connection(conn) as _conn:
        try:
            _conn.execute("BEGIN")
            # Resolved before the profiles row goes, since that row is what carries
            # the account_id the three Faz 2 tables are keyed on.
            account_id = _account_id_of(_conn, telefon)
            # 0007 sonrası bu yedi tablonun tek anahtarı `account_id`. Anahtar
            # yoksa silinecek satır da yoktur; `WHERE telefon` bırakmak bu silmeyi
            # sessizce sıfır satıra indirirdi ve yarım silinmiş bir hesap KVKK
            # açısından silinmemiştir.
            decision_ids = (
                [
                    row[0]
                    for row in _conn.execute(
                        "SELECT decision_id FROM clinical_decisions WHERE account_id = ?",
                        (account_id,),
                    ).fetchall()
                ]
                if account_id
                else []
            )
            event_count = 0
            if decision_ids:
                placeholders = ",".join("?" for _ in decision_ids)
                event_count = _conn.execute(
                    f"DELETE FROM decision_events WHERE decision_id IN ({placeholders})",
                    decision_ids,
                ).rowcount
            decision_count = interaction_count = macro_count = consent_count = 0
            riza_kaydi_count = geri_bildirim_count = 0
            butce_sayilari = {t: 0 for t in _BUTCE_TABLOLARI}
            artifact_count = media_count = dietitian_count = 0
            goal_count = subscription_count = quota_count = meal_status_count = 0
            if account_id:
                decision_count = _conn.execute(
                    "DELETE FROM clinical_decisions WHERE account_id = ?", (account_id,)
                ).rowcount
                interaction_count = _conn.execute(
                    "DELETE FROM interaction_logs WHERE account_id = ?", (account_id,)
                ).rowcount
                macro_count = _conn.execute(
                    "DELETE FROM daily_macros WHERE account_id = ?", (account_id,)
                ).rowcount
                # The account is gone, so every consent granted over it goes with it.
                # expert_rules / verified_recipes are catalog data, not this person's
                # data, and are deliberately left alone.
                consent_count = _conn.execute(
                    "DELETE FROM dietitian_clients WHERE account_id = ?", (account_id,)
                ).rowcount
                # Hesap bir diyetisyen kaydıysa o kayıt ve ona verilmiş rızalar da
                # gider: ad-soyad ve diploma özeti bu kişinin verisidir. Silinmiş bir
                # diyetisyene bağlı rıza kaydı geçersizdir, askıda bırakılmaz.
                dietitian_ids = [
                    row[0]
                    for row in _conn.execute(
                        "SELECT dietitian_id FROM dietitians WHERE account_id = ?", (account_id,)
                    ).fetchall()
                ]
                for dietitian_id in dietitian_ids:
                    consent_count += _conn.execute(
                        "DELETE FROM dietitian_clients WHERE dietitian_id = ?", (dietitian_id,)
                    ).rowcount
                dietitian_count = _conn.execute(
                    "DELETE FROM dietitians WHERE account_id = ?", (account_id,)
                ).rowcount
                # Kullanıcının kendi ürettiği çıktılar ve yüklediği görüntüler.
                # `media_assets.data` bir BLOB: menü fotoğrafı ve lab raporu
                # görüntüsü, yani doğrudan PHI. Bu iki tablo silme listesinde
                # yoktu; hesap silindikten sonra satırlar hiçbir ürün yolundan
                # erişilemeyen ama diskte duran veri olarak kalıyordu.
                artifact_count = _conn.execute(
                    "DELETE FROM saved_artifacts WHERE account_id = ?", (account_id,)
                ).rowcount
                media_count = _conn.execute(
                    "DELETE FROM media_assets WHERE account_id = ?", (account_id,)
                ).rowcount
                # Faz 2 tabloları: hesap gidiyorsa hedefi, aboneliği ve kotası da
                # gider. Aynı transaction içinde, çünkü yarım silinmiş bir hesap
                # KVKK açısından silinmemiş sayılır.
                goal_count = _conn.execute(
                    "DELETE FROM user_goals WHERE account_id = ?", (account_id,)
                ).rowcount
                meal_status_count = _conn.execute(
                    "DELETE FROM meal_status WHERE account_id = ?", (account_id,)
                ).rowcount
                subscription_count = _conn.execute(
                    "DELETE FROM users_premium WHERE account_id = ?", (account_id,)
                ).rowcount
                quota_count = _conn.execute(
                    "DELETE FROM user_quotas WHERE account_id = ?", (account_id,)
                ).rowcount
                for tablo in _BUTCE_TABLOLARI:  # günlük bütçe verisi de aynı transaction'da gider
                    butce_sayilari[tablo] = _conn.execute(
                        f"DELETE FROM {tablo} WHERE account_id = ?", (account_id,)
                    ).rowcount
                # KVKK rıza geçmişi de hesapla gider (ispat yükü için saklama: avukat sorusu, Görev 21c).
                riza_kaydi_count = _conn.execute(
                    "DELETE FROM consent_records WHERE user_id = ?", (account_id,)
                ).rowcount
                geri_bildirim_count = geri_bildirim_hesap_sil(anonymize_account(account_id), _conn)
                _conn.execute("DELETE FROM sifre_sifirlama WHERE account_id = ?", (account_id,))
            # Profil satırı da `account_id` ile silinir. `WHERE telefon = ?`
            # bırakmak telefonsuz (e-posta ile kayıtlı) bir hesapta sıfır satır
            # siler: diğer yedi tablo temizlendiği için istek başarılı görünür,
            # ama `profil_data` -- hastalık, alerji, ilaç, tıbbi geçmiş -- diskte
            # kalır. Yarım silinmiş hesap KVKK açısından silinmemiştir.
            profile_count = (
                _conn.execute(
                    "DELETE FROM profiles WHERE account_id = ?", (account_id,)
                ).rowcount
                if account_id
                else 0
            )
            analytics_count = (
                _conn.execute("DELETE FROM analytics_events WHERE anonymous_user_id = ?", (analytics_anon_id,)).rowcount
                if analytics_anon_id
                else 0
            )
            llm_count = (
                _conn.execute("DELETE FROM llm_usage WHERE anon_user_id = ?", (llm_anon_id,)).rowcount
                if llm_anon_id
                else 0
            )
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise
    return {
        "analytics_events": int(analytics_count or 0),
        "llm_usage": int(llm_count or 0),
        "profiles": profile_count,
        "interactions": interaction_count,
        "clinical_decisions": decision_count,
        "decision_events": event_count,
        "daily_macros": macro_count,
        "dietitian_clients": consent_count,
        "dietitians": dietitian_count,
        "saved_artifacts": artifact_count,
        "media_assets": media_count,
        "user_goals": goal_count,
        "meal_status": meal_status_count,
        "users_premium": subscription_count,
        "user_quotas": quota_count,
        "consent_records": riza_kaydi_count,
        "mesaj_geri_bildirim": geri_bildirim_count,
        **butce_sayilari,
    }


def retention_summary_db(
    cutoff_iso: str,
    *,
    apply: bool = False,
    conn: sqlite3.Connection = None,
) -> dict[str, int]:
    """Count or delete expired interaction and decision records without touching profiles."""
    _ensure_db()
    with get_connection(conn) as _conn:
        interaction_count = _conn.execute(
            "SELECT COUNT(*) FROM interaction_logs WHERE tarih < ?", (cutoff_iso,)
        ).fetchone()[0]
        decision_ids = [
            row[0]
            for row in _conn.execute(
                "SELECT decision_id FROM clinical_decisions WHERE completed_at < ?",
                (cutoff_iso,),
            ).fetchall()
        ]
        event_count = 0
        if decision_ids:
            placeholders = ",".join("?" for _ in decision_ids)
            event_count = _conn.execute(
                f"SELECT COUNT(*) FROM decision_events WHERE decision_id IN ({placeholders})",
                decision_ids,
            ).fetchone()[0]
        macro_count = _conn.execute(
            "SELECT COUNT(*) FROM daily_macros WHERE created_at < ?", (cutoff_iso,)
        ).fetchone()[0]
        if apply:
            try:
                _conn.execute("BEGIN")
                if decision_ids:
                    placeholders = ",".join("?" for _ in decision_ids)
                    _conn.execute(
                        f"DELETE FROM decision_events WHERE decision_id IN ({placeholders})",
                        decision_ids,
                    )
                _conn.execute(
                    "DELETE FROM clinical_decisions WHERE completed_at < ?", (cutoff_iso,)
                )
                _conn.execute("DELETE FROM interaction_logs WHERE tarih < ?", (cutoff_iso,))
                _conn.execute("DELETE FROM daily_macros WHERE created_at < ?", (cutoff_iso,))
                _conn.commit()
            except Exception:
                _conn.rollback()
                raise
    return {
        "interactions": interaction_count,
        "clinical_decisions": len(decision_ids),
        "decision_events": event_count,
        "daily_macros": macro_count,
    }
