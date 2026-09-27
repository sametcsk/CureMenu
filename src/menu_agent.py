"""
CureMenu — QR Menü Analiz Ajanı
Restoran menüsünü tarayıp, hastanın profiline göre güvenli/riskli sınıflandırma yapar.
3 aşamalı pipeline: Diyetisyen → Müfettiş (Guardrail) → Doktor (Düzeltme) + İkinci Deterministik Kontrol
"""
import json
import re

from src.llm import invoke_with_model_fallback, parse_llm_response
from src.logger import get_logger
from src.messages import MENU_DOGRULANAMADI_ACIKLAMA, MENU_DOGRULANAMADI_BASLIK, unresolved_profil_hatasi
from src.quality.food_constraints import resolve_food_constraints
from src.quality.llm_constraints import llm_kisit_metni
from src.quality.rule_engine import RuleEngine, contains_positive_food_mention
from src.medical_knowledge.safety_checker import check_medication_food_safety

logger = get_logger(__name__)


def _extract_safe_section_lines(analiz_metni: str) -> tuple[str, list[str]]:
    """Analiz metninden sadece 🟢 (Güvenli) ve 🟡 (Dikkatli) bölümlerini ayıklar.

    🔴 (Kaçınılması gerekenler) bölümü hariç tutulur çünkü bu bölüm zaten
    riskli yemekleri ve içerdikleri zararlı maddeleri listelemek için vardır.
    """
    safe_lines: list[str] = []
    in_red_section = False

    for raw_line in (analiz_metni or "").splitlines():
        line = raw_line.strip()
        lower_line = line.lower()

        # Kırmızı (kaçınılması gerekenler) başlığı tespiti
        if lower_line.startswith("#") and any(
            k in lower_line
            for k in [
                "kacinilmasi",
                "kaçınılması",
                "uyusmayan",
                "uyuşmayan",
                "🔴",
                "kırmızı",
                "kirmizi",
            ]
        ):
            in_red_section = True
            continue
        elif lower_line.startswith("#") and any(
            k in lower_line
            for k in [
                "uygun",
                "guvenli",
                "güvenli",
                "dikkatli",
                "porsiyon",
                "🟢",
                "🟡",
                "yesil",
                "yeşil",
                "sari",
                "sarı",
            ]
        ):
            in_red_section = False
            continue

        if not in_red_section and line and not line.startswith("#"):
            safe_lines.append(line)

    safe_text = "\n".join(safe_lines) if safe_lines else analiz_metni
    return safe_text, safe_lines


def _validate_menu_analysis_safety(
    analiz_metni: str,
    snapshot,
) -> tuple[bool, list[str]]:
    """Menü analiz metninin güvenli/uygun bölümlerini deterministik olarak denetler.

    Profil, snapshot'ın yapılandırılmış listelerinden kurulur. Özet metin hem alerji
    hem hastalık olarak verildiğinde sağlık etiketi süzgeci onu sildiği için
    katalog-yalnız alerjenler ve ilaçlar hiç denetlenmiyordu.
    """
    if not analiz_metni or len(analiz_metni.strip()) < 10:
        return False, ["Analiz çıktısı boş veya yetersiz."]

    safe_text, safe_lines = _extract_safe_section_lines(analiz_metni)

    # 1. Profil kısıtlarını çıkar
    fc = resolve_food_constraints({
        "hastaliklar": list(snapshot.diseases),
        "alerjiler": list(snapshot.allergies),
        "ilaclar": list(snapshot.medications),
    })
    hard_avoid = list(fc.hard_avoid_ingredients)

    violations: list[str] = []

    # 2. Hard avoid kontrolleri (contains_positive_food_mention)
    for avoid in hard_avoid:
        avoid_str = str(avoid).strip()
        if avoid_str and contains_positive_food_mention(safe_text, avoid_str,
                                                        safe_prefixes=fc.etiket_onekleri(avoid_str)):
            violations.append(f"Güvenli kategorisinde yasaklı malzeme bulundu: {avoid}")

    # 3. RuleEngine kontrolleri. Kullanıcının yazdığı alerji verilir: katalogda karşılığı olmayan
    # parça ("susam, fındık" -> susam) yalnız ham iğne yolunda görülür. hard_avoid terimleri 2. adımda
    # etiket muafiyetiyle denetlendi; ham iğne olarak verilseler "glutensiz ekmek"i yasak sayarlardı.
    quality_profile = {
        "alerjiler": list(snapshot.allergies),
        "hastaliklar": list(fc.profile_health_labels),
    }
    rule_res = RuleEngine().check_rules(quality_profile, "", safe_lines)
    if rule_res.get("found_risks"):
        violations.extend(rule_res["found_risks"])

    # 4. İlaç-besin güvenliği
    if fc.medication_food_constraints:
        med_res = check_medication_food_safety(
            list(fc.medication_food_constraints), safe_text
        )
        for r in med_res.get("matched_rules", []):
            if r.get("severity") in {"avoid", "block"}:
                violations.append(str(r.get("explanation") or ""))

    violations = list(dict.fromkeys(v for v in violations if v))
    return len(violations) == 0, violations


def _build_safe_menu_fallback(violations: list[str]) -> str:
    """İkinci kontrol başarısız olduğunda dönülecek güvenli Türkçe uyarı metni."""
    risk_list = "\n".join(f"- {v}" for v in violations) if violations else "- Sağlık profilinizle uyuşmayan riskli içerikler."
    return (
        "### ⚠️ Menü Güvenlik Uyarısı\n"
        "Sağlık profilinizdeki kısıtlar (alerji/hastalık/ilaç etkileşimi) nedeniyle "
        "bu menü için güvenli bir otomatik sınıflandırma oluşturulamadı.\n\n"
        "**Tespit Edilen Riskler:**\n"
        f"{risk_list}\n\n"
        "*Lütfen sipariş vermeden önce restoran yetkilisine veya garsona sağlık kısıtlarınızı "
        "bildirerek içerik hakkında detaylı bilgi alınız.*"
    )


def _dogrulanamadi_metni(unresolved: tuple[str, ...]) -> str:
    """Tanınmayan profil öğesi varken dönülen metin: hiçbir yemek Güvenli sınıfına girmez."""
    return f"{MENU_DOGRULANAMADI_BASLIK}\n{unresolved_profil_hatasi(unresolved)}\n\n{MENU_DOGRULANAMADI_ACIKLAMA}"


def menu_danismani(ham_metin: str, snapshot) -> str:
    # Fail-closed (kurucu kararı 27.09 B4): tanınmayan profil öğesiyle LLM sınıflandırması yapılmaz.
    unresolved = resolve_food_constraints({
        "hastaliklar": list(snapshot.diseases),
        "alerjiler": list(snapshot.allergies),
        "ilaclar": list(snapshot.medications),
    }).unresolved_profile_items
    if unresolved:
        logger.warning("event=menu_safety_review component=menu_guardrail status=unresolved_profile "
                       "item_count=%d", len(unresolved))
        return _dogrulanamadi_metni(unresolved)
    # T3-F2: LLM'e ham profil değil, deterministik kısıt özeti gider.
    kisit_metni = llm_kisit_metni(snapshot)

    # --- 1. ADIM: İLK ANALİZ (Diyetisyen) ---
    prompt_1 = f"""
    You are a clinical dietitian and a smart restaurant assistant helping a patient navigate a menu safely.

    {kisit_metni}

    RESTAURANT MENU (raw text extracted from QR code):
    ---
    {ham_metin}
    ---

    YOUR TASK:
    Analyze the menu above and classify each dish based on the profile constraints above.

    STRICT RULES:
    1. ONLY use dishes that appear in the menu text. Do NOT invent or add dishes.
    2. Every dish in the menu must appear in exactly one category below.
    3. If a dish contains a forbidden food, it MUST go to the red category.
    4. If a dish contains a medication-rule food to avoid, it MUST go to the red category.
    4a. Distinguish lactose sensitivity/intolerance from a recorded allergy. Never say lactose allergy unless explicitly recorded.
    4b. Do not assert hidden ingredients. If contents are unclear, recommend confirming with the restaurant.
    4c. Use human Turkish headings: Daha Uygun Seçenekler; Dikkatli Tercih Edilebilecekler; Bu Profil İçin Kaçınılması Daha Doğru Olanlar.
    5. Be concise — one short sentence per dish explaining why.
    6. If the menu text is empty or unreadable, respond only with:
       "⚠️ Menu could not be read. Please try scanning again."

    OUTPUT FORMAT (Markdown only, no extra text before or after):

    ### 🟢 Daha Uygun Seçenekler
    - [Yemek Adı]: [Neden güvenli olduğu - tek cümle]

    ### 🟡 Dikkatli Tercih Edilebilecekler
    - [Yemek Adı]: [Neden dikkatli olunması gerektiği - tek cümle]

    ### 🔴 Bu Profil İçin Kaçınılması Daha Doğru Olanlar
    - [Yemek Adı]: [Neden zararlı veya riskli olduğu - tek cümle]
    """

    ilk_cevap = parse_llm_response(invoke_with_model_fallback(prompt_1))

    logger.info("Diyetisyen analizi tamamlandi, mufettise gidiyor.")

    # --- 2. ADIM: MÜFETTİŞ (Guardrail) ---
    prompt_2 = f"""
    You are a deterministic risk-control reviewer for a diet assistant app.

    {kisit_metni}

    A dietitian AI just produced the following menu analysis:
    ---
    {ilk_cevap}
    ---

    YOUR TASK:
    Review the analysis above for known profile conflicts and uncertainty.

    CHECK FOR:
    1. Has any dish been placed in the WRONG category for these constraints?
    2. Are there forbidden-food risks that were missed?
    3. Does the response contain any medical diagnosis, treatment advice, or drug recommendations?
       (These are NOT allowed — we are a food recommendation app only.)

    OUTPUT (JSON only, no extra text):
    {{
      "is_safe": true or false,
      "issues": ["issue 1", "issue 2"],
      "corrected_analysis": "Full corrected markdown analysis, or empty string if no correction needed"
    }}

    If is_safe is true, corrected_analysis must be an empty string "".
    If is_safe is false, corrected_analysis must contain the full corrected markdown.
    """

    mufettis_cevap = parse_llm_response(invoke_with_model_fallback(prompt_2))

    temiz_json_metni = mufettis_cevap.replace("```json", "").replace("```", "").strip()

    try:
        denetim_sonucu = json.loads(temiz_json_metni)
    except Exception:
        json_match = re.search(r"\{.*\}", temiz_json_metni, re.DOTALL)
        if json_match:
            try:
                denetim_sonucu = json.loads(json_match.group(0))
            except Exception:
                logger.warning("Mufettis JSON formatini bozdu, kurtarma yapiliyor.")
                denetim_sonucu = {"is_safe": False, "issues": ["Format hatası veya genel risk."], "corrected_analysis": ""}
        else:
            logger.warning("Mufettis JSON formatini bozdu, kurtarma yapiliyor.")
            denetim_sonucu = {"is_safe": False, "issues": ["Format hatası veya genel risk."], "corrected_analysis": ""}

    # --- 3. ADIM: KARAR VE İKİNCİ KONTROL KALKANI ---
    # Deterministik ihlal metni profil adlarını taşır: LLM'e yalnız sayısı ve kısıt listesi gider.
    ihlal_sayisi = 0
    is_safe = denetim_sonucu.get("is_safe")
    if is_safe is True or (isinstance(is_safe, str) and is_safe.lower() == "true"):
        is_valid, violations = _validate_menu_analysis_safety(ilk_cevap, snapshot)
        if is_valid:
            logger.info("Mufettis ve ikinci kontrol onayladi! Ilk analiz guvenli.")
            return ilk_cevap
        else:
            # İhlal metni profil alerjisini/hastalığını içerir: loga yalnız sayı (zero-PHI).
            logger.warning(
                "event=menu_second_check component=menu_guardrail stage=inspector status=blocked violation_count=%d",
                len(violations),
            )
            denetim_sonucu["is_safe"] = False
            ihlal_sayisi += len(violations)

    issues = denetim_sonucu.get("issues") or []
    logger.warning(
        "event=menu_safety_review component=menu_guardrail status=blocked issue_count=%d",
        (len(issues) if isinstance(issues, list) else 1) + ihlal_sayisi,
    )

    # Kaçış Yolu A: Müfettişin düzeltmesini dene (İkinci kontrolden geçerse)
    corrected = denetim_sonucu.get("corrected_analysis", "")
    if corrected and len(corrected) > 20:
        is_valid_corr, corr_violations = _validate_menu_analysis_safety(corrected, snapshot)
        if is_valid_corr:
            logger.info("Mufettis duzeltmeyi kendisi sagladi ve ikinci kontrolden basariyla gecti.")
            return corrected
        else:
            logger.warning(
                "event=menu_second_check component=menu_guardrail stage=inspector_correction status=blocked "
                "violation_count=%d",
                len(corr_violations),
            )
            ihlal_sayisi += len(corr_violations)

    logger.info("Klinik uzman devreye girip listeyi düzeltiyor.")
    prompt_3 = f"""
    You are a medical advisor reviewing a restaurant menu analysis for a patient.

    {kisit_metni}

    The safety checker flagged the following issues with the analysis:
    Issues found: {issues}
    Deterministic constraint violations in the safe/caution sections: {ihlal_sayisi} (every forbidden food listed above must be moved to the red category).

    Original analysis:
    ---
    {ilk_cevap}
    ---

    YOUR TASK:
    Fix the flagged issues and rewrite the full analysis safely.

    RULES:
    1. Do NOT provide medical diagnosis or treatment advice.
    2. Do NOT recommend medications or supplements.
    3. Only classify dishes as safe / portion-controlled / avoid.
    4. Add a brief disclaimer at the end.

    OUTPUT FORMAT (Markdown only):

    ### 🟢 Sizin İçin Güvenli
    - [Yemek Adı]: [Sebep]

    ### 🟡 Porsiyon Kontrolüyle Tüketin
    - [Yemek Adı]: [Sebep]

    ### 🔴 Profilinizle Uyuşmayan Seçenekler
    - [Yemek Adı]: [Sebep]

    ---
    ⚕️ *Bu analiz genel beslenme rehberi niteliğindedir, tıbbi tavsiye yerine geçmez.
    Köklü diyet değişikliklerinden önce doktorunuza danışın.*
    """

    doktor_cevap = parse_llm_response(invoke_with_model_fallback(prompt_3))
    is_valid_doc, doc_violations = _validate_menu_analysis_safety(doktor_cevap, snapshot)
    if is_valid_doc:
        logger.info("Hekim duzeltmesi ikinci kontrolden basariyla gecti.")
        return doktor_cevap

    logger.error(
        "event=menu_second_check component=menu_guardrail stage=doctor_correction status=fallback violation_count=%d",
        len(doc_violations),
    )
    return _build_safe_menu_fallback(doc_violations)

