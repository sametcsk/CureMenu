"""Alışkanlıklar (ör. sabah kahvesi, akşam tatlısı): kullanıcı onayıyla kaydedilir, güne baştan yerleştirilir.

Güvenlik kuralına (ilaç-besin, alerji, intolerans, hastalık) takılan alışkanlık bütçeye YERLEŞTİRİLMEZ;
kural motorunun kararı (kural kimlikleri ve nedenler) döner. Denetim her yerleştirmede yeniden yapılır:
profil sonradan değişirse (yeni ilaç/alerji) eski bir alışkanlık sessizce kalmaz.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

SAAT_DILIMLERI = ("sabah", "ogle", "aksam", "gece")
SIKLIKLAR = ("her_gun", "hafta_ici", "hafta_sonu")

# denetle(ad) -> {"blocked": bool, "kural_idleri": [...], "nedenler": [...]}
Denetle = Callable[[str], "dict[str, Any]"]


def gunde_gecerli_mi(siklik: str, tarih: date) -> bool:
    hafta_sonu = tarih.weekday() >= 5
    return siklik == "her_gun" or (siklik == "hafta_sonu" and hafta_sonu) or (siklik == "hafta_ici" and not hafta_sonu)


def yerlestir(
    aliskanliklar: list[dict[str, Any]], tarih: date, denetle: Denetle,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(yerleşenler, reddedilenler). O gün geçerli olmayan alışkanlık ne yerleşir ne reddedilir."""
    yerlesen, reddedilen = [], []
    for a in aliskanliklar:
        if not gunde_gecerli_mi(a["siklik"], tarih):
            continue
        karar = denetle(a["ad"])
        if karar.get("blocked"):
            reddedilen.append({"habit_id": a["habit_id"], "ad": a["ad"],
                               "kural_idleri": list(karar.get("kural_idleri") or []), "nedenler": list(karar.get("nedenler") or [])})
        else:
            yerlesen.append(a)
    return yerlesen, reddedilen
