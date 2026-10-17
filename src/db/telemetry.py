"""LLM telemetry and usage aggregate database operations."""
from datetime import datetime
import logging
import sqlite3

from src import saat
from src.db.core import _ensure_db, get_connection

logger = logging.getLogger("healmenu.db.telemetry")


def llm_usage_kaydet(record: dict, conn: sqlite3.Connection = None) -> None:
    """Insert one anonymized AI-usage row. Callers use best-effort telemetry."""
    _ensure_db()
    columns = [
        "ts", "request_id", "conversation_id", "anon_user_id", "feature", "provider",
        "model", "graph_used", "node", "input_tokens", "output_tokens", "total_tokens",
        "cached_tokens", "image_input", "image_count", "call_count", "latency_ms",
        "success", "retry_count", "estimated_cost", "currency",
    ]
    values = [record.get("ts") or saat.simdi().isoformat()] + [record.get(col) for col in columns[1:]]
    placeholders = ", ".join("?" for _ in columns)
    with get_connection(conn) as _conn:
        _conn.execute(
            f"INSERT INTO llm_usage ({', '.join(columns)}) VALUES ({placeholders})",
            values,
        )
        _conn.commit()


def llm_usage_ozet(date_from: str = None, conn: sqlite3.Connection = None) -> dict:
    """Aggregate AI usage by feature (read-only) for cost reporting."""
    _ensure_db()
    where = " WHERE ts >= ?" if date_from else ""
    params = [date_from] if date_from else []
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            f"""
            SELECT feature,
                   COUNT(*) AS calls,
                   COUNT(DISTINCT anon_user_id) AS users,
                   SUM(input_tokens) AS input_tokens,
                   SUM(output_tokens) AS output_tokens,
                   SUM(total_tokens) AS total_tokens,
                   SUM(image_count) AS images,
                   SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) AS failures,
                   SUM(retry_count) AS retries,
                   AVG(latency_ms) AS avg_latency_ms,
                   SUM(estimated_cost) AS estimated_cost
            FROM llm_usage{where}
            GROUP BY feature
            ORDER BY calls DESC
            """,
            params,
        )
        columns = [col[0] for col in cursor.description]
        by_feature = [dict(zip(columns, row)) for row in cursor.fetchall()]
        cursor.execute(f"SELECT COUNT(*), COUNT(DISTINCT anon_user_id) FROM llm_usage{where}", params)
        total_calls, total_users = cursor.fetchone()
    return {"by_feature": by_feature, "total_calls": int(total_calls or 0), "total_users": int(total_users or 0)}


def llm_gunluk_harcama_db(baslangic_iso: str, bitis_iso: str, conn: sqlite3.Connection = None) -> tuple[float, int]:
    """[baslangic, bitis) aralığının (APP_TZ günü) toplam tahmini maliyeti ve fiyatı bilinmeyen çağrı sayısı (read-only)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        toplam, fiyatsiz = _conn.execute(
            "SELECT COALESCE(SUM(estimated_cost), 0.0), COALESCE(SUM(CASE WHEN estimated_cost IS NULL THEN 1 ELSE 0 END), 0) "
            "FROM llm_usage WHERE ts >= ? AND ts < ?",
            (baslangic_iso, bitis_iso),
        ).fetchone()
    return float(toplam or 0.0), int(fiyatsiz or 0)


def llm_usage_hesap_sil_db(anon_user_id: str, conn: sqlite3.Connection = None) -> int:
    """Bir hesabın takma kimlikli LLM kullanım satırlarını siler (hesap silme, KVKK md.7)."""
    _ensure_db()
    if not anon_user_id:
        return 0
    with get_connection(conn) as _conn:
        silinen = _conn.execute("DELETE FROM llm_usage WHERE anon_user_id = ?", (anon_user_id,)).rowcount
        _conn.commit()
        return int(silinen or 0)


def llm_usage_retention_db(cutoff_iso: str, *, apply: bool = False, conn: sqlite3.Connection = None) -> int:
    """Süresi dolan `llm_usage` satırlarını sayar ya da siler (`ts` ISO metin)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        sayi = int(_conn.execute("SELECT COUNT(*) FROM llm_usage WHERE ts < ?", (cutoff_iso,)).fetchone()[0])
        if apply and sayi:
            _conn.execute("DELETE FROM llm_usage WHERE ts < ?", (cutoff_iso,))
            _conn.commit()
        return sayi
