import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from src.medical_knowledge.normalizer import normalize_text
from src.medical_knowledge.provenance import get_rule_provenance, rule_provenance_version
from src.rules.registry import load_medications_unified


SEVERITY_RANK = {"safe": 0, "unknown": 1, "caution": 2, "avoid": 3}


@dataclass(frozen=True)
class MedicationFoodRule:
    rule_id: str
    medication: str
    aliases: list[str]
    risk_terms: list[str]
    severity: str
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "medication": self.medication,
            "aliases": self.aliases,
            "risk_terms": self.risk_terms,
            "severity": self.severity,
            "explanation": self.explanation,
        }


def build_decision_rules(unified: dict[str, Any]) -> dict[str, Any]:
    """Doğrulanmış birleşik kaynaktan karar kurallarını üretir; "info" kararı etkilemez."""
    rules = [
        MedicationFoodRule(
            rule_id=inter["message_key"],
            medication=med["id"],
            aliases=list(med["names"]),
            risk_terms=list(inter["ingredients"]),
            severity=inter["severity"],
            explanation=inter["note"],
        )
        for med in unified["medications"]
        for inter in med["interactions"]
        if inter["severity"] != "info"
    ]
    return {"version": unified["version"], "rules": rules}


@lru_cache(maxsize=1)
def load_high_risk_medication_rules() -> dict[str, Any]:
    return build_decision_rules(load_medications_unified())


def high_risk_rules_version() -> str:
    return str(load_high_risk_medication_rules()["version"])


def rules_for_medication(normalized_name: str | None) -> list[MedicationFoodRule]:
    if not normalized_name:
        return []
    target = normalize_text(normalized_name)
    matches = []
    for rule in load_high_risk_medication_rules()["rules"]:
        aliases = [rule.medication, *rule.aliases]
        if any(normalize_text(alias) == target for alias in aliases):
            matches.append(rule)
    return matches


def taslak_ilac_mi(normalized_name: str | None) -> bool:
    """İlacın karar etkili TÜM kuralları taslak mı (kanıt kaydında `onaylayan` anahtarı var ve boş)?
    Taslak kapsamı dar tutar: eşleşmeyen besin için "kayıtlı kısıt yok" denemez. Kuralı olmayan ilaç taslak sayılmaz."""
    kurallar = rules_for_medication(normalized_name)
    if not kurallar:
        return False
    for kural in kurallar:
        kayit = get_rule_provenance(kural.rule_id)
        if not isinstance(kayit, dict):
            continue  # kanıt kaydı yok: onaysız say (fail-closed)
        if "onaylayan" not in kayit or kayit["onaylayan"]:
            return False  # eski onaylı kural (anahtar yok) ya da açıkça onaylanmış
    return True


def match_rules(normalized_medications: list[str], food_text: str) -> list[dict[str, Any]]:
    folded_food = normalize_text(food_text)
    matches: list[dict[str, Any]] = []
    for medication in normalized_medications:
        for rule in rules_for_medication(medication):
            matched_terms = [term for term in rule.risk_terms if _risk_term_present(folded_food, term)]
            if matched_terms:
                matches.append(
                    {
                        "rule_id": rule.rule_id,
                        "medication": rule.medication,
                        "matched_terms": matched_terms,
                        "severity": rule.severity,
                        "explanation": rule.explanation,
                        "source_type": "deterministic_rule",
                        "rule_version": high_risk_rules_version(),
                        "provenance_version": rule_provenance_version(),
                        "evidence": get_rule_provenance(rule.rule_id),
                    }
                )
    return matches


# Türkçe çekim (Görev 26-3b): kök + ek zinciri, kelime listesi DEĞİL. Metin `normalize_text` ile ünlü uyumu düşmüş
# ASCII'dir (ı->i, ü->u, ö->o, ğ->g); bu yüzden ek kümesi uyum varyantlarını birlikte taşır. Zincir en çok 3 ek:
# "greyfurt suyunu" (suyu+nu), "ispanaklarindan" (lar+in+dan). Ek olmayan kalıntı ("birazdan" = biraz+dan) eşleşmez.
_EKLER = (
    "ler", "lar", "leri", "lari", "li", "lu", "lik", "luk", "ci", "cu", "ki",  # -siz/-suz YOK: "sütsüz/alkolsüz" yokluk bildirir
    "si", "su", "i", "u", "e", "a", "ye", "ya", "yi", "yu", "ni", "nu", "ne", "na",
    "de", "da", "te", "ta", "den", "dan", "ten", "tan", "nde", "nda", "nden", "ndan",
    "in", "un", "nin", "nun", "le", "la", "yle", "yla", "ile", "im", "um", "imiz", "umuz", "iniz", "unuz", "miz", "niz",
)
_EK_ZINCIRI = "(?:" + "|".join(sorted(_EKLER, key=len, reverse=True)) + "){0,3}"
# Ünsüz yumuşaması: kök sonu k/t/p, ünlüyle başlayan ek önünde g/d/b olur (ispanak->ispanagi, yogurt->yogurdu, sarap->sarabi).
_YUMUSAMA = {"k": "g", "t": "d", "p": "b"}


@lru_cache(maxsize=512)
def _terim_deseni(needle: str) -> re.Pattern[str]:
    """Çok sözcüklü terimde her sözcük çekimlenebilir ("tuzun ikamesini"); yumuşama yalnız son sözcükte ve ≥4 harfli kökte
    (kısa kökte "sut"->"sudan", "et"->"edi" gibi ilgisiz sözcük üretir)."""
    kelimeler = needle.split()
    on = "".join(re.escape(k) + _EK_ZINCIRI + r"\s+" for k in kelimeler[:-1])
    son = kelimeler[-1]
    govde = on + re.escape(son) + _EK_ZINCIRI
    yumusak = _YUMUSAMA.get(son[-1])
    if yumusak and len(son) >= 4:
        govde += "|" + on + re.escape(son[:-1] + yumusak) + r"(?=[aeiuo])" + _EK_ZINCIRI
    return re.compile(rf"(?<![a-z0-9])(?:{govde})(?![a-z0-9])")


def _risk_term_present(normalized_food: str, term: str) -> bool:
    needle = normalize_text(term)
    if not needle:
        return False
    pattern = _terim_deseni(needle)
    for match in pattern.finditer(normalized_food):
        after = normalized_food[match.end():match.end() + 50]
        if re.match(
            r"^\s*(?:urunu\s+)?(?:icermez|icermeyen|bulunmaz|yok(?:tur)?|"
            r"kullanilmadan|yerine)",
            after,
        ):
            continue
        return True
    return False


def highest_severity(severities: list[str]) -> str:
    if not severities:
        return "safe"
    return max(severities, key=lambda severity: SEVERITY_RANK.get(severity, 0))
