"""TikTok Recipe Harvester for Verified Dietitian Content.

Fetches video metadata and recipe captions from TikTok profiles (e.g., @dyt.eminolcekci)
using yt-dlp, filters recipe-specific content, parses nutritional details and ingredients
using Gemini LLM structured outputs, resolves ingredients against the deterministic
ingredient catalog, and persists them into the `verified_recipes` table.

Usage:
    # 1. Test / Dry-run using yt-dlp live fetch:
    python scripts/tiktok_recipe_harvester.py --dry-run --limit 5

    # 2. Ingest from a pre-downloaded JSON/JSONL dump file:
    python scripts/tiktok_recipe_harvester.py --file raw_tiktok.jsonl --apply

    # 3. Full live fetch and database commit:
    python scripts/tiktok_recipe_harvester.py --url "https://www.tiktok.com/@dyt.eminolcekci" --apply
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any, List, Optional
import uuid

# Set up project root in path for standalone script execution
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import BaseModel, Field

from src.config import settings
from src.database import _ensure_db, get_connection
from src.llm import invoke_with_model_fallback, parse_llm_response
from src.logger import get_logger
from src.quality.ingredient_catalog import IngredientCatalog
from src.verified_recipes import ham_ad_eksikleri

logger = get_logger(__name__)


# --- Pydantic Schema for Structured Recipe Extraction ---

class RecipeIngredient(BaseModel):
    ad: str = Field(description="Malzemenin sade adı (örn: yulaf ezmesi, süzme yoğurt, zeytinyağı, muz)")
    miktar: Optional[str] = Field(default=None, description="Miktar ve ölçü birimi (örn: 2 yemek kaşığı, 100g, 1 adet)")


class ParsedRecipeDraft(BaseModel):
    ad: str = Field(description="Yemeğin / tarifin anlaşılır ve net adı (örn: 'Yulaflı Muzlu Fit Pankek')")
    kategori: str = Field(
        default="ana yemek",
        description="Kategori: 'kahvaltı', 'ana yemek', 'ara öğün', 'tatlı', 'salata', 'çorba', 'içecek'",
    )
    malzemeler: List[RecipeIngredient] = Field(
        default_factory=list,
        description="Tarifte yer alan tüm malzemeler ve miktarları",
    )
    hazirlanis: str = Field(default="", description="Adım adım hazırlanış ve pişirme talimatı")
    porsiyon: str = Field(default="1 porsiyon", description="Porsiyon açıklaması (örn: '1 porsiyon', '2 kişilik')")
    kalori: Optional[float] = Field(default=None, description="Toplam veya porsiyon başına kalori (kcal)")
    protein_g: Optional[float] = Field(default=None, description="Protein miktarı (gram)")
    karbonhidrat_g: Optional[float] = Field(default=None, description="Karbonhidrat miktarı (gram)")
    yag_g: Optional[float] = Field(default=None, description="Yağ miktarı (gram)")
    lif_g: Optional[float] = Field(default=None, description="Lif miktarı (gram)")
    sodyum_mg: Optional[float] = Field(default=None, description="Sodyum miktarı (mg)")


# --- Recipe Filtering Heuristics ---

RECIPE_KEYWORDS = (
    "tarif",
    "malzeme",
    "kalori",
    "kcal",
    "hazırlanış",
    "yapılış",
    "porsiyon",
    "kaşık",
    "bardak",
    "gram",
    "gr",
    "yemek kaşığı",
    "tatlı kaşığı",
    "su bardağı",
    "fırın",
    "tava",
    "pişir",
    "karıştır",
    "pankek",
    "smoothie",
    "salata",
    "çorba",
    "fit",
    "diyet",
    "protein",
)


def is_likely_recipe(text: str) -> bool:
    """Check if the text contains keywords indicative of a food recipe."""
    if not text or len(text.strip()) < 30:
        return False
    lower_text = text.lower()
    matches = sum(1 for kw in RECIPE_KEYWORDS if kw in lower_text)
    return matches >= 2


# --- Video Fetching using yt-dlp ---

def fetch_videos_via_ytdlp(profile_url: str, max_videos: int = 150) -> list[dict[str, Any]]:
    """Fetch video metadata from a TikTok profile URL using yt-dlp."""
    if not shutil.which("yt-dlp"):
        raise RuntimeError(
            "yt-dlp komutu sistemde bulunamadı. Lütfen 'pip install yt-dlp' komutuyla yükleyin."
        )

    cmd = [
        "yt-dlp",
        "--dump-json",
        "--flat-playlist",
        "--playlist-end",
        str(max_videos),
        "--no-warnings",
        "--ignore-errors",
        profile_url,
    ]

    print(f"[*] yt-dlp ile videolar taranıyor: {profile_url} (Maks: {max_videos} video)...")
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    if result.returncode != 0 and not result.stdout.strip():
        logger.error("yt-dlp çalıştırma hatası: %s", result.stderr)
        raise RuntimeError(f"yt-dlp veri çekemedi. Hata: {result.stderr.strip()}")

    videos: list[dict[str, Any]] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
            videos.append(entry)
        except json.JSONDecodeError:
            continue

    print(f"[+] Toplam {len(videos)} video metadata girişi başarıyla çekildi.")
    return videos


def load_videos_from_file(file_path: str) -> list[dict[str, Any]]:
    """Load video metadata from a local JSON or JSONL file."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Belirtilen dosya bulunamadı: {file_path}")

    content = path.read_text(encoding="utf-8", errors="replace").strip()
    videos: list[dict[str, Any]] = []

    if content.startswith("[") and content.endswith("]"):
        try:
            items = json.loads(content)
            if isinstance(items, list):
                return items
        except json.JSONDecodeError:
            pass

    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
            videos.append(entry)
        except json.JSONDecodeError:
            continue

    print(f"[+] '{file_path}' dosyasından {len(videos)} video kaydı okundu.")
    return videos


# --- LLM Parsing Pipeline ---

EXTRACTION_SYSTEM_PROMPT = """Sen uzman bir klinik diyetisyen asistanısın.
Sana bir diyetisyenin sosyal medya videosunun açıklama metni ve başlığı verilecek.
Görevin bu metinden YEMEK TARİFİ bilgilerini yapılandırılmış JSON olarak çıkarmaktır.

Kurallar:
1. Yalnızca metinde açıkça bahsedilen veya tarif içeriğinden kesinlikle anlaşılan malzemeleri çıkar.
2. Malzeme adlarını 'ad' alanında sade/katalog ismiyle (örn: 'yulaf ezmesi', 'zeytinyağı', 'süt') yaz. Miktarı 'miktar' alanında belirt (örn: '2 yk', '1 su bardağı').
3. Kategori olarak şu değerlerden birini seç: 'kahvaltı', 'ana yemek', 'ara öğün', 'tatlı', 'salata', 'çorba', 'içecek'.
4. Kalori veya makro besinler (protein, karbonhidrat, yağ, lif, sodyum) metinde varsa sayısal (float/int) olarak ekle; yoksa null bırak.
5. Hazırlanış kısmını anlaşılır, sakin ve adım adım cümlelerle özetle.

Çıktıyı SADECE geçerli bir JSON nesnesi olarak döndür:
{
  "ad": "Yemek Adı",
  "kategori": "kahvaltı",
  "malzemeler": [{"ad": "yulaf ezmesi", "miktar": "3 yemek kaşığı"}],
  "hazirlanis": "Tüm malzemeleri karıştırıp tavada pişirin.",
  "porsiyon": "1 porsiyon",
  "kalori": 250.0,
  "protein_g": 12.0,
  "karbonhidrat_g": 35.0,
  "yag_g": 6.0,
  "lif_g": 5.0,
  "sodyum_mg": null
}
"""


def parse_recipe_with_llm(
    video_meta: dict[str, Any],
    max_retries: int = 3,
    backoff_seconds: float = 60.0,
) -> Optional[ParsedRecipeDraft]:
    """Parse recipe data from video description using Gemini LLM with 429 backoff retry."""
    title = str(video_meta.get("title") or "")
    description = str(video_meta.get("description") or video_meta.get("caption") or "")
    raw_text = f"Başlık: {title}\n\nAçıklama:\n{description}".strip()

    if not is_likely_recipe(raw_text):
        return None

    prompt = (
        f"{EXTRACTION_SYSTEM_PROMPT}\n\n"
        f"--- VİDEO METNİ ---\n{raw_text}\n-------------------"
    )

    for attempt in range(1, max_retries + 1):
        try:
            response = invoke_with_model_fallback(
                prompt,
                preferred_model=settings.GEMINI_FAST_MODEL,
                fallback_models=settings.model_fallback_list,
                temperature=0.1,
            )
            content = parse_llm_response(response).strip()

            # Clean markdown codeblocks if present
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)

            data = json.loads(content)
            return ParsedRecipeDraft.model_validate(data)
        except Exception as exc:
            exc_str = str(exc).lower()
            if "429" in exc_str or "resource_exhausted" in exc_str or "quota" in exc_str:
                if attempt < max_retries:
                    print(
                        f"  [!] 429 Hız Sınırı (15 RPM) tetiklendi. {backoff_seconds:.0f}s "
                        f"bekleniyor ve tekrar denenecek... (Deneme {attempt}/{max_retries})"
                    )
                    time.sleep(backoff_seconds)
                    continue
            logger.warning("LLM tarif ayrıştırma hatası (%s): %s", title[:40], exc)
            return None

    return None


# --- Catalog Validation & DB Persistence ---

def get_existing_recipe_ids() -> set[str]:
    """Retrieve existing recipe_ids from verified_recipes table."""
    _ensure_db()
    try:
        with get_connection() as conn:
            rows = conn.execute("SELECT recipe_id FROM verified_recipes").fetchall()
            return {str(row[0]) for row in rows if row and row[0]}
    except Exception as exc:
        logger.warning("Mevcut tarif ID'leri okunamadı: %s", exc)
        return set()


class HamAdEksikHatasi(ValueError):
    """Malzeme `ham_ad`'sız: kayıt REDDEDİLİR (fail-closed); sessizce katalog adına düşülmez (Görev 24a)."""


def validate_and_save_recipe(
    draft: ParsedRecipeDraft,
    raw_meta: dict[str, Any],
    expert_name: str = "Dyt. Emin Ölçekçi",
    apply: bool = False,
) -> dict[str, Any]:
    """Validate ingredients with IngredientCatalog and save to verified_recipes."""
    _ensure_db()
    catalog = IngredientCatalog()

    # Standardize ingredients list
    ingredient_dicts = []
    unresolved = []

    for ing in draft.malzemeler:
        ad_str = str(ing.ad).strip()
        miktar_str = str(ing.miktar or "").strip()
        match = catalog.resolve(ad_str)
        if match:
            canonical = match.canonical_name
        else:
            canonical = ad_str
            unresolved.append(ad_str)

        ingredient_dicts.append({
            "ad": canonical,
            "ham_ad": ad_str,
            "miktar": miktar_str,
        })

    eksik_ham_ad = ham_ad_eksikleri(ingredient_dicts)
    if not draft.malzemeler or eksik_ham_ad:
        raise HamAdEksikHatasi(f"{draft.ad!r}: malzemede ham_ad eksik/boş ya da malzeme yok -> kayıt reddedildi: {eksik_ham_ad}")

    katalog_cozuldu = 1 if not unresolved else 0
    recipe_id = f"tiktok_{raw_meta.get('id') or uuid.uuid4().hex[:12]}"
    source_url = raw_meta.get("webpage_url") or raw_meta.get("url") or "https://www.tiktok.com/@dyt.eminolcekci"
    now_iso = datetime.now(timezone.utc).isoformat()

    record = {
        "recipe_id": recipe_id,
        "ad": draft.ad,
        "kategori": draft.kategori,
        "malzemeler_json": json.dumps(ingredient_dicts, ensure_ascii=False),
        "hazirlanis": draft.hazirlanis,
        "porsiyon": draft.porsiyon,
        "kalori": draft.kalori,
        "protein_g": draft.protein_g,
        "karbonhidrat_g": draft.karbonhidrat_g,
        "yag_g": draft.yag_g,
        "lif_g": draft.lif_g,
        "sodyum_mg": draft.sodyum_mg,
        "besin_kaynagi": f"TikTok (@dyt.eminolcekci) - {source_url}",
        "katalog_cozuldu": katalog_cozuldu,
        "cozulmeyen_json": json.dumps(unresolved, ensure_ascii=False),
        "onaylayan_uzman": expert_name,
        "aktif": 1,
        "created_at": now_iso,
    }

    if apply:
        # Yazmadan hemen önce son kapı: saklanacak JSON'da her malzemenin ham_ad'ı olmalı.
        if ham_ad_eksikleri(json.loads(record["malzemeler_json"])):
            raise HamAdEksikHatasi(f"{record['recipe_id']}: yazılacak malzeme listesinde ham_ad eksik")
        sql = """
            INSERT OR REPLACE INTO verified_recipes (
                recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon,
                kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg,
                besin_kaynagi, katalog_cozuldu, cozulmeyen_json, onaylayan_uzman,
                aktif, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            record["recipe_id"],
            record["ad"],
            record["kategori"],
            record["malzemeler_json"],
            record["hazirlanis"],
            record["porsiyon"],
            record["kalori"],
            record["protein_g"],
            record["karbonhidrat_g"],
            record["yag_g"],
            record["lif_g"],
            record["sodyum_mg"],
            record["besin_kaynagi"],
            record["katalog_cozuldu"],
            record["cozulmeyen_json"],
            record["onaylayan_uzman"],
            record["aktif"],
            record["created_at"],
        )
        with get_connection() as conn:
            conn.execute(sql, params)
            conn.commit()

    return record


# --- Main Pipeline Orchestrator ---

def run_harvester(
    target_url: str,
    file_path: Optional[str] = None,
    limit: Optional[int] = None,
    expert_name: str = "Dyt. Emin Ölçekçi",
    apply: bool = False,
    save_raw: Optional[str] = None,
    delay: float = 4.0,
) -> int:
    """Run the complete TikTok recipe harvesting pipeline."""
    print("=" * 70)
    print("CureMenu - TikTok Diyetisyen Tarif Hasat Betiği (Harvester)")
    print(f"Mod: {'CANLI KAYIT (--apply)' if apply else 'TEST / DRY-RUN (Veritabanına yazılmaz)'}")
    print(f"Hedef: {file_path if file_path else target_url}")
    print(f"Hız Sınırı Koruması (Delay): {delay:.1f} saniye")
    print("=" * 70)

    # 1. Fetch metadata
    if file_path:
        raw_videos = load_videos_from_file(file_path)
    else:
        raw_videos = fetch_videos_via_ytdlp(target_url, max_videos=limit or 150)

    if save_raw and not file_path:
        raw_path = Path(save_raw)
        raw_path.write_text(
            "\n".join(json.dumps(v, ensure_ascii=False) for v in raw_videos),
            encoding="utf-8",
        )
        print(f"[+] Ham video metadataları '{save_raw}' dosyasına kaydedildi.")

    # 2. Filter & Parse
    recipe_candidates = []
    for vid in raw_videos:
        text = str(vid.get("description") or vid.get("caption") or vid.get("title") or "")
        if is_likely_recipe(text):
            recipe_candidates.append(vid)

    print(f"[*] Toplam {len(raw_videos)} videodan {len(recipe_candidates)} tanesi tarif adayı olarak filtrelendi.")

    if limit:
        recipe_candidates = recipe_candidates[:limit]
        print(f"[*] Limit uygulandı: İlk {len(recipe_candidates)} tarif işlenecek.")

    existing_ids = get_existing_recipe_ids() if apply else set()
    if existing_ids:
        print(f"[*] Veritabanında önceden kayıtlı {len(existing_ids)} tarif bulundu (Kaldığı yerden devam edilecek).")

    parsed_count = 0
    saved_count = 0
    skipped_count = 0

    for idx, vid in enumerate(recipe_candidates, 1):
        vid_title = str(vid.get("title") or vid.get("description") or "")[:40].replace("\n", " ")
        raw_id = vid.get("id")
        candidate_recipe_id = f"tiktok_{raw_id}" if raw_id else None

        if apply and candidate_recipe_id and candidate_recipe_id in existing_ids:
            print(f"\n[{idx}/{len(recipe_candidates)}] [ZATEN KAYITLI - ATLANDI] {vid_title}")
            skipped_count += 1
            saved_count += 1
            continue

        print(f"\n[{idx}/{len(recipe_candidates)}] İşleniyor: {vid_title}...")

        draft = parse_recipe_with_llm(vid)
        if not draft:
            print("  [-] LLM tarif bilgisi çıkaramadı veya tarif formatında değil.")
            continue

        parsed_count += 1
        try:
            record = validate_and_save_recipe(draft, vid, expert_name=expert_name, apply=apply)
        except HamAdEksikHatasi as hata:
            print(f"  [-] REDDEDİLDİ (ham_ad zorunlu): {hata}")
            continue

        print(f"  [+] Yemek Adı: {record['ad']} ({record['kategori']})")
        print(f"  [+] Porsiyon: {record['porsiyon']} | Kalori: {record['kalori'] or 'Bilinmiyor'} kcal")
        print(f"  [+] Malzeme Sayısı: {len(draft.malzemeler)} (Katalog Çözümü: {'Tam' if record['katalog_cozuldu'] else 'Kısmi'})")
        if apply:
            saved_count += 1
            print("  [✓] Veritabanına 'verified_recipes' tablosuna kaydedildi.")

        # Rate limiting throttle to stay safely under 15 RPM
        if delay > 0 and idx < len(recipe_candidates):
            time.sleep(delay)

    print("\n" + "=" * 70)
    print("ÖZET RAPOR:")
    print(f"- Taranan Video Sayısı: {len(raw_videos)}")
    print(f"- Tarif Adayı Sayısı: {len(recipe_candidates)}")
    print(f"- Önceden Kayıtlı (Atlanan): {skipped_count}")
    print(f"- Yeni Ayrıştırılan Tarif Sayısı: {parsed_count}")
    print(f"- Veritabanındaki Toplam: {saved_count}")
    if not apply and parsed_count > 0:
        print("\n[!] Not: Bu işlem DRY-RUN modunda çalıştırıldı. Veritabanına kaydetmek için '--apply' parametresini ekleyin.")
    print("=" * 70)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="TikTok Dietitian Recipe Harvester for CureMenu")
    parser.add_argument(
        "--url",
        type=str,
        default="https://www.tiktok.com/@dyt.eminolcekci",
        help="TikTok profil URL'si (varsayılan: @dyt.eminolcekci)",
    )
    parser.add_argument(
        "--file",
        type=str,
        default=None,
        help="Önceden indirilmiş yerel JSON/JSONL dosyasından oku",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="İşlenecek maksimum tarif sayısı",
    )
    parser.add_argument(
        "--expert",
        type=str,
        default="Dyt. Emin Ölçekçi",
        help="Onaylayan uzman adı",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Ayrıştırılan tarifleri SQLite veritabanına kaydet",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Veritabanına yazmadan sadece ayrıştır ve ekrana bas",
    )
    parser.add_argument(
        "--save-raw",
        type=str,
        default=None,
        help="Çekilen ham JSONL çıktısını bir dosyaya kaydet",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=4.0,
        help="Her istek arası bekleme süresi (saniye, varsayılan: 4.0 - 15 RPM sınırı için)",
    )
    args = parser.parse_args()

    return run_harvester(
        target_url=args.url,
        file_path=args.file,
        limit=args.limit,
        expert_name=args.expert,
        apply=args.apply and not args.dry_run,
        save_raw=args.save_raw,
        delay=args.delay,
    )


if __name__ == "__main__":
    raise SystemExit(main())
