from dataclasses import dataclass

from src.messages import KISIT_CAKISMASI_GENEL, YOKLUK_LISTESI_BELIRSIZ
from src.presentation import format_rule_risks_for_user
from src.medical_knowledge.bioportal_client import BioPortalClient
from src.medical_knowledge.medication_rules import kural_metni
from src.medical_knowledge.normalizer import MedicationNormalizer
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.besin_karari import (
    COZUMSUZ_PROFIL_KIMLIGI, DIKKAT, EMIN_DEGIL, KACIN, KAPSAM_KURAL_KIMLIGI, TUR_BELIRSIZ_KURAL_KIMLIGI, besin_karari,
)
from src.quality.food_constraints import resolve_food_constraints
from src.quality.rule_engine import RuleEngine
from src.rules.registry import resolve_intolerances


@dataclass(frozen=True)
class HealthAssessment:
    status: str
    reason: str


# Kısıtlayıcılık sırası (düşükten yükseğe) ve karar kartı → market durumu eşlemesi (Görev 50 Y3).
_SIRA = ("safe", "caution", "unknown", "avoid")
_KARTTAN = {KACIN: "avoid", EMIN_DEGIL: "unknown", DIKKAT: "caution"}


def _kart_degerlendirmesi(item_name: str, allergies, diseases, medications, intolerances) -> tuple[HealthAssessment, tuple[str, ...]] | None:
    """Tek besin karar kartı (sohbet/CureBot ile aynı çekirdek, aynı girdiler) ve kural kimlikleri. İlaç adları
    marketin çevrimdışı normalizer'ıyla çözülür (ağ çağrısı yok)."""
    fc = resolve_food_constraints({"alerjiler": list(allergies), "hastaliklar": list(diseases),
                                   "intoleranslar": list(intolerances or [])})
    kart = besin_karari(fc, list(medications or []), list(diseases), item_name,
                        normalizer=MedicationNormalizer(BioPortalClient(api_key="")))
    durum = _KARTTAN.get(kart.karar)
    return (HealthAssessment(durum, " ".join(kart.gerekce)), kart.kural_kimlikleri) if durum else None


def assess_item_health(
    item_name: str,
    *,
    allergies: list[str],
    diseases: list[str],
    medications: list[str] | None = None,
    intolerances: list[str] | None = None,
) -> HealthAssessment:
    """Market ürünü sağlık durumu. Alerjili profilde karar kartıyla tutarlıdır (Görev 50 Y3): kural motoru ve
    kart sonucundan SIKI olan döner — kart marketi hiçbir zaman gevşetmez."""
    sonuc = _kural_motoru_degerlendirmesi(item_name, allergies=allergies, diseases=diseases,
                                          medications=medications, intolerances=intolerances)
    if not (allergies or diseases or medications):
        return sonuc
    sonuc_kart = _kart_degerlendirmesi(item_name, allergies, diseases, medications, intolerances)
    if sonuc_kart is None:
        return sonuc
    kart, kimlikler = sonuc_kart
    # Alerjili profilde kart her zaman (Görev 50); alerjisiz profilde yalnız Kaçın düzeyi kuralın kapsam kararı
    # (Görev 51, K-1/K-3). Diğer kart nedenleri (ad tanınmadı, KBH) alerjisiz profilde market sonucunu değiştirmez (50d).
    # Görev 54: Kaçın kurallı profilde kart "Kaçın" diyorsa market kendi sonucuyla kartın SIKI olanını alır (Görev 50 ilkesi).
    # Görev 67 (kurucu kararı 3): çözümsüz profil öğesi (hastalık dahil; tek kaynak `unresolved_profile_items`) de muaf
    # değil — market sohbetten gevşek kalamaz ("Emin değilim").
    muaf_olmayan = {KAPSAM_KURAL_KIMLIGI, TUR_BELIRSIZ_KURAL_KIMLIGI, COZUMSUZ_PROFIL_KIMLIGI}
    if not allergies and kart.status != "avoid" and not muaf_olmayan & set(kimlikler):
        return sonuc
    return kart if _SIRA.index(kart.status) > _SIRA.index(sonuc.status) else sonuc


def _kural_motoru_degerlendirmesi(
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
        # Görev 64: kural mesajı iç etiket olabilir ("Kesin İhlal"); kullanıcı metni mesaj politikasından.
        neden = format_rule_risks_for_user(constraint_result["found_risks"])  # boş öğeler süzülür
        return HealthAssessment("avoid", neden[0] if neden else KISIT_CAKISMASI_GENEL)
    if medication_assessment and medication_assessment.status == "avoid":
        return medication_assessment
    if constraint_result.get("belirsiz_kacin"):  # Görev 54: Kaçın besinin yokluk listesi okunamıyor -> Emin değilim
        return HealthAssessment("unknown", YOKLUK_LISTESI_BELIRSIZ.format(terim=constraint_result["belirsiz_kacin"][0]))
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
