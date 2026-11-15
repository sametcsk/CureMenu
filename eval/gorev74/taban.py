"""Görev 74 Adım A: bilgi tabanı kapsamı + kullanılabilirlik taban çizgisi (LLM YOK, ağ YOK, DB salt-okunur).

Çıktı: argv[1] (ayrıntılı metin) ve argv[2] (özet JSON). Ekrana yalnız özet satırları.
Profiller sentetiktir; sağlık metni loga/telemetriye yazılmaz (yalnız dosyaya, .tmp altında).
Besin seçimi veriden türetilir (kelime listesi yazılmaz): standart yemekler (dosya sırası) + 146 hazır tarifin en sık
malzemeleri (eşitlikte alfabetik) → 40 ad. İkinci küme: kurucunun 15 Kas menü taramasındaki kart adları (DB'den okunur).
"""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))

from src.medical_knowledge.bioportal_client import BioPortalClient  # noqa: E402
from src.medical_knowledge.medication_rules import (  # noqa: E402
    eczaci_onayi_bekliyor_mu, kural_taslak_mi, rules_for_medication, taslak_ilac_mi)
from src.medical_knowledge.normalizer import MedicationNormalizer, canonical_medication_name  # noqa: E402
from src.quality import besin_karari as bk  # noqa: E402
from src.quality.food_constraints import resolve_food_constraints  # noqa: E402
from src.quality.ingredient_catalog import normalize_catalog_text  # noqa: E402
from src.rules.registry import load_ingredient_catalog, load_medications_unified  # noqa: E402
from src.standart_yemek import yemekler  # noqa: E402

# Sentetik profiller: P1-P3 kurucunun 15 Kas elle test profilleri (girdiği biçimde); P4-P5 Hüsna formundaki (Görev 41)
# ilaçlardan. Yaygınlık verisi bu betikte doğrulanmadı (rapor bunu ayrıca söyler).
PROFILLER = {
    "P1_ayse": {"hastaliklar": ["Tip 2 diyabet", "Hipertansiyon", "Yüksek kolesterol"], "alerjiler": ["Fındık alerjisi"],
                "ilaclar": ["Metformin", "Amlodipin"]},
    "P2_mehmet": {"hastaliklar": ["Hipertansiyon", "Yüksek kolesterol"], "ilaclar": ["Amlodipin", "Atorvastatin"]},
    "P3_ece": {"alerjiler": ["Laktoz intoleransı"]},
    "P4_tiroid_colyak": {"hastaliklar": ["Hipotiroidi", "Çölyak"], "ilaclar": ["Levotiroksin"]},
    "P5_bobrek_gut": {"hastaliklar": ["Kronik böbrek hastalığı", "Gut"], "ilaclar": ["Ramipril", "Warfarin"]},
}
# Kimlik → sınıf. "soru": kullanıcıya yol gösteren netleştirme (çıkmaz sayılmaz); geri kalan Emin değilim = çıkmaz.
SORU_KIMLIKLERI = {bk.TUR_BELIRSIZ_KURAL_KIMLIGI}
NORMALIZER = MedicationNormalizer(BioPortalClient(api_key=""))  # ağsız


def db():
    return sqlite3.connect(f"file:{KOK / 'healmenu.db'}?mode=ro", uri=True)


def tarifler():
    with db() as c:
        return [(ad, json.loads(m or "[]"), kc) for ad, m, kc in
                c.execute("SELECT ad, malzemeler_json, katalog_cozuldu FROM verified_recipes WHERE aktif=1")]


def menu_kalemleri():
    with db() as c:
        row = c.execute("SELECT cevap FROM interaction_logs WHERE sayfa='Menü Analizi' AND tarih >= '2026-11-15T19' "
                        "ORDER BY id DESC LIMIT 1").fetchone()
    adlar = []
    bolum = 0
    for satir in (row[0] if row else "").splitlines():
        if satir.startswith("###"):
            bolum += 1
            continue
        if bolum == 1 and satir.startswith("- ") and ": " in satir:
            ad, karar = satir[2:].split(": ", 1)
            if karar.split(" — ")[0] in (bk.KACIN, bk.EMIN_DEGIL, bk.DIKKAT):
                adlar.append((ad.strip(), karar.split(" — ")[0]))
    return adlar


def kirk_besin(tarif_listesi):
    adlar = [y["ad"] for y in yemekler()]
    sayac = Counter(normalize_catalog_text(m.get("ham_ad") or m.get("ad") or "") for _, ml, _ in tarif_listesi for m in ml)
    gorunen = {}
    for _, ml, _ in tarif_listesi:
        for m in ml:
            gorunen.setdefault(normalize_catalog_text(m.get("ham_ad") or m.get("ad") or ""), (m.get("ham_ad") or m.get("ad")))
    secim = list(adlar[:20])
    for norm, _ in sorted(sayac.items(), key=lambda kv: (-kv[1], kv[0])):
        if len(secim) >= 40:
            break
        if norm and norm not in {normalize_catalog_text(a) for a in secim}:
            secim.append(gorunen[norm].strip().lower())
    return secim, len(adlar)


def kart(profil, ad):
    fc = resolve_food_constraints(profil)
    return bk.besin_karari(fc, profil.get("ilaclar", []), profil.get("hastaliklar", []), ad, normalizer=NORMALIZER), fc


def sinif(k):
    if k.karar != bk.EMIN_DEGIL:
        return "karar"
    return "soru" if set(k.kural_kimlikleri) <= SORU_KIMLIKLERI or k.tur_sorulmali else "cikmaz"


def main(cikti: str, ozet_yolu: str):
    out = open(cikti, "w", encoding="utf-8")
    ozet = {}

    def p(*a):
        print(*a, file=out)

    # 1a — ilaç kataloğu
    meds = load_medications_unified()["medications"]
    p("== 1a İlaç kataloğu (src/rules/medications_unified.json)")
    ilac_satir = []
    for m in meds:
        kurallar = rules_for_medication(m["id"])
        onayli = [k.rule_id for k in kurallar if not kural_taslak_mi(k.rule_id) and not eczaci_onayi_bekliyor_mu(k.rule_id)]
        taslak = [k.rule_id for k in kurallar if kural_taslak_mi(k.rule_id)]
        ilac_satir.append((m["id"], len(m["names"]), len(m["interactions"]), len(kurallar), len(onayli), len(taslak),
                           taslak_ilac_mi(m["id"])))
        p(f"  {m['id']}: ad={len(m['names'])} etkilesim={len(m['interactions'])} kural={len(kurallar)} "
          f"onayli_kapsam={len(onayli)} taslak={len(taslak)} taslak_ilac={taslak_ilac_mi(m['id'])}")
    ozet["ilac_sayisi"] = len(meds)
    ozet["etkilesimsiz_ilac"] = sum(1 for r in ilac_satir if r[2] == 0)
    ozet["tum_kurallari_taslak_ilac"] = sum(1 for r in ilac_satir if r[6])
    p("\n  Tanınma denemesi (canonical_medication_name):")
    for ad in ["Metformin", "Amlodipin", "Atorvastatin", "Levotiroksin", "Ramipril", "Warfarin", "Tansiyon ilacı"]:
        p(f"    {ad} -> {canonical_medication_name(ad)}")

    # 1b — katalog
    kat = load_ingredient_catalog()["ingredients"]
    harita = {k: v for k, v in json.loads((KOK / "data/ingredient_nutrition_map.json").read_text(encoding="utf-8")).items()
              if not k.startswith("_")}
    sy = yemekler()
    with open(KOK / "data/core_foods_usda_sr_legacy.csv", encoding="utf-8") as f:
        core_csv = sum(1 for _ in csv.reader(f)) - 1
    with db() as c:
        core_db = c.execute("SELECT count(*) FROM core_foods").fetchone()[0]
    harita_icerik_bilinmez = sorted(k for k in harita if not bk.icerik_bilinir(k))
    ozet.update({
        "katalog_girdisi": len(kat), "katalog_ad_toplam": sum(1 + len(i["aliases"]) for i in kat),
        "standart_yemek": len(sy), "standart_yemek_malzemeli": sum(1 for y in sy if y.get("malzemeler")),
        "besin_haritasi_anahtar": len(harita), "harita_icerigi_bilinmeyen": len(harita_icerik_bilinmez),
        "core_foods_csv": core_csv, "core_foods_db": core_db, "sozluk_ad": len(bk._sozluk()),
    })
    p("\n== 1b Katalog", json.dumps({k: ozet[k] for k in ("katalog_girdisi", "katalog_ad_toplam", "standart_yemek",
      "standart_yemek_malzemeli", "besin_haritasi_anahtar", "harita_icerigi_bilinmeyen", "core_foods_csv", "core_foods_db",
      "sozluk_ad")}, ensure_ascii=False))
    p("  Haritada olup alerjen içeriği (katalog) bilinmeyen adlar:", ", ".join(harita_icerik_bilinmez))

    # 1c — 146 tarif
    tl = tarifler()
    tam_icerik = tam_ad = kc_say = 0
    bilinmeyen_malzeme = Counter()
    for ad, ml, kc in tl:
        adlar = [str(m.get("ham_ad") or m.get("ad") or "") for m in ml]
        icerik = [bk.icerik_bilinir(a) for a in adlar]
        tam_icerik += all(icerik)
        tam_ad += all(bk.ad_taninir(a) for a in adlar)
        kc_say += bool(kc)
        bilinmeyen_malzeme.update(normalize_catalog_text(a) for a, ok in zip(adlar, icerik) if not ok)
    ozet.update({"tarif": len(tl), "tarif_tum_malzeme_icerik_bilinir": tam_icerik, "tarif_tum_malzeme_ad_taninir": tam_ad,
                 "tarif_katalog_cozuldu_kolonu": kc_say})
    p("\n== 1c Tarifler", json.dumps({k: ozet[k] for k in ("tarif", "tarif_tum_malzeme_icerik_bilinir",
      "tarif_tum_malzeme_ad_taninir", "tarif_katalog_cozuldu_kolonu")}, ensure_ascii=False))
    p("  En sık içeriği bilinmeyen malzemeler (ilk 25):", bilinmeyen_malzeme.most_common(25))

    # 1d — kurucunun menüsü
    tarif_adlari = {normalize_catalog_text(a): a for a, _, _ in tl}
    p("\n== 1d Kurucu menü kartları (15 Kas 19:58, hedef: P3_ece profili)")
    menu = menu_kalemleri()
    ozet["menu_kart_sayisi"] = len(menu)
    for ad, o_gun in menu:
        norm = normalize_catalog_text(ad)
        k, _ = kart(PROFILLER["P3_ece"], ad)
        tarif_eslesme = tarif_adlari.get(norm) or next((v for t, v in tarif_adlari.items() if norm in t), "")
        p(f"  {ad} | o gün: {o_gun} | bugün: {k.karar} {list(k.kural_kimlikleri)} | standart_yemek_malz="
          f"{bool(bk._malzemeler(ad))} icerik_bilinir={bk.icerik_bilinir(ad)} ad_taninir={bk.ad_taninir(ad)} "
          f"haritada={norm in {normalize_catalog_text(h) for h in harita}} tarif_ad_eslesme={tarif_eslesme!r} "
          f"malzemeler={list(bk._malzemeler(ad))}")

    # 2 — taban çizgisi
    secim, sy_say = kirk_besin(tl)
    ozet["kirk_besin"] = secim
    p(f"\n== 2 Taban çizgisi: 5 profil × {len(secim)} besin (ilk {min(20, sy_say)} standart yemek, kalan tarif malzemesi)")
    p("  Besinler:", ", ".join(secim))
    toplam = Counter()
    kimlik_say = Counter()
    profil_ozet = {}
    for pad, prof in PROFILLER.items():
        sayac = Counter()
        for ad in secim:
            k, _ = kart(prof, ad)
            s = sinif(k)
            sayac[s] += 1
            sayac[k.karar] += 1
            if k.karar == bk.EMIN_DEGIL:
                kimlik_say.update(k.kural_kimlikleri)
            p(f"  {pad} | {ad} | {k.karar} | {list(k.kural_kimlikleri)} | {s}")
        profil_ozet[pad] = dict(sayac)
        toplam.update(sayac)
    ozet["profil"] = profil_ozet
    ozet["toplam"] = dict(toplam)
    ozet["emin_degil_kimlik"] = dict(kimlik_say.most_common())
    n = len(secim) * len(PROFILLER)
    ozet["cikmaz_orani"] = round(toplam["cikmaz"] / n, 4)

    # 2b — menü kalemleri × 5 profil
    toplam_m = Counter()
    kimlik_m = Counter()
    for pad, prof in PROFILLER.items():
        for ad, _ in menu:
            k, _ = kart(prof, ad)
            toplam_m[sinif(k)] += 1
            if k.karar == bk.EMIN_DEGIL:
                kimlik_m.update(k.kural_kimlikleri)
    ozet["menu_x5"] = dict(toplam_m)
    ozet["menu_x5_kimlik"] = dict(kimlik_m.most_common())
    p("\n== 2b menü × 5", json.dumps(ozet["menu_x5"], ensure_ascii=False), json.dumps(ozet["menu_x5_kimlik"], ensure_ascii=False))
    # 2c — karşı-olgu: ilaç katmanı (tanınmayan / tümü taslak ilaç) çözülmüş sayılırsa kalan çıkmaz.
    # Yalnız ölçüm: profilden kuralı kapsam açmayan ilaçlar çıkarılır; ürün davranışı DEĞİLDİR.
    def ilacsiz(prof):
        kalan = [i for i in prof.get("ilaclar", []) if canonical_medication_name(i) and not taslak_ilac_mi(canonical_medication_name(i))]
        return {**prof, "ilaclar": kalan}
    toplam_c = Counter()
    kimlik_c = Counter()
    for pad, prof in PROFILLER.items():
        for ad in secim:
            k, _ = kart(ilacsiz(prof), ad)
            toplam_c[sinif(k)] += 1
            if k.karar == bk.EMIN_DEGIL:
                kimlik_c.update(k.kural_kimlikleri)
    ozet["karsi_olgu_ilac_cozuldu"] = dict(toplam_c)
    ozet["karsi_olgu_kimlik"] = dict(kimlik_c.most_common())
    p("\n== 2c karşı-olgu (ilaç katmanı çözülmüş)", json.dumps(ozet["karsi_olgu_ilac_cozuldu"], ensure_ascii=False),
      json.dumps(ozet["karsi_olgu_kimlik"], ensure_ascii=False))
    out.close()
    Path(ozet_yolu).write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"cikmaz_orani={ozet['cikmaz_orani']} toplam={dict(toplam)} menu_x5={dict(toplam_m)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
