"""Karar kartının dayanağı (Görev 74 Aşama 0 (d)): `KararKarti.sozluk()["kaynak_etiketi"]`.

YALNIZ veriden türetilir; seviye ve kural kimliği değiştirmez. En zayıf halka kazanır, onay asla fazla söylenmez:
- besin/hastalık kuralı: ham kayıtta `durum=diyetisyen_onayli` + dolu `onaylayan` → onaylı; onaysız alerji/intolerans kuralı
  `kisit_turu`'ndan "… kaydına göre" (kurucu kararı 15 Kas 2026); diğer onaysız kural → taslak;
- ilaç kuralı: onay yalnız DOLU `onaylayan` ile; eczacı onayı bekleyen kural tam onaylıdan zayıf;
- kural kaydı olmayan motor kimliği → "Kayıtlı kural yok".
"""
from __future__ import annotations

import json
from functools import lru_cache

from src.medical_knowledge.medication_rules import eczaci_onayi_bekliyor_mu, kural_taslak_mi
from src.medical_knowledge.provenance import get_rule_provenance
_GENEL_BILGI_KIMLIKLERI = frozenset({"medication:kuralsiz", "medication:taslak_genel"})
from src.messages import (  # noqa: E402
    KAYNAK_GENEL_BILGI, KAYNAK_ECZACI_BEKLIYOR, KAYNAK_KAYIT_ETIKETLERI, KAYNAK_KURAL_YOK, KAYNAK_ONAYLI_KURAL, KAYNAK_STANDART_TARIF,
    KAYNAK_TASLAK_KURAL,
)
from src.quality.besin_karari import _YOKSUN_SIFAT, KISIT_YOK
from src.quality.ingredient_catalog import normalize_catalog_text


@lru_cache(maxsize=1)
def _besin_kurallari() -> dict[str, dict]:
    """Ham kural kayıtları: doğrulanmış kayıt (`load_food_constraint_registry`) onay alanlarını (`durum`, `onaylayan`)
    taşımaz; onay kuralın kendi dosyasından okunur."""
    from src.rules.registry import FOOD_CONSTRAINT_RULE_PATH

    return {r["rule_id"]: r for r in json.loads(FOOD_CONSTRAINT_RULE_PATH.read_text(encoding="utf-8"))["profile_rules"]}


def _kimlik_kaynagi(kimlik: str) -> tuple[int, str]:
    """(sıra, etiket); küçük sıra = zayıf dayanak. Kural kaydı değilse (motorun boşluk kimliği) en zayıfı."""
    if kimlik in _GENEL_BILGI_KIMLIKLERI:  # Görev 74: ilaç kaydı var, kural yok/onaysız → dayanak "Genel bilgi"
        return 0, KAYNAK_GENEL_BILGI
    besin = _besin_kurallari().get(kimlik)
    if besin is not None:
        if besin.get("durum") == "diyetisyen_onayli" and besin.get("onaylayan"):
            return 3, KAYNAK_ONAYLI_KURAL
        kayit = KAYNAK_KAYIT_ETIKETLERI.get(str(besin.get("kisit_turu")))
        return (2, kayit) if kayit else (1, KAYNAK_TASLAK_KURAL)
    kayit = get_rule_provenance(kimlik)
    if kayit is not None:  # ilaç–besin kuralı
        # Etiket onayı yalnız DOLU `onaylayan` ile söyler; anahtarsız "eski onaylı" kayıt (karar kapsamı için onaylı,
        # `kural_taslak_mi`) etikette taslaktır (bağımsız inceleme YÜKSEK-1). Karar davranışı değişmez.
        if kural_taslak_mi(kimlik) or not str(kayit.get("onaylayan") or "").strip():
            return 1, KAYNAK_TASLAK_KURAL
        return (2, KAYNAK_ECZACI_BEKLIYOR) if eczaci_onayi_bekliyor_mu(kimlik) else (3, KAYNAK_ONAYLI_KURAL)
    return 0, KAYNAK_KURAL_YOK


def _standart_tarif(ad: str) -> dict | None:
    """`besin_karari._malzemeler` ile aynı arama: ad ya da yoksun sıfatlı adın yalın hâli."""
    from src.standart_yemek import bul

    ilk, _, kalan = normalize_catalog_text(ad).partition(" ")
    return bul(ad) or (bul(kalan) if kalan and _YOKSUN_SIFAT.search(ilk + " ") else None)


def kaynak_etiketi(yemek: str, kimlikler, karar: str) -> str:
    """Standart tariften gelen içerik, tarif onaylı değilse ve karar içeriğe bağlıysa eklenir (içerikten bağımsız kural,
    ör. KBH genel kuralı `ingredient_group: null`, eki almaz)."""
    kaynaklar = [_kimlik_kaynagi(k) for k in kimlikler] or [(0, KAYNAK_KURAL_YOK)]
    en_zayif = min(s for s, _ in kaynaklar)
    etiket = ", ".join(dict.fromkeys(e for s, e in kaynaklar if s == en_zayif))
    tarif = _standart_tarif(yemek)
    icerige_bagli = karar == KISIT_YOK or any(
        bool(_besin_kurallari()[k].get("ingredient_group")) if k in _besin_kurallari() else get_rule_provenance(k) is not None
        for k in kimlikler)
    if tarif and tarif.get("durum") != "onayli" and icerige_bagli:
        etiket = f"{etiket} · {KAYNAK_STANDART_TARIF.format(durum=tarif['durum'])}"
    return etiket
