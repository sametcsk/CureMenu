import json
from datetime import datetime
import re

from src.llm import invoke_with_model_fallback, parse_llm_response

LOCATION_REGEX = re.compile(r"^[a-zA-Z0-9çğıöşüÇĞİÖŞÜ\s,\.-]+$")
MAX_LOCATION_LEN = 100


def validate_location_info(location_info: str | None) -> str | None:
    """Konum bilgisini doğrular, uzunluk ve karakter kümesi sınırlarını denetler.

    Prompt injection girişimlerini ve geçersiz karakterleri reddeder.
    """
    if location_info is None:
        return None

    loc_clean = location_info.strip()
    if not loc_clean:
        return None

    if len(loc_clean) > MAX_LOCATION_LEN:
        raise ValueError("Konum bilgisi en fazla 100 karakter olabilir.")

    if not LOCATION_REGEX.fullmatch(loc_clean):
        raise ValueError("Konum bilgisi geçersiz karakter içeriyor.")

    return loc_clean


def alisveris_ve_butce_hesapla(haftalik_plan_metni: str, location_info: str = None) -> str:
    """
    Haftalık plan metninden malzemeleri çıkarır,
    Yapay Zekanın genel fiyat bilgisiyle (Tahmini)
    kullanıcıya ekonomik bir alışveriş listesi raporu sunar.
    """
    sanitized_location = validate_location_info(location_info)

    # 1. Adım: Plandan malzemeleri çıkar (Kısa liste)
    prompt_extract = f"""
    IMPORTANT: use only ingredients that actually appear in the weekly plan. Do not invent products such as kefir,
    fruit or snacks. Combine duplicates and mark uncertain items as optional.
    Aşağıdaki haftalık beslenme planını oku ve bu menüleri yapmak için gereken temel malzemelerin
    kısa bir alışveriş listesini (sadece en önemli et, sebze, bakliyat ve süt ürünleri) çıkar.
    Liste formatı virgülle ayrılmış kelimeler olsun. Örn: Tavuk göğsü, Domates, Kıyma, Yulaf, Süt.

    Haftalık Plan:
    {haftalik_plan_metni[:3000]}

    Sadece virgülle ayrılmış malzeme listesi ver.
    """
    malzemeler_ham = invoke_with_model_fallback(prompt_extract)
    malzemeler = parse_llm_response(malzemeler_ham).strip()

    if not malzemeler:
        malzemeler = "Tavuk, Kıyma, Mevsim Sebzeleri, Yumurta, Süt"

    # 2. Adım: Ekonomist Raporu (Markdown Tablo)
    location_context = ""
    if sanitized_location:
        location_context = (
            f"\n<user_location>\n{sanitized_location}\n</user_location>\n"
            "Please provide market recommendations tailored to this specific location "
            "(e.g. suggesting physical store chains likely to be in this area) and include online delivery options "
            "(Getir, Yemeksepeti, Migros Sanal Market, Trendyol Go, etc.) for specific items.\n"
        )

    current_year = datetime.now().year
    prompt_report = f"""
    Use only the listed ingredients; do not invent products. Do not use inflation projections, guaranteed savings claims,
    or live-price language. State that the total is an approximate weekly range.
    You are an Expert Economist and Smart Shopper in Turkey.

    INGREDIENTS NEEDED: {malzemeler}{location_context}

    YOUR TASK:
    Create a budget-friendly shopping list report in Turkish for these ingredients.
    Estimate realistic AVERAGE market prices in Turkey (in TRY - ₺) for {current_year}.
    These are model-based estimates, not live store prices. Never present 2024 or another older year as current data.

    OUTPUT FORMAT (Strictly Markdown):

    ### 🛒 Haftalık Akıllı Alışveriş Listeniz ve Bütçeniz
    Bu haftaki sağlıklı menünüz için gerekli temel malzemeler ve tahmini ortalama fiyatları:

    | Ürün (Kategori) | Önerilen Tür/Market | Tahmini Birim Fiyat (₺) |
    |---|---|---|
    | ... | ... | ... |

    **💡 Tasarruf İpucu:** [Sadece 1-2 cümlelik, menüdeki malzemelerle ilgili zekice bir mutfak tasarrufu veya saklama tavsiyesi]

    ### 📍 Nereden Alınır? (Size Özel Öneriler)
    Aşağıdaki konum veya bilgiye göre en mantıklı market zincirlerini (fiziksel) ve online sipariş platformlarını yaz:
    **Kullanıcı Konumu/Durumu:** {sanitized_location or 'Belirtilmedi'}
    - Fiziki Market Önerileri: [Konuma uygun 2-3 zincir market]
    - E-Ticaret / Hızlı Teslimat Önerileri: [Migros Sanal Market, Getir, Trendyol Go, Wefood vb. linkleriyle]

    **Tahmini Toplam Mutfak Masrafı:** ... ₺
    """
    
    rapor_ham = invoke_with_model_fallback(prompt_report)
    rapor = parse_llm_response(rapor_ham)
    rapor = re.sub(r"\b2024\b", str(current_year), rapor)
    rapor = (
        f"### {current_year} Türkiye geneli tahmini bütçe\n"
        "Bu tutarlar canlı fiyat değildir; markete, şehre, markaya ve tarihe göre değişebilir.\n\n"
        f"{rapor}"
    )
    
    return rapor
