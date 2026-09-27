import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from src.rules.registry import load_ingredient_catalog


def normalize_catalog_text(value: str) -> str:
    folded = unicodedata.normalize("NFKD", str(value or "").casefold())
    without_marks = "".join(char for char in folded if not unicodedata.combining(char))
    return without_marks.translate(str.maketrans({"ı": "i"})).strip()


# Normalizasyon sonrası kalan ünlüler: ö→o, ü→u, ı→i dönüşmüş olur.
_UNLULER = re.compile(r"[aeiou]")
# Ünsüz yumuşaması: k→ğ normalizasyonda g'ye düşer, bu yüzden hedef "g".
_YUMUSAMA = {"k": "g", "t": "d", "p": "b"}
# Hâl ekleri (G4 K1): yönelme -a/-ya/-na, bulunma/ayrılma -da/-ta/-nda/-dan, vasıta -la/-yla,
# ilgi -ın/-nın, belirtme -yı. "sütte", "tereyağında", "yumurtayı" eskiden eşleşmiyordu.
# Fikstür taraması (.tmp/reports/k1_hal_eki_tarama.txt): yeni eşleşmelerin hepsi yalın hâli zaten
# eşleşen kelimenin çekimi. Tek heceli köklerin yumuşama yasağı ("suda") aşağıda aynen korunur.
_HAL_EKLERI = "(?:[yn]?[ae]|n?[dt][ae]n?|y?l[ae]|n?[iu]n|y[iu])"
# İyelik ve türetme ekleri: -ı/-i/-u/-ü, -sı/-si/-su/-sü, -lı/-li, -lık/-lik; ardından isteğe bağlı hâl eki.
_EKLER = f"(?:i|u|si|su|li|lu|lik|luk)?{_HAL_EKLERI}?"
# Yumuşamış kökten sonra yalnızca ünlüyle başlayan ek gelebilir ("ekmeğ" + "i", "ekmeğ" + "i" + "nde").
_YUMUSAK_EKLER = f"(?:i|u|e|a){_HAL_EKLERI}?"


# Saf str -> str: aynı alias her profil x tarif kontrolünde yeniden kuruluyordu
# (tek suz_tarifleri çağrısında 356.781 kez). Dönen değer değişmez bir dizedir.
@lru_cache(maxsize=4096)
def build_turkish_stem_pattern(normalized_alias: str) -> str:
    """Normalize edilmiş bir alias için Türkçe ek + ünsüz yumuşaması desenini üret.

    Tek kaynak: hem serbest metin yolu (`rule_engine.contains_positive_food_mention`)
    hem katalog yolu (`IngredientCatalog.resolve_all`) bu deseni kullanır; iki yolun
    ayrışması klinik olarak bir sızıntı yolu açar.

    Yumuşamış kök YALNIZCA alias'ın son kelimesi en az iki ünlü içeriyorsa üretilir.
    Tek heceli kökler ("süt", "malt", "frik") yumuşatılırsa gündelik kelimeler gıda
    sanılır: "sut" → "sud" + "-a" = "suda", yani "suda haşlanmış brokoli" süt
    alerjisini tetiklerdi. Yumuşamamış dal her koşulda aktif kalır.
    """
    duz = rf"{re.escape(normalized_alias)}{_EKLER}"
    if normalized_alias.endswith("yagi"):
        # Bileşik adın iyelik eki ek alınca düşer: "tereyağı" → "tereyağlı", "susam yağı" → "susam yağlı".
        duz = rf"(?:{duz}|{re.escape(normalized_alias[:-1])}{_EKLER})"
    son_kelime = normalized_alias.rsplit(" ", 1)[-1]
    son_harf = son_kelime[-1:]
    if son_harf not in _YUMUSAMA or len(_UNLULER.findall(son_kelime)) < 2:
        return duz
    yumusak = normalized_alias[:-1] + _YUMUSAMA[son_harf]
    return rf"(?:{duz}|{re.escape(yumusak)}{_YUMUSAK_EKLER})"


@dataclass(frozen=True)
class IngredientMatch:
    raw_value: str
    matched_alias: str
    ingredient: dict[str, Any]

    @property
    def canonical_name(self) -> str:
        return str(self.ingredient["canonical_name"])


class IngredientCatalog:
    """Resolve explicit ingredient wording to a small, versioned catalog."""

    def __init__(self) -> None:
        registry = load_ingredient_catalog()
        self.version = str(registry["version"])
        self.ingredients = list(registry["ingredients"])
        aliases: list[tuple[str, str, dict[str, Any]]] = []
        for ingredient in self.ingredients:
            for alias in [ingredient["canonical_name"], *ingredient["aliases"]]:
                normalized_alias = normalize_catalog_text(alias)
                if normalized_alias:
                    aliases.append((normalized_alias, str(alias), ingredient))
        self._aliases = sorted(aliases, key=lambda item: len(item[0]), reverse=True)

    def resolve_all(self, value: str) -> list[IngredientMatch]:
        normalized = normalize_catalog_text(value)
        if not normalized:
            return []

        candidates: list[tuple[int, int, str, dict[str, Any]]] = []
        for normalized_alias, display_alias, ingredient in self._aliases:
            pattern = re.compile(
                rf"(?<![a-z0-9]){build_turkish_stem_pattern(normalized_alias)}(?![a-z0-9])"
            )
            for match in pattern.finditer(normalized):
                candidates.append((match.start(), match.end(), display_alias, ingredient))

        selected: list[tuple[int, int, str, dict[str, Any]]] = []
        for candidate in sorted(candidates, key=lambda item: (item[0], -(item[1] - item[0]))):
            start, end, _, _ = candidate
            if any(start < selected_end and end > selected_start for selected_start, selected_end, _, _ in selected):
                continue
            selected.append(candidate)

        return [
            IngredientMatch(raw_value=value, matched_alias=alias, ingredient=ingredient)
            for _, _, alias, ingredient in selected
        ]

    def resolve(self, value: str) -> IngredientMatch | None:
        matches = self.resolve_all(value)
        return matches[0] if matches else None
