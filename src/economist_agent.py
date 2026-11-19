import json
from datetime import datetime
import re

from src.db.billing import KotaAsildi
from src.llm import gecici_hata_mi, invoke_with_model_fallback, parse_llm_response
from src.privacy.consent import RizaGerekli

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


def plandan_malzeme_ozeti(plan: dict | None, limit: int = 24) -> str | None:
    """Haftalık plandaki hazır `meal_details`/`snack_details` malzemelerini tekilleştirip alışveriş listesine çıkarır."""
    if not isinstance(plan, dict):
        return None
    gorulen: list[str] = []
    bilinen: set[str] = set()
    atlanacak = {"su", "içme suyu", "buz", "kaynar su"}

    def _ekle(malzemeler) -> None:
        for ham in malzemeler or ():
            temiz = str(ham or "").strip()
            anahtar = temiz.casefold()
            if not temiz or anahtar in atlanacak or anahtar in bilinen:
                continue
            bilinen.add(anahtar)
            gorulen.append(temiz)

    for gun in plan.get("days") or ():
        if not isinstance(gun, dict):
            continue
        for detay in (gun.get("meal_details") or {}).values():
            if isinstance(detay, dict):
                _ekle(detay.get("ingredients"))
        for sd in gun.get("snack_details") or ():
            if isinstance(sd, dict):
                _ekle(sd.get("ingredients"))
    return ", ".join(gorulen[:limit]) if len(gorulen) >= 4 else None


def plandan_malzeme_cikar(telefon: str, kimin_icin: str, db, limit: int = 24) -> str | None:
    """Kayıtlı haftalık plandaki hazır malzemeleri DB'den çeker (hata olursa None; akışı bozmaz)."""
    try:
        from src.database import artifact_getir
        from src.profile_context import resolve_profile_snapshot

        snapshot = resolve_profile_snapshot(telefon, kimin_icin, db=db)
        kayitli = artifact_getir(telefon, snapshot.target_key, "weekly_plan", conn=db)
        plan_sozluk = json.loads(kayitli["data_json"]).get("plan") if kayitli else None
        return plandan_malzeme_ozeti(plan_sozluk, limit=limit)
    except Exception:
        return None


_ALISVERIS_KATEGORILERI = (
    ("Et, Tavuk, Balık & Yumurta", ("tavuk", "hindi", "et", "kıyma", "balık", "somon", "ton", "yumurta")),
    ("Süt & Kahvaltılık", ("süt", "yoğurt", "kefir", "peynir", "lor", "labne", "tereyağı")),
    ("Sebze & Meyve", ("domates", "salatalık", "biber", "kabak", "patlıcan", "ıspanak", "brokoli", "havuç", "marul", "roka", "maydanoz", "soğan", "sarımsak", "patates", "avokado", "elma", "muz", "limon", "çilek", "yaban mersini", "armut", "portakal")),
    ("Bakliyat, Tahıl & Kuru Gıda", ("mercimek", "nohut", "fasulye", "bulgur", "pirinç", "yulaf", "makarna", "ekmek", "tam buğday", "ceviz", "badem", "fındık", "chia", "keten")),
)


def _alisveris_kategorisi(urun: str) -> str:
    ad = urun.casefold()
    for kategori, ipuclari in _ALISVERIS_KATEGORILERI:
        if any(k in ad for k in ipuclari):
            return kategori
    return "Yağ, Baharat & Diğer"


def _deterministik_alisveris_raporu(malzemeler: str, location: str | None, current_year: int) -> str:
    """EVREN/LLM geçici zaman aşımında plandan çıkan gerçek malzemelerle fiyatsız deterministik alışveriş listesi üretir."""
    parcalar: list[str] = []
    gorulen: set[str] = set()
    for ham in (malzemeler or "").split(","):
        temiz = ham.strip()
        anahtar = temiz.casefold()
        if temiz and anahtar not in gorulen:
            gorulen.add(anahtar)
            parcalar.append(temiz)
    if not parcalar:
        parcalar = ["Tavuk göğsü", "Mevsim sebzeleri", "Yumurta", "Yoğurt", "Zeytinyağı"]
    satirlar = "\n".join(
        f"| {urun} | {_alisveris_kategorisi(urun)} | — (market kontrolü) |"
        for urun in parcalar[:18]
    )
    konum = location or "Belirtilmedi"
    return (
        f"### {current_year} Türkiye geneli tahmini bütçe\n"
        "Bu tutarlar canlı fiyat değildir; markete, şehre, markaya ve tarihe göre değişebilir.\n\n"
        "### 🛒 Haftalık Alışveriş Listeniz (Hızlı Plan Özeti)\n"
        "Fiyat tahmin servisi geçici olarak yanıt vermediği için haftalık planınızdaki malzemeler doğrudan listelendi:\n\n"
        "| Ürün | Kategori | Tahmini Birim Fiyat |\n"
        "|---|---|---|\n"
        f"{satirlar}\n\n"
        "**💡 Tasarruf İpucu:** Öncelikle evde/buzdolabında bulunan ürünleri listeden eleyin; bozulabilecek taze sebzeleri haftaya bölerek alın.\n\n"
        "### 📍 Nereden Alınır? (Genel Öneriler)\n"
        f"**Kullanıcı Konumu/Durumu:** {konum}\n"
        "- Fiziki Market Önerileri: Yakınınızdaki zincir marketler (Migros, CarrefourSA, A101, BİM, Şok)\n"
        "- Hızlı Teslimat / Online: Migros Sanal Market, Getir, Trendyol Go"
    )


def alisveris_ve_butce_hesapla(
    haftalik_plan_metni: str, location_info: str = None, *, hazir_malzemeler: str | None = None
) -> str:
    """
    Haftalık plan metninden malzemeleri çıkarır,
    Yapay Zekanın genel fiyat bilgisiyle (Tahmini)
    kullanıcıya ekonomik bir alışveriş listesi raporu sunar.
    """
    sanitized_location = validate_location_info(location_info)

    if hazir_malzemeler and hazir_malzemeler.strip():
        malzemeler = hazir_malzemeler.strip()
    else:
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
    Create a concise, budget-friendly shopping list report in Turkish for at most 12 key grocery items from these ingredients.
    Estimate realistic AVERAGE market prices in Turkey (in TRY - ₺) for {current_year}.
    These are model-based estimates, not live store prices. Never present 2024 or another older year as current data.

    OUTPUT FORMAT (Strictly Markdown):

    ### 🛒 Haftalık Akıllı Alışveriş Listeniz ve Bütçeniz
    Bu haftaki sağlıklı menünüz için gerekli temel malzemeler ve tahmini ortalama fiyatları:

    | Ürün (Kategori) | Önerilen Tür/Market | Tahmini Birim Fiyat (₺) |
    |---|---|---|
    | ... | ... | ... |

    **💡 Tasarruf İpucu:** [Sadece 1-2 cümlelik pratik tasarruf veya saklama tavsiyesi]

    ### 📍 Nereden Alınır? (Size Özel Öneriler)
    **Kullanıcı Konumu/Durumu:** {sanitized_location or 'Belirtilmedi'}
    - Fiziki Market Önerileri: [2-3 zincir market]
    - Online Seçenekler: [Migros Sanal Market, Getir, Trendyol Go]

    **Tahmini Toplam Mutfak Masrafı:** ... ₺
    """

    try:
        rapor_ham = invoke_with_model_fallback(prompt_report)
    except (RizaGerekli, KotaAsildi):
        raise
    except Exception as exc:
        if gecici_hata_mi(exc) or "timeout" in f"{type(exc).__name__} {exc}".lower():
            return _deterministik_alisveris_raporu(malzemeler, sanitized_location, current_year)
        raise

    rapor = parse_llm_response(rapor_ham)
    rapor = re.sub(r"\b2024\b", str(current_year), rapor)
    rapor = (
        f"### {current_year} Türkiye geneli tahmini bütçe\n"
        "Bu tutarlar canlı fiyat değildir; markete, şehre, markaya ve tarihe göre değişebilir.\n\n"
        f"{rapor}"
    )

    return rapor
