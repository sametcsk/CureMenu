"""Clinical decisions and audit trail database operations."""
from datetime import datetime
import json
import logging
import sqlite3

from src.db.core import _ensure_db, kimlik_cozumle, get_connection
from src.governance.events import kalici_metadata
from src.governance.kpi import calculate_clinical_kpis
from src.messages import ilac_adlarini_gizle
from src.privacy.redaction import dumps_redacted_json, redact_text

logger = logging.getLogger("healmenu.db.clinical")


def klinik_karar_kaydet(record: dict, conn: sqlite3.Connection = None) -> None:
    """Persist one auditable clinical decision and redact direct identifiers first."""
    _ensure_db()
    if not record.get("decision_id"):
        raise ValueError("decision_id is required")

    safe_record = {
        **record,
        "request": redact_text(record.get("request", "")),
        "final_answer": redact_text(ilac_adlarini_gizle(record.get("final_answer") or "")),  # Görev 72: ilaç adı kayda girmez
        "confidence": record.get("confidence", {}),
        "component_versions": record.get("component_versions", {}),
        "citations": record.get("citations", []),
        "events": record.get("events", []),
    }

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        # 0007 sonrası tek anahtar `account_id`; `telefon` artık bu tabloda yok.
        # Çeviri veri katmanında yapılır, çünkü çağıranın elindeki kimlik JWT'den
        # gelen telefondur.
        cursor.execute(
            """
            INSERT OR REPLACE INTO clinical_decisions (
                decision_id, account_id, kimin_icin, istek, final_answer, final_action,
                risk_score, confidence_score, confidence_data, component_versions,
                citations, created_at, completed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_record["decision_id"],
                kimlik_cozumle(_conn, safe_record.get("telefon", "")),
                safe_record.get("kimin_icin", ""),
                safe_record.get("request", ""),
                safe_record.get("final_answer", ""),
                safe_record.get("final_action", ""),
                safe_record.get("risk_score", 0.0),
                safe_record.get("confidence_score", 0.0),
                dumps_redacted_json(safe_record.get("confidence", {})),
                dumps_redacted_json(safe_record.get("component_versions", {})),
                dumps_redacted_json(safe_record.get("citations", [])),
                safe_record.get("created_at", datetime.now().isoformat()),
                safe_record.get("completed_at", datetime.now().isoformat()),
            ),
        )

        cursor.execute(
            "DELETE FROM decision_events WHERE decision_id = ?",
            (safe_record["decision_id"],),
        )
        for index, event in enumerate(safe_record.get("events", []), start=1):
            cursor.execute(
                """
                INSERT INTO decision_events (
                    decision_id, sequence_no, event_type, component,
                    status, metadata, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    safe_record["decision_id"],
                    index,
                    event.get("event_type", ""),
                    event.get("component", ""),
                    event.get("status", "ok"),
                    # Görev 48: sıfır-PHI izin listesi (ilaç/hastalık/alerji adı, serbest metin, ad özeti düşer).
                    dumps_redacted_json(kalici_metadata(event.get("metadata"))),
                    event.get("created_at", datetime.now().isoformat()),
                ),
            )

        _conn.commit()


def klinik_karar_getir(decision_id: str, conn: sqlite3.Connection = None) -> dict | None:
    """Fetch one clinical decision with its event chain."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT * FROM clinical_decisions WHERE decision_id = ?",
            (decision_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None

        columns = [col[0] for col in cursor.description]
        decision = dict(zip(columns, row))
        for key in ("confidence_data", "component_versions", "citations"):
            try:
                decision[key] = json.loads(decision.get(key) or "{}")
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode error (clinical_decisions.{key}): {e}")
                decision[key] = {} if key != "citations" else []

        cursor.execute(
            """
            SELECT sequence_no, event_type, component, status, metadata, created_at
            FROM decision_events
            WHERE decision_id = ?
            ORDER BY sequence_no ASC
            """,
            (decision_id,),
        )
        event_columns = [col[0] for col in cursor.description]
        events = []
        for event_row in cursor.fetchall():
            event = dict(zip(event_columns, event_row))
            try:
                event["metadata"] = json.loads(event.get("metadata") or "{}")
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode error (decision_events.metadata): {e}")
                event["metadata"] = {}
            events.append(event)
        decision["events"] = events
        return decision


def klinik_kararlari_getir(
    telefon: str,
    limit: int = 10,
    offset: int = 0,
    conn: sqlite3.Connection = None,
) -> list[dict]:
    """List recent clinical decisions for one user."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT decision_id, kimin_icin, istek, final_action, risk_score,
                   confidence_score, created_at, completed_at
            FROM clinical_decisions
            WHERE account_id = ?
            ORDER BY completed_at DESC
            LIMIT ? OFFSET ?
            """,
            (kimlik_cozumle(_conn, telefon), limit, offset),
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def klinik_kpi_getir(telefon: str, conn: sqlite3.Connection = None) -> dict:
    """Calculate operational clinical KPIs for one user's audit records."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT decision_id, risk_score, confidence_score, confidence_data,
                   citations, final_action, completed_at
            FROM clinical_decisions
            WHERE account_id = ?
            """,
            (kimlik_cozumle(_conn, telefon),),
        )
        decision_columns = [col[0] for col in cursor.description]
        decisions = []
        decision_ids = []
        for row in cursor.fetchall():
            decision = dict(zip(decision_columns, row))
            decision_ids.append(decision["decision_id"])
            for key in ("confidence_data", "citations"):
                try:
                    decision[key] = json.loads(decision.get(key) or ("[]" if key == "citations" else "{}"))
                except json.JSONDecodeError as e:
                    logger.error(f"JSON decode error (clinical_decisions.{key} in kpi): {e}")
                    decision[key] = [] if key == "citations" else {}
            decisions.append(decision)

        if not decision_ids:
            return calculate_clinical_kpis([], [])

        placeholders = ",".join("?" for _ in decision_ids)
        cursor.execute(
            f"""
            SELECT decision_id, event_type, component, status, metadata, created_at
            FROM decision_events
            WHERE decision_id IN ({placeholders})
            """,
            decision_ids,
        )
        event_columns = [col[0] for col in cursor.description]
        events = []
        for row in cursor.fetchall():
            event = dict(zip(event_columns, row))
            try:
                event["metadata"] = json.loads(event.get("metadata") or "{}")
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode error (decision_events.metadata): {e}")
                event["metadata"] = {}
            events.append(event)

        return calculate_clinical_kpis(decisions, events)
