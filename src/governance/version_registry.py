"""Central component version registry for reproducible clinical decisions."""

from copy import deepcopy

from src.config import settings


COMPONENT_VERSIONS = {
    "clinical_decision_graph": "v1",
    "supervisor_prompt": "supervisor_agent:v1",
    "triage_prompt": "triage_agent:v1",
    "dietitian_prompt": "dietitian_agent:v1",
    "auditor_prompt": "auditor_agent:v1",
    "rule_engine": "v1",
    "food_constraints": "food_constraints:v11",
    "policy_engine": "v1",
    "medication_safety": "hybrid_rules_rag:v1",
    "medication_food_rules": "medication_food_rules:v2",
    "medical_knowledge_normalizer": "bioportal_local_fallback:v1",
    "high_risk_medications": "high_risk_medications:v2",
    "medication_rule_provenance": "medication_rule_provenance:v1",
    "clinical_evidence_registry": "clinical_evidence_registry:v1",
    "confidence_calculator": "v1",
    "citation_validator": "lexical_distance_quality:v2",
    "model": settings.text_model_name,
    "text_model": settings.text_model_name,
    "vision_model": settings.GEMINI_VISION_MODEL,
    "fast_model": settings.GEMINI_FAST_MODEL,
    "eval_model": settings.GEMINI_EVAL_MODEL,
    "embedding_model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "vector_db": f"chroma:{settings.CLINICAL_RAG_COLLECTION}",
    "official_clinical_vector_db": f"chroma:{settings.CLINICAL_OFFICIAL_RAG_COLLECTION}",
    "official_clinical_scope": "official_clinical_scope:v1",
    "clinical_rag_source_policy": "rag_source_policy:v1",
    "guideline": "project_internal:v1",
    "evaluation_dataset": "golden_v1+adversarial_v1",
}


def get_component_versions() -> dict[str, str]:
    """Return a copy so callers cannot mutate the process-wide registry."""
    return deepcopy(COMPONENT_VERSIONS)
