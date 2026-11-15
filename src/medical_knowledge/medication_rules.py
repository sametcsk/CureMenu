import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from src.medical_knowledge.normalizer import normalize_text
from src.quality.turkce_eslestirici import normalize, terim_deseni
from src.messages import ECZACI_INCELEMESI_NOTU, TASLAK_KURAL_NOTU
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


def kural_taslak_mi(rule_id: str) -> bool:
    """Kural bazında: onay YALNIZ dolu `onaylayan` ile. Kanıt kaydı yok, anahtar yok ya da boş → taslak (fail-closed).
    Görev 74 Aşama 1 adım 3 (kurucu kararı, seçenek 2): anahtarsız "eski onaylı" sayılmaz; onay kaydı uydurulmaz."""
    kayit = get_rule_provenance(rule_id)
    if not isinstance(kayit, dict):
        return True
    return not str(kayit.get("onaylayan") or "").strip()


def kural_metni(kural: dict[str, Any]) -> str:
    """Eşleşen kuralın kullanıcıya giden açıklaması; taslak (uzman onaysız) kurala `TASLAK_KURAL_NOTU` eklenir.
    Yalnız metin: seviye/karar değişmez (Görev 37-2)."""
    metin = str(kural.get("explanation") or "")
    if metin and kural_taslak_mi(str(kural.get("rule_id") or "")):
        return f"{metin} {TASLAK_KURAL_NOTU}"
    if metin and eczaci_onayi_bekliyor_mu(str(kural.get("rule_id") or "")):
        return f"{metin} {ECZACI_INCELEMESI_NOTU}"
    return metin


def eczaci_onayi_bekliyor_mu(rule_id: str) -> bool:
    """Görev 44: diyetisyen onaylı ama klinik eczacı (ulaşılamadı) onayı bekleyen kural. Bayrak yalnız eczacı onayıyla kalkar."""
    kayit = get_rule_provenance(rule_id)
    # Fail-closed: "true" gibi metin/rakam da bayrağı AÇIK sayar; yalnız anahtarın yokluğu ya da False/None/boş kapatır.
    return isinstance(kayit, dict) and bool(kayit.get("eczaci_onayi_bekliyor"))


def kapsam_onayli_mi(rule_id: str) -> bool:
    """Kural, KURALI OLMAYAN besinde "kayıtlı kısıt yok" diyebilecek kadar onaylı mı? Taslak ya da eczacı onayı
    bekleyen kural eşleşen besinde kendi seviyesini verir ama eşleşmeyen besinin kapsamını açmaz."""
    return not kural_taslak_mi(rule_id) and not eczaci_onayi_bekliyor_mu(rule_id)


def taslak_ilac_mi(normalized_name: str | None) -> bool:
    """İlacın karar etkili kurallarından HİÇBİRİ kapsam açacak kadar onaylı değil mi? Karar kural bazındadır (Görev 36):
    - eşleşen kural kendi seviyesini verir; taslak kural yalnız sıkılaştırır (`highest_severity` en sıkıyı alır);
    - eşleşme yokken ilacın en az bir TAM onaylı kuralı varsa mevcut onaylı davranış (bu işlev False);
    - eşleşme yokken tüm kuralları taslak ya da eczacı onayı bekliyorsa "Emin değilim" (bu işlev True): kapsam dar
      tutulur, eşleşmeyen besin için "kayıtlı kısıt yok" denemez (Görev 44, G1). Kuralı olmayan ilaç taslak sayılmaz."""
    kurallar = rules_for_medication(normalized_name)
    return bool(kurallar) and not any(kapsam_onayli_mi(k.rule_id) for k in kurallar)


def match_rules(normalized_medications: list[str], food_text: str) -> list[dict[str, Any]]:
    folded_food = normalize(food_text)  # ortak normalizasyon: "sütun" ünlü uyumu işareti dahil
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


def _risk_term_present(normalized_food: str, term: str) -> bool:
    needle = normalize(term)
    if not needle:
        return False
    pattern = terim_deseni(needle)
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
