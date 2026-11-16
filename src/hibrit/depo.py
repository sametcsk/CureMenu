"""Hibrit katmanın kişisiz deposu (Görev 74 Aşama 1, alembic 0022).

- `bilgi_onbellegi`: tipik içerik / genel bilgi önbelleği. Anahtar yalnız yemek adı ya da etken madde+besin; İLK YAZAN
  KAZANIR (aynı ad herkese aynı içerik; DUR-1 (b): canlı kayıt `canli_aday`, aylık denetimde tohuma alınır ya da silinir).
- `bosluk_sayaci`: ay bazında kural boşluğu sayacı. Yalnız BESİN adı sayılır; ilaç boşluğu skalerdir (DUR-2): ilaç için
  ad alan bir işlev YOK, şema da ilaç satırına ad yazılmasını reddeder. Sayaç best-effort: hata ürün isteğini bozmaz.
"""
from __future__ import annotations

import json
import logging

from src import saat
from src.db.core import _ensure_db, get_connection
from src.quality.ingredient_catalog import normalize_catalog_text

logger = logging.getLogger("healmenu.hibrit.depo")

ONBELLEK_TURLERI = ("tipik_icerik", "genel_bilgi", "ilac_besin_taslak")
ONBELLEK_DURUMLARI = ("tohum", "canli_aday", "reddedildi")
BESIN_BOSLUK_TURLERI = ("icerik", "ad")
AD_SINIRI = 40  # sayaca yazılan besin adı üst sınırı (serbest metin taşımasın)


def onbellek_oku(tur: str, anahtar: str, surum: str) -> dict | None:
    _ensure_db()
    with get_connection() as conn:
        satir = conn.execute(
            "SELECT icerik_json, durum, model, olusturma FROM bilgi_onbellegi WHERE tur = ? AND anahtar = ? AND surum = ?",
            (tur, anahtar, surum),
        ).fetchone()
    if satir is None:
        return None
    return {"icerik": json.loads(satir[0]), "durum": satir[1], "model": satir[2], "olusturma": satir[3]}


def onbellek_yaz(tur: str, anahtar: str, surum: str, icerik: dict, durum: str, model: str | None) -> dict:
    """Kaydı yazar; anahtar zaten varsa DOKUNMAZ ve saklı kaydı döndürür (eşzamanlı yazımlar aynı içeriğe yakınsar)."""
    if tur not in ONBELLEK_TURLERI or durum not in ONBELLEK_DURUMLARI:
        raise ValueError("geçersiz önbellek türü/durumu")
    _ensure_db()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO bilgi_onbellegi (tur, anahtar, surum, icerik_json, durum, model, olusturma) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (tur, anahtar, surum) DO NOTHING",
            (tur, anahtar, surum, json.dumps(icerik, ensure_ascii=False, sort_keys=True), durum, model,
             saat.simdi().isoformat()),
        )
        conn.commit()
    return onbellek_oku(tur, anahtar, surum)


def besin_anahtari(ad: str) -> str:
    return normalize_catalog_text(ad)[:AD_SINIRI]


def _artir(ay: str | None, tur: str, anahtar: str) -> None:
    try:
        _ensure_db()
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO bosluk_sayaci (ay, tur, anahtar, sayi) VALUES (?, ?, ?, 1) "
                "ON CONFLICT (ay, tur, anahtar) DO UPDATE SET sayi = bosluk_sayaci.sayi + 1",
                (ay or saat.simdi().strftime("%Y-%m"), tur, anahtar),
            )
            conn.commit()
    except Exception as e:  # noqa: BLE001 — sayaç best-effort (telemetri kuralı): ürün isteğini bozmaz
        logger.warning("event=hibrit_bosluk_sayaci_hata tur=%s hata=%s", tur, type(e).__name__)


def bosluk_besin(tur: str, ad: str, *, ay: str | None = None) -> None:
    """Besin adı boşluğu (+1). Ad normalize edilir ve kısaltılır; boş ad sayılmaz."""
    if tur not in BESIN_BOSLUK_TURLERI:
        raise ValueError("geçersiz boşluk türü")
    anahtar = besin_anahtari(ad)
    if anahtar:
        _artir(ay, tur, anahtar)


def bosluk_kuralsiz_ilac(*, ay: str | None = None) -> None:
    """Kimliği belli kuralsız ilaç kartı (+1). Skaler: ilaç adı ya da kimliği ALINMAZ (DUR-2)."""
    _artir(ay, "kuralsiz_ilac", "-")
