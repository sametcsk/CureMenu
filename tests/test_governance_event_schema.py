from src.governance.events import SCHEMA_VERSION, make_event
from src.governance.kpi import calculate_clinical_kpis, event_is_blocking, event_requires_review
from src.grocery.capability import build_smart_grocery
from src.grocery.profile import GroceryProfileFacts
from src.medical_knowledge.safety_checker import check_medication_food_safety, medication_safety_events


def test_event_factory_standart_metadata_alanlarini_ekler():
    event = make_event(
        "PolicyChecked",
        "policy_engine",
        status="review",
        metadata={"legacy_field": "kept"},
    )

    metadata = event["metadata"]
    assert metadata["legacy_field"] == "kept"
    assert metadata["event_name"] == "PolicyChecked"
    assert metadata["category"] == "policy"
    assert metadata["severity"] == "medium"
    assert metadata["decision_effect"] == "review_required"
    assert metadata["blocking"] is False
    assert metadata["review_required"] is True
    assert metadata["source_component"] == "policy_engine"
    assert metadata["schema_version"] == SCHEMA_VERSION


def test_medication_safety_event_schema_alanlari_tasir(monkeypatch):
    monkeypatch.delenv("BIOPORTAL_API_KEY", raising=False)

    result = check_medication_food_safety(["Lipitor"], "Greyfurtlu salata")
    events = medication_safety_events(result)
    checked = next(event for event in events if event["event_type"] == "MedicationSafetyChecked")

    metadata = checked["metadata"]
    assert metadata["category"] == "medication_safety"
    assert metadata["severity"] == "medium"
    assert metadata["decision_effect"] == "review_required"
    assert metadata["blocking"] is False
    assert metadata["review_required"] is True
    assert metadata["source_component"] == "medical_knowledge.safety_checker"
    assert metadata["schema_version"] == SCHEMA_VERSION
    assert metadata["source_type"] == "deterministic_rule"


def test_smart_grocery_event_schema_alanlari_ve_legacy_metadata_korunur():
    profile = GroceryProfileFacts(
        summary="test profile",
        allergies=["yumurta"],
        diseases=[],
        medications=[],
    )

    _basket, state = build_smart_grocery(
        weekly_plan=None,
        shopping_items=[{"name": "Yumurta"}],
        profile_facts=profile,
        resolved_profile_snapshot={
            "target_id": "self-a",
            "target_scope": "self",
            "diseases": [],
            "allergies": ["yumurta"],
            "medications": [],
            "ages": [30],
            "genders": ["kadın"],
            "goals": [],
        },
    )
    events = state["governance_events"]
    health = next(event for event in events if event["event_type"] == "HealthComplianceChecked")
    price = next(event for event in events if event["event_type"] == "PriceEstimationAttempted")
    basket = next(event for event in events if event["event_type"] == "GroceryBasketSuggested")

    assert health["metadata"]["category"] == "grocery"
    assert health["metadata"]["decision_effect"] == "block"
    assert health["metadata"]["blocking"] is True
    assert health["metadata"]["risk_item_count"] == 1  # Görev 48: ad/gerekçe olayda değil
    assert "risk_items" not in health["metadata"]
    assert price["metadata"]["category"] == "grocery"
    assert price["metadata"]["decision_effect"] == "none"
    assert price["metadata"]["live_price"] is False
    assert basket["metadata"]["category"] == "grocery"
    assert basket["metadata"]["included_item_count"] == 0
    assert basket["metadata"]["excluded_item_count"] == 1


def test_kpi_helper_eski_ve_yeni_eventleri_geriye_uyumlu_okur():
    old_blocked = {"event_type": "RuleTriggered", "status": "ok", "metadata": {}}
    new_review = {
        "event_type": "PolicyChecked",
        "status": "ok",
        "metadata": {"review_required": True, "severity": "medium"},
    }

    assert event_is_blocking(old_blocked) is True
    assert event_requires_review(new_review) is True

    kpis = calculate_clinical_kpis(
        decisions=[],
        events=[old_blocked, new_review],
    )

    assert kpis["blocked_decision_events"] == 1
    assert kpis["review_required_event_count"] == 1


def test_pending_clinical_review_kpi_tarafinda_onay_gibi_sayilmaz():
    event = make_event(
        "MedicationRuleMatched",
        "medical_knowledge.safety_checker",
        status="review",
        metadata={
            "matched_rules": [
                {"evidence": {"clinical_review_status": "pending"}}
            ]
        },
    )

    kpis = calculate_clinical_kpis(decisions=[], events=[event])

    assert kpis["pending_clinical_review_event_count"] == 1
    assert kpis["kpi_scope"] == "operational_not_clinical_performance"
    assert kpis["approve_count"] == 0

def test_citation_validation_min_is_dynamic():
    from src.memory import ClinicalEvidence
    from src.governance.decision import extract_citations_from_rag
    from src.quality.citation_validator import CitationValidator

    text = "[Makale 1]:\nİçerik..."
    evidence1 = ClinicalEvidence(text)
    evidence1.citations = [{"source_id": "Makale 1", "similarity_score": 0.2, "evidence_span": "İçerik..."}]

    citations1 = extract_citations_from_rag(evidence1)
    assert len(citations1) == 1
    assert citations1[0]["similarity_score"] == 0.2
    assert citations1[0]["evidence_span"] == "İçerik..."

    score1 = CitationValidator().validate_citation(similarity_score=citations1[0].get("similarity_score", 1.0))

    evidence2 = ClinicalEvidence(text)
    evidence2.citations = [{"source_id": "Makale 1", "similarity_score": 0.8, "evidence_span": "İçerik..."}]
    citations2 = extract_citations_from_rag(evidence2)
    score2 = CitationValidator().validate_citation(similarity_score=citations2[0].get("similarity_score", 1.0))

    assert score1 != 0.0
    assert score1 > score2


def test_citation_validation_lexical_relevance_has_priority():
    from src.quality.citation_validator import CitationValidator

    validator = CitationValidator()
    semantically_close_but_irrelevant = validator.validate_citation(
        similarity_score=0.1,
        lexical_score=0.0,
    )
    farther_but_lexically_relevant = validator.validate_citation(
        similarity_score=0.8,
        lexical_score=0.8,
    )

    assert farther_but_lexically_relevant > semantically_close_but_irrelevant

def test_explainability_logger_integration():
    from src.governance.decision import build_decision_record
    
    state = {
        "decision_id": "dec_test_expl",
        "guvenli_mi": True,
        "istek": "Test query",
        "governance_events": [],
    }
    
    record = build_decision_record(state, telefon="555", kimin_icin="self", final_answer="OK")
    
    events = record.get("events", [])
    expl_events = [e for e in events if e.get("event_type") == "ExplainabilityLogged"]
    
    assert len(expl_events) == 1
    event = expl_events[0]
    assert event["component"] == "quality.explainability"
    assert event["metadata"]["decision_id"] == "dec_test_expl"
    assert "user_id" not in event["metadata"]  # Görev 48: kimlik olayda değil, karar satırında
    assert "555" not in str(event["metadata"])
    assert event["metadata"]["applied_rule_count"] == 0
    assert event["metadata"]["citations_used_count"] == 0


def test_citation_metadatada_olan_gercek_kaynak_doner():
    from src.governance.decision import extract_citations_from_rag
    from src.memory import ClinicalEvidence

    evidence = ClinicalEvidence("[Gercek Kaynak]:\nKanit metni...")
    evidence.citations = [
        {"source_id": "Gercek Kaynak", "similarity_score": 0.4, "title": "Rehber", "evidence_span": "Kanit metni..."}
    ]

    citations = extract_citations_from_rag(evidence)

    assert len(citations) == 1
    assert citations[0]["source_id"] == "Gercek Kaynak"
    assert citations[0]["similarity_score"] == 0.4
    assert citations[0]["title"] == "Rehber"


def test_citation_metadatada_olmayan_sahte_etiket_donmez():
    from src.governance.decision import extract_citations_from_rag
    from src.memory import ClinicalEvidence

    evidence = ClinicalEvidence("[Gercek Kaynak]:\nKanit...\n[Uydurma Kaynak]:\nSahte kanit...")
    evidence.citations = [{"source_id": "Gercek Kaynak", "similarity_score": 0.4}]

    citations = extract_citations_from_rag(evidence)

    source_ids = [c["source_id"] for c in citations]
    assert source_ids == ["Gercek Kaynak"]
    assert "Uydurma Kaynak" not in source_ids


def test_citation_metadatasiz_duz_metin_citation_uretmez():
    from src.governance.decision import extract_citations_from_rag

    plain_text = "[Etiketli Kaynak]:\nMetadata'sı olmayan düz metin."

    assert extract_citations_from_rag(plain_text) == []
    assert extract_citations_from_rag("") == []
