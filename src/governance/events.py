"""Event-sourcing primitives for clinical decision traces."""

import re
from datetime import datetime, timezone
from functools import wraps
from uuid import uuid4
from typing import Any, Callable


SCHEMA_VERSION = "governance_event.v1"

DEFAULT_EVENT_SCHEMA: dict[str, dict[str, Any]] = {
    "MedicalTermNormalized": {
        "category": "medication_safety",
        "severity": "low",
        "decision_effect": "review_required",
    },
    "MedicationRuleMatched": {
        "category": "medication_safety",
        "severity": "medium",
        "decision_effect": "caution",
    },
    "MedicationSafetyChecked": {
        "category": "medication_safety",
        "severity": "medium",
        "decision_effect": "review_required",
    },
    "GroceryListGenerated": {
        "category": "grocery",
        "severity": "info",
        "decision_effect": "none",
    },
    "HealthComplianceChecked": {
        "category": "grocery",
        "severity": "medium",
        "decision_effect": "caution",
    },
    "PriceEstimationAttempted": {
        "category": "grocery",
        "severity": "info",
        "decision_effect": "none",
    },
    "GroceryBasketSuggested": {
        "category": "grocery",
        "severity": "low",
        "decision_effect": "allow",
    },
    "PolicyChecked": {
        "category": "policy",
        "severity": "medium",
        "decision_effect": "review_required",
    },
    "RuleChecked": {
        "category": "rule",
        "severity": "medium",
        "decision_effect": "caution",
    },
    "RiskClassified": {
        "category": "rule",
        "severity": "medium",
        "decision_effect": "review_required",
    },
    "FinalAnswerGenerated": {
        "category": "generation",
        "severity": "info",
        "decision_effect": "allow",
    },
    "RetrieverExecuted": {
        "category": "retrieval",
        "severity": "info",
        "decision_effect": "none",
    },
}

VALID_SEVERITIES = {"info", "low", "medium", "high", "critical"}
VALID_DECISION_EFFECTS = {"none", "allow", "caution", "block", "review_required"}
BLOCKING_STATUSES = {"blocked", "rejected"}
REVIEW_STATUSES = {"review", "fallback"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_decision_id() -> str:
    return f"dec_{uuid4().hex}"


def _severity_from_status(status: str, default: str) -> str:
    if status in BLOCKING_STATUSES:
        return "high"
    if status in REVIEW_STATUSES:
        return "medium"
    return default


def _decision_effect_from_status(status: str, default: str) -> str:
    if status in BLOCKING_STATUSES:
        return "block"
    if status in REVIEW_STATUSES:
        return "review_required"
    return default


def normalize_event_metadata(
    event_type: str,
    component: str,
    status: str = "ok",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Add governance schema fields while preserving existing event metadata."""
    original = dict(metadata or {})
    defaults = DEFAULT_EVENT_SCHEMA.get(
        event_type,
        {"category": "system", "severity": "info", "decision_effect": "none"},
    )
    original_severity = original.get("severity")
    severity = original_severity or _severity_from_status(status, defaults["severity"])
    decision_effect = original.get("decision_effect") or _decision_effect_from_status(status, defaults["decision_effect"])
    if severity not in VALID_SEVERITIES:
        severity = _severity_from_status(status, defaults["severity"])
    if decision_effect not in VALID_DECISION_EFFECTS:
        decision_effect = defaults["decision_effect"]

    blocking = bool(original.get("blocking", status in BLOCKING_STATUSES or decision_effect == "block"))
    review_required = bool(
        original.get(
            "review_required",
            status in REVIEW_STATUSES or decision_effect in {"caution", "review_required", "block"},
        )
    )
    category = original.get("category", defaults["category"])
    return {
        **original,
        "event_name": original.get("event_name", event_type),
        "category": category,
        "severity": severity,
        "decision_effect": decision_effect,
        "blocking": blocking,
        "review_required": review_required,
        "source_component": original.get("source_component", component),
        "schema_version": original.get("schema_version", SCHEMA_VERSION),
    }


def make_event(
    event_type: str,
    component: str,
    *,
    status: str = "ok",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_metadata = normalize_event_metadata(event_type, component, status, metadata)
    return {
        "event_type": event_type,
        "component": component,
        "status": status,
        "metadata": normalized_metadata,
        "created_at": utc_now_iso(),
    }


def create_governance_event(
    event_name: str,
    source_component: str,
    *,
    status: str = "ok",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return make_event(event_name, source_component, status=status, metadata=metadata)


def event_update(
    state: dict[str, Any],
    event_type: str,
    component: str,
    *,
    status: str = "ok",
    metadata: dict[str, Any] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    events = list(state.get("governance_events") or [])
    events.append(
        make_event(
            event_type=event_type,
            component=component,
            status=status,
            metadata=metadata,
        )
    )
    return {"governance_events": events}


def apply_event(
    state: dict[str, Any],
    event_type: str,
    component: str,
    *,
    status: str = "ok",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    updated = dict(state)
    updated.update(event_update(updated, event_type, component, status=status, metadata=metadata))
    return updated


# --- Görev 48: kalıcı olay metadata'sı için sıfır-PHI izin listesi (fail-closed) ---
# Bellekteki olay (ör. `RuleTriggered.risks`, kullanıcıya gösterilen engelleme gerekçesi) değişmez; yalnız
# `decision_events.metadata`'ya yazılan kopya bu süzgeçten geçer. Bilinmeyen anahtar/değer DÜŞER.
# Her tür için KAPALI anahtar listesi (anahtarın kendisi de ad taşıyabilir: {"metformin": true} düşer).
# Sayı/bool yalnız KALICI_SAYI_ANAHTARLARI'nda; metin yalnız KALICI_METIN_DEGERLERI'nde ve değer o anahtarın sabit
# kümesinde ya da sıkı kalıbındaysa kalır (tek kelimelik ad, ör. "warfarin", hiçbir kalıba uymaz).
KALICI_SAYI_ANAHTARLARI = frozenset({
    "applied_policy_count", "applied_rule_count", "attempt", "avoid", "blocking", "caution", "citation_count",
    "citation_validation_min", "citations_used_count", "confidence_score", "denetim_turu", "dropped_field_count",
    "estimated_max_total", "estimated_min_total", "evidence_found", "excluded_item_count", "fast_path",
    "included_item_count", "item_count", "known_rule_conflict", "known_rule_warning", "live_price", "matched_count",
    "medical_risk_score", "medication_count", "medications_count", "memory_items", "merged_medication_count",
    "message_medication_count", "needs_professional_review", "normalized_count", "output_chars",
    "pending_review_citation_count", "pending_review_rule_count", "policies_count", "previous_decision_found", "profile_chars", "repairs", "request_length",
    "requires_review", "response_chars", "review_required", "risk_count", "risk_item_count", "risk_score", "safe",
    "scope_review_count", "selected_index", "unknown", "unknown_count", "verified_citation_count", "warning_count",
})
KALICI_METIN_DEGERLERI: dict[str, frozenset[str] | re.Pattern[str]] = {
    # İnceleme ORTA: kalıp "WarfarinIspanak"/"warfarin.ispanak"ı da kabul ediyordu → kapalı küme. Koddaki her
    # literal bu kümede olmalı (tests/test_zero_phi_olaylar_48.py statik test); bilinmeyen değer düşer, sayılır.
    "event_name": frozenset({
        "AIFallbackActivated", "ClinicalDocumentationGenerated", "ClinicalPriorityResolved", "ConversationRouted",
        "ConversationStarted", "ExplainabilityLogged", "FastAnswerGenerated", "FinalAnswerBlocked",
        "FinalAnswerGenerated", "GroceryBasketSuggested", "GroceryListGenerated", "HealthComplianceChecked",
        "InputGuardrailBlocked", "MealSelectionResolved", "MedicalTermNormalized", "MedicationReviewRequired",
        "MedicationRuleMatched", "MedicationSafetyChecked", "NutritionOptionsGenerated", "PatientProfileLoaded",
        "PolicyChecked", "PriceEstimationAttempted", "RetrieverExecuted", "RiskClassified", "RuleChecked",
        "RuleTriggered", *DEFAULT_EVENT_SCHEMA,
    }),
    "source_component": frozenset({
        "adime_reporter", "api.chat", "auditor", "chef_capability", "conversation_capability",
        "conversation_context", "estimated_price_bands", "evidence_retrieval", "fast_path_safety",
        "health_compliance", "medical_knowledge.medication_rules", "medical_knowledge.normalizer",
        "medical_knowledge.safety_checker", "medication_safety", "nemo_guardrails", "nutrition_capability",
        "policy_engine", "profile_context", "quality.explainability", "rule_engine", "smart_grocery",
        "supervisor", "tool_output_safety", "triage",
    }),
    "category": frozenset({*(d["category"] for d in DEFAULT_EVENT_SCHEMA.values()), "system"}),
    "severity": frozenset(VALID_SEVERITIES),
    "decision_effect": frozenset(VALID_DECISION_EFFECTS),
    "schema_version": frozenset({SCHEMA_VERSION}),
    "reason": frozenset({"json_parse_error", "numeric_selection_unresolved", "short_selection_unresolved",
                         "pre_graph_guardrail", "simple_chat_or_lab_guidance", "auditor_response_unparseable"}),
    "source_type": frozenset({"deterministic_rule", "local_fallback", "bioportal"}),
    "evidence_policy": frozenset({"official_scoped_only"}),
    "clinical_review_status": frozenset({"pending", "not_established", "approved", "reviewed"}),
    "source": frozenset({"shopping_items", "weekly_plan"}),
    "next_node": frozenset({"FINISH", "DIETITIAN", "CHEF"}),               # LLM çıktısı: yalnız bilinen yönler
    "target_action": frozenset({"SOHBET", "SECENEK_SUN", "SECENEK_SUN_BITTI", "TARIF_GETIR"}),
    "error_type": re.compile(r"[A-Z][A-Za-z0-9]{0,60}(?:Error|Exception|Exhausted|Timeout|Exceeded|Unavailable)"),
    "decision_id": re.compile(r"dec_[0-9a-f]{32}"),
    # İnceleme ORTA: sürüm anahtarları ön ek kümesine bağlı ("warfarin:v1" düşer).
    "rule_version": re.compile(r"high_risk_medications:v\d{1,3}"),
    "rule_provenance_version": re.compile(r"medication_rule_provenance:v\d{1,3}"),
    "price_catalog_version": re.compile(r"estimated_price_bands:v\d{1,3}"),
    "medical_guideline_version": frozenset({"TBD"}),
}
KALICI_METIN_ANAHTARLARI = frozenset(KALICI_METIN_DEGERLERI)
# Liste: uymayan öğe tek tek düşer (sayılır), kalanlar korunur. `matched_rule_ids` kural kimliğidir (kurucu kararı
# Görev 48/1: kabul); KPI çıktısına, analitiğe ve loglara gitmez (tests/test_zero_phi_olaylar_48.py).
KALICI_LISTE_ANAHTARLARI = {
    "matched_rule_ids": re.compile(r"[a-z0-9][a-z0-9_.-]{0,79}:v\d{1,3}"),
    "source_types": frozenset({"deterministic_rule", "local_fallback", "bioportal", "unknown"}),
}


def _izinli(kural: frozenset[str] | re.Pattern[str], deger: str) -> bool:
    return deger in kural if isinstance(kural, frozenset) else kural.fullmatch(deger) is not None


def _eski_alanlardan_sayac_turet(metadata: dict[str, Any]) -> dict[str, Any]:
    """Ad taşıyan liste alanlarından yalnız sayaç/kural kimliği türetir (eski satırlar ve bellek olayları için)."""
    turetilen: dict[str, Any] = {}
    kurallar = metadata.get("matched_rules")
    if isinstance(kurallar, list):
        sozluk_kurallar = [k for k in kurallar if isinstance(k, dict)]
        if "matched_rule_ids" not in metadata:
            turetilen["matched_rule_ids"] = sorted({str(k.get("rule_id") or "") for k in sozluk_kurallar} - {""})
        if "pending_review_rule_count" not in metadata:
            turetilen["pending_review_rule_count"] = sum(
                1 for k in sozluk_kurallar
                if isinstance(k.get("evidence"), dict) and k["evidence"].get("clinical_review_status") == "pending"
            )
    aciklama = metadata.get("explainability")
    if isinstance(aciklama, dict) and "pending_review_citation_count" not in metadata:
        kaynaklar = aciklama.get("citations_used")
        if isinstance(kaynaklar, list):
            turetilen["pending_review_citation_count"] = sum(
                1 for c in kaynaklar if isinstance(c, dict) and c.get("clinical_review_status") == "pending"
            )
    for kaynak, hedef in (("risks", "risk_count"), ("risk_items", "risk_item_count")):
        if isinstance(metadata.get(kaynak), list) and hedef not in metadata:
            turetilen[hedef] = len(metadata[kaynak])
    return turetilen


def kalici_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Diske yazılacak olay metadata'sı: kapalı anahtar listesi; sayı/bool, sabit kümeli metin, süzülmüş kimlik listesi.
    Düşen alan/öğe sayısı `dropped_field_count` olarak kalır (ne düştüğü yazılmaz)."""
    kaynak = dict(metadata or {})
    kaynak.update(_eski_alanlardan_sayac_turet(kaynak))
    onceki = kaynak.pop("dropped_field_count", 0)  # yeniden süzmede (temizlik betiği) sayaç kaybolmaz
    dusen = onceki if isinstance(onceki, int) and not isinstance(onceki, bool) and onceki >= 0 else 0
    temiz: dict[str, Any] = {}
    for anahtar, deger in kaynak.items():
        if anahtar in KALICI_SAYI_ANAHTARLARI and (deger is None or isinstance(deger, (bool, int, float))):
            temiz[anahtar] = deger
        elif anahtar in KALICI_METIN_DEGERLERI and isinstance(deger, str) and _izinli(KALICI_METIN_DEGERLERI[anahtar], deger):
            temiz[anahtar] = deger
        elif anahtar in KALICI_LISTE_ANAHTARLARI and isinstance(deger, list):
            kalan = [o for o in deger if isinstance(o, str) and _izinli(KALICI_LISTE_ANAHTARLARI[anahtar], o)]
            dusen += len(deger) - len(kalan)
            temiz[anahtar] = kalan
        else:
            dusen += 1
    temiz["dropped_field_count"] = dusen
    return temiz


def denetim_turu_no(event: dict[str, Any]) -> int:
    """Olayın denetim turu; denetmen dışı (etiketsiz) olaylar için 0 (kurucu kararı 27.09 B5)."""
    return int((event.get("metadata") or {}).get("denetim_turu") or 0)


def karar_olaylari(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Kararı veren olaylar: etiketsiz olaylar + son denetim turu; önceki turlar yalnız iz olarak kalır."""
    son_tur = max((denetim_turu_no(e) for e in events), default=0)
    return [e for e in events if denetim_turu_no(e) in {0, son_tur}]


def denetim_turu_etiketli(dugum: Callable[[dict[str, Any]], dict[str, Any]]):
    """Denetim düğümü sarmalayıcısı: düğümün bu turda eklediği olaylara `denetim_turu` yazar."""

    @wraps(dugum)
    def _sarmal(state: dict[str, Any]) -> dict[str, Any]:
        onceki = list(state.get("governance_events") or [])
        tur = 1 + max((denetim_turu_no(e) for e in onceki), default=0)
        guncelleme = dugum(state)
        olaylar = list(guncelleme.get("governance_events") or [])
        guncelleme["governance_events"] = olaylar[: len(onceki)] + [
            {**e, "metadata": {**(e.get("metadata") or {}), "denetim_turu": tur}} for e in olaylar[len(onceki):]
        ]
        return guncelleme

    return _sarmal
