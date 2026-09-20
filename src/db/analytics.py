"""Product analytics events and retention database operations."""
import json
import logging
import sqlite3

from src.db.core import _ensure_db, get_connection

logger = logging.getLogger("healmenu.db.analytics")


def analytics_event_kaydet_db(event: dict, conn: sqlite3.Connection = None) -> None:
    """Persist one already validated first-party product analytics event."""
    _ensure_db()
    with get_connection(conn) as _conn:
        _conn.execute(
            """
            INSERT INTO analytics_events (
                anonymous_user_id, session_id, event_name, screen, feature,
                event_time, active_duration_ms, app_version, research_cohort, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["anonymous_user_id"], event["session_id"], event["event_name"],
                event.get("screen"), event.get("feature"), event["event_time"],
                event.get("active_duration_ms"), event.get("app_version"),
                event.get("research_cohort"), json.dumps(event.get("metadata") or {}, ensure_ascii=False),
            ),
        )
        _conn.commit()


def analytics_delete_account_db(anonymous_user_id: str, conn: sqlite3.Connection = None) -> int:
    """Delete product analytics for one pseudonymous authenticated account."""
    _ensure_db()
    with get_connection(conn) as _conn:
        deleted = _conn.execute(
            "DELETE FROM analytics_events WHERE anonymous_user_id = ?", (anonymous_user_id,)
        ).rowcount
        _conn.commit()
        return int(deleted or 0)


def analytics_retention_summary_db(cutoff_iso: str, *, apply: bool = False, conn: sqlite3.Connection = None) -> int:
    """Count or delete expired product analytics events."""
    _ensure_db()
    with get_connection(conn) as _conn:
        count = int(_conn.execute("SELECT COUNT(*) FROM analytics_events WHERE event_time < ?", (cutoff_iso,)).fetchone()[0])
        if apply and count:
            _conn.execute("DELETE FROM analytics_events WHERE event_time < ?", (cutoff_iso,))
            _conn.commit()
        return count
