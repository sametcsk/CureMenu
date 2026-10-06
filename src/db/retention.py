"""Saklama süresi (KVKK md.7) için ilişkisel temizlik: fotoğraflar ve silinmiş hesap artıkları."""
import sqlite3

from src.db.core import _ensure_db, get_connection

# Hesabı silinmiş kişinin (profili yok) artık satırları. `dietitians` ve `profiles` hariç: ilki
# diyetisyen kaydıyla birlikte silinir, ikincisi referans tablosudur. Hesap silme zaten hepsini
# hemen siler; bu süpürme yarım kalmış silmenin ya da yedekten dönen satırın güvenlik ağıdır.
YETIM_TABLOLAR = (
    "interaction_logs", "clinical_decisions", "daily_macros", "saved_artifacts", "media_assets",
    "user_goals", "meal_status", "users_premium", "user_quotas", "dietitian_clients",
    "budget_items", "budget_suggestions", "budget_portions", "budget_habits", "budget_overrides",
)


def fotograf_retention_db(cutoff_iso: str, *, apply: bool = False, conn: sqlite3.Connection = None) -> int:
    """Menü/buzdolabı/öğün fotoğraflarını sayar ya da siler. Diyetisyen diploması (`dietitian:`) hariç."""
    _ensure_db()
    kosul = "created_at < ? AND target_key NOT LIKE 'dietitian:%'"
    with get_connection(conn) as _conn:
        sayi = int(_conn.execute(f"SELECT COUNT(*) FROM media_assets WHERE {kosul}", (cutoff_iso,)).fetchone()[0])
        if apply and sayi:
            _conn.execute(f"DELETE FROM media_assets WHERE {kosul}", (cutoff_iso,))
            _conn.commit()
        return sayi


def butce_oneri_retention_db(cutoff_iso: str, *, apply: bool = False, conn: sqlite3.Connection = None) -> int:
    """Süresi dolmuş günlük bütçe önerilerini (uygulanmış ya da uygulanmamış) sayar ya da siler.

    `cutoff_iso` = şimdi - 7 gün: öneri en geç kendi gününün sonunda dolar (`son_gecerlilik_at`); bu 7 günlük pay,
    saat dilimi farkını ve "dün ne önerilmişti" bakışını rahatça karşılar.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        sayi = int(_conn.execute("SELECT COUNT(*) FROM budget_suggestions WHERE son_gecerlilik_at < ?", (cutoff_iso,)).fetchone()[0])
        if apply and sayi:
            _conn.execute("DELETE FROM budget_suggestions WHERE son_gecerlilik_at < ?", (cutoff_iso,))
            _conn.commit()
        return sayi


def yetim_hesap_retention_db(*, apply: bool = False, conn: sqlite3.Connection = None) -> dict[str, int]:
    """Profili olmayan `account_id` satırlarını sayar ya da siler (silinmiş hesap artığı)."""
    _ensure_db()
    sonuc: dict[str, int] = {}
    with get_connection(conn) as _conn:
        for tablo in YETIM_TABLOLAR:
            kosul = f'account_id NOT IN (SELECT account_id FROM profiles WHERE account_id IS NOT NULL)'
            sonuc[tablo] = int(_conn.execute(f'SELECT COUNT(*) FROM "{tablo}" WHERE {kosul}').fetchone()[0])
            if apply and sonuc[tablo]:
                if tablo == "clinical_decisions":
                    _conn.execute(
                        f"DELETE FROM decision_events WHERE decision_id IN "
                        f"(SELECT decision_id FROM clinical_decisions WHERE {kosul})"
                    )
                _conn.execute(f'DELETE FROM "{tablo}" WHERE {kosul}')
        if apply:
            _conn.commit()
    return sonuc


def gecerli_hesap_idleri_db(conn: sqlite3.Connection = None) -> list[str]:
    """Var olan tüm hesapların `account_id` listesi (Chroma yetim süpürmesi için)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        return [r[0] for r in _conn.execute("SELECT account_id FROM profiles WHERE account_id IS NOT NULL")]
