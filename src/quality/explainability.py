from typing import Dict, Any

class ExplainabilityLogger:
    """Tıbbi Kararların 'Neden?' verildiğini izleyen log mekanizması.

    Sıfır-PHI (Görev 48): kimlik (karar satırı zaten `account_id` taşır), kural/politika metni ve kaynak içeriği
    yazılmaz; yalnız sayaç ve sürüm.
    """

    def log_decision(
        self,
        decision_id: str,
        final_score: float,
        rules_applied: list,
        policies_applied: list,
        citations: list,
        medical_guideline: str = "TBD"
    ) -> Dict[str, Any]:

        log_entry = {
            "decision_id": decision_id,
            "confidence_score": final_score,
            "applied_rule_count": len(rules_applied or []),
            "applied_policy_count": len(policies_applied or []),
            "citations_used_count": len(citations or []),
            "medical_guideline_version": medical_guideline,
        }

        # The log_entry is captured as a Governance Event and saved to decision_events.
        return log_entry
