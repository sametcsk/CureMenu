"""Bütçe bağlamı kurucusu (Görev 25d-2): router'dan taşındı, davranış birebir.

Hem `/api/budget/*` router'ı hem CureBot v2 araçları aynı `Baglam`'ı buradan kurar (kopya yok).
Profil/plan/güvenlik denetimi/tarif çözümü burada bağlanır; iş mantığı `src/budget/servis.py`'dedir.
Hata sözleşmesi eskisi gibi `HTTPException` (404 profil yok, 422 aile kapsamı).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import HTTPException

from src.budget.servis import Baglam
from src.database import artifact_getir, profil_getir_db
from src.db.meal_status import plan_ref
from src.messages import PROFIL_BULUNAMADI
from src.models import RecipeRecommendation
from src.profile_context import resolve_profile_snapshot
from src.quality.evidence import render_finding
from src.routers.profile import _kalori_sinirlari, plan_ogun_degisimini_uygula
from src.routers.tools import _check_tool_output_safety
from src.verified_recipes import guvenli_tarif_cozucu, suz_tarifleri

_KATEGORI = {"breakfast": "kahvaltı", "lunch": "ana yemek", "dinner": "ana yemek"}
_ARA_OGUN = "ara öğün"
_ADAY_SINIRI = 15  # güvenlik denetimi pahalı: kalori sırasına göre ilk N aday denetlenir
AILE_MESAJI = "Günlük bütçe tek bir kişi için hesaplanır; aile/çoklu seçim desteklenmiyor."


def denetim_sonucu(snapshot, model: RecipeRecommendation) -> dict[str, Any]:
    s = _check_tool_output_safety(snapshot, model)
    kural_idleri = [f"{f.get('restriction_type')}:{f.get('restriction_identifier')}" for f in (s.get("evidence_findings") or [])]
    nedenler = list(s.get("reasons") or [])
    return {"blocked": bool(s["blocked"]), "takildi": bool(s["blocked"] or kural_idleri), "kural_idleri": kural_idleri,
            "nedenler": nedenler, "uyari": s.get("warning") or "",
            # Kural motorunun kullanıcıya okunur açıklaması (ör. ilaç–besin etkileşimi); kimlik yalnız teknik ayrıntıdır.
            "aciklamalar": list(dict.fromkeys(a for a in (render_finding(f) for f in (s.get("evidence_findings") or [])) if a.strip()))}


def siki(karar: dict[str, Any]) -> dict[str, Any]:
    """Alışkanlık ve önerilen yemek için SIKI ölçüt: engel VEYA herhangi bir kural bulgusu (ör. statin + greyfurt, 'caution')."""
    return {**karar, "blocked": karar["takildi"]}


def kur(kimlik: str, account_id: str, kimin_icin: str, db: sqlite3.Connection, *, denetim=None) -> Baglam:
    """`denetim`: (snapshot, RecipeRecommendation) -> karar sözlüğü; verilmezse `denetim_sonucu` (router mutasyon testi için enjekte edilebilir)."""
    _denetim = denetim or denetim_sonucu
    profil = profil_getir_db(kimlik, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    snapshot = resolve_profile_snapshot(kimlik, kimin_icin, db=db)
    if snapshot.target_scope not in ("self", "member"):
        raise HTTPException(status_code=422, detail=AILE_MESAJI)
    uye = profil.ana_kullanici if snapshot.target_scope == "self" else next(
        m for m in profil.aile_uyeleri if m.id == snapshot.target_key
    )
    kayit = artifact_getir(kimlik, snapshot.target_key, "weekly_plan", conn=db)
    try:
        plan = json.loads(kayit["data_json"])["plan"] if kayit else None
    except (TypeError, ValueError, KeyError):
        plan = None
    plan = plan if isinstance(plan, dict) else None

    def kalem_denetle(ad: str) -> dict[str, Any]:
        return _denetim(snapshot, RecipeRecommendation(name=ad, ingredients=[ad], preparation="Bütçe kalemi.", portion=""))

    def denetle(ad: str) -> dict[str, Any]:
        return siki(kalem_denetle(ad))

    tarif_cozucu = guvenli_tarif_cozucu(snapshot, conn=db)

    def aday_getir(slot: dict[str, Any]):
        kategori = _KATEGORI.get(slot["ogun"], _ARA_OGUN)
        adaylar = [
            t for t in suz_tarifleri(snapshot, kategori=kategori, limit=None, conn=db)
            if t["kalori"] is not None and slot["kalori"] is not None and t["kalori"] < slot["kalori"]
        ]
        adaylar.sort(key=lambda t: (-t["kalori"], t["recipe_id"]))
        # Her aday, tüm malzemeleriyle AYNI güvenlik denetiminden (ilaç-besin dahil) geçer; geçmeyen sunulmaz.
        return [
            t for t in adaylar[:_ADAY_SINIRI]
            if not siki(_denetim(snapshot, RecipeRecommendation(
                name=t["ad"], ingredients=list(t["malzemeler"]) or [t["ad"]],
                preparation=t.get("hazirlanis") or "Bütçe önerisi.", portion=t.get("porsiyon") or "")))["blocked"]
        ]

    def plan_degistirici(gun: int, ogun: str, degisimler: list[dict]):
        return plan_ogun_degisimini_uygula(kimlik, account_id, kimin_icin, gun, ogun, degisimler, db)

    return Baglam(
        kimlik=kimlik, account_id=account_id, target_key=snapshot.target_key,
        makro_key="self" if snapshot.target_scope == "self" else snapshot.target_key,
        uye=uye.model_dump(mode="json"), kalori_sinirlari=_kalori_sinirlari(), plan=plan,
        plan_ref=plan_ref(plan) if plan else None, tarif_cozucu=tarif_cozucu, aday_getir=aday_getir,
        denetle=denetle, kalem_denetle=kalem_denetle, plan_degistirici=plan_degistirici, db=db,
    )
