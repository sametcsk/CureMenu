"""besin_karar: yemek/malzeme adları için deterministik karar kartı (alerji/intolerans/hastalık/ilaç–besin)."""
from __future__ import annotations

from pydantic import Field

from src.curebot_v2.araclar import GirdiTemel, tamam
from src.curebot_v2.baglam import TurBaglami
from src.quality.besin_karari import EMIN_DEGIL, KISIT_YOK, karar_kartlari
from src.quality.food_constraints import resolve_food_constraints_from_snapshot

ACIKLAMA = (
    "Verilen yemek/malzeme adları için profil kurallarına göre karar kartı döner (Kaçın / Dikkat / Emin değilim / "
    "Kayıtlı kısıt bulunmadı). 'Kayıtlı kısıt bulunmadı' bir onay DEĞİLDİR."
)


class Girdi(GirdiTemel):
    adlar: list[str] = Field(min_length=1, max_length=5)


def calistir(tb: TurBaglami, g: Girdi) -> dict:
    adlar = [a.strip()[:80] for a in g.adlar if a and a.strip()]
    fc = resolve_food_constraints_from_snapshot(tb.snapshot)
    kartlar = karar_kartlari(fc, list(tb.ilaclar if tb.ilaclar is not None else tb.snapshot.medications), list(tb.snapshot.diseases), adlar)
    return tamam(
        {
            "kartlar": [k.sozluk(llm=True) for k in kartlar],  # araç sonucu modele gider: tanınmayan ilaç adı yok
            "onay_degil": [k.yemek for k in kartlar if k.karar == KISIT_YOK],  # "kısıt yok" ≠ "güvenli"
            "profil_cozumsuz": bool(fc.unresolved_profile_items),  # çözümlenemeyen alerji metni varsa kararlar eksik olabilir
        },
        bilinmiyor=[f"karar:{k.yemek}" for k in kartlar if k.karar == EMIN_DEGIL],
        kaynak="kural_motoru",
    )
