"""Hibrit karar katmanı (Görev 74 Aşama 1).

Motor (`src/quality/besin_karari.py`) karar verir; bu paket yalnız kural boşluğunda eksik GİRDİYİ tamamlar (malzeme listesi,
ilaç kimliği) ve motoru yeniden çağırır. Seviyeyi hiçbir zaman LLM söylemez; onaylı kural gevşetilmez (İlke 2).
`HIBRIT_KATMAN` kapalıyken paket hiç çağrılmaz ve davranış Aşama 0 ile birebir aynıdır (tests/test_hibrit_74.py T1).
Tasarım: docs/operasyon/hibrit_74_asama1_mimari.md.
"""
from __future__ import annotations

from src.config import settings


def acik() -> bool:
    """Tek anahtar: `settings.HIBRIT_KATMAN` (varsayılan AÇIK, kurucu kararı 15 Kas 2026)."""
    return bool(settings.HIBRIT_KATMAN)
