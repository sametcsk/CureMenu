"""KVKK / privacy lifecycle, export, deletion, and retention operations."""
from datetime import datetime
import json
import logging
import sqlite3

from src.db.core import _ensure_db, kimlik_cozumle, get_connection
from src.db.logs import loglari_getir_db

logger = logging.getLogger("healmenu.db.privacy")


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
            SELECT telefon, kullanici_adi, profil_data, kayit_tarihi, son_guncelleme
            FROM profiles WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()
        if not profile_row:
            return None

        profile_columns = ["telefon", "kullanici_adi", "profil_data", "kayit_tarihi", "son_guncelleme"]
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
        if account_id:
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
                dict(zip(["target_key", "plan_ref", "gun", "ogun", "durum", "updated_at"], row))
                for row in _conn.execute(
                    "SELECT target_key, plan_ref, gun, ogun, durum, updated_at FROM meal_status "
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

        return {
            "schema_version": "2",
            "exported_at": datetime.now().isoformat(),
            "profile": profile,
            "interactions": interactions,
            "clinical_decisions": decisions,
            "decision_events": events,
            "user_goals": goals,
            "meal_status": meal_statuses,
            "subscription": subscription,
            "quotas": quotas,
        }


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


def delete_account_relational_db(telefon: str, conn: sqlite3.Connection = None) -> dict[str, int]:
    """Delete one account's relational records in a single SQLite transaction."""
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
            artifact_count = media_count = 0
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
                # expert_rules / verified_recipes / dietitians are catalog data, not
                # this person's data, and are deliberately left alone.
                consent_count = _conn.execute(
                    "DELETE FROM dietitian_clients WHERE account_id = ?", (account_id,)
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
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise
    return {
        "profiles": profile_count,
        "interactions": interaction_count,
        "clinical_decisions": decision_count,
        "decision_events": event_count,
        "daily_macros": macro_count,
        "dietitian_clients": consent_count,
        "saved_artifacts": artifact_count,
        "media_assets": media_count,
        "user_goals": goal_count,
        "meal_status": meal_status_count,
        "users_premium": subscription_count,
        "user_quotas": quota_count,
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
