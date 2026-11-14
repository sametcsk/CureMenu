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


@lru_cache(maxsize=1)
def _kural_kodlari() -> dict[str, frozenset[str] | None]:
    """Kural kimliği → bağlı hastalık kodları (Görev 64). Besin kuralında kodlar `hastaliklar` alanı alias'larından
    (doğrudan ya da çapraz alan) `hastalik_kodlari` ile türetilir — ayrı liste yok. Hastalık alias'ı olup koda
    çözülemeyen kural None (çözülemedi); alerji kuralı boş küme (çözüldü, hastalığa bağlı değil). İlaç kuralları ve
    sentetik kimlikler eşlemede YOK → çözülemez (kurucu kararı ORTA-2 (a), 13 Kas 2026: ilaç kartında not gösterilir)."""
    from src.rules.registry import load_food_constraint_registry

    eslem: dict[str, frozenset[str] | None] = {}
    for kural in load_food_constraint_registry()["profile_rules"]:
        aliaslar = [*(kural["profile_aliases"] if kural["profile_field"] == "hastaliklar" else ()),
                    *kural["cross_field_aliases"].get("hastaliklar", ())]
        kodlar = frozenset(hastalik_kodlari(aliaslar)) if aliaslar else frozenset()
        eslem[kural["rule_id"]] = None if aliaslar and not kodlar else kodlar
    return eslem


def _karta_bagli(kombinasyon: frozenset[str], kural_kimlikleri) -> bool:
    """Fail-closed (kurucu şartı, 13 Kas 2026): kimliklerden biri hastalık koduna çözülemiyorsa (bilinmeyen/sentetik
    kimlik, boş eşleme) bağlı sayılır; not yalnız TÜM kimlikler çözülmüş ve hiçbiri kombinasyona bağlı değilse düşer."""
    if not kural_kimlikleri:
        return True  # "Kısıt yok" olmayan kimliksiz kart: çözüldüğü kanıtlanamaz (odaklı inceleme DÜŞÜK-1)
    eslem = _kural_kodlari()
    for kimlik in kural_kimlikleri:
        kodlar = eslem.get(kimlik)
        if kodlar is None or kodlar & kombinasyon:
            return True
    return False


def kombinasyon_notlari(hastaliklar, *, kural_kimlikleri=None, kisit_yok: bool = False) -> tuple[str, ...]:
    """Profil hastalıklarına uyan kombinasyon notları (yönlendirme önce). Tek hastalıkta boş döner.

    `kural_kimlikleri` verilirse (karar kartı, Görev 64) not karttan türetilir: `yonlendir` notu HER ZAMAN;
    `motor_notu` yalnız kart "Kısıt yok" değilse ve kart kombinasyonun bir hastalığına bağlıysa (`_karta_bagli`).
    Verilmezse profil düzeyi (bütün eşleşen notlar). Karar seviyesini değiştirmez."""
    kodlar = set(hastalik_kodlari(list(hastaliklar or [])))
    if len(kodlar) < 2:
        return ()
    eslesen = [k for k in _tablo() if k["kodlar"] <= kodlar]
    if kural_kimlikleri is not None:
        eslesen = [k for k in eslesen if k["tur"] == "yonlendir"
                   or (not kisit_yok and _karta_bagli(k["kodlar"], tuple(kural_kimlikleri)))]
    eslesen.sort(key=lambda k: k["tur"] != "yonlendir")  # kararlı sıralama: tablo sırası korunur
    return tuple(dict.fromkeys(k["metin"] for k in eslesen))
