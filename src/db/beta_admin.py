"""Internal admin telemetry, aggregated stats, and audit query operations."""
import logging
import sqlite3

from src.db.core import _ensure_db, get_connection

logger = logging.getLogger("healmenu.db.beta_admin")


def beta_modul_ozet(conn: sqlite3.Connection = None) -> list:
    """Interactions and distinct users grouped by module (sayfa), busiest first."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT sayfa, COUNT(*) AS interactions, COUNT(DISTINCT account_id) AS users
            FROM interaction_logs
            GROUP BY sayfa
            ORDER BY interactions DESC
            """
        )
        return [
            {
                "module": row[0] or "(bilinmiyor)",
                "interactions": int(row[1]),
                "users": int(row[2]),
            }
            for row in cursor.fetchall()
        ]


def beta_zaman_serisi(days: int = 30, conn: sqlite3.Connection = None) -> list:
    """Interaction counts per calendar day (newest first), capped to `days` rows."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT substr(tarih, 1, 10) AS gun, COUNT(*) AS interactions
            FROM interaction_logs
            GROUP BY gun
            ORDER BY gun DESC
            LIMIT ?
            """,
            (int(days),),
        )
        return [{"date": row[0], "interactions": int(row[1])} for row in cursor.fetchall()]


def beta_curebot_metadata(limit: int = 5000, conn: sqlite3.Connection = None) -> list:
    """Most recent CureBot interaction metadata blobs for aggregate quality stats."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT metadata FROM interaction_logs WHERE sayfa = 'CureBot' ORDER BY id DESC LIMIT ?",
            (int(limit),),
        )
        return [row[0] for row in cursor.fetchall()]


def beta_distinct_telefonlar(conn: sqlite3.Connection = None) -> list:
    """Distinct account keys, used only to resolve a pseudonym filter back to rows.

    0007 sonrası `interaction_logs` telefon taşımıyor; telefon `profiles` üzerinden
    türetilir. Takma ad (`U-XXXXXX`) hâlâ telefon string'inden hash'lendiği için
    çağıranın beklediği değer değişmedi -- hash girdisini değiştirmek geçmiş
    etiketleri yetim bırakırdı ve o ayrı bir adım.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT DISTINCT p.telefon FROM interaction_logs l "
            "JOIN profiles p ON p.account_id = l.account_id "
            "WHERE p.telefon IS NOT NULL"
        )
        return [row[0] for row in cursor.fetchall()]


def beta_interactions_ara(
    *,
    module: str = None,
    date_from: str = None,
    date_to: str = None,
    search: str = None,
    telefonlar: list = None,
    limit: int = 50,
    offset: int = 0,
    conn: sqlite3.Connection = None,
) -> tuple:
    """READ-ONLY, filtered, paginated interaction_logs read.

    Returns (rows, total). All user-supplied values are bound as SQL parameters;
    only fixed placeholder strings are interpolated into the statement text.
    """
    _ensure_db()
    where: list = []
    params: list = []
    if module:
        where.append("l.sayfa = ?")
        params.append(module)
    if date_from:
        where.append("substr(l.tarih, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        where.append("substr(l.tarih, 1, 10) <= ?")
        params.append(date_to)
    if search:
        where.append("(l.istek LIKE ? OR l.cevap LIKE ?)")
        like = f"%{search}%"
        params.extend([like, like])
    if telefonlar is not None:
        # 0007 sonrası satırlar `account_id` ile anahtarlı. Çağıran hâlâ telefon
        # listesi veriyor (takma ad telefondan hash'leniyor), çeviriyi alt sorgu
        # yapıyor -- filtre parametreleri yine bağlanmış durumda.
        if not telefonlar:
            return [], 0
        placeholders = ",".join("?" for _ in telefonlar)
        where.append(
            f"l.account_id IN (SELECT account_id FROM profiles WHERE telefon IN ({placeholders}))"
        )
        params.extend(telefonlar)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(f"SELECT COUNT(*) FROM interaction_logs l{clause}", params)
        total = int(cursor.fetchone()[0])
        cursor.execute(
            f"SELECT l.id, p.telefon, l.sayfa, l.istek, l.cevap, l.metadata, l.tarih "
            f"FROM interaction_logs l LEFT JOIN profiles p ON p.account_id = l.account_id"
            f"{clause} ORDER BY l.id DESC LIMIT ? OFFSET ?",
            params + [int(limit), int(offset)],
        )
        columns = [col[0] for col in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
    return rows, total


def beta_konusma_kayitlari(
    conversation_id: str,
    limit: int = 200,
    conn: sqlite3.Connection = None,
) -> list:
    """READ-ONLY CureBot turns for one conversation, oldest-first (chronological).

    Prefilters on the metadata blob with LIKE (conversation_id lives inside the
    JSON); the caller must still verify the exact conversation_id per row, since
    LIKE can over-match. Over-fetches so the exact matches are not truncated away.
    """
    _ensure_db()
    like = f"%{conversation_id}%"
    fetch_cap = max(int(limit) * 3, 300)
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT l.id, p.telefon, l.sayfa, l.istek, l.cevap, l.metadata, l.tarih
            FROM interaction_logs l
            LEFT JOIN profiles p ON p.account_id = l.account_id
            WHERE l.sayfa = 'CureBot' AND l.metadata LIKE ?
            ORDER BY l.id ASC
            LIMIT ?
            """,
            (like, fetch_cap),
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
