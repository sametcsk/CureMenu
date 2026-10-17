"""Subscription state and metered quota consumption.

Two rules shape this module.

The first is that the limit check and the increment are a single SQL statement. A
read-then-write pair leaves a window between the two in which a second request sees
the same counter, and a user on a 200-call plan makes 260. That window is where the
money leaks, so `kota_tuket_db` puts the bound in the WHERE clause and reads the
verdict off `rowcount` -- there is no moment at which the counter is known but not
yet incremented.

The second is that quotas are commercial, never clinical. A refusal here is a 429
and it happens *before* the clinical chain, so it cannot loosen a guard or widen a
repair bound. The inverse also holds: a paid tier buys more calls, never a different
safety answer.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any

from src import saat
from src.config import settings
from src.db.core import _ensure_db, get_connection, immediate_transaction

logger = logging.getLogger("healmenu.db.billing")

TIERS_DOSYASI = Path(__file__).resolve().parents[2] / "config" / "tiers.json"

VARSAYILAN_TIER = "free"
DONEM_GUN_SAYISI = 30

# An operation with no counter cannot be metered, and silently letting it through
# would make every un-mapped endpoint free. Callers pass one of these keys or get
# a ValueError.
ISLEM_KOTA_ALANI: dict[str, str] = {
    "chat": "chat_sayaci",
    "plan": "plan_sayaci",
    "lab_scan": "lab_scan_sayaci",
}

# Used when config/tiers.json is missing or unreadable. Free-tier numbers on
# purpose: a config problem must cost the product a little revenue, never hand out
# unlimited usage.
_ACIL_DURUM_LIMITLERI: dict[str, int] = {"chat": 20, "plan": 0, "lab_scan": 0}

_tier_cache: dict[str, dict[str, int]] | None = None


class KotaAsildi(Exception):
    """Raised when a metered operation would exceed the account's plan.

    Carries the operation and the limit so the router can build a 429 body without
    querying again. Never carries the account id -- it must not reach a log line.

    `sifirlanma_tarihi` is optional because the limit alone answers "why was I
    refused"; the date answers "when does it come back" and only the HTTP layer
    needs it. Keeping it optional also leaves every existing construction valid.
    """

    def __init__(
        self,
        islem: str,
        limit: int,
        tier: str,
        sifirlanma_tarihi: str | None = None,
    ):
        super().__init__(f"kota_asildi:{islem}")
        self.islem = islem
        self.limit = limit
        self.tier = tier
        self.sifirlanma_tarihi = sifirlanma_tarihi


def _tier_tanimlari() -> dict[str, dict[str, int]]:
    """Load and cache tier limits from config.

    Limits live in config rather than in a database column because "Plus is 200
    chats" is a pricing decision, not user data -- changing it should be a deploy,
    not a 25k-row migration.
    """
    global _tier_cache
    if _tier_cache is not None:
        return _tier_cache

    try:
        with open(TIERS_DOSYASI, "r", encoding="utf-8") as f:
            veri = json.load(f)
        _tier_cache = {
            ad: {islem: int(limit) for islem, limit in tanim.items()}
            for ad, tanim in veri.get("tiers", {}).items()
        }
    except (OSError, ValueError, TypeError, AttributeError):
        logger.warning("event=tier_config_load status=failed component=billing")
        _tier_cache = {VARSAYILAN_TIER: dict(_ACIL_DURUM_LIMITLERI)}

    if VARSAYILAN_TIER not in _tier_cache:
        _tier_cache[VARSAYILAN_TIER] = dict(_ACIL_DURUM_LIMITLERI)
    return _tier_cache


def tier_limitleri(tier: str | None) -> dict[str, int]:
    """Return the per-operation limits for a tier.

    An unknown tier resolves to free rather than raising. A typo in a subscription
    row should degrade a user to the free plan, not take the endpoint down.
    """
    tanimlar = _tier_tanimlari()
    return dict(tanimlar.get(tier or "", tanimlar[VARSAYILAN_TIER]))


def _varsayilan_tier() -> str:
    """Aboneliği olmayan hesabın katmanı: `CUREMENU_VARSAYILAN_TIER` (kapalı beta: "beta"), tanımsızsa "free"."""
    ad = (settings.CUREMENU_VARSAYILAN_TIER or "").strip()
    return ad if ad in _tier_tanimlari() else VARSAYILAN_TIER


def etkin_tier(abonelik: dict[str, Any] | None, simdi: datetime | None = None) -> str:
    """Resolve what a subscription row actually entitles the account to *today*.

    A row can say `tier='pro'` while the subscription lapsed last week. Entitlement
    is derived here, once, so no caller has to remember to check `bitis_at` -- the
    kind of check that gets forgotten in exactly one place and becomes free Pro.
    """
    if not abonelik:
        return _varsayilan_tier()
    if abonelik.get("abonelik_durumu") != "active":
        return _varsayilan_tier()

    bitis = abonelik.get("bitis_at")
    if bitis:
        try:
            if datetime.fromisoformat(bitis) <= (simdi or saat.simdi()):
                return _varsayilan_tier()
        except (TypeError, ValueError):
            # An unparseable expiry is treated as expired, not as never-expiring.
            logger.warning("event=subscription_expiry_parse status=failed component=billing")
            return _varsayilan_tier()

    return abonelik.get("tier") or _varsayilan_tier()


def abonelik_getir_db(account_id: str, conn: sqlite3.Connection = None) -> dict[str, Any] | None:
    """Read the raw subscription row, or None when the account never subscribed."""
    _ensure_db()

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT tier, abonelik_durumu, iyzico_customer_ref, iyzico_subscription_ref,
                   baslangic_at, bitis_at, iptal_at, updated_at
              FROM users_premium
             WHERE account_id = ?
            """,
            (account_id,),
        )
        row = cursor.fetchone()

    if not row:
        return None
    return {
        "tier": row[0],
        "abonelik_durumu": row[1],
        "iyzico_customer_ref": row[2],
        "iyzico_subscription_ref": row[3],
        "baslangic_at": row[4],
        "bitis_at": row[5],
        "iptal_at": row[6],
        "updated_at": row[7],
    }


def abonelik_kaydet_db(
    account_id: str,
    tier: str,
    abonelik_durumu: str = "active",
    iyzico_customer_ref: str | None = None,
    iyzico_subscription_ref: str | None = None,
    baslangic_at: str | None = None,
    bitis_at: str | None = None,
    iptal_at: str | None = None,
    conn: sqlite3.Connection = None,
) -> None:
    """Upsert the subscription row.

    Only opaque provider references are accepted. Card number, expiry, CVC, BIN and
    cardholder name have no parameter here because they must never enter this
    database, its logs, or its telemetry.
    """
    _ensure_db()
    simdi = saat.simdi().isoformat()

    with immediate_transaction(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            INSERT INTO users_premium (
                account_id, tier, abonelik_durumu, iyzico_customer_ref,
                iyzico_subscription_ref, baslangic_at, bitis_at, iptal_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                tier = excluded.tier,
                abonelik_durumu = excluded.abonelik_durumu,
                iyzico_customer_ref = COALESCE(excluded.iyzico_customer_ref, users_premium.iyzico_customer_ref),
                iyzico_subscription_ref = COALESCE(excluded.iyzico_subscription_ref, users_premium.iyzico_subscription_ref),
                baslangic_at = COALESCE(excluded.baslangic_at, users_premium.baslangic_at),
                bitis_at = excluded.bitis_at,
                iptal_at = excluded.iptal_at,
                updated_at = excluded.updated_at
            """,
            (
                account_id,
                tier,
                abonelik_durumu,
                iyzico_customer_ref,
                iyzico_subscription_ref,
                baslangic_at or simdi,
                bitis_at,
                iptal_at,
                simdi,
            ),
        )


def _kota_satiri_hazirla(cursor, account_id: str, simdi: datetime) -> None:
    """Create the quota row if absent, then roll the period over if it has elapsed.

    Rollover is lazy -- it happens just before consumption rather than on a
    schedule. A cron would be a new infrastructure component and a new dependency
    for a job that does nothing for an account nobody used.
    """
    simdi_iso = simdi.isoformat()
    sifirlanma = (simdi + timedelta(days=DONEM_GUN_SAYISI)).isoformat()

    cursor.execute(
        """
        INSERT INTO user_quotas (account_id, donem_baslangic, sifirlanma_tarihi, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(account_id) DO NOTHING
        """,
        (account_id, simdi_iso, sifirlanma, simdi_iso),
    )
    cursor.execute(
        """
        UPDATE user_quotas
           SET chat_sayaci = 0, plan_sayaci = 0, lab_scan_sayaci = 0,
               donem_baslangic = ?, sifirlanma_tarihi = ?, updated_at = ?
         WHERE account_id = ? AND sifirlanma_tarihi <= ?
        """,
        (simdi_iso, sifirlanma, simdi_iso, account_id, simdi_iso),
    )


def kota_tuket_db(
    account_id: str,
    islem: str,
    conn: sqlite3.Connection = None,
    simdi: datetime | None = None,
) -> bool:
    """Consume one unit of the account's quota for `islem`. True if it was allowed.

    The check and the increment are one statement, so two concurrent requests cannot
    both see the last remaining unit. `rowcount` is the verdict: 1 means the row
    satisfied `sayac < limit` and was incremented, 0 means it did not and nothing
    was written.
    """
    alan = ISLEM_KOTA_ALANI.get(islem)
    if alan is None:
        raise ValueError(f"bilinmeyen kota islemi: {islem}")

    _ensure_db()
    an = simdi or saat.simdi()
    an_iso = an.isoformat()

    with immediate_transaction(conn) as _conn:
        cursor = _conn.cursor()
        _kota_satiri_hazirla(cursor, account_id, an)

        tier = etkin_tier(abonelik_getir_db(account_id, conn=_conn), simdi=an)
        limit = tier_limitleri(tier).get(islem, 0)

        cursor.execute(
            f"""
            UPDATE user_quotas
               SET {alan} = {alan} + 1, updated_at = ?
             WHERE account_id = ? AND {alan} < ?
            """,
            (an_iso, account_id, limit),
        )
        izin_verildi = cursor.rowcount == 1

    return izin_verildi


def kota_iade_et_db(
    account_id: str,
    islem: str,
    tuketim_ani: str,
    conn: sqlite3.Connection = None,
) -> bool:
    """Give back one unit consumed at `tuketim_ani`. True if a unit was returned.

    Two guards live in the WHERE clause rather than in Python, so concurrent
    refunds cannot talk each other into a negative counter:

    `{alan} > 0` -- a double refund cannot mint free quota. The second call
    matches no row and returns False.

    `donem_baslangic <= tuketim_ani` -- a refund may not reach outside the period
    it consumed from. If the period rolled over between the consumption and the
    failure, the counter has already been zeroed; decrementing again would hand
    the user an extra unit in a period they never spent one in.

    Refunding is deliberately *not* the caller's decision to make twice: the
    verdict is the row count, never a prior read.
    """
    alan = ISLEM_KOTA_ALANI.get(islem)
    if alan is None:
        raise ValueError(f"bilinmeyen kota islemi: {islem}")

    _ensure_db()

    with immediate_transaction(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            f"""
            UPDATE user_quotas
               SET {alan} = {alan} - 1, updated_at = ?
             WHERE account_id = ?
               AND {alan} > 0
               AND donem_baslangic <= ?
            """,
            (saat.simdi().isoformat(), account_id, tuketim_ani),
        )
        iade_edildi = cursor.rowcount == 1

    return iade_edildi


def kota_durumu_db(
    account_id: str, conn: sqlite3.Connection = None, simdi: datetime | None = None
) -> dict[str, Any]:
    """Report counters, limits and remaining units without consuming anything.

    Rolls the period over first, so a user who returns after a lapsed period sees a
    fresh allowance rather than last period's exhausted one.
    """
    _ensure_db()
    an = simdi or saat.simdi()

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        _kota_satiri_hazirla(cursor, account_id, an)
        _conn.commit()

        cursor.execute(
            """
            SELECT chat_sayaci, plan_sayaci, lab_scan_sayaci, donem_baslangic, sifirlanma_tarihi
              FROM user_quotas WHERE account_id = ?
            """,
            (account_id,),
        )
        row = cursor.fetchone()
        tier = etkin_tier(abonelik_getir_db(account_id, conn=_conn), simdi=an)

    limitler = tier_limitleri(tier)
    sayaclar = {"chat": row[0], "plan": row[1], "lab_scan": row[2]}
    return {
        "tier": tier,
        "sayaclar": sayaclar,
        "limitler": limitler,
        "kalan": {
            islem: max(0, limitler.get(islem, 0) - sayac) for islem, sayac in sayaclar.items()
        },
        "donem_baslangic": row[3],
        "sifirlanma_tarihi": row[4],
    }
