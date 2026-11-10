from dataclasses import dataclass

from src.medical_knowledge.bioportal_client import BioPortalClient
from src.medical_knowledge.medication_rules import kural_metni
from src.medical_knowledge.normalizer import MedicationNormalizer
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.rule_engine import RuleEngine
from src.rules.registry import resolve_intolerances


@dataclass(frozen=True)
class HealthAssessment:
    status: str
    reason: str


def assess_item_health(
    item_name: str,
    *,
    allergies: list[str],
    diseases: list[str],
    medications: list[str] | None = None,
    intolerances: list[str] | None = None,
) -> HealthAssessment:
    has_profile_data = bool(allergies or diseases or medications or intolerances)
    medication_assessment: HealthAssessment | None = None

    if medications:
        medication_safety = check_medication_food_safety(
            medications,
            item_name,
            normalizer=MedicationNormalizer(BioPortalClient(api_key="")),
        )
        matched_rules = medication_safety.get("matched_rules") or []
        if matched_rules:
            explanation = " ".join(kural_metni(rule) for rule in matched_rules)
            severity = medication_safety.get("severity", "caution")
            medication_assessment = HealthAssessment(
                "avoid" if severity == "avoid" else "caution",
                f"İlaç-besin riski ({severity}): {explanation}",
            )
        elif medication_safety.get("severity") == "unknown":
            medication_assessment = HealthAssessment(
                "unknown",
                "Kayıtlı ilaç için bu ürünün etkileşimi doğrulanamadı; sağlık profesyoneline danışılmalı.",
            )

    constraint_result = RuleEngine().check_rules(
        {"alerjiler": allergies, "hastaliklar": diseases, "intoleranslar": intolerances or []},
        item_name,
        [item_name],
    )
    if constraint_result["found_risks"]:
        return HealthAssessment("avoid", constraint_result["found_risks"][0])
    if medication_assessment and medication_assessment.status == "avoid":
        return medication_assessment
    if constraint_result["found_warnings"]:
        return HealthAssessment("caution", constraint_result["found_warnings"][0])
    if medication_assessment:
        return medication_assessment

    secenekler, cozulemeyen = resolve_intolerances(intolerances)
    if cozulemeyen:
        # Seçim listesinde olmayan (eski serbest metin) intolerans: kontrol edilemedi, güvenli varsayılmaz.
        return HealthAssessment("unknown", "Kayıtlı intoleransınız doğrulanamadı; profilinizi güncelleyip listeden seçin.")
    if any(secenek.get("liste_disi") == "emin_degilim" for secenek in secenekler):
        # Görev 44: kalıtsal/genel fruktoz — listede olmayan ürün için "kısıt yok" denemez (Hüsna, G3).
        return HealthAssessment("unknown", "Fruktoz intoleransınız için bu ürün kayıtlı listede yok; güvenli olduğu varsayılmadı.")

    if not has_profile_data:
        return HealthAssessment("unknown", "Sağlık profili sınırlı; güvenli olduğu varsayılmadı.")

    return HealthAssessment("safe", "Profil kayıtlarıyla belirgin bir çakışma bulunmadı.")
