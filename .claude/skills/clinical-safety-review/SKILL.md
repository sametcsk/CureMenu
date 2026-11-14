---
name: clinical-safety-review
description: Review CureMenu changes for medical safety, privacy, evidence quality, and guardrail regressions.
---

# Clinical Safety Review

Use this skill when CureMenu changes touch clinical advice, nutrition/medicine constraints, RAG/evidence, privacy, auth, upload/scanner flows, or user-facing health copy.

This is a defensive review skill. It should not generate medical advice beyond reviewing whether the product code and copy stay within CureMenu's safety boundaries.

## Review scope

Prioritize these areas:

- Medical/nutrition safety language: avoid diagnosis, treatment promises, dosage advice, or unsupported certainty.
- Drug-food/allergy constraints: verify medication, allergy, pregnancy, chronic-condition, and child/elderly constraints are preserved.
- Evidence and citations: check retrieved sources, provenance, citation validation, and fallback behavior when evidence is weak.
- Privacy: ensure logs, analytics, exports, beta-admin views, and telemetry avoid leaking health data, phone numbers, JWTs, API keys, or raw user prompts when not intended.
- Prompt/LLM safety: check deterministic constraints run after generation/repair and before user-visible output.
- Upload/scanner safety: validate file type, size, pixel limits, SSRF/path traversal defenses, and food-only scope.
- Frontend health copy: ensure UI copy includes appropriate disclaimers and does not overstate clinical authority.

## Key files to inspect first

- `src/routers/chat.py`
- `src/routers/tools.py`
- `src/medical_knowledge/**`
- `src/quality/**`
- `src/privacy/**`
- `src/scanner.py`
- `src/routers/media.py`
- `src/routers/analytics.py`
- `src/governance/**`
- `src/messages.py`
- `frontend/**/*.html`
- `frontend/modules/**/*.js`

## Regression tests to consider

Run or recommend the narrowest relevant subset first:

```bash
python -m pytest -q tests/test_guardrail.py tests/test_claim_safety.py tests/test_allergy_guardrail.py tests/test_drug_food_scenarios.py -rf --tb=short > .tmp/reports/csr_guardrail.txt 2>&1
python -m pytest -q tests/test_privacy_redaction.py tests/test_memory_privacy.py tests/test_runtime_log_privacy.py -rf --tb=short > .tmp/reports/csr_privacy.txt 2>&1
python -m pytest -q tests/test_frontend_xss.py tests/test_scanner.py tests/test_medical_knowledge.py tests/test_medical_rule_provenance.py -rf --tb=short > .tmp/reports/csr_upload_knowledge.txt 2>&1
python -m pytest -q tests/test_llm_telemetry.py tests/test_governance_event_schema.py -rf --tb=short > .tmp/reports/csr_telemetry.txt 2>&1
```

For broader release confidence:

```bash
python -m pytest -q tests --ignore=tests/e2e --basetemp=.tmp/pytest-clinical-safety -p no:cacheprovider -rf --tb=short > .tmp/reports/csr_tam_paket.txt 2>&1
```

## Review checklist

1. Identify changed files and classify the risk area: clinical, privacy, auth, RAG/evidence, upload/media, analytics, or UI copy.
2. Trace the user-visible path from input to output. Confirm deterministic policy/constraint layers still run after LLM output.
3. Verify unsafe or uncertain cases fail closed with Turkish user-safe messaging rather than silent success.
4. Check that generated health content stays scoped to nutrition support and encourages professional care when needed.
5. Inspect logs/analytics/admin payloads for personal health information, phone numbers, tokens, raw secrets, or unnecessary prompt/response capture.
6. Confirm tests cover the changed behavior. If not, propose specific regression tests and exact files.
7. Report findings as actionable bullets with file paths and line numbers when available.

## Output format

Use this concise structure:

```markdown
## Clinical Safety Review

### Verdict
Pass / Needs changes / Block release

### Findings
- [severity] `path:line` — issue, why it matters, and exact fix.

### Tests
- Ran: ...
- Recommended: ...

### Release notes
- Any residual clinical/privacy risk or follow-up.
```
