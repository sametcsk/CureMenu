"""Çözülemeyen malzemeler için USDA aday eşleme tablosu üreticisi (SALT OKUNUR).

`measure_recipe_integrity.analyze()` çıktısındaki çözülemeyen malzeme adlarını
alır, her biri için `core_foods` tablosunda LIKE sorgusu çalıştırır ve adayları
Kurucu'nun kararlarıyla birlikte CSV'ye yazar.

Tablo satırları **elle yazılmaz**: `food_id`, `name_en`, `kalori_100g` ve
"hedef kaydın kendi cup porsiyonu var mı" bilgisi veritabanından/USDA arşivinden
okunur. Script yalnızca TR->EN arama ipucunu ve Kurucu'nun karar metnini taşır.

Bu script veritabanına ASLA yazmaz: bağlantı `mode=ro` URI ile açılır.

Kullanım:
    python scripts/oneoff/map_candidates.py
    python scripts/oneoff/map_candidates.py --db-path .tmp/backups/x.db
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from scripts.oneoff.measure_recipe_integrity import analyze  # noqa: E402

USDA_ZIP_ADRESLERI = (".tmp/usda/sr_legacy.zip", ".tmp/usda_portion/sr_legacy.zip")
MEVCUT_HARITA = "data/ingredient_nutrition_map.json"

# "X veya Y" kuralı: iki seçeneğin kcal/100g farkı bu oranın içindeyse ilk seçenek.
VEYA_TOLERANSI = 0.15

# Karar kodları
ONAY = "ONAY"
RED = "RED->no_usda_equivalent"
DEGISTI = "DEGISTI (ilk öneri reddedildi)"
BEKLIYOR = "KARAR BEKLIYOR"
VEYA = "VEYA-KURALI"

# ham_ad -> (karar_kodu, alias_anahtari|None, arama_ipucu(EN LIKE), gerekce)
# alias_anahtari: harita kataloğunda zaten var olan anahtar (yeni kayıt değil).
KARARLAR: dict[str, tuple[str, str | None, str | None, str]] = {
    # --- Su grubu (ONAY: 14429) ---
    "su": (ONAY, None, "beverages, water, tap, municipal", "Gerçek USDA musluk suyu kaydı, 0 kcal"),
    "soğuk su": (ONAY, "su", "beverages, water, tap, municipal", "Sıcaklık makroyu değiştirmez"),
    "kaynar su": (ONAY, "su", "beverages, water, tap, municipal", "Sıcaklık makroyu değiştirmez"),
    "sıcak su": (ONAY, "su", "beverages, water, tap, municipal", "Sıcaklık makroyu değiştirmez"),
    "ılık su": (ONAY, "su", "beverages, water, tap, municipal", "Sıcaklık makroyu değiştirmez"),
    "buz": (ONAY, "su", "beverages, water, tap, municipal", "Donmuş su, 0 kcal"),

    # --- Hindistan cevizi grubu (DEGISTI: 12104 -> 12108 desiccated) ---
    "hindistan cevizi tozu": (
        DEGISTI, None, "coconut meat, dried (desiccated), not sweetened",
        "Tatlılardaki toz/rende KURUTULMUŞ üründür; 12104 çiğ ettir (354 vs 660 kcal)",
    ),
    "Hindistan cevizi tozu": (
        DEGISTI, "hindistan cevizi tozu", "coconut meat, dried (desiccated), not sweetened",
        "Aynı malzemenin büyük harfli yazımı",
    ),
    "şekersiz hindistan cevizi sütü": (
        RED, None, None,
        "Kutu içecek (~20 kcal) ile konserve krema (~230 kcal) arasında belirsizlik",
    ),

    # --- Reddedilenler (no_usda_equivalent) ---
    "dut şekeri": (RED, None, None, "Kurutulmuş toz ürün; taze dut kaydı YANLIŞ olur"),
    "örgü peynir": (RED, None, None, "USDA'da tel/örgü peynir eşdeğeri yok"),
    "şekersiz çikolata": (RED, None, None, "Tatlandırıcılı ürün, karbonhidrat profili farklı"),
    "şekersiz bitter çikolata": (RED, None, None, "Tatlandırıcılı ürün, karbonhidrat profili farklı"),
    "şeker ilavesiz bitter çikolata": (RED, None, None, "Tatlandırıcılı ürün, karbonhidrat profili farklı"),
    "şekersiz beyaz çikolata": (RED, None, None, "USDA'da şekersiz beyaz çikolata yok"),
    "elma suyu konsantresi": (
        RED, None, None,
        "ŞİMDİLİK no_usda. NOT: TR piyasa ürün etiketiyle kcal/100g doğrulanırsa "
        "09410 ile ±%15 içindeyse eşlenir",
    ),
    "maden suyu": (RED, None, None, "Sodyum markaya göre çok değişken"),
    "light ketçap": (RED, None, None, "Şeker azaltılmış TR ürünü; USDA catsup profili uymaz"),
    "dana füme et": (RED, None, None, "TR füme ürünü; USDA cured/dried profili uymaz"),
    "tavuk": (RED, None, None, "Belirsiz parça (göğüs/but/kanat) — fail-closed"),
    "pirinç yufkası": (RED, None, None, "USDA SR Legacy'de pirinç yufkası yok"),
    "sumak": (RED, None, None, "USDA'da sumak baharatı yok — Sınıf C adayı"),
    "cajun baharatı": (RED, None, None, "Özel baharat karışımı — Sınıf C adayı"),
    "kajun baharatı": (RED, None, None, "Özel baharat karışımı — Sınıf C adayı"),
    "matcha": (RED, None, None, "Konsantre yeşil çay tozu — Sınıf C adayı"),
    "eti burçak bisküvi": (RED, None, None, "Ticari marka ürün"),
    "karnıyarık otu tozu": (RED, None, None, "Psyllium husk; USDA'da yok"),
    "şeker ilavesiz proteinli çikolata": (RED, None, None, "Takviyeli ticari ürün"),
    "turşu suyu": (RED, None, None, "Fermantasyon sıvısı, tuz/asit profili belirsiz"),

    # --- Değişenler ---
    "tavuk bonfile": (
        DEGISTI, "çiğ tavuk göğsü", "chicken, broiler or fryers, breast, skinless, boneless, meat only, raw",
        "Tarif gramajı ÇİĞ ağırlıktır; cooked kayıt yanlış olur",
    ),
    "karabuğday patlağı": (
        DEGISTI, None, "buckwheat groats, roasted, dry",
        "20009 kcal kabul; cup yoğunluğu MİRAS ALINMAZ (patlak hacim yoğunluğu farklı)",
    ),
    "badem unu": (
        DEGISTI, None, "nuts, almonds, blanched",
        "Beyazlatılmış badem kaydı; bütün bademden yoğunluk mirası alınmaz",
    ),
    "domates sosu": (
        DEGISTI, None, "tomato sauce, canned",
        "TUZLU istendi; core_foods'ta yalnızca 43217 (no salt added) var -> Kurucu kararı gerekli",
    ),
    "portakal suyu": (
        DEGISTI, None, "orange juice, raw",
        "Taze sıkım (raw) kaydı",
    ),
    "közlenmiş kırmızı biber": (
        DEGISTI, None, "peppers, sweet, red, cooked, boiled, drained, without salt",
        "TUZSUZ haşlanmış kayıt",
    ),
    "sade kefir": (
        ONAY, "kefir", "kefir, lowfat, plain",
        "Mevcut 'kefir' kaydına alias",
    ),

    # --- Onaylananlar ---
    "ceviz içi": (ONAY, "ceviz", "nuts, walnuts, english", "'içi' eki gıdayı değiştirmez"),
    "cheddar peyniri": (ONAY, "cheddar", "cheese, cheddar", "Aynı gıda"),
    "kurutulmuş kayısı": (ONAY, "kuru kayısı", "apricots, dried, sulfured, uncooked", "Kuru kayısı ile tam eşdeğer (09032)"),
    "günkurusu": (ONAY, "kuru kayısı", "apricots, dried, sulfured, uncooked", "Gün kurusu = kuru kayısı (09032)"),
    "kabak çekirdeği": (ONAY, "kabak çekirdeği içi", "seeds, pumpkin and squash seed kernels, dried", "Kabuksuz iç ile aynı"),
    "kırmızı elma": (ONAY, "elma", "apples, raw, with skin", "Çeşit farkı makroyu değiştirmez"),
    "yeşil elma": (ONAY, "elma", "apples, raw, with skin", "Çeşit farkı makroyu değiştirmez"),
    "glutensiz yulaf unu": (ONAY, "yulaf unu", "oat flour, partially debranned", "Glutensiz etiketi makroyu değiştirmez"),
    "pirinç patlağı": (ONAY, None, "cereals ready-to-eat, rice, puffed", "Patlatılmış sade pirinç gevreği"),
    "mozzarella peyniri": (ONAY, "mozzarella", "cheese, mozzarella, whole milk", "Aynı gıda"),
    "yağsız taze ricotta peyniri": (ONAY, None, "cheese, ricotta, part skim milk", "Az yağlı ricotta"),
    "light cheddar peyniri": (ONAY, None, "cheese, cheddar, reduced fat", "Yağı azaltılmış cheddar"),
    "light mayonez": (ONAY, None, "salad dressing, mayonnaise, light", "Düşük yağlı mayonez"),
    "haşlanmış tavuk göğsü": (ONAY, None, "chicken, broilers or fryers, breast, meat only, cooked, stewed", "'haşlanmış' açıkça yazıyor -> pişmiş kayıt"),
    "haşlanmış karabuğday": (ONAY, None, "buckwheat groats, roasted, cooked", "'haşlanmış' açıkça yazıyor -> pişmiş kayıt"),
    "beyaz kinoa": (ONAY, "kinoa", "quinoa, uncooked", "Renk farkı makroyu değiştirmez"),
    "çiğ fındık": (ONAY, "fındık", "nuts, hazelnuts or filberts", "Aynı gıda, aynı durum"),
    "olgun muz": (ONAY, "muz", "bananas, raw", "Olgunluk USDA'da ayrı kayıt değil"),
    "probiyotik yoğurt": (ONAY, "yoğurt", "yogurt, plain, whole milk", "Sade yoğurt"),
    "pesto sos": (ONAY, None, "sauce, pesto", "Hazır pesto sosu kaydı"),
    "turna yemişi": (ONAY, "kuru kızılcık", "cranberries, dried, sweetened", "Kurutulmuş cranberry"),
    "limon kabuğu rendesi": (ONAY, "limon kabuğu", "lemon peel, raw", "Çiğ limon kabuğu"),
    "portakal kabuğu rendesi": (ONAY, None, "orange peel, raw", "Çiğ portakal kabuğu"),
    "tam buğday mini tortilla": (ONAY, "tam buğday lavaş", "tortillas, ready-to-bake or -fry, whole wheat", "Aynı ürün, boy farkı"),
    "wasa": (ONAY, None, "crackers, crispbread, rye", "Çavdarlı kıtır ekmek"),
    "domates püresi": (ONAY, None, "tomato products, canned, puree, without salt added", "Tuzsuz konserve domates püresi"),
    "yağsız lor peyniri": (ONAY, "lor peyniri", "cheese, cottage, nonfat, uncreamed, dry", "Yağsız lor"),
    "yarım yağlı lor peyniri": (ONAY, None, "cheese, cottage, lowfat, 2% milkfat", "Az yağlı lor"),
    "az yağlı lor peyniri": (ONAY, None, "cheese, cottage, lowfat, 2% milkfat", "Az yağlı lor"),
    "yarım yağlı yoğurt": (ONAY, None, "yogurt, plain, low fat", "Az yağlı sade yoğurt"),
    "protein quark": (ONAY, "yüksek proteinli quark", "cheese, cottage, lowfat, 1% milkfat", "Yüksek proteinli quark"),

    # --- "X veya Y" kuralına giren satırlar ---
    "Hindistan cevizi yağı veya zeytinyağı": (
        VEYA, None, "oil, coconut",
        "İki seçenek ±%15 içindeyse ilk seçenek (hindistan cevizi yağı)",
    ),
    "süzme yoğurt veya quark": (
        VEYA, None, "yogurt, greek, plain, whole milk",
        "İki seçenek ±%15 DIŞINDA ise unresolvable",
    ),
    "gün kurusu veya kuru incir": (
        VEYA, None, "apricots, dried, sulfured, uncooked",
        "İki seçenek ±%15 içindeyse ilk seçenek (gün kurusu = 09032)",
    ),

    # --- Kurucu kararı bekleyenler ---
    "şekersiz fıstık ezmesi": (BEKLIYOR, "fıstık ezmesi", "peanut butter, smooth style, without salt", "Şekersiz/tuzsuz fıstık ezmesi"),
    "şekersiz vanilya": (BEKLIYOR, "vanilya", "vanilla extract", "Şekersiz vanilya özütü"),
    "çiğ badem": (BEKLIYOR, "badem", "nuts, almonds", "Çiğ badem"),
    "cherry domates": (BEKLIYOR, "çeri domates", "tomatoes, red, ripe, raw, year round average", "Çeri domates yazım varyantı"),
    "labne peyniri": (BEKLIYOR, "labne", "cheese, cream", "Labne / krem peynir"),
    "dana jambon": (BEKLIYOR, None, "beef, cured", "Kürlenmiş dana dilim"),
    "yumurta beyazı": (BEKLIYOR, "yumurta akı", "egg, white, raw, fresh", "Yumurta akı ile tam eşdeğer"),
}

# "X veya Y" satırları için ikinci seçeneğin arama ipucu.
VEYA_IKINCI_SECENEK: dict[str, str] = {
    "Hindistan cevizi yağı veya zeytinyağı": "oil, olive, salad or cooking",
    "süzme yoğurt veya quark": "cheese, cottage, lowfat, 2% milkfat",
    "gün kurusu veya kuru incir": "figs, dried, uncooked",
}


def _open_readonly(db_path: str) -> sqlite3.Connection:
    """Veritabanını salt okunur URI ile açar; yazma denemesi hata verir."""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Veritabanı bulunamadı: {db_path}")
    conn = sqlite3.connect(f"file:{db_path.replace(os.sep, '/')}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _mevcut_harita_food_idleri() -> dict[str, str]:
    """Mevcut haritadaki anahtar -> food_id eşlemesini okur.

    Alias satırlarında hedef kayıt LIKE sorgusuyla tahmin EDİLMEZ: alias'ın
    bağlanacağı anahtar haritada zaten varsa, onun food_id'si tek doğru
    cevaptır (aksi halde alias ile kaynağı farklı kayda düşebilir).
    """
    yol = Path(MEVCUT_HARITA)
    if not yol.exists():
        return {}
    import json

    with open(yol, encoding="utf-8") as f:
        harita = json.load(f)
    return {
        anahtar: kayit.get("food_id")
        for anahtar, kayit in harita.items()
        if isinstance(kayit, dict) and kayit.get("food_id")
    }


def _adaylari_bul(conn: sqlite3.Connection, ipucu: str | None) -> list[sqlite3.Row]:
    """Arama ipucuna en yakın 3 `core_foods` kaydını döndürür (önce tam önek)."""
    if not ipucu:
        return []
    sorgu = (
        "SELECT food_id, name_en, kalori_100g, protein_100g, yag_100g, sodyum_100g "
        "FROM core_foods WHERE aktif = 1 AND lower(name_en) LIKE ? "
        "ORDER BY length(name_en), food_id LIMIT 3"
    )
    onek = conn.execute(sorgu, (f"{ipucu.lower()}%",)).fetchall()
    if onek:
        return onek
    return conn.execute(sorgu, (f"%{ipucu.lower()}%",)).fetchall()


def _cup_porsiyonlari_oku() -> dict[str, list[str]]:
    """USDA arşivinden food_id -> cup içeren porsiyon modifier listesi çıkarır.

    Yoğunluk mirası kuralı bunu gerektirir: hedef kaydın KENDİ cup porsiyonu
    yoksa, hacimle ölçülen malzeme unresolvable kalmalıdır.
    """
    zip_yolu = next((Path(p) for p in USDA_ZIP_ADRESLERI if Path(p).exists()), None)
    if zip_yolu is None:
        return {}

    with zipfile.ZipFile(zip_yolu) as z:
        taban = next(
            n[: -len("sr_legacy_food.csv")]
            for n in z.namelist()
            if n.endswith("/sr_legacy_food.csv")
        )
        fdc_to_ndb: dict[str, str] = {}
        with z.open(taban + "sr_legacy_food.csv") as f:
            for satir in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                fdc_to_ndb[satir["fdc_id"].strip()] = satir["NDB_number"].strip().zfill(5)

        cupler: dict[str, list[str]] = {}
        with z.open(taban + "food_portion.csv") as f:
            for satir in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                ndb = fdc_to_ndb.get(satir["fdc_id"].strip())
                modifier = (satir.get("modifier") or "").strip()
                if ndb and "cup" in modifier.lower():
                    cupler.setdefault(ndb, []).append(
                        f"{modifier} = {satir.get('gram_weight')} g"
                    )
    return cupler


def _veya_karari(
    conn: sqlite3.Connection, ham_ad: str, ilk: list[sqlite3.Row]
) -> tuple[str, str]:
    """'X veya Y' satırı için ±%15 kuralını fiilen hesaplar."""
    ikinci = _adaylari_bul(conn, VEYA_IKINCI_SECENEK.get(ham_ad))
    if not ilk or not ikinci:
        return "unresolvable", "İki seçenekten biri core_foods'ta bulunamadı"

    a, b = float(ilk[0]["kalori_100g"]), float(ikinci[0]["kalori_100g"])
    taban = max(a, b)
    fark = abs(a - b) / taban if taban else 1.0
    ozet = (
        f"{ilk[0]['food_id']}={a} kcal vs {ikinci[0]['food_id']}={b} kcal, "
        f"fark %{fark * 100:.1f}"
    )
    if fark <= VEYA_TOLERANSI:
        return "ilk seçenek", f"{ozet} -> ±%15 İÇİNDE, ilk seçenek kullanılır"
    return "unresolvable", f"{ozet} -> ±%15 DIŞINDA, unresolvable"


def satirlari_uret(db_path: str) -> list[dict[str, Any]]:
    """Ölçüm script'inin çözülemeyen listesini adaylarla zenginleştirir."""
    olcum = analyze(db_path)
    cupler = _cup_porsiyonlari_oku()
    mevcut = _mevcut_harita_food_idleri()
    conn = _open_readonly(db_path)

    satirlar: list[dict[str, Any]] = []
    for ham_ad, frekans in olcum["unmatched_sayaci"].most_common():
        karar, alias, ipucu, gerekce = KARARLAR.get(
            ham_ad, (BEKLIYOR, None, None, "Kararlar tablosunda yok")
        )
        # Alias ise hedef LIKE ile tahmin edilmez; kaynak anahtarın food_id'si alınır.
        alias_food_id = mevcut.get(alias) if alias else None
        if alias_food_id:
            adaylar = conn.execute(
                "SELECT food_id, name_en, kalori_100g, protein_100g, yag_100g, "
                "sodyum_100g FROM core_foods WHERE food_id = ?",
                (alias_food_id,),
            ).fetchall()
        else:
            adaylar = _adaylari_bul(conn, ipucu)

        veya_sonuc = ""
        if karar == VEYA:
            sonuc, aciklama = _veya_karari(conn, ham_ad, adaylar)
            veya_sonuc = f"{sonuc} | {aciklama}"

        hedef = adaylar[0] if adaylar else None
        satirlar.append(
            {
                "ham_ad": ham_ad,
                "frekans": frekans,
                "karar": karar,
                "hedef_food_id": hedef["food_id"] if hedef else "",
                "hedef_name_en": hedef["name_en"] if hedef else "",
                "hedef_kcal_100g": hedef["kalori_100g"] if hedef else "",
                "hedef_yag_100g": hedef["yag_100g"] if hedef else "",
                "hedef_sodyum_100g": hedef["sodyum_100g"] if hedef else "",
                "alias_mi": f"alias -> {alias}" if alias else ("yeni kayıt" if hedef else ""),
                "cup_porsiyonu": "; ".join(cupler.get(hedef["food_id"], [])) if hedef else "",
                "cup_var_mi": (
                    "EVET" if hedef and cupler.get(hedef["food_id"]) else "HAYIR"
                ) if hedef else "",
                "veya_kurali": veya_sonuc,
                "gerekce": gerekce,
                "diger_adaylar": " || ".join(
                    f"{r['food_id']} {r['name_en']} ({r['kalori_100g']} kcal)"
                    for r in adaylar[1:]
                ),
            }
        )

    conn.close()
    return satirlar


def _yaz_csv(satirlar: list[dict[str, Any]]) -> str:
    """Aday tablosunu .tmp/reports altına CSV olarak yazar."""
    rapor_dizini = os.path.join(".tmp", "reports")
    os.makedirs(rapor_dizini, exist_ok=True)
    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    yol = os.path.join(rapor_dizini, f"map_candidates_{zaman}.csv")
    alanlar = list(satirlar[0].keys()) if satirlar else []
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=alanlar)
        writer.writeheader()
        writer.writerows(satirlar)
    return yol


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Çözülemeyen malzemeler için USDA aday tablosu (salt okunur)."
    )
    parser.add_argument("--db-path", default="healmenu.db", help="Veritabanı yolu")
    args = parser.parse_args()

    satirlar = satirlari_uret(args.db_path)
    sayac: dict[str, int] = {}
    for s in satirlar:
        sayac[s["karar"]] = sayac.get(s["karar"], 0) + 1

    print(f"Toplam ayrık çözülemeyen ad: {len(satirlar)}")
    for karar, adet in sorted(sayac.items()):
        print(f"  {karar:<32} : {adet}")
    print()
    print(f"{'ham_ad':<38} | {'frek':>4} | {'karar':<30} | {'food_id':<8} | "
          f"{'kcal':>7} | cup")
    print("-" * 120)
    for s in satirlar:
        print(
            f"{s['ham_ad'][:38]:<38} | {s['frekans']:>4} | {s['karar'][:30]:<30} | "
            f"{str(s['hedef_food_id']):<8} | {str(s['hedef_kcal_100g']):>7} | "
            f"{s['cup_var_mi']}"
        )
        if s["veya_kurali"]:
            print(f"{'':>38}   -> VEYA: {s['veya_kurali']}")

    print()
    print(f"[CSV] {_yaz_csv(satirlar)}")


if __name__ == "__main__":
    main()
