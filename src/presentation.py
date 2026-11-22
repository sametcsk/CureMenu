"""User-facing wording for internal safety outcomes."""

from __future__ import annotations

import re
import unicodedata

from src.rules.registry import profile_matches_condition, profile_matches_medication


GENERAL_REVIEW_GUIDANCE = (
    "Sağlık profiliniz nedeniyle bu öneri dikkat gerektirebilir. Kişisel porsiyon "
    "ve zamanlama için doktorunuza, eczacınıza veya diyetisyeninize danışmanız uygun olur."
)

KIDNEY_GUIDANCE = (
    "Böbrek hastalığında porsiyon, protein miktarı ve güncel tahliller birlikte "
    "değerlendirilmelidir. Kişisel sınırlar için sağlık profesyonelinizin önerisini izleyin."
)

MEDICATION_GUIDANCE = (
    "Kullandığınız ilaçlar bazı besinlerin zamanlamasını veya porsiyonunu etkileyebilir. "
    "Kişisel öneri için doktorunuza veya eczacınıza danışın."
)

CELIAC_GUIDANCE = (
    "Çölyak için glutensiz içerik ve çapraz bulaş riskine dikkat edin."
)

DIABETES_GUIDANCE = (
    "Diyabet açısından lif ve protein içeren, ilave şekeri düşük seçenekleri tercih etmek daha uygun olur."
)

ALLERGY_GUIDANCE = (
    "Kayıtlı alerjenlerinizi içermeyen ve içerik etiketi net olan seçenekleri tercih edin."
)

LEVOTHYROXINE_GUIDANCE = (
    "Levotiroksin kullanıyorsanız bazı besin ve takviyeler ilacın emilimini "
    "etkileyebilir. Zamanlama için doktorunuzun veya eczacınızın önerisini izleyin."
)

WARFARIN_GUIDANCE = (
    "Warfarin kullanıyorsanız K vitamini içeren besinleri tamamen kesmek yerine "
    "tüketim miktarını düzenli ve tutarlı tutmanız gerekebilir. Kişisel öneri için "
    "doktorunuza veya eczacınıza danışın."
)

YOUTH_GUIDANCE = (
    "18 yaş altındaki kullanıcılar için öğün ve porsiyon önerileri büyüme ve gelişim "
    "gereksinimleriyle birlikte değerlendirilmelidir. Ebeveyn ve çocuk sağlığı alanında "
    "çalışan bir doktor veya diyetisyen görüşü alınması uygun olur."
)


def _normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", str(value or "").casefold().replace("ı", "i"))
    return "".join(char for char in folded if not unicodedata.combining(char))


def _profile_values(profile: dict | None, *keys: str) -> list[str]:
    if not isinstance(profile, dict):
        return []
    values: list[str] = []
    for key in keys:
        raw = profile.get(key)
        if isinstance(raw, (list, tuple, set)):
            values.extend(str(item) for item in raw if str(item).strip())
        elif raw:
            values.append(str(raw))
    return values


def _profile_context(profile: dict | None) -> dict[str, bool]:
    diseases = _profile_values(profile, "diseases", "hastaliklar")
    allergies = _profile_values(profile, "allergies", "alerjiler")
    medications = _profile_values(profile, "medications", "ilaclar")
    return {
        "kidney": profile_matches_condition(diseases, "kidney"),
        "celiac": profile_matches_condition(diseases, "celiac"),
        "diabetes": profile_matches_condition(diseases, "diabetes"),
        "allergies": bool(allergies),
        "medications": bool(medications),
        "levothyroxine": profile_matches_medication(medications, "levothyroxine"),
        "warfarin": profile_matches_medication(medications, "warfarin"),
    }


def format_rule_risks_for_user(risks: list[str]) -> list[str]:
    """Keep rule outcomes intact while removing internal rule-engine labels."""
    from src.quality.evidence import ic_etiketi_ayir  # iç etiket deseni tek kaynak (Görev 64)

    formatted: list[str] = []
    for risk in risks:
        terim, kalan = ic_etiketi_ayir(str(risk))
        etiket = "" if terim is None else (f"Kayıtlı alerjenle eşleşme bulundu: {terim}." if terim
                                            else "Kayıtlı alerjenle eşleşme bulundu.")
        formatted.append(" ".join(p for p in (etiket, kalan) if p))
    return list(dict.fromkeys(item for item in formatted if item))  # ham etiket + kullanıcı metni = tek satır


def menu_guvenlik_kutusu(analysis: str, safety: dict) -> str:
    """Menü "Profil İçin Zorunlu Güvenlik Uyarıları" kutusu (Görev 62 K5). Satır anahtarı TİPLİ, metin değil:
    kart (yemek) başına bir satır — kart tek karar kaynağı (Görev 53), bütün gerekçeleri aynı satırda; kartın adında
    geçmeyen malzemenin bulguları `bulgu_satirlari` ile (Görev 64: sohbetle aynı anahtar — kısıt ve seviye başına bir
    satır, malzemeler birleşir); kart metni olan `reasons` dizgisi tekrar yazılmaz; rehber metni paragraf başına bir
    satır. İç etiket ("Kesin İhlal") kullanıcıya gitmez."""
    from src.quality.evidence import bulgu_satirlari, coerce_finding
    from src.quality.ingredient_catalog import normalize_catalog_text

    if not safety.get("reasons") and not safety.get("warning"):
        return analysis
    from src.messages import ortak_gerekceleri_ayir

    # Görev 74 (c): birden çok kartta aynı gerekçe bir kez (hangi besinler için), kartlardan önce; karar/kimlik aynen.
    ham = [{**k, "gerekce": format_rule_risks_for_user(list(dict.fromkeys(k.get("gerekce") or [])))}
           for k in safety.get("kartlar") or []]
    notlar, kartlar = ortak_gerekceleri_ayir(ham)
    kart_adlari = [normalize_catalog_text(k["yemek"]) for k in kartlar]
    satirlar: dict[tuple, str] = {("ortak", n): n for n in notlar}
    for k in kartlar:
        gerekce = " ".join(format_rule_risks_for_user(list(dict.fromkeys(k.get("gerekce") or []))))
        satirlar.setdefault(("kart", normalize_catalog_text(k["yemek"])), f"{k['yemek']}: {k['karar']}" + (f" — {gerekce}" if gerekce else ""))
    bulgular = [coerce_finding(f) for f in (safety.get("evidence_findings") or []) if isinstance(f, dict)]

    def _kart_kapsar(f) -> bool:
        # Kart bulguyu kapsar yalnız malzeme kart adında TAM sözcükse ya da "-lı/-li" sıfatıysa ("fıstık" ⊂ "fıstıklı
        # baklava"); önek değil ("süt" ⊄ "sütlaç").
        malzeme = normalize_catalog_text(f.matched_ingredient)
        return bool(malzeme) and any(re.search(rf"(^|\s){re.escape(malzeme)}(li|lu)?(\s|$)", ad) for ad in kart_adlari)

    for satir in bulgu_satirlari(f for f in bulgular if f.evidence_level != "CLEAR" and not _kart_kapsar(f)):
        satirlar.setdefault(("bulgu", satir), satir)
    # Karşılaştırma kullanıcı metni uzayında (Görev 64): ham iç etiket ile onun kullanıcı metni aynı nedendir.
    atla = set(format_rule_risks_for_user([f.explanation for f in bulgular if f.explanation]))
    atla |= set(format_rule_risks_for_user(list(safety.get("kart_metinleri") or ())))
    for neden in format_rule_risks_for_user(list(safety.get("reasons") or [])):
        if neden not in atla:
            satirlar.setdefault(("neden", neden), neden)
    for paragraf in str(safety.get("warning") or "").split("\n"):
        if paragraf.strip():
            satirlar.setdefault(("rehber", paragraf.strip()), paragraf.strip())
    alert_lines = "\n".join(f"- {s}" for s in dict.fromkeys(satirlar.values()))
    return f"### Profil İçin Zorunlu Güvenlik Uyarıları\n{alert_lines}\n\n{analysis}"


def friendly_source_title(title: str) -> str:
    """Return a readable title without exposing file or chunk identifiers."""
    raw = str(title or "").strip()
    normalized = _normalize(raw)
    if "kdigo" in normalized:
        return "KDIGO böbrek rehberi"
    if "levothyroxine" in normalized or "levotiroksin" in normalized:
        return "Levothyroxine ilaç etiketi"
    if "metformin" in normalized:
        return "Metformin ilaç etiketi"
    cleaned = re.sub(r"\s+", " ", re.sub(r"[_-]+", " ", re.sub(r"\.pdf$", "", raw, flags=re.IGNORECASE))).strip()
    return cleaned or "Sağlık kaynağı"


def user_facing_safety_guidance(raw_warning: str, *, blocked: bool = False, profile: dict | None = None) -> str:
    """Translate internal review detail into calm decision-support language."""
    normalized = _normalize(raw_warning)
    context = _profile_context(profile)
    messages: list[str] = []

    if context["warfarin"] and ("warfarin" in normalized or "coumadin" in normalized or "inr" in normalized):
        messages.append(WARFARIN_GUIDANCE)
    if context["levothyroxine"] and ("levothyroxine" in normalized or "levotiroksin" in normalized):
        messages.append(LEVOTHYROXINE_GUIDANCE)
    if context["kidney"] and "bobrek" in normalized:
        messages.append(KIDNEY_GUIDANCE)
    if context["celiac"] and any(term in normalized for term in ("colyak", "gluten")):
        messages.append(CELIAC_GUIDANCE)
    if context["allergies"] and any(term in normalized for term in ("alerji", "alerjen")):
        messages.append(ALLERGY_GUIDANCE)
    if context["diabetes"] and any(term in normalized for term in ("diyabet", "kan seker", "karbonhidrat")):
        messages.append(DIABETES_GUIDANCE)
    if "18 yas alti" in normalized or "cocuk" in normalized or "ergen" in normalized:
        messages.append(YOUTH_GUIDANCE)
    if context["medications"] and not (context["levothyroxine"] or context["warfarin"]) and any(
        term in normalized for term in ("ilac", "etkilesim", "zamanlama")
    ):
        messages.append(MEDICATION_GUIDANCE)

    if not messages:
        messages.append(GENERAL_REVIEW_GUIDANCE)

    return "\n\n".join(dict.fromkeys(messages))


_SAYI = r"~?\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?"
_MAKRO = r"(?:protein|karbonhidrat(?:lar)?|lif|fat|fats|carbs?|carbohydrates?|fiber|sodyum|sodium)"
# LLM klinik sayı üretmez: enerji, makro-gram ve doz ifadeleri. Tarif miktarı ("30 g peynir",
# "200 ml süt") eşleşmez; "yağ" yalnız etiket biçiminde ("Yağ: 12 g") sayılır, "sıvı yağ: 10 g" değil.
# Makro etiketi bir adın parçası değilse sayılır: "Protein: 25 g" evet, "Whey protein 30 g" hayır;
# "12 g protein" evet, "30 g protein tozu" hayır (ardından ad gelir).
_MAKRO_SONU = r"(?=\s*(?:$|[^\w\s]|ve\b|içer|sağla|var\b|bulun))"
_KLINIK_SAYI = re.compile(
    rf"{_SAYI}\s*(?:kcal|kkal|kilokalori|kalori|calories|cal)\b"
    rf"|\b(?:kalori|enerji|calories)\b\s*(?:\(kcal\))?\s*[:=]\s*{_SAYI}"
    rf"|(?<!\w\s)\b{_MAKRO}\b\s*(?:\((?:g|gr|mg)\))?\s*[:=]?\s*{_SAYI}\s*(?:g|gr|gram|mg)\b"
    rf"|(?<!\w\s)\b{_MAKRO}\b\s*\((?:g|gr|mg)\)\s*[:=]?\s*{_SAYI}"
    rf"|{_SAYI}\s*(?:g|gr|gram|mg)\s+{_MAKRO}\b{_MAKRO_SONU}"
    rf"|(?<!\w\s)\byağ\b\s*(?:\(g\))?\s*[:=]\s*{_SAYI}\s*(?:g|gr|gram)?\b"
    rf"|{_SAYI}\s*(?:mg|mcg|µg|μg|iu|ünite|unite)\b",
    re.IGNORECASE,
)
_SARKAN_ETIKET = re.compile(
    r"(?:[\s,;:\-–—]+(?:porsiyon başına|başına|yaklaşık|toplam|tahmini))*[\s,;:\-–—]*([.!?]?)\s*$", re.IGNORECASE
)
_KLINIK_ETIKET = re.compile(
    r"\b(?:toplam|porsiyon|başına|basina|yaklaşık|yaklasik|tahmini|kalori|enerji|protein|karbonhidrat(?:lar)?"
    r"|yağ|lif|sodyum|makro|değerleri|degerleri|kcal|calories|fat|carbs?|fiber)\b|[\W\d_]",
    re.IGNORECASE,
)


def klinik_sayilari_temizle(metin):
    """Model metnindeki kalori/makro/doz sayılarını kullanıcı çıktısından çıkarır.

    Sayı içeren parantez düşer; sayı hâlâ kalan cümle düşer; satırın bütün cümleleri düşerse
    ve geriye etiket dışında cümle olmayan bir ad kalıyorsa (ör. öğün adı) yalnız sayı silinir.
    """
    if not isinstance(metin, str) or not _KLINIK_SAYI.search(metin):
        return metin
    metin = re.sub(r"\s*\([^()]*\)", lambda m: "" if _KLINIK_SAYI.search(m.group(0)) else m.group(0), metin)
    satirlar: list[str] = []
    for satir in metin.split("\n"):
        if not _KLINIK_SAYI.search(satir):
            satirlar.append(satir)
            continue
        cumleler = re.split(r"(?<=[.!?])(?<!\d\.)\s+", satir)
        kalan = [c for c in cumleler if not _KLINIK_SAYI.search(c)]
        if kalan:
            satirlar.append(" ".join(kalan))
            continue
        # Liste öğesi (tarif adımı) düşmez, yalnız sayı ve sarkan etiketi silinir.
        artik = _SARKAN_ETIKET.sub(r"\1", _KLINIK_SAYI.sub("", satir))
        liste_ogesi = re.match(r"\s*(?:[-*•]|\d+[.)])\s", satir)
        if _KLINIK_ETIKET.sub("", artik) and (liste_ogesi or not re.search(r"[.!?]\s*$", artik)):
            satirlar.append(artik.rstrip())
    return "\n".join(satirlar)


def klinik_sayilari_temizle_derin(deger):
    """Sözlük/liste içindeki bütün metin alanlarına `klinik_sayilari_temizle` uygular."""
    if isinstance(deger, dict):
        return {k: klinik_sayilari_temizle_derin(v) for k, v in deger.items()}
    if isinstance(deger, list):
        temiz = [klinik_sayilari_temizle_derin(v) for v in deger]
        # Yalnız sayıdan ibaret öğe ("Yağ: 12 g") boş dize olarak kalıp şema doğrulamasını bozmaz.
        return [v for v, eski in zip(temiz, deger) if not (isinstance(eski, str) and eski.strip() and not v.strip())]
    return klinik_sayilari_temizle(deger)


def soften_generated_guidance(raw_text: str) -> str:
    """Remove authoritative clinical wording from model-generated user copy."""
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", str(raw_text or "")) if part.strip()]
    softened: list[str] = []

    for paragraph in paragraphs:
        normalized = _normalize(paragraph)
        medication_guidance: list[str] = []
        if "levothyroxine" in normalized or "levotiroksin" in normalized:
            if any(term in normalized for term in ("60 dakika", "ac karnina", "emin olun", "unutmay")):
                medication_guidance.append(LEVOTHYROXINE_GUIDANCE)
        if "warfarin" in normalized or "inr" in normalized:
            if any(term in normalized for term in ("kritik", "koruyunuz", "emin olun", "unutmay")):
                medication_guidance.append(WARFARIN_GUIDANCE)
        if medication_guidance:
            softened.extend(medication_guidance)
            continue

        paragraph = re.sub(r"(?i)\*\*Önemli (?:Not|Uyarı):\*\*", "**Dikkat:**", paragraph)
        paragraph = re.sub(r"(?i)\bharika ve güvenli\b", "profilinize göre değerlendirilebilecek", paragraph)
        paragraph = re.sub(
            r"(?i)\bböbrek dostu(?:dur)?\b",
            "böbrek durumunuz açısından porsiyonu değerlendirilmesi gereken",
            paragraph,
        )
        paragraph = re.sub(r"(?i)\ben güvenli\b", "değerlendirilebilecek", paragraph)
        paragraph = re.sub(r"(?i)\b(?:güvenli|sorunsuz)\b", "profil kısıtlarıyla karşılaştırılmış", paragraph)
        paragraph = re.sub(
            r"(?i)\bwarfarin etkileşimi yaratmayacak şekilde\b",
            "Warfarin kullanımı açısından uzmanla değerlendirilmek üzere",
            paragraph,
        )
        paragraph = re.sub(r"(?i)\bhayati önem taşır\b", "dikkat gerektirir", paragraph)
        paragraph = re.sub(r"(?i)\bkritiktir\b", "uzmanla değerlendirilmelidir", paragraph)
        paragraph = re.sub(r"(?i)\bkesinlikle\b", "", paragraph)
        softened.append(re.sub(r" {2,}", " ", paragraph).strip())

    return "\n\n".join(dict.fromkeys(item for item in softened if item))
