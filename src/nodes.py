"""
CureMenu — LLM Ajan Düğümleri (Nodes)
Sistemin beynini oluşturan tüm yapay zeka ajanlarımızı (Yönlendirici, Diyetisyen, Denetmen) burada tanımlıyoruz.
"""
import json
import re

from fastapi import HTTPException

from src import saat
from src.config import settings
from src.llm import invoke_with_model_fallback, parse_llm_response
from src.agent_state import AgentState
from src.logger import get_logger, log_failure
from src.memory import klinik_bilgi_getir
from src.messages import DENETIM_DOGRULANAMADI, GUARDRAIL_UYARI, KALORI_HESAPLANAMADI, KLINIK_KANIT_ALINAMADI
from src.presentation import klinik_sayilari_temizle, klinik_sayilari_temizle_derin
from src.prompt_manager import PromptManager
from src.governance.decision import calculate_confidence, extract_citations_from_rag
from src.governance.events import denetim_turu_etiketli, event_update, make_event
from src.medical_knowledge.medication_rules import kural_metni
from src.medical_knowledge.safety_checker import check_medication_food_safety, medication_safety_events
from src.quality.food_constraints import (
    avoided_ingredients_in_text,
    generate_with_safety_repair_sync,
    otomatik_uretim_engeli,
    resolve_food_constraints,
    ResolvedFoodConstraints,
)
from src.quality.besin_karari import olumlu_besin_adlari, uretim_karari
from src.quality.llm_constraints import llm_kisit_metni, llm_kisit_ozeti
from src.quality.policy_engine import PolicyEngine
from src.quality.rule_engine import RuleEngine, contains_positive_food_mention
from src.quality.citation_validator import CitationValidator

logger = get_logger(__name__)


def _canonical_response_request(state: AgentState) -> str:
    """Expose upstream-resolved semantics to graph responders as authoritative."""
    request = str(state.get("istek") or "")
    turn = dict(state.get("resolved_turn") or {})
    if not turn:
        return request
    contract = {
        "intent": turn.get("intent"),
        "subject": turn.get("subject"),
        "object": turn.get("object_label"),
        "object_type": turn.get("object_type"),
        "artifact_reference": turn.get("artifact_reference"),
        "target_scope": turn.get("target_scope"),
    }
    return (
        f"{request}\n\n"
        "CANONICAL RESPONSE CONTRACT (authoritative; do not re-resolve): "
        f"{json.dumps(contract, ensure_ascii=False)}"
    )


def _governance_update(
    state: AgentState,
    event_type: str,
    component: str,
    *,
    status: str = "ok",
    metadata: dict | None = None,
    **extra,
) -> dict:
    update = event_update(
        state,
        event_type,
        component,
        status=status,
        metadata=metadata,
    )
    update.update(extra)
    return update


def _governance_events_update(
    state: AgentState,
    events: list[dict],
    **extra,
) -> dict:
    current_events = list(state.get("governance_events") or [])
    current_events.extend(events)
    update = {"governance_events": current_events}
    update.update(extra)
    return update


def _hafiza_metni_olustur(state: AgentState, bos_mesaj: str = "Kayıtlı tahlil veya geçmiş bilgi bulunmuyor.") -> str:
    """State'teki hafıza listesini birleştirip tek metin olarak döndürür (DRY)."""
    return " ".join(state['hafiza']) if state.get('hafiza') else bos_mesaj


def _sohbet_gecmisi_metni(state: AgentState, son_n: int = 6) -> str:
    """Son N mesajı role: content formatında birleştirip metin döndürür (DRY)."""
    if not state.get('sohbet_gecmisi'):
        return ""
    satirlar = []
    for m in state['sohbet_gecmisi'][-son_n:]:
        satirlar.append(f"{m['role']}: {m['content']}")
    return "\n".join(satirlar)


def _resolve_numeric_meal_selection(selection: str, state: AgentState) -> str | None:
    text = (selection or "").strip()
    if not text.isdigit():
        return None
    selected_index = int(text) - 1
    if selected_index < 0:
        return None

    numbered_line = re.compile(r"^\s*(?:[-*]\s*)?(\d+)[\.\)]\s+(.+?)\s*$")
    for message in reversed(state.get("sohbet_gecmisi") or []):
        if message.get("role") != "assistant":
            continue
        candidates: list[str] = []
        for line in str(message.get("content") or "").splitlines():
            match = numbered_line.match(line)
            if not match:
                continue
            candidate = re.sub(r"\*\*|__", "", match.group(2)).strip()
            candidate = re.sub(r"\s{2,}", " ", candidate)
            if candidate:
                candidates.append(candidate)
        if selected_index < len(candidates):
            return candidates[selected_index]
    return None


def _quality_profile_from_snapshot(snapshot: dict | None) -> dict:
    """Build RuleEngine input only from the canonical resolved snapshot."""
    data = snapshot or {}
    ages = [value for value in data.get("ages", []) if isinstance(value, int)]
    genders = [str(value) for value in data.get("genders", []) if str(value).strip()]
    return {
        "alerjiler": list(data.get("allergies") or []),
        "hastaliklar": list(data.get("diseases") or []),
        "ilaclar": list(data.get("medications") or []),
        "intoleranslar": list(data.get("intolerances") or []),
        "yas": min(ages) if ages else 30,
        "cinsiyet": genders[0] if len(genders) == 1 else "",
        "hedef": ", ".join(data.get("goals") or []),
    }


def supervisor_node(state: AgentState) -> dict:
    """
    Dinamik Medical Supervisor Agent.
    Kullanıcının niyetini analiz eder ve LangGraph'ta hangi ajanların (node) tetikleneceğine karar verir.
    (Örn: Basit sohbet ise diğer ajanları yormadan doğrudan yanıt döner).
    """
    istek = _canonical_response_request(state)
    sohbet_gecmisi_str = _sohbet_gecmisi_metni(state)
    # T3-F1: yönlendirme teşhis istemez; LLM'e yalnız boolean bayrak gider (profil/hafıza yok).
    profil = _quality_profile_from_snapshot(state.get("resolved_profile_snapshot"))
    bayraklar = {"allergy_present": bool(profil["alerjiler"]), "disease_present": bool(profil["hastaliklar"]),
                 "medication_present": bool(profil["ilaclar"]), "has_hard_avoid": bool(resolve_food_constraints(profil).hard_avoid_ingredients)}
    template = PromptManager.get_agent_prompt("supervisor", "v1")
    prompt = PromptManager.hydrate_prompt(template, {
        "saglik_bayraklari": json.dumps(bayraklar),
        "sohbet_gecmisi_str": sohbet_gecmisi_str,
        "istek": istek
    })
    
    cevap = invoke_with_model_fallback(prompt)
    icerik = parse_llm_response(cevap)
    
    try:
        temiz = icerik.replace("```json", "").replace("```", "").strip()
        veri = json.loads(temiz)
        
        next_node = veri.get("next_node", "FINISH")
        hedef_islem = veri.get("hedef_islem", "SOHBET")
        return _governance_update(
            state,
            "ConversationRouted",
            "supervisor",
            metadata={"next_node": next_node, "target_action": hedef_islem},
            next_node=next_node,
            hedef_islem=hedef_islem,
            uzman_onerisi=veri.get("uzman_onerisi", ""),
        )
    except Exception as e:
        log_failure(logger, "supervisor_response_parse", e, component="supervisor")
        # Fallback to diet if failed
        return _governance_update(
            state,
            "ConversationRouted",
            "supervisor",
            status="fallback",
            metadata={"reason": "json_parse_error"},
            next_node="DIETITIAN",
            hedef_islem="SECENEK_SUN",
            uzman_onerisi="",
        )


def onceliklendirme_node(state: AgentState) -> dict:
    """
    Klinik Triyaj Ajanı (Health Prioritization Agent).
    Hastanın hastalıklarını, ilaçlarını ve hedeflerini alıp birbiriyle çelişen durumları çözer.
    Örn: Kilo alma hedefi vs Diyabet kısıtlaması -> Tıbbi kısıtlama her zaman önceliklidir.
    """
    template = PromptManager.get_agent_prompt("triage", "v1")
    prompt = PromptManager.hydrate_prompt(template, {
        "profil_ozeti": state['profil_ozeti'],
        "ilaclar": state.get('ilaclar', []),
        "istek": _canonical_response_request(state)
    })
    cevap = invoke_with_model_fallback(prompt)
    icerik = parse_llm_response(cevap)
    logger.info(
        "event=clinical_priority_resolved component=triage status=completed output_chars=%d",
        len(icerik),
    )
    return _governance_update(
        state,
        "ClinicalPriorityResolved",
        "triage",
        metadata={"output_chars": len(icerik)},
        klinik_oncelik=icerik,
    )

def beslenme_uzmani(state: AgentState) -> dict:
    """
    Hastalık profilini, klinik öncelikleri ve geçmiş mesajları birleştirip Klinik Diyetisyenimize iletiyoruz.
    Buradan sadece tek bir net yemek önerisi dönmesini bekliyoruz.
    """
    # uyari_mesaji ham kural bulgusu (alerji/ilaç adı) taşır; LLM'e yalnız ret bilgisi gider (T3-F2).
    hata_notu = (f"The previous suggestion ({str(state.get('uzman_onerisi') or '')[:200]}) failed the deterministic "
                 "safety check. Do NOT suggest this meal again!") if state.get('uyari_mesaji') else ""

    hafiza_metni = _hafiza_metni_olustur(state, "No past negative feedback or lab records.")
    sohbet_gecmisi_str = _sohbet_gecmisi_metni(state, son_n=5)
            
    template = PromptManager.get_agent_prompt("dietitian", "v1")
    prompt = PromptManager.hydrate_prompt(template, {
        # T3-F2: ham profil yerine deterministik kısıt özeti (yasak gıdalar dahil).
        "profil_ozeti": llm_kisit_metni(state.get("resolved_profile_snapshot") or {}),
        "klinik_oncelik": state.get('klinik_oncelik', 'Bulunmuyor.'),
        "hafiza_metni": hafiza_metni,
        "sohbet_gecmisi_str": sohbet_gecmisi_str,
        "istek": _canonical_response_request(state),
        "hata_notu": hata_notu
    })
    
    cevap = invoke_with_model_fallback(prompt)
    icerik = parse_llm_response(cevap)
    
    deneme = state.get("deneme_sayisi", 0) + 1
    return _governance_update(
        state,
        "NutritionOptionsGenerated",
        "nutrition_capability",
        metadata={"attempt": deneme, "output_chars": len(icerik)},
        uzman_onerisi=icerik,
        deneme_sayisi=deneme,
        hedef_islem="SECENEK_SUN_BITTI",
    )


_SAFE_SATIRI = re.compile(r"^\s*[-*_\s]*SAFE[\s*_]*:[\s*_\[]*(YES|NO)[\s*_\].]*$", re.IGNORECASE | re.MULTILINE)


def _denetim_karari(icerik: str) -> bool | None:
    """Denetmen yanıtındaki tek ve açık SAFE satırı; yok, boş ya da çelişkiliyse None (fail-closed)."""
    kararlar = {karar.upper() for karar in _SAFE_SATIRI.findall(icerik or "")}
    return kararlar == {"YES"} if len(kararlar) == 1 else None


@denetim_turu_etiketli
def denetleyici_node(state: AgentState) -> dict:
    """Tıbbi Denetim Kurulu turu; olaylar tur etiketli, sonuç son turdan (kurucu kararı 27.09 B5).
    Numaralı seçim önce çözülür; RuleEngine/alerjen ve ilaç-besin kontrolleri her turda çözülmüş öneride çalışır."""
    onerilen_yemek = str(state.get("uzman_onerisi") or "").strip()
    istek_metni = str(state.get("istek") or "").strip()
    quality_profile = _quality_profile_from_snapshot(state.get("resolved_profile_snapshot"))
    # Sayısal seçim deterministik kontrollerden ÖNCE çözülür; kontroller gerçek yemek adında çalışır.
    if onerilen_yemek.isdigit():
        resolved_meal = _resolve_numeric_meal_selection(onerilen_yemek, state)
        if resolved_meal:
            state = dict(state)
            selected_index = int(onerilen_yemek)
            state["uzman_onerisi"] = resolved_meal
            onerilen_yemek = resolved_meal
            state["governance_events"] = list(state.get("governance_events") or []) + [
                make_event(
                    "MealSelectionResolved",
                    "conversation_context",
                    metadata={"selected_index": selected_index},
                )
            ]
        # Çözülemeyen numara: istek alerjen/kaçınılacak içeriyorsa aşağıdaki bloklu dala düşer.
        elif not RuleEngine().check_rules(quality_profile, istek_metni, [istek_metni]).get("found_risks"):
            warning = (
                "Seçtiğin numarayı önceki seçeneklerle güvenli biçimde eşleştiremedim. "
                "İlaç-besin etkileşimini doğrulayabilmem için yemek adını açıkça yazar mısın? "
                "Emin olmadığın durumda doktoruna veya eczacına danış."
            )
            confidence = calculate_confidence(
                safe=True,
                evidence_found=False,
                citations=[],
            )
            confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.5)
            return _governance_update(
                state,
                "MedicationSafetyChecked",
                "medical_knowledge.safety_checker",
                status="review",
                metadata={"severity": "unknown", "reason": "numeric_selection_unresolved"},
                hedef_islem="SOHBET",
                guvenli_mi=True,
                uyari_mesaji=warning,
                tarif_metni=warning,
                uzman_onerisi=None,
                risk_score=confidence["medical_risk"],
                confidence=confidence,
            )
    policy_result = PolicyEngine().check_policy(quality_profile, state.get("hedef_islem", "meal_recommendation"))
    policy_warning = " ".join(policy_result.get("applied_policies") or [])
    rule_inputs = [onerilen_yemek]
    if istek_metni:
        rule_inputs.append(istek_metni)
    rule_result = RuleEngine().check_rules(quality_profile, onerilen_yemek, rule_inputs)
    rule_warnings = list(rule_result.get("found_warnings") or [])
    # Görev 53: kart tek karar kaynağı — öneri adı karttan geçer (Kaçın + kapsam/tür belirsiz = engel; diğer belirsizlik = uyarı).
    _fc_oneri = resolve_food_constraints(quality_profile)
    _uretim = uretim_karari(
        _fc_oneri,
        [*(state.get("ilaclar") or []), *_fc_oneri.medication_food_constraints],
        quality_profile.get("hastaliklar") or [],
        olumlu_besin_adlari(onerilen_yemek) or [onerilen_yemek],
    )
    if _uretim.engel:
        rule_result = {**rule_result, "found_risks": [*(rule_result.get("found_risks") or []), *_uretim.engel]}
    rule_warnings.extend(_uretim.uyari)
    quality_events = [
        make_event(
            "PolicyChecked",
            "policy_engine",
            status="review" if policy_result.get("requires_review") else "ok",
            metadata={
                "requires_review": bool(policy_result.get("requires_review")),
                "policies_count": len(policy_result.get("applied_policies", [])),
            },
        ),
        make_event(
            "RuleChecked",
            "rule_engine",
            status="blocked" if rule_result.get("found_risks") else ("review" if rule_warnings else "ok"),
            metadata={
                "risk_count": len(rule_result.get("found_risks", [])),
                "warning_count": len(rule_warnings),
                "medical_risk_score": rule_result.get("medical_risk_score", 0.0),
            },
        ),
    ]
    state = dict(state)
    state["governance_events"] = list(state.get("governance_events") or []) + quality_events

    if rule_result.get("found_risks"):
        input_medication_safety = check_medication_food_safety(
            state.get("ilaclar") or [],
            istek_metni,
        )
        state = dict(state)
        state["governance_events"] = list(state.get("governance_events") or []) + medication_safety_events(
            input_medication_safety
        )
        warning_parts = list(rule_result["found_risks"])
        warning_parts.extend(
            kural_metni(rule).strip()
            for rule in input_medication_safety.get("matched_rules", [])
            if kural_metni(rule).strip()
        )
        warning_parts.extend(policy_result.get("applied_policies") or [])
        warning_parts = list(dict.fromkeys(warning_parts))
        confidence = calculate_confidence(
            safe=False,
            evidence_found=True,
            citations=[],
            deterministic_block=True,
        )
        return _governance_update(
            state,
            "RuleTriggered",
            "rule_engine",
            status="blocked",
            metadata={"risks": rule_result["found_risks"]},
            guvenli_mi=False,
            uyari_mesaji=" ".join(warning_parts),
            risk_score=confidence["medical_risk"],
            confidence=confidence,
        )
    
    if not onerilen_yemek.strip().isdigit() and len(onerilen_yemek.strip()) <= 3:
        warning = (
            "Yemek adını net anlayamadığım için ilaç-besin etkileşimini doğrulayamadım. "
            "Lütfen yemeğin adını açıkça yaz; emin olmadığın durumda sağlık profesyoneline danış."
        )
        confidence = calculate_confidence(
            safe=True,
            evidence_found=False,
            citations=[],
        )
        confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.5)
        return _governance_update(
            state,
            "MedicationSafetyChecked",
            "medical_knowledge.safety_checker",
            status="review",
            metadata={"severity": "unknown", "reason": "short_selection_unresolved"},
            hedef_islem="SOHBET",
            guvenli_mi=True,
            uyari_mesaji=warning,
            tarif_metni=warning,
            uzman_onerisi=None,
            risk_score=confidence["medical_risk"],
            confidence=confidence,
        )

    ilaclar = state.get("ilaclar") or []
    medication_safety = check_medication_food_safety(ilaclar, onerilen_yemek)
    state = dict(state)
    state["governance_events"] = list(state.get("governance_events") or []) + medication_safety_events(medication_safety)
    deterministik_ilac_riskleri = [
        f"{rule['medication']}: {kural_metni(rule)}"
        for rule in medication_safety.get("matched_rules", [])
    ]
    unknown_medications = [
        item.get("original")
        for item in medication_safety.get("normalized_medications", [])
        if not item.get("normalized_name")
    ]
    if medication_safety.get("severity") == "unknown" and medication_safety.get("needs_professional_review"):
        warning = " ".join(
            [
                *rule_warnings,
                (
                    "İlaç-besin etkileşimi doğrulanamadı; kayıtlı ilacın güvenli eşleşmesini yapamadım. "
                    "Bu öneriyi uygulamadan önce doktoruna veya eczacına danış."
                ),
            ]
        )
        confidence = calculate_confidence(
            safe=True,
            evidence_found=False,
            citations=[],
        )
        confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.5)
        updated = {
            "guvenli_mi": True,
            "uyari_mesaji": warning,
            "risk_score": confidence["medical_risk"],
            "confidence": confidence,
        }
        if state.get("hedef_islem") in {"SOHBET", "SECENEK_SUN", "SECENEK_SUN_BITTI"}:
            updated["uzman_onerisi"] = onerilen_yemek
        return _governance_update(
            state,
            "MedicationReviewRequired",
            "medical_knowledge.safety_checker",
            status="review",
            metadata={
                "severity": medication_safety.get("severity"),
                "needs_professional_review": True,
            },
            **updated,
        )
    if deterministik_ilac_riskleri and medication_safety.get("severity") == "avoid":
        if unknown_medications:
            deterministik_ilac_riskleri.append(
                "Bazı ilaçların etkileşimi doğrulanamadı; sağlık profesyoneli değerlendirmesi gerekir."
            )
        sebep = " ".join(deterministik_ilac_riskleri)
        logger.warning(
            "event=medication_food_rule component=medical_safety status=blocked reason_chars=%d",
            len(sebep),
        )
        confidence = calculate_confidence(
            safe=False,
            evidence_found=True,
            citations=[],
            deterministic_block=True,
        )
        return _governance_update(
            state,
            "RuleTriggered",
            "medication_safety",
            status="blocked" if medication_safety.get("severity") == "avoid" else "review",
            metadata={
                "risks": deterministik_ilac_riskleri,
                "severity": medication_safety.get("severity"),
                "needs_professional_review": medication_safety.get("needs_professional_review"),
            },
            guvenli_mi=False,
            uyari_mesaji=sebep,
            risk_score=confidence["medical_risk"],
            confidence=confidence,
        )

    if deterministik_ilac_riskleri:
        warning = " ".join([*rule_warnings, *deterministik_ilac_riskleri])
        if unknown_medications:
            warning += " Bazı ilaçların etkileşimi doğrulanamadı; sağlık profesyoneline danış."
        confidence = calculate_confidence(
            safe=True,
            evidence_found=True,
            citations=[],
        )
        confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.5)
        updated = {
            "guvenli_mi": True,
            "uyari_mesaji": warning,
            "risk_score": confidence["medical_risk"],
            "confidence": confidence,
        }
        if state.get("hedef_islem") in {"SOHBET", "SECENEK_SUN", "SECENEK_SUN_BITTI"}:
            updated["uzman_onerisi"] = onerilen_yemek
        return _governance_update(
            state,
            "RuleTriggered",
            "medication_safety",
            status="review",
            metadata={
                "risks": deterministik_ilac_riskleri,
                "severity": medication_safety.get("severity"),
                "needs_professional_review": medication_safety.get("needs_professional_review"),
            },
            **updated,
        )

    # RAG: Veritabanındaki makalelerden yemeğe veya hasta profiline uygun bilimsel kuralları getir
    ilac_sorgu_metni = ", ".join(ilaclar) if ilaclar else "Yok"
    sorgu = f"İlaç Besin Etkileşimi: Kullanılan İlaçlar: {ilac_sorgu_metni} - Önerilen Yemek: {onerilen_yemek} - Profil: {state['profil_ozeti']}"
    
    klinik_kanit = klinik_bilgi_getir(sorgu, k_adet=4)
    citations = extract_citations_from_rag(klinik_kanit)
    evidence_review_required = bool(getattr(klinik_kanit, "review_required", True))
    evidence_review_status = str(getattr(klinik_kanit, "clinical_review_status", "not_established"))
    if getattr(klinik_kanit, "kanit_alinamadi", False):
        evidence_warning = KLINIK_KANIT_ALINAMADI
    elif not klinik_kanit:
        evidence_warning = (
            "Bu öneri için registry kapsamındaki resmî kaynaklarda yeterli eşleşme bulunamadı. "
            "Belirsizliği sağlık profesyoneliyle değerlendirin."
        )
    elif evidence_review_required:
        evidence_warning = (
            "Kaynak kaydı izlenebilir olsa da ilgili sağlık kuralının uzman incelemesi henüz tamamlanmadı. "
            "Riskli veya yeni bir durumda sağlık profesyoneline danışın."
        )
    else:
        evidence_warning = ""
    final_policy_warning = " ".join(
        item for item in (*rule_warnings, policy_warning, evidence_warning) if item
    )
    citation_scores = [
        CitationValidator().validate_citation(
            similarity_score=float(citation.get("similarity_score", float('inf'))),
            evidence_span=citation.get("evidence_span", ""),
            lexical_score=(
                float(citation["lexical_score"])
                if citation.get("lexical_score") is not None
                else None
            ),
        )
        for citation in citations
    ]
    if klinik_kanit:
        logger.info("Tıbbi Denetim Kurulu RAG çalıştırdı. %d karakterlik kanıt bulundu.", len(klinik_kanit))
        
    hafiza_metni = _hafiza_metni_olustur(state, "No past negative feedback or lab records.")
    
    template = PromptManager.get_agent_prompt("auditor", "v1")
    prompt = PromptManager.hydrate_prompt(template, {
        "profil_ozeti": llm_kisit_metni(state.get("resolved_profile_snapshot") or {}),
        "hafiza_metni": hafiza_metni,
        "onerilen_yemek": onerilen_yemek,
        "klinik_kanit": klinik_kanit or ""
    })
    
    cevap = invoke_with_model_fallback(prompt)
    icerik = parse_llm_response(cevap)
    karar = _denetim_karari(icerik)

    if karar is not True:
        # Ayrıştırılamayan yanıtın metni kullanıcıya ya da olaya taşınmaz; öneri güvenli sayılmaz.
        if karar is None:
            sebep, olay_sebebi = DENETIM_DOGRULANAMADI, "auditor_response_unparseable"
        else:
            sebep = icerik.split("REASON:")[1].strip() if "REASON:" in icerik else "Tıbbi profilinize uygun değil."
            olay_sebebi = sebep
        logger.warning(
            "event=medical_safety_review component=auditor status=blocked "
            "recommendation_chars=%d reason_chars=%d",
            len(onerilen_yemek or ""),
            len(sebep or ""),
        )
        confidence = calculate_confidence(
            safe=False,
            evidence_found=bool(klinik_kanit),
            citations=citations,
        )
        return _governance_events_update(
            state,
            [
                make_event(
                    "RetrieverExecuted",
                    "evidence_retrieval",
                    metadata={
                        "evidence_found": bool(klinik_kanit),
                        "citation_count": len(citations),
                        "citation_validation_min": min(citation_scores) if citation_scores else 0.0,
                        "evidence_policy": "official_scoped_only",
                        "clinical_review_status": evidence_review_status,
                        "review_required": evidence_review_required,
                    },
                ),
                make_event(
                    "RiskClassified",
                    "auditor",
                    status="blocked",
                    metadata={"reason": olay_sebebi, "risk_score": confidence["medical_risk"]},
                ),
            ],
            guvenli_mi=False,
            uyari_mesaji=sebep,
            risk_score=confidence["medical_risk"],
            confidence=confidence,
            citations=citations,
        )
        
    logger.info(
        "Tibbi denetim tamamlandi: output_chars=%d citation_count=%d",
        len(onerilen_yemek or ""),
        len(citations),
    )
    confidence = calculate_confidence(
        safe=True,
        evidence_found=bool(klinik_kanit),
        citations=citations,
    )
    if policy_result.get("requires_review"):
        confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.5)
    if rule_warnings:
        confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.4)
    if evidence_review_required:
        confidence["medical_risk"] = max(float(confidence.get("medical_risk", 0.0)), 0.5)
    return _governance_events_update(
        state,
        [
            make_event(
                "RetrieverExecuted",
                "evidence_retrieval",
                    metadata={
                        "evidence_found": bool(klinik_kanit),
                        "citation_count": len(citations),
                        "citation_validation_min": min(citation_scores) if citation_scores else 0.0,
                        "evidence_policy": "official_scoped_only",
                        "clinical_review_status": evidence_review_status,
                        "review_required": evidence_review_required,
                    },
                ),
            make_event(
                "RiskClassified",
                "auditor",
                status="review" if evidence_review_required or rule_warnings else "ok",
                metadata={
                    "known_rule_conflict": False,
                    "known_rule_warning": bool(rule_warnings),
                    "risk_score": confidence["medical_risk"],
                    "clinical_review_status": evidence_review_status,
                },
            ),
        ],
        guvenli_mi=True,
        uyari_mesaji=final_policy_warning,
        risk_score=confidence["medical_risk"],
        confidence=confidence,
        citations=citations,
    )

_ENERJI_SAYISI = re.compile(r"[\s,;:\-–—]*\d+\s*(?:kcal|kkal|kalori)", re.IGNORECASE)

def makro_ifadelerini_temizle(metin: str) -> str:
    """Parantezli kalori/makro ifadelerini siler; porsiyon gramajına ("30 g peynir") dokunmaz."""
    return re.sub(r"\s*\([^()\"]*\d+\s*(?:kcal|kkal|kalori|g\s*[PKY](?![A-Za-zÇĞİÖŞÜçğıöşü]))[^()\"]*\)", "", metin, flags=re.IGNORECASE)

def _enerji_degerlerini_ele(plan: dict) -> dict:
    """Parantezsiz kalan enerji değerlerini siler: sayı içeren madde/cümle düşer, öğün adı korunur."""
    for gun in plan.get("days") or []:
        for alan in ("notes", "snacks"):
            gun[alan] = [m for m in gun.get(alan) or [] if not _ENERJI_SAYISI.search(str(m))]
        for ogun in ("breakfast", "lunch", "dinner"):
            gun[ogun] = _ENERJI_SAYISI.sub("", gun[ogun]).strip() if isinstance(gun.get(ogun), str) else gun.get(ogun)
    plan["warnings"] = [u for u in plan.get("warnings") or [] if not _ENERJI_SAYISI.search(str(u))]
    plan["summary"] = "".join(c for c in re.findall(r"[^.!?]+[.!?]?", str(plan.get("summary") or "")) if not _ENERJI_SAYISI.search(c)).strip()
    return plan

PLAN_MAX_TOKENS = 8192  # 7 gün × (3 öğün + atıştırmalık + malzeme) ayrıntılı JSON; varsayılan sınır yanıtı ortada kesiyordu
PLAN_BICIM_ONARIMI = (
    "\n\nFORMAT REPAIR: Your previous answer was not valid JSON for the required schema (it may have been cut off). "
    "Return ONLY the complete JSON object covering all 7 days. No markdown, no extra text. Keep every field short."
)


def haftalik_plan_olustur(
    kisit_metni: str, hafiza_metni: str, is_regeneration: bool = False,
    plan_style: str = "balanced", plan_preferences: list[str] | None = None,
    hard_avoid_terms: list[str] | None = None, *, aday_tarifler: list[dict] | None = None,
) -> dict:
    """Profil kısıtları ve ön-doğrulanmış tarif havuzuna göre 7 günlük haftalık plan üretir."""
    season_by_month = {12: "kış", 1: "kış", 2: "kış", 3: "ilkbahar", 4: "ilkbahar", 5: "ilkbahar",
                       6: "yaz", 7: "yaz", 8: "yaz", 9: "sonbahar", 10: "sonbahar", 11: "sonbahar"}
    current_season = season_by_month[saat.bugun().month]
    preference_text = ", ".join(plan_preferences or []) or "none"
    forbidden_text = ", ".join(dict.fromkeys(t for t in (hard_avoid_terms or []) if str(t or "").strip())) or "none"

    if aday_tarifler:
        from src.models import WeeklyPlan
        from src.verified_recipes import plan_sablonla, plan_secim_semasi

        satirlar = "\n".join(f"{r['kimlik']} [{r.get('kategori') or 'öğün'}] {r['ad']}" for r in aday_tarifler)
        istek_metni = (
            f"You are an expert Clinical Dietitian. Select a balanced, varied 7-day Turkish meal plan using ONLY candidate IDs.\n"
            f"{kisit_metni}\nPATIENT NEGATIVE FEEDBACK (avoid): {hafiza_metni}\nFORBIDDEN: {forbidden_text}\n"
            f"STYLE: {plan_style}; PREFERENCES: {preference_text}; SEASON: {current_season}\n"
            + ("CRITICAL REGENERATION: pick a DIFFERENT combination than before.\n" if is_regeneration else "")
            + f"VERIFIED RECIPE CANDIDATES (pre-checked for this profile; select ONLY by id):\n{satirlar}\n"
            + "RULES: Fill all 7 days (Pazartesi..Pazar) with varied breakfast/lunch/dinner/snack IDs matching meal categories. "
            + "Prefer non-consecutive repetition when categories have few items. Write summary/notes/warnings in Turkish without calorie, macro, or numeric energy values."
        )
        secim = invoke_with_model_fallback(istek_metni, temperature=0.8 if is_regeneration else 0.5,
                                           response_schema=plan_secim_semasi(aday_tarifler), son_tarih_siki=True,
                                           **settings.plan_model_secimi)
        plan_data = klinik_sayilari_temizle_derin(_enerji_degerlerini_ele(plan_sablonla(secim, aday_tarifler)))
        return WeeklyPlan(**plan_data).model_dump()

    prompt = f"""You are an expert Clinical Dietitian.
    {kisit_metni}
    PATIENT'S NEGATIVE FEEDBACK (Do not suggest these): {hafiza_metni}
    ABSOLUTE FORBIDDEN — these recorded restrictions are HARD CONSTRAINTS, not notes. Do NOT use, in ANY meal/snack/dessert, these items or foods containing/derived from them: {forbidden_text}
    USER PLAN STYLE: {plan_style} | USER GENERAL PREFERENCES: {preference_text}
    YOUR TASK: Create a complete 7-day meal plan (Monday to Sunday) with 3 meals per day (Breakfast, Lunch, Dinner).
    STRICT MEDICAL GUARDRAILS (CRITICAL):
    1. Apply only the listed profile constraints. Do not invent blanket bans or treat caution foods as absolute contraindications.
    2. Before adding a meal, verify explicit ingredients against every listed constraint. Exclude forbidden foods completely; use conservative portions for caution foods.
    3. Another AI agent will verify your menu later. If you suggest a harmful food, the system will crash and the patient will lose trust. Be extremely conservative.
    4. Exclude any allergies or negatively reviewed items completely.
    REQUIREMENTS:
    - Treat USER PLAN STYLE and USER GENERAL PREFERENCES as culinary and lifestyle preferences only. They must never override allergies, disease constraints, medication timing, or professional-review boundaries.
    - If style is "mediterranean", prefer olive oil, legumes when profile-appropriate, fish, vegetables, whole grains, and Turkish/Mediterranean meal patterns.
    - If style is "practical", prefer quick, low-prep, accessible meals.
    - If style is "budget", prefer economical ingredients and avoid expensive specialty items unless medically necessary.
    - If style is "seasonal", prefer ingredients that are plausible for the current season in Turkey; do not ban off-season foods.
    - If style is "family", prefer shared meals that can be adjusted by portion and garnish rather than separate dishes.
    - For preferences, adapt variety toward quick prep, budget, seasonal produce, Turkish cuisine, or fewer ingredients when requested.
    - Current date is {saat.bugun().isoformat()} and the current season in Turkey is {current_season}. Prefer seasonally plausible Turkish produce automatically; seasonality is a quality signal, not a strict ban.
    - HIGH VARIETY & PSYCHOLOGICAL SUSTAINABILITY: Include safe desserts/snacks and avoid repetitive patterns.
    - Output MUST BE IN STRICT JSON FORMAT matching this schema:
    {{
      "days": [{{"day": "Pazartesi", "breakfast": "Meal Name", "lunch": "...", "dinner": "...", "snacks": ["..."], "notes": ["..."], "meal_details": {{"breakfast": {{"name": "Kahvaltı adı", "ingredients": ["kullanılan gerçek malzeme"]}}, "lunch": {{"name": "Öğle öğünü adı", "ingredients": ["kullanılan gerçek malzeme"]}}, "dinner": {{"name": "Akşam öğünü adı", "ingredients": ["kullanılan gerçek malzeme"]}}}}, "snack_details": [{{"name": "Atıştırmalık adı", "ingredients": ["kullanılan gerçek malzeme"]}}]}}],
      "summary": "A short motivational summary in Turkish",
      "warnings": ["Important medical warnings or dietary notes in Turkish"],
      "confidence": {{"medical_risk": 0.1}}
    }}
    - CRITICAL: Meal fields contain the meal name only. Do not write calories, macros or any numeric energy values anywhere in the plan, including notes, summary and warnings.
    - Every displayed breakfast, lunch, dinner, and snack MUST have a matching structured detail with every ingredient actually used.
    - Do NOT output markdown, ONLY pure JSON. No markdown code blocks like ```json."""
    if is_regeneration:
        prompt += "\n\nCRITICAL REGENERATION REQUEST: Generate a COMPLETELY DIFFERENT meal plan."
    logger.info("Sizin için özenle 7 günlük, sağlıklı ve lezzetli bir beslenme planı hazırlıyoruz...")
    # Görev 84 A1-2: şemalı çıktı + çıktı sınırı; biçim hatasında TAM BİR onarım denemesi, sonra RuntimeError (→ 503).
    # Sağlayıcı hataları (zaman aşımı, kota) onarım sayılmaz, olduğu gibi yükselir. Plan yine çağıranın çıkış denetiminden geçer.
    from src.models import PlanTaslagi, WeeklyPlan
    sicaklik = 0.9 if is_regeneration else 0.7
    son_hata: Exception | None = None
    for deneme in range(2):
        istem = prompt if deneme == 0 else prompt + PLAN_BICIM_ONARIMI
        try:
            taslak = invoke_with_model_fallback(istem, temperature=sicaklik, response_schema=PlanTaslagi, max_tokens=PLAN_MAX_TOKENS,
                                                 son_tarih_siki=True, **settings.plan_model_secimi)
            temiz = makro_ifadelerini_temizle(json.dumps(taslak.model_dump(), ensure_ascii=False))
            plan_data = klinik_sayilari_temizle_derin(_enerji_degerlerini_ele(json.loads(temiz)))
            return WeeklyPlan(**plan_data).model_dump()
        except ValueError as e:  # StructuredOutputError, ValidationError, JSONDecodeError
            son_hata = e
            log_failure(logger, "weekly_plan_response_parse", e, component="weekly_plan")
    raise RuntimeError("Plan format validation failed") from son_hata

def mutfak_sefi_node(state: AgentState) -> dict:
    """
    Tıbbi denetimden (Guardrail) başarıyla geçen yemeğin en güncel tarifini
    ve malzemelerini üretiyoruz. Üretilen tarif bounded repair (generate_with_safety_repair_sync)
    süzgecinden geçirilir ve hasta için güvenli olduğundan emin olunur.
    """
    onerilen_yemek = str(state.get("uzman_onerisi", "Sağlıklı Yemek"))[:50]
    logger.info(
        "event=recipe_generation component=kitchen status=started recommendation_chars=%d",
        len(onerilen_yemek),
    )

    sohbet_gecmisi_str = _sohbet_gecmisi_metni(state)
    snapshot = state.get("resolved_profile_snapshot")
    quality_profile = _quality_profile_from_snapshot(snapshot)
    constraints = resolve_food_constraints(quality_profile)
    ilaclar = state.get("ilaclar") or quality_profile.get("ilaclar") or []

    if engel := otomatik_uretim_engeli(constraints):
        # Görev 44: kalıtsal/genel fruktozda LLM'e hiç gidilmez; diyetisyene yönlendirme (fail-closed).
        return _governance_update(
            state,
            "FinalAnswerBlocked",
            "chef_capability",
            status="blocked",
            metadata={"reasons": ["otomatik_uretim_engeli"], "repairs": 0},
            guvenli_mi=False,
            uyari_mesaji=engel,
            tarif_metni=engel,
        )

    base_prompt = f"""
    You are an expert Clinical Dietitian and Master Chef. Create a detailed recipe for the meal provided.
    If the meal name looks like a full paragraph instead of a name, extract the main dish idea and write a recipe for it.

    MEAL REQUESTED: '{state.get("uzman_onerisi", "Sağlıklı Yemek")}'

    CRITICAL INSTRUCTION: If the "MEAL REQUESTED" is just a number (e.g. "2", "3", "option 1"), you MUST look at the RECENT CHAT HISTORY below, find the exact meal name that corresponds to that number from the assistant's previous suggestions, and write the recipe for THAT specific meal. DO NOT invent a random meal.

    {llm_kisit_metni(snapshot or {})}
    USER'S ORIGINAL CRAVING/REQUEST: {state.get('istek', 'Bilinmiyor')}

    RECENT CHAT HISTORY:
    {sohbet_gecmisi_str}

    Format the response in markdown:

    ### 👨‍🍳 Şefin Mesajı
    (Acknowledge the user's original request here. If it conflicts with the profile constraints and you suggest an alternative instead, kindly explain that you followed their recorded restrictions. Do not name or guess a health condition.)

    ### 🛒 Malzemeler
    (Bullet points)

    ### 🍳 Yapılışı
    (Numbered list)

    Do not write calorie, macro or dose numbers; nutrition values are calculated by the system, not by you.

    MEDICAL GUARDRAIL: The recipe MUST follow every profile constraint above.

    IMPORTANT: Write the entire recipe in Turkish language.
    """

    def _generate(feedback: dict | None) -> str:
        prompt = base_prompt
        if feedback:
            # Ham bulgu metni alerji/ilaç adı taşır: LLM'e yalnız gıda terimleri (T3-F2).
            blocked = llm_kisit_ozeti(snapshot or {}).onarim_ogeleri()
            hard_avoids = feedback.get("hard_avoid_ingredients") or []
            caution = feedback.get("caution_ingredients") or []
            notes = [f"YASAKLI / GÜVENSİZ MALZEMELER: {', '.join(blocked)}"]
            if hard_avoids:
                notes.append(f"KESİNLİKLE KULLANILMAYACAKLAR: {', '.join(str(a) for a in hard_avoids)}")
            if caution:
                notes.append(f"DİKKAT EDİLMESİ GEREKENLER: {', '.join(str(c) for c in caution)}")

            prompt += (
                f"\n\nKRİTİK GÜVENLİK DÜZELTME TALİMATI:\n"
                f"Önceki taslağınız hastanın sağlık profili/kısıtları ile çelişen maddeler içerdiği için REDDEDİLDİ.\n"
                f"{chr(10).join(notes)}\n"
                f"Lütfen tarifi derhal yeniden düzenleyin. Bu yasaklı/güvensiz malzemeleri ve türevlerini tariften TAMAMEN ÇIKARIN ve hastaya uygun güvenli alternatifler kullanın."
            )
        cevap = invoke_with_model_fallback(prompt)
        return parse_llm_response(cevap)

    def _check(tarif_text: str) -> dict:
        reasons: list[str] = []
        findings: list[str] = []

        # 1. RuleEngine check
        rule_result = RuleEngine().check_rules(quality_profile, onerilen_yemek, [tarif_text])
        if rule_result.get("found_risks"):
            reasons.extend(rule_result["found_risks"])
            findings.extend(rule_result["found_risks"])

        # 2. Medication-food safety check
        if ilaclar:
            med_safety = check_medication_food_safety(ilaclar, tarif_text)
            for r in med_safety.get("matched_rules", []):
                if r.get("severity") in {"avoid", "block"}:
                    expl = kural_metni(r).strip()
                    if expl:
                        reasons.append(expl)
                        findings.append(expl)

        # 3. Hard avoid ingredients check
        tarif_lower = tarif_text.lower()
        for avoid in constraints.hard_avoid_ingredients:
            avoid_str = str(avoid).strip().lower()
            if avoid_str and avoided_ingredients_in_text(tarif_lower, (avoid_str,), constraints.etiket_onekleri):
                reasons.append(f"Tarifte yasaklı malzeme tespit edildi: {avoid}")
                findings.append(f"Yasaklı malzeme: {avoid}")

        # 4. Görev 53: kart tek karar kaynağı (Kaçın + kapsam/tür belirsiz = engel; diğer belirsizlik = uyarı).
        uretim = uretim_karari(
            constraints,
            [*ilaclar, *constraints.medication_food_constraints],
            quality_profile.get("hastaliklar") or [],
            olumlu_besin_adlari(tarif_text),
        )
        reasons.extend(uretim.engel)
        findings.extend(uretim.engel)

        reasons = list(dict.fromkeys(reasons))
        findings = list(dict.fromkeys(findings))
        return {
            "blocked": bool(reasons),
            "reasons": reasons,
            "findings": findings,
            "warnings": list(uretim.uyari),
        }

    tarif, safety, repair_attempts = generate_with_safety_repair_sync(
        generate=_generate,
        check=_check,
        constraints=constraints,
        max_repairs=2,
    )

    if safety.get("blocked"):
        warning_msg = (
            "Tarif üretiminde sağlık profilinize uygun olmayan malzemeler tespit edildi "
            "ve güvenli bir alternatif oluşturulamadı."
        )
        if safety.get("reasons"):
            warning_msg += " Tespit edilen riskler: " + "; ".join(safety["reasons"])
        blocked_text = GUARDRAIL_UYARI.format(sebep=warning_msg)
        return _governance_update(
            state,
            "FinalAnswerBlocked",
            "chef_capability",
            status="blocked",
            metadata={
                "reasons": safety.get("reasons"),
                "repairs": repair_attempts,
            },
            guvenli_mi=False,
            uyari_mesaji=warning_msg,
            tarif_metni=blocked_text,
        )

    belirsizlik = "\n".join(f"- {w}" for w in (safety.get("warnings") or ()))
    uyari_blogu = f"\n\nDikkat — doğrulanamayan noktalar (uygulamadan önce uzmanınıza danışın):\n{belirsizlik}" if belirsizlik else ""
    return _governance_update(
        state,
        "FinalAnswerGenerated",
        "chef_capability",
        metadata={"output_chars": len(tarif), "repairs": repair_attempts},
        tarif_metni=f"{klinik_sayilari_temizle(tarif).rstrip()}{uyari_blogu}\n\n{KALORI_HESAPLANAMADI}",
    )

def aile_ortak_menu_olustur(
    profil_ozeti_listesi: str,
    family_profiles: list[dict] | None = None,
) -> str:
    """
    Tüm aile üyelerinin profillerini alıp ortak 5 yemeklik bir menü üretir.
    Deterministik kural motoru ve sınırlandırılmış onarım döngüsü (max 2) ile korunur.
    """
    hard_avoid: list[str] = []
    caution: list[str] = []
    health_labels: list[str] = []
    medications: list[str] = []
    preferences: list[str] = []
    considerations: list[str] = []
    unresolved: list[str] = []
    unresolved_alerji: list[str] = []
    evidence: list[dict] = []
    liste_disi: list[str] = []

    if family_profiles:
        for prof in family_profiles:
            fc = resolve_food_constraints(prof)
            hard_avoid.extend(fc.hard_avoid_ingredients)
            caution.extend(fc.caution_ingredients)
            health_labels.extend(fc.profile_health_labels)
            medications.extend(fc.medication_food_constraints)
            preferences.extend(fc.dietary_preferences)
            considerations.extend(fc.health_considerations)
            unresolved.extend(fc.unresolved_profile_items)
            unresolved_alerji.extend(fc.unresolved_allergy_items)
            liste_disi.extend(fc.liste_disi_belirsiz)
            evidence.extend(fc.evidence)

    if profil_ozeti_listesi:
        text_fc = resolve_food_constraints({
            "hastaliklar": [profil_ozeti_listesi],
            "alerjiler": [profil_ozeti_listesi],
        })
        hard_avoid.extend(text_fc.hard_avoid_ingredients)
        caution.extend(text_fc.caution_ingredients)
        health_labels.extend(text_fc.profile_health_labels)
        considerations.extend(text_fc.health_considerations)
        evidence.extend(text_fc.evidence)

    def _dedupe_list(items: list[str]) -> tuple[str, ...]:
        seen: set[str] = set()
        res: list[str] = []
        for it in items:
            k = str(it).strip().casefold()
            if k and k not in seen:
                seen.add(k)
                res.append(str(it).strip())
        return tuple(res)

    combined_constraints = ResolvedFoodConstraints(
        profile_health_labels=_dedupe_list(health_labels),
        hard_avoid_ingredients=_dedupe_list(hard_avoid),
        caution_ingredients=_dedupe_list(caution),
        dietary_preferences=_dedupe_list(preferences),
        medication_food_constraints=_dedupe_list(medications),
        health_considerations=_dedupe_list(considerations),
        unresolved_profile_items=_dedupe_list(unresolved),
        unresolved_allergy_items=_dedupe_list(unresolved_alerji),
        liste_disi_belirsiz=_dedupe_list(liste_disi),
        evidence=tuple(evidence),
    )

    forbidden_text = ", ".join(dict.fromkeys(t for t in combined_constraints.hard_avoid_ingredients if str(t or "").strip())) or "yok"

    def _generate(feedback: dict | None) -> str:
        prompt = f"""
        You are an expert Clinical Dietitian and Family Chef specializing in Turkish cuisine.

        FAMILY PROFILES (Allergies, Diseases, Needs):
        {profil_ozeti_listesi}

        ABSOLUTE FORBIDDEN INGREDIENTS (Deterministic Combined Constraints):
        {forbidden_text}

        YOUR TASK:
        Analyze ALL family members' medical restrictions.
        You must find the "lowest common denominator" — only suggest foods compatible with every known restriction in the supplied family profiles.
        If one person has diabetes and another has celiac, the food MUST be BOTH sugar-free and gluten-free.

        REQUIREMENTS:
        - Suggest exactly 5 traditional Turkish main courses (Ana Yemek).
        - For each dish, explain BRIEFLY which recorded profile restrictions it addresses. Do not claim clinical certainty.
        - Format as a beautiful Markdown list in Turkish. Do not add any extra conversational text.
        """
        if feedback and (feedback.get("blocked_ingredients") or feedback.get("hard_avoid_ingredients")):
            blocked = feedback.get("blocked_ingredients") or []
            findings = feedback.get("safety_findings") or []
            hard_avoids = feedback.get("hard_avoid_ingredients") or []
            notes = []
            if blocked:
                notes.append(f"YASAKLI / GÜVENSİZ MALZEMELER: {', '.join(str(b) for b in blocked)}")
            if findings:
                notes.append(f"GÜVENLİK BULGULARI: {'; '.join(str(f) for f in findings)}")
            if hard_avoids:
                notes.append(f"KESİNLİKLE KULLANILMAYACAKLAR: {', '.join(str(a) for a in hard_avoids)}")

            prompt += (
                f"\n\nKRİTİK GÜVENLİK DÜZELTME TALİMATI:\n"
                f"Önceki taslağınız aile üyelerinin sağlık profili/kısıtları ile çelişen maddeler içerdiği için REDDEDİLDİ.\n"
                f"{chr(10).join(notes)}\n"
                f"Lütfen menüyü derhal yeniden düzenleyin. Bu yasaklı/güvensiz malzemeleri ve türevlerini menüden TAMAMEN ÇIKARIN ve aileye uygun güvenli alternatifler kullanın."
            )

        logger.info("Tüm ailenin güvenle yiyebileceği ortak, sağlıklı bir sofra hazırlıyoruz...")
        cevap = invoke_with_model_fallback(prompt)
        return parse_llm_response(cevap)

    def _check(menu_text: str) -> dict:
        reasons: list[str] = []
        findings: list[str] = []

        # 1. RuleEngine check
        quality_profile = {
            "alerjiler": [*(a for p in family_profiles or () for a in p.get("alerjiler") or ()), *combined_constraints.hard_avoid_ingredients],
            "hastaliklar": list(combined_constraints.profile_health_labels),
            "intoleranslar": [i for p in family_profiles or () for i in p.get("intoleranslar") or ()],
        }
        rule_result = RuleEngine().check_rules(quality_profile, "", [menu_text])
        if rule_result.get("found_risks"):
            reasons.extend(rule_result["found_risks"])
            findings.extend(rule_result["found_risks"])

        # 2. Medication-food safety check if medications present
        if combined_constraints.medication_food_constraints:
            med_safety = check_medication_food_safety(
                list(combined_constraints.medication_food_constraints),
                menu_text,
            )
            for r in med_safety.get("matched_rules", []):
                if r.get("severity") in {"avoid", "block"}:
                    expl = kural_metni(r).strip()
                    if expl:
                        reasons.append(expl)
                        findings.append(expl)

        # 3. Hard avoid ingredients check using contains_positive_food_mention
        for avoid in combined_constraints.hard_avoid_ingredients:
            avoid_str = str(avoid).strip()
            if avoid_str and contains_positive_food_mention(
                    menu_text, avoid_str, safe_prefixes=combined_constraints.etiket_onekleri(avoid_str)):
                reasons.append(f"Aile ortak menüsünde yasaklı malzeme tespit edildi: {avoid}")
                findings.append(f"Yasaklı malzeme: {avoid}")

        # 4. Görev 53: kart tek karar kaynağı. (Ölü kod: canlı yola bağlanırsa uyarılar da çıktıya eklenmeli.)
        uretim = uretim_karari(
            combined_constraints,
            list(combined_constraints.medication_food_constraints),
            list(combined_constraints.profile_health_labels),
            olumlu_besin_adlari(menu_text),
        )
        reasons.extend(uretim.engel)
        findings.extend(uretim.engel)

        reasons = list(dict.fromkeys(reasons))
        findings = list(dict.fromkeys(findings))
        return {
            "blocked": bool(reasons),
            "reasons": reasons,
            "findings": findings,
            "warnings": list(uretim.uyari),
        }

    menu_text, safety, repair_attempts = generate_with_safety_repair_sync(
        generate=_generate,
        check=_check,
        constraints=combined_constraints,
        max_repairs=2,
    )

    if safety.get("blocked"):
        logger.warning(
            f"Aile ortak menüsü üretimi güvenlik kontrolünü geçemedi ({repair_attempts} onarım denendi): "
            f"{safety.get('reasons')}"
        )
        raise HTTPException(
            status_code=422,
            detail=(
                "Aile üyelerinin sağlık ve alerji kısıtlarına uygun güvenli bir ortak menü "
                f"oluşturulamadı. Tespit edilen riskler: {'; '.join(safety.get('reasons', []))}"
            ),
        )

    return menu_text

def mutfak_asistani(kisit_metni: str, malzemeler: str, hard_avoid_terms: list[str] | None = None) -> str:
    """
    Buzdolabındaki malzemeleri ve hastanın tıbbi profilini alarak,
    kullanıcının profilinde bilinen kısıtları dikkate alan bir yemek tarifi üretir.
    """
    logger.info("Mutfaktaki malzemelerinize bakıyoruz... Size özel, pratik ve güvenli bir tarif yolda!")
    forbidden_text = ", ".join(dict.fromkeys(t for t in (hard_avoid_terms or []) if str(t or "").strip())) or "none"
    prompt = f"""
    You are an expert Clinical Dietitian and Master Chef of Traditional Turkish Cuisine working for CureMenu.

    {kisit_metni}
    ABSOLUTE FORBIDDEN — these deterministically verified food terms are HARD CONSTRAINTS, not notes. Do NOT use them or foods containing/derived from them: {forbidden_text}

    AVAILABLE INGREDIENTS IN THE PATIENT'S FRIDGE/KITCHEN:
    {malzemeler}
    
    YOUR TASK:
    Create a delicious and traditional Turkish recipe using MAINLY the available ingredients.
    (You may assume basic pantry staples like salt, pepper, olive oil, water, onion, and garlic are always available).
    
    STRICT MEDICAL GUARDRAILS:
    1. The recipe MUST comply with every profile constraint above.
    2. If the available ingredients list contains ANY forbidden food or medication-rule food to avoid, you MUST NOT use that ingredient in the recipe!
    3. In `why_it_fits`, provide the former detailed "Şefin Yorumu ve Profil Notu" style explanation (decision support, not medical advice): state which visible ingredients were excluded and connect the decision to the relevant supplied profile restriction.
    4. Keep the explanation useful and specific, but do not claim clinical certainty or invent profile facts.
    5. If an ingredient is unknown, do not use it. Briefly ask the user to identify it if they want it considered later.
    
    OUTPUT FORMAT: Return ONLY valid JSON, without markdown fences. Write all values in Turkish.
    List only ingredients that are actually used in the recipe. Ingredients visible in the fridge but omitted
    for safety must not appear in the ingredients array.
    {{
      "name": "Tarif adı",
      "ingredients": ["miktarıyla kullanılan gerçek malzeme 1", "miktarıyla kullanılan gerçek malzeme 2"],
      "preparation": "Kısa ve uygulanabilir hazırlama adımları",
      "portion": "Porsiyon bilgisi",
      "why_it_fits": "Şefin Yorumu ve Profil Notu: Kullanılan ve kullanılmayan malzemeleri, ilgili profil kısıtlarıyla birlikte ayrıntılı açıklama"
    }}
    """
    
    cevap = invoke_with_model_fallback(prompt)
    return parse_llm_response(cevap)

def adime_raporlayici_node(state: AgentState) -> dict:
    """
    Sistemin ürettiği nihai tarifi/planı uluslararası ADIME (JSON) formatına dönüştürür.
    """
    prompt = f"""
    You are a Clinical Documentation Specialist. Your task is to convert the generated meal plan and patient data into a strict JSON object following the ADIME structure.
    
    Patient Profile: {state['profil_ozeti']}
    Final Meal/Intervention: {state.get('tarif_metni', state.get('uzman_onerisi', 'Bulunmuyor.'))}
    Guardrail Warnings: {state.get('uyari_mesaji', 'Yok')}
    Triage Priorities: {state.get('klinik_oncelik', 'Yok')}
    
    Convert this into a valid JSON block exactly following this schema:
    {{
        "assessment": "Summary of patient profile and current state",
        "diagnosis": "Nutrition-related considerations from the supplied profile (not a medical diagnosis)",
        "intervention": "The final selected meal (no calorie, macro or dose numbers)",
        "monitoring_evaluation": "What the patient may discuss with their clinician (no numeric targets or timings)"
    }}
    
    RETURN ONLY JSON.
    """
    cevap = invoke_with_model_fallback(prompt)
    icerik = parse_llm_response(cevap)
    # Temizleme (Eğer LLM markdown ile dönerse)
    icerik = icerik.replace("```json", "").replace("```", "").strip()
    return _governance_update(
        state,
        "ClinicalDocumentationGenerated",
        "adime_reporter",
        metadata={"output_chars": len(icerik)},
        adime_raporu=icerik,
        hedef_islem="RAPORLANDI",
    )
