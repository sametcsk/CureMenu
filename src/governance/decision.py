"""Build auditable clinical decision records from graph state."""

import re
from typing import Any

from src.governance.events import utc_now_iso
from src.quality.confidence import ConfidenceCalculator

_calculator: ConfidenceCalculator | None = None


def _get_calculator() -> ConfidenceCalculator:
    global _calculator
    if _calculator is None:
        _calculator = ConfidenceCalculator()
    return _calculator


def extract_citations_from_rag(clinical_evidence: str) -> list[dict[str, Any]]:
    """Extract citations only for sources backed by attached RAG metadata."""
    if not clinical_evidence:
        return []

    # Check if the string object has the citations list attached
    citation_metadata: dict[str, dict[str, Any]] = {}
    if hasattr(clinical_evidence, "citations"):
        for c in clinical_evidence.citations:
            source_id = str(c.get("source_id") or "").strip()
            if source_id:
                citation_metadata[source_id] = dict(c)

    # Plain text without attached metadata must not produce citations
    if not citation_metadata:
        return []

    citations = []
    seen = set()

    def _append_citation(source_id: str, metadata: dict[str, Any]) -> None:
        citations.append(
            {
                "source_id": source_id,
                "similarity_score": float(metadata.get("similarity_score", 0.0)),
                "title": str(metadata.get("title") or source_id),
                "page": metadata.get("page"),
                "lexical_score": float(metadata.get("lexical_score", 0.0)),
                "matched_terms": list(metadata.get("matched_terms") or []),
                "evidence_span": str(metadata.get("evidence_span") or ""),
                "authority": metadata.get("authority"),
                "authority_tier": metadata.get("authority_tier", 3),
                "source_role": metadata.get("source_role"),
                "source_url": metadata.get("source_url"),
                "scope_version": metadata.get("scope_version"),
                "file_sha256": metadata.get("file_sha256"),
                "registry_source_id": metadata.get("registry_source_id"),
                "verification_status": metadata.get("verification_status"),
                "clinical_review_status": metadata.get("clinical_review_status", "not_established"),
                "review_required": bool(metadata.get("review_required", True)),
            }
        )

    # Text labels are used only for ordering/matching against real metadata
    for match in re.finditer(r"\[([^\]]+)\]:", clinical_evidence):
        source_id = match.group(1).strip()
        if source_id and source_id not in seen and source_id in citation_metadata:
            seen.add(source_id)
            _append_citation(source_id, citation_metadata[source_id])

    # Metadata-backed sources not labeled in the text are still real citations
    for source_id, metadata in citation_metadata.items():
        if source_id not in seen:
            seen.add(source_id)
            _append_citation(source_id, metadata)

    return citations


def calculate_confidence(
    *,
    safe: bool,
    evidence_found: bool,
    citations: list[dict[str, Any]] | None = None,
    deterministic_block: bool = False,
) -> dict[str, Any]:
    medical_risk = 0.95 if deterministic_block else (0.15 if safe else 0.85)
    evidence_strength = 0.75 if evidence_found else 0.35
    
    if citations:
        from src.quality.citation_validator import CitationValidator
        validator = CitationValidator()
        scores = [
            validator.validate_citation(
                similarity_score=float(c.get("similarity_score", float('inf'))),
                evidence_span=c.get("evidence_span", ""),
                lexical_score=(
                    float(c["lexical_score"])
                    if c.get("lexical_score") is not None
                    else None
                ),
            )
            for c in citations
        ]
        citation_quality = min(scores) if scores else 0.2
    else:
        citation_quality = 0.2
    model_confidence = 0.85 if safe else 0.75

    scores = _get_calculator().calculate_final_score(
        model_confidence=model_confidence,
        evidence_strength=evidence_strength,
        medical_risk=medical_risk,
        citation_quality=citation_quality,
    )
    scores["action"] = _get_calculator().determine_action(scores["final_score"])
    return scores


def build_decision_record(
    state: dict[str, Any],
    *,
    telefon: str,
    kimin_icin: str,
    final_answer: str,
) -> dict[str, Any]:
    confidence = state.get("confidence") or calculate_confidence(
        safe=bool(state.get("guvenli_mi", True)),
        evidence_found=bool(state.get("citations")),
        citations=state.get("citations") or [],
    )
    risk_score = state.get("risk_score")
    if risk_score is None:
        risk_score = confidence.get("medical_risk", 0.5)

    decision_id = state.get("decision_id")
    events = list(state.get("governance_events") or [])
    
    from src.quality.explainability import ExplainabilityLogger
    from src.governance.events import make_event
    
    log_entry = ExplainabilityLogger().log_decision(
        decision_id=decision_id or "unknown",
        final_score=float(confidence.get("final_score", 0.0)),
        rules_applied=[str(rule) for rule in state.get("applied_rules", [])],
        policies_applied=[],
        citations=state.get("citations", [])
    )
    # Görev 48: kaynak listesi artık yazılmaz; KPI "bekleyen klinik inceleme" sinyali sayaçla korunur.
    log_entry["pending_review_citation_count"] = sum(
        1 for c in state.get("citations", []) or []
        if isinstance(c, dict) and c.get("clinical_review_status") == "pending"
    )
    events.append(make_event("ExplainabilityLogged", "quality.explainability", metadata=log_entry))

    return {
        "decision_id": decision_id,
        "telefon": telefon,
        "kimin_icin": kimin_icin,
        "request": state.get("istek", ""),
        "final_answer": final_answer,
        "final_action": state.get("hedef_islem", "UNKNOWN"),
        "risk_score": float(risk_score),
        "confidence_score": float(confidence.get("final_score", 0.0)),
        "confidence": confidence,
        "citations": state.get("citations") or [],
        "component_versions": state.get("component_versions") or {},
        "events": events,
        "created_at": state.get("created_at") or utc_now_iso(),
        "completed_at": utc_now_iso(),
    }
