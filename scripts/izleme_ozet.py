"""Günlük izleme özeti (Görev 28-2/8): LLM hata oranı, günlük maliyet ve 5xx sayısı. Dış servis yok, çıktıda yalnız SAYI var (PHI yok).

LLM verisi `llm_usage` telemetrisinden (APP_TZ günü); 5xx sayısı isteğe bağlı bir platform log dosyasından
(`--log dosya`; uvicorn erişim satırları ve `event=unhandled_request`) yalnız SAYILIR, satır içeriği yazdırılmaz.

Çıkış kodu: 0 = eşikler içinde, 2 = en az bir uyarı (cron/Render alarmı bu koda ya da `UYARI` satırına bağlanabilir).

Kullanım:
    python -m scripts.izleme_ozet                     # bugün (APP_TZ)
    python -m scripts.izleme_ozet --gun 2026-10-16 --log render.log
    python -m scripts.izleme_ozet --esik-hata-orani 0.1 --esik-5xx 5
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import quantiles

from src import saat
from src.config import settings

_ERISIM_5XX = re.compile(r'"\s*[A-Z]+ \S+ HTTP/\d(?:\.\d)?"\s+5\d\d\b')
_YAKALANMAYAN = re.compile(r"event=unhandled_request\b")


def _p95(degerler: list[float]) -> float:
    if not degerler:
        return 0.0
    if len(degerler) < 20:
        return float(max(degerler))
    return float(quantiles(degerler, n=20, method="inclusive")[-1])


def log_5xx_say(satirlar) -> int:
    """5xx erişim satırı + yakalanmayan istisna satırı sayısı (içerik saklanmaz). İkisi aynı isteği sayabilir; üst sınırdır."""
    return sum(1 for s in satirlar if _ERISIM_5XX.search(s) or _YAKALANMAYAN.search(s))


def llm_ozeti(gun: date, conn=None) -> dict:
    from src.database import _ensure_db, get_connection

    _ensure_db()
    bas = datetime(gun.year, gun.month, gun.day)
    bit = bas + timedelta(days=1)
    with get_connection(conn) as c:
        satirlar = c.execute(
            "SELECT feature, success, latency_ms, estimated_cost FROM llm_usage WHERE ts >= ? AND ts < ?",
            (bas.isoformat(), bit.isoformat()),
        ).fetchall()
    cagri = len(satirlar)
    hata = sum(1 for _, ok, _, _ in satirlar if not ok)
    return {
        "cagri": cagri,
        "hata": hata,
        "hata_orani": (hata / cagri) if cagri else 0.0,
        "maliyet_usd": sum(m for *_, m in satirlar if m is not None),
        "fiyatsiz_cagri": sum(1 for *_, m in satirlar if m is None),
        "p95_ms": _p95([float(l or 0) for _, ok, l, _ in satirlar if ok]),
        "ozellik": {f or "bilinmiyor": sum(1 for x in satirlar if (x[0] or "bilinmiyor") == (f or "bilinmiyor")) for f in {x[0] for x in satirlar}},
    }


def uyarilar(ozet: dict, *, esik_hata_orani: float, esik_5xx: int, tavan_usd: float, min_cagri: int = 10) -> list[str]:
    u: list[str] = []
    if ozet["cagri"] >= min_cagri and ozet["hata_orani"] > esik_hata_orani:
        u.append(f"LLM hata oranı {ozet['hata_orani']:.0%} > {esik_hata_orani:.0%} ({ozet['hata']}/{ozet['cagri']})")
    if ozet.get("5xx") is not None and ozet["5xx"] > esik_5xx:
        u.append(f"5xx sayısı {ozet['5xx']} > {esik_5xx}")
    if tavan_usd > 0 and ozet["maliyet_usd"] >= 0.8 * tavan_usd:
        u.append(f"günlük LLM maliyeti ${ozet['maliyet_usd']:.2f}, tavanın %80'i (${tavan_usd:.2f}) aşıldı")
    if ozet["fiyatsiz_cagri"]:
        u.append(f"{ozet['fiyatsiz_cagri']} çağrının fiyatı bilinmiyor (config/pricing.json); tavan temkinli aşılmış sayılır")
    return u


def metin(gun: date, ozet: dict, uyari: list[str]) -> str:
    satirlar = [
        f"İzleme özeti {gun.isoformat()} (APP_TZ={settings.APP_TZ})",
        f"LLM: {ozet['cagri']} çağrı, {ozet['hata']} hata (%{ozet['hata_orani'] * 100:.1f}), p95 {ozet['p95_ms']:.0f} ms",
        f"Maliyet: ${ozet['maliyet_usd']:.4f} (fiyatsız çağrı: {ozet['fiyatsiz_cagri']})",
        "5xx: " + ("log verilmedi" if ozet.get("5xx") is None else str(ozet["5xx"])),
        "Özellik çağrıları: " + (", ".join(f"{k}={v}" for k, v in sorted(ozet["ozellik"].items())) or "yok"),
        *[f"UYARI: {x}" for x in uyari],
    ]
    return "\n".join(satirlar)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--gun", help="YYYY-MM-DD (varsayılan: bugün, APP_TZ)")
    p.add_argument("--log", help="platform log dosyası (yalnız 5xx SAYILIR)")
    p.add_argument("--esik-hata-orani", type=float, default=0.2)
    p.add_argument("--esik-5xx", type=int, default=10)
    a = p.parse_args(argv)
    gun = date.fromisoformat(a.gun) if a.gun else saat.bugun()
    ozet = llm_ozeti(gun)
    ozet["5xx"] = None
    if a.log:
        with Path(a.log).open(encoding="utf-8", errors="replace") as f:
            ozet["5xx"] = log_5xx_say(f)
    uyari = uyarilar(ozet, esik_hata_orani=a.esik_hata_orani, esik_5xx=a.esik_5xx, tavan_usd=float(settings.GUNLUK_LLM_TAVAN_USD or 0.0))
    print(metin(gun, ozet, uyari))
    return 2 if uyari else 0


if __name__ == "__main__":
    sys.exit(main())
