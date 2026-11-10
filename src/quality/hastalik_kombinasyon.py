"""Hastalık kombinasyonu notları (Görev 44, Hüsna toplu formu sayfa 3).

Saf ve deterministik: profil hastalıklarını `daily_limits.hastalik_kodlari` ile kodlara çözer, tablodaki
kod kümesi profilin alt kümesiyse notu döndürür. Karar SEVİYESİNİ değiştirmez (yalnız karta not eklenir);
hastalık hiçbir zaman yasaklı malzemeye dönüşmez (değişmez 1). Kullanıcıya SAYISIZ genel metin gider;
Hüsna'nın sayıları `ic_kanit` içinde kalır ve burada hiç okunmaz.

Sıra: yönlendirme metni önce, motor notları altında (hiçbiri bastırılmaz).
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from src.rules.daily_limits import hastalik_kodlari

_YOL = Path(__file__).resolve().parents[1] / "rules" / "hastalik_kombinasyonlari.json"
_TURLER = ("yonlendir", "motor_notu")
_BILINEN_KODLAR = frozenset({"kidney", "diabetes", "hypertension", "gout", "celiac", "heart"})


class KombinasyonKaydiHatasi(ValueError):
    """Tablo bozuksa açılışta/ilk kullanımda hata verir (fail-closed)."""


@lru_cache(maxsize=1)
def _tablo() -> tuple[dict, ...]:
    try:
        ham = json.loads(_YOL.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as hata:
        raise KombinasyonKaydiHatasi(f"hastalik_kombinasyonlari okunamadı: {hata}") from hata
    if not isinstance(ham, dict) or ham.get("schema_version") != 1 or not ham.get("kombinasyonlar"):
        raise KombinasyonKaydiHatasi("hastalik_kombinasyonlari: şema geçersiz")
    kayitlar, kimlikler = [], set()
    for sira, kayit in enumerate(ham["kombinasyonlar"]):
        kimlik = str(kayit.get("id") or "").strip()
        kodlar = kayit.get("kodlar")
        metin = str(kayit.get("metin") or "").strip()
        if not kimlik or kimlik in kimlikler:
            raise KombinasyonKaydiHatasi(f"kayıt #{sira}: id yok ya da tekrar")
        if kayit.get("tur") not in _TURLER:
            raise KombinasyonKaydiHatasi(f"{kimlik}: tur geçersiz")
        if not isinstance(kodlar, list) or len(kodlar) < 2 or not set(kodlar) <= _BILINEN_KODLAR:
            raise KombinasyonKaydiHatasi(f"{kimlik}: kodlar geçersiz")
        if not metin or re.search(r"\d", metin):
            raise KombinasyonKaydiHatasi(f"{kimlik}: metin boş ya da sayı içeriyor (kullanıcı metni sayısız olmalı)")
        if not (kayit.get("ic_kanit") or {}).get("husna_metni"):
            raise KombinasyonKaydiHatasi(f"{kimlik}: ic_kanit yok")
        kimlikler.add(kimlik)
        kayitlar.append({"id": kimlik, "kodlar": frozenset(kodlar), "tur": kayit["tur"], "metin": metin})
    return tuple(kayitlar)


def kombinasyon_notlari(hastaliklar) -> tuple[str, ...]:
    """Profil hastalıklarına uyan kombinasyon notları (yönlendirme önce). Tek hastalıkta boş döner."""
    kodlar = set(hastalik_kodlari(list(hastaliklar or [])))
    if len(kodlar) < 2:
        return ()
    eslesen = [k for k in _tablo() if k["kodlar"] <= kodlar]
    eslesen.sort(key=lambda k: k["tur"] != "yonlendir")  # kararlı sıralama: tablo sırası korunur
    return tuple(dict.fromkeys(k["metin"] for k in eslesen))
