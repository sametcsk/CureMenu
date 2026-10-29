from dataclasses import asdict, dataclass
import re
from typing import Any

from src.medical_knowledge.bioportal_client import BioPortalClient, default_bioportal_client


TR_MAP = str.maketrans(
    {
        "ç": "c",
        "ğ": "g",
        "ı": "i",
        "ö": "o",
        "ş": "s",
        "ü": "u",
        "Ç": "c",
        "Ğ": "g",
        "İ": "i",
        "I": "i",
        "Ö": "o",
        "Ş": "s",
        "Ü": "u",
    }
)

@dataclass(frozen=True)
class NormalizedMedication:
    original: str
    normalized_name: str | None
    source_type: str
    pref_label: str | None = None
    ontology_id: str | None = None
    cui: str | None = None
    semantic_types: list[str] | None = None
    synonyms: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_text(value: str) -> str:
    return (value or "").strip().translate(TR_MAP).casefold()


# Sınıf sözcüğü: tek bir etken maddeye bağlanmaz; tanınmaz (bilinmeyen ilaç = "Emin değilim").
_SINIF_SOZCUKLERI = frozenset({"statin"})


def _build_local_aliases() -> dict[str, str]:
    """Tek kaynak: src/rules/medications_unified.json (id + names). Kodda ikinci liste tutulmaz."""
    from src.rules.registry import load_medications_unified

    aliases: dict[str, str] = {}
    for med in load_medications_unified()["medications"]:
        for name in (med["id"], *med["names"]):
            key = normalize_text(name)
            if key in _SINIF_SOZCUKLERI:
                continue
            if aliases.setdefault(key, med["id"]) != med["id"]:
                raise ValueError(f"ilac adi iki ilaca gidiyor: {key}")
    return aliases


LOCAL_MEDICATION_ALIASES = _build_local_aliases()

# Kombinasyon ürünler kapsam dışı: tek etken maddeye sessizce eşleşmez (fail-closed).
_KOMBINASYON_IZI = re.compile(r"[+/&,]|(?<![a-z0-9])(?:plus|hct|hctz|comp|combi|co|ve|ile|and)(?![a-z0-9])|co-")


_MEDICATION_MENTION_PATTERNS = (
    re.compile(
        r"(?P<name>[A-Za-zÇĞİÖŞÜçğıöşü][A-Za-zÇĞİÖŞÜçğıöşü0-9.-]{1,39})\s+"
        r"(?:(?:adlı|adli|isimli)\s+)?(?:ila[cç](?:ı|i|ını|ini)?\s+)?"
        r"kullan(?:ıyorum|iyorum|maktayım|maktayim)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:ilacım|ilacim|ilacın adı|ilacin adi|ilaç adı)\s*[:=-]?\s*"
        r"(?P<name>[A-Za-zÇĞİÖŞÜçğıöşü][A-Za-zÇĞİÖŞÜçğıöşü0-9.-]{1,39})",
        re.IGNORECASE,
    ),
)


def extract_medication_mentions(text: str) -> list[str]:
    """Extract explicit medication mentions without using an LLM."""
    found: list[str] = []
    seen: set[str] = set()
    stopwords = {
        "ben",
        "bunu",
        "onu",
        "duzenli",
        "düzenli",
        "surekli",
        "sürekli",
        "ilac",
        "ilaç",
        "ilaci",
        "ilacı",
    }
    for pattern in _MEDICATION_MENTION_PATTERNS:
        for match in pattern.finditer(text or ""):
            name = match.group("name").strip(" .,:;!?()[]{}")
            key = normalize_text(name)
            has_medication_context = bool(re.search(r"\bila[cç]", text or "", re.IGNORECASE))
            looks_like_named_product = bool(name[:1].isupper()) or canonical_medication_name(name) is not None
            if key in stopwords or not (has_medication_context or looks_like_named_product):
                continue
            if name and key not in seen:
                seen.add(key)
                found.append(name)
    return found


def _candidate_values(result: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for key in ("prefLabel", "notation", "cui"):
        value = result.get(key)
        if isinstance(value, str):
            values.append(value)
    synonyms = result.get("synonym")
    if isinstance(synonyms, list):
        values.extend(str(item) for item in synonyms)
    elif isinstance(synonyms, str):
        values.append(synonyms)
    return values


def canonical_medication_name(value: str) -> str | None:
    normalized = normalize_text(value)
    if _KOMBINASYON_IZI.search(normalized):
        return None
    if normalized in LOCAL_MEDICATION_ALIASES:
        return LOCAL_MEDICATION_ALIASES[normalized]
    # Çekimli yazım ("metforminim", "metformini"): sınırlı ek zinciri, sağ-açık DEĞİL (Görev 39).
    from src.quality.turkce_eslestirici import normalize as eslestirici_normalize, terim_deseni

    metin = eslestirici_normalize(value)
    bulunan = {
        canonical
        for alias, canonical in LOCAL_MEDICATION_ALIASES.items()
        if terim_deseni(eslestirici_normalize(alias), False).search(metin)
    }
    # İki farklı bilinen ilaç adı = kombinasyon/belirsiz yazım: tek etken maddeye eşlenmez.
    return next(iter(bulunan)) if len(bulunan) == 1 else None


class MedicationNormalizer:
    def __init__(self, bioportal_client: BioPortalClient | None = None) -> None:
        self._bioportal_client = bioportal_client or default_bioportal_client()
        self._cache: dict[str, NormalizedMedication] = {}

    def normalize(self, medication: str) -> NormalizedMedication:
        original = (medication or "").strip()
        cache_key = normalize_text(original)
        if cache_key in self._cache:
            return self._cache[cache_key]

        canonical = canonical_medication_name(original)
        if canonical:
            result = NormalizedMedication(
                original=original,
                normalized_name=canonical,
                source_type="local_fallback",
                pref_label=canonical,
            )
            self._cache[cache_key] = result
            return result

        for hit in self._bioportal_client.search(original):
            for candidate in _candidate_values(hit):
                canonical = canonical_medication_name(candidate)
                if canonical:
                    result = NormalizedMedication(
                        original=original,
                        normalized_name=canonical,
                        source_type="bioportal",
                        pref_label=str(hit.get("prefLabel") or canonical),
                        ontology_id=str(hit.get("@id") or hit.get("id") or "") or None,
                        cui=str(hit.get("cui") or "") or None,
                        semantic_types=hit.get("semanticType") if isinstance(hit.get("semanticType"), list) else None,
                        synonyms=hit.get("synonym") if isinstance(hit.get("synonym"), list) else None,
                    )
                    self._cache[cache_key] = result
                    return result

        result = NormalizedMedication(
            original=original,
            normalized_name=None,
            source_type="local_fallback",
            pref_label=None,
        )
        self._cache[cache_key] = result
        return result

    def normalize_many(self, medications: list[str]) -> list[NormalizedMedication]:
        return [self.normalize(medication) for medication in medications or [] if str(medication or "").strip()]
