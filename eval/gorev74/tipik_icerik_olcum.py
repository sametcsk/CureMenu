"""Görev 74 Aşama 1 adım 4 ÖN ÖLÇÜM: modelin yalnız yemek adından verdiği tipik içerik ne kadar doğru?

Girdi: 30 standart yemek + 146 hazır tarif. Modele YALNIZ yemek adı gider (profil/kimlik/başka bağlam yok).
Gerçek değer: tarifin kendi malzeme listesi. Alerjen grubu mevcut katalog takma adlarıyla çıkarılır.
Eşik yok; sonuç docs/olcum/gorev74_tipik_icerik.md. Ham cevaplar .tmp/reports/g74_tipik_ham.json (yeniden çağrı yok).
Kullanım: python eval/gorev74/tipik_icerik_olcum.py [--model gemma-4-31b-it]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))

from src.config import settings  # noqa: E402
from src.quality.ingredient_catalog import normalize_catalog_text  # noqa: E402
from src.quality.turkce_eslestirici import terim_deseni  # noqa: E402
from src.rules.registry import load_food_constraint_registry  # noqa: E402
from src.standart_yemek import yemekler  # noqa: E402

HAM = KOK / ".tmp" / "reports" / "g74_tipik_ham.json"
RAPOR = KOK / "docs" / "olcum" / "gorev74_tipik_icerik.md"
GRUPLAR = {
    "gluten": ["gluten"], "süt": ["cow_milk", "lactose_dairy"], "yumurta": ["egg"],
    "fındık/kuruyemiş": ["hazelnut", "walnut", "almond", "cashew", "pistachio", "pine_nut", "tree_nut", "peanut"],
    "susam": ["sesame"], "balık": ["fish"], "kabuklu": ["shellfish", "mollusc"], "soya": ["soy"],
}
# Eşleştiriciden BAĞIMSIZ ipucu kökleri: eşleştiricinin kaçırdığı satırları saymak için (gerçek değerin eksikliği).
IPUCU = {
    "gluten": ["un", "makarna", "bulgur", "irmik", "yufka", "yufa", "ekmek", "erişte", "şehriye", "galeta", "buğday", "arpa", "kuskus"],
    "süt": ["süt", "yoğurt", "peynir", "tereyağ", "krema", "kaymak", "lor", "ayran", "kefir"],
    "yumurta": ["yumurta"], "fındık/kuruyemiş": ["fındık", "ceviz", "badem", "fıstık", "kaju", "antep"],
    "susam": ["susam", "tahin"], "balık": ["balık", "hamsi", "somon", "levrek", "ton", "sardalya"],
    "kabuklu": ["karides", "midye", "kalamar", "ahtapot"], "soya": ["soya", "tofu"],
}
ISTEM = (
    "Türk mutfağında '{ad}' yemeğinin tipik malzeme listesini ver. Yalnız şu JSON'u döndür, başka metin yok: "
    '{{"temel": [...], "sik": [...], "bazen": [...]}}. temel = hemen her tarifte olan malzemeler, sik = çoğu tarifte, '
    "bazen = bazı tariflerde. Her öğe yalnız malzeme adı (miktar yok)."
)


def _n(s: str) -> str:
    return normalize_catalog_text(s or "")


def grup_desenleri() -> dict[str, list]:
    g = load_food_constraint_registry()["ingredient_groups"]
    sonuc = {}
    for ad, anahtarlar in GRUPLAR.items():
        desenler = []
        for k in anahtarlar:
            oz = [_n(a) for a in g[k].get("allowed_prefixes", [])]
            for alias in g[k]["aliases"]:
                desenler.append((terim_deseni(_n(alias), False), oz))
        sonuc[ad] = desenler
    return sonuc


def esles(metin: str, desenler) -> bool:
    t = _n(metin)
    for desen, izinli in desenler:
        if desen.search(t) and not any(re.search(rf"\b{re.escape(p)}", t) for p in izinli):
            return True
    return False


def ipucu_var(metin: str, ad: str) -> bool:
    belirtecler = _n(metin).split()
    for kok in IPUCU[ad]:
        kok = _n(kok)
        if any(b == kok or (len(kok) >= 4 and b.startswith(kok)) for b in belirtecler):
            return True
    return False


def girdiler() -> list[dict]:
    liste = [{"ad": y["ad"], "kaynak": "standart", "malz": [m.get("ham_ad") or "" for m in y.get("malzemeler", [])]} for y in yemekler()]
    with sqlite3.connect(f"file:{KOK / 'healmenu.db'}?mode=ro", uri=True) as c:
        for ad, m in c.execute("SELECT ad, malzemeler_json FROM verified_recipes WHERE aktif=1 ORDER BY ad"):
            liste.append({"ad": ad, "kaynak": "tarif", "malz": [x.get("ham_ad") or x.get("ad") or "" for x in json.loads(m or "[]")]})
    return liste


def sor(model: str, ad: str) -> dict:
    from google import genai

    istemci = genai.Client(api_key=settings.GOOGLE_API_KEY)
    son = ""
    for deneme in range(3):
        try:
            r = istemci.models.generate_content(model=model, contents=ISTEM.format(ad=ad),
                                                config={"temperature": 0, "max_output_tokens": 2048})
            return {"metin": r.text or ""}
        except Exception as e:  # noqa: BLE001 — ölçüm betiği: hata "cevap yok" olarak sayılır
            son = type(e).__name__ + ": " + str(e)[:120]
            time.sleep(2 + 4 * deneme)
    return {"hata": son}


def ayristir(ham: dict) -> dict | None:
    if "metin" not in ham:
        return None
    m = re.search(r"\{.*\}", ham["metin"], re.S)
    try:
        d = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    if not isinstance(d, dict) or not all(isinstance(d.get(k), list) and all(isinstance(x, str) for x in d[k]) for k in ("temel", "sik", "bazen")):
        return None
    return d


def belirtec_kumesi(metin: str) -> set[str]:
    return {b if len(b) < 5 else b[:5] for b in _n(metin).split() if len(b) >= 2}


HAM2 = KOK / ".tmp" / "reports" / "g74_tipik_ham2.json"
ISTEM2 = (
    "Türk mutfağında '{ad}' yemeğinin yaygın tariflerinde şu gruplardan hangileri bulunabilir: gluten, süt, yumurta, "
    "fındık/kuruyemiş, susam, balık, kabuklu, soya. Her grup için 'evet', 'hayır' veya 'olabilir' de. Yalnız şu JSON'u "
    'döndür, başka metin yok: {{"gluten": "...", "süt": "...", "yumurta": "...", "fındık/kuruyemiş": "...", '
    '"susam": "...", "balık": "...", "kabuklu": "...", "soya": "..."}}'
)


def sor2(model: str, ad: str) -> dict:
    from google import genai

    istemci = genai.Client(api_key=settings.GOOGLE_API_KEY)
    son = ""
    for deneme in range(4):
        try:
            r = istemci.models.generate_content(model=model, contents=ISTEM2.format(ad=ad),
                                                config={"temperature": 0, "max_output_tokens": 1024})
            return {"metin": r.text or ""}
        except Exception as e:  # noqa: BLE001
            son = type(e).__name__ + ": " + str(e)[:120]
            time.sleep(2 + 5 * deneme)
    return {"hata": son}


def ayristir2(ham: dict) -> dict | None:
    if "metin" not in ham:
        return None
    m = re.search(r"\{.*\}", ham["metin"], re.S)
    try:
        d = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    if not isinstance(d, dict) or any(str(d.get(g, "")).strip().lower() not in ("evet", "hayır", "olabilir") for g in GRUPLAR):
        return None
    return {g: str(d[g]).strip().lower() for g in GRUPLAR}


def ikinci_olcum(veri, model, desenler, ilk, tahmin1) -> list[str]:
    ham = json.loads(HAM2.read_text(encoding="utf-8")) if HAM2.exists() else {}
    bekleyen = [v["ad"] for v in veri if v["ad"] not in ham or "hata" in ham[v["ad"]] or ayristir2(ham[v["ad"]]) is None]
    if bekleyen:
        with ThreadPoolExecutor(3) as ex:
            for ad, sonuc in zip(bekleyen, ex.map(lambda a: sor2(model, a), bekleyen)):
                ham[ad] = sonuc
        HAM2.write_text(json.dumps(ham, ensure_ascii=False, indent=1), encoding="utf-8")
    cevapsiz = [v["ad"] for v in veri if "metin" not in ham.get(v["ad"], {})]
    gecerli, bozuk = [], []
    for v in veri:
        if v["ad"] in cevapsiz:
            continue
        p = ayristir2(ham[v["ad"]])
        (gecerli if p else bozuk).append((v, p) if p else v["ad"])
    sy = {g: defaultdict(int) for g in GRUPLAR}
    kacan = []
    for v, p in gecerli:
        for g, d in desenler.items():
            gercek = any(esles(m, d) for m in v["malz"])
            for etiket, pozitif in (("OL", p[g] in ("evet", "olabilir")), ("EV", p[g] == "evet")):
                sy[g][etiket + "tp"] += gercek and pozitif
                sy[g][etiket + "fp"] += (not gercek) and pozitif
                sy[g][etiket + "fn"] += gercek and not pozitif
            if gercek and p[g] == "hayır":
                kacan.append((v["ad"], g))

    def oran(a, b):
        return "—" if b == 0 else f"{100 * a / b:.0f}% ({a}/{b})"

    s = ["\n# İkinci ölçüm — alerjene özel soru\n",
         "Aynı yemek adlarıyla, modele ayrı soru: 8 grup için evet/hayır/olabilir. Pozitif = 'evet'+'olabilir' (OL) ya da yalnız 'evet' (EV). "
         "Gerçek değer: ilk ölçümdeki A (eşleştirici). Eşik yok.\n",
         f"- Cevap yok: {len(cevapsiz)}/{len(veri)} ({', '.join(cevapsiz) or '—'}) · şema bozuk: {len(bozuk)}/{len(veri)} · geçerli: {len(gecerli)}/{len(veri)}\n",
         "| Grup | gerçek | ① recall (tipik içerik, H) | ① precision (H) | ② recall (OL) | ② precision (OL) | ② recall (yalnız evet) | ② precision (yalnız evet) |",
         "|---|---|---|---|---|---|---|---|"]
    for g in GRUPLAR:
        a, b = ilk[g], sy[g]
        s.append(f"| {g} | {b['OLtp'] + b['OLfn']} | {oran(a['Htp'], a['Htp'] + a['Hfn'])} | {oran(a['Htp'], a['Htp'] + a['Hfp'])} | "
                 f"{oran(b['OLtp'], b['OLtp'] + b['OLfn'])} | {oran(b['OLtp'], b['OLtp'] + b['OLfp'])} | "
                 f"{oran(b['EVtp'], b['EVtp'] + b['EVfn'])} | {oran(b['EVtp'], b['EVtp'] + b['EVfp'])} |")
    s.append("\nNot: ① ile ② geçerli yemek kümeleri farklı olabilir (her biri kendi geçerli cevaplarıyla); ① satırları ilk bölümdeki A değerleridir.")
    # BİRLEŞİM: ① (herhangi bir rol) ya da ② (evet/olabilir) grubu işaretlediyse grup var. En az bir ölçümde geçerli cevap şart.
    p2 = {v["ad"]: ayristir2(ham[v["ad"]]) for v in veri if v["ad"] not in cevapsiz}
    kume = [v for v in veri if v["ad"] in tahmin1 or p2.get(v["ad"])]
    both = sum(1 for v in kume if v["ad"] in tahmin1 and p2.get(v["ad"]))
    bos = [v["ad"] for v in veri if v not in kume]
    s += ["\n## Birleşim (①∪②): iki sorudan biri işaretlediyse grup var",
          f"- Kümede en az bir geçerli cevap olan yemek: {len(kume)}/{len(veri)} (ikisi de geçerli: {both}); hiç geçerli cevabı olmayan: {len(bos)} ({', '.join(bos) or '—'}) — bunlar teyit davranışına düşer, aşağıdaki sayılara girmez.\n",
          "| Grup | gerçek | birleşim recall | birleşim precision | kaçırılan vaka |", "|---|---|---|---|---|"]
    kacan_b = []
    for g, d in desenler.items():
        tp = fp = fn = 0
        for v in kume:
            gercek = any(esles(m, d) for m in v["malz"])
            tah = (v["ad"] in tahmin1 and any(esles(m, d) for m in tahmin1[v["ad"]])) or (p2.get(v["ad"]) or {}).get(g) in ("evet", "olabilir")
            tp += gercek and tah
            fp += (not gercek) and tah
            if gercek and not tah:
                fn += 1
                kacan_b.append((v["ad"], g))
        s.append(f"| {g} | {tp + fn} | {oran(tp, tp + fn)} | {oran(tp, tp + fp)} | {fn} |")
    s.append(f"\nBirleşimde kaçırılan vaka toplamı: {len(kacan_b)}")
    s += [f"- {a} — {g}" for a, g in sorted(kacan_b, key=lambda x: (x[1], x[0]))] or ["- yok"]
    s.append(f"\n## İkinci ölçümde kaçırılan alerjen vakaları ('hayır' denen, gerçekte var): {len(kacan)}")
    s += [f"- {a} — {g}" for a, g in sorted(kacan, key=lambda x: (x[1], x[0]))] or ["- yok"]
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma-4-31b-it")
    model = ap.parse_args().model
    veri = girdiler()
    ham = json.loads(HAM.read_text(encoding="utf-8")) if HAM.exists() else {}
    bekleyen = [v["ad"] for v in veri if v["ad"] not in ham or "hata" in ham[v["ad"]]]
    if bekleyen:
        with ThreadPoolExecutor(4) as ex:
            for ad, sonuc in zip(bekleyen, ex.map(lambda a: sor(model, a), bekleyen)):
                ham[ad] = sonuc
        HAM.parent.mkdir(parents=True, exist_ok=True)
        HAM.write_text(json.dumps(ham, ensure_ascii=False, indent=1), encoding="utf-8")

    desenler = grup_desenleri()
    cevapsiz, bozuk, gecerli = [], [], []
    for v in veri:
        h = ham.get(v["ad"], {"hata": "yok"})
        if "metin" not in h:
            cevapsiz.append(v["ad"])
        elif (p := ayristir(h)) is None:
            bozuk.append(v["ad"])
        else:
            gecerli.append((v, p))

    # Gerçek değer ve tahmin; iki gerçek değer tanımı: (A) eşleştirici, (B) eşleştirici ∪ bağımsız ipucu.
    say = {ad: {"A": defaultdict(int), "B": defaultdict(int)} for ad in GRUPLAR}
    kacan, kacan_eslestirici, eksik_gercek = [], defaultdict(list), defaultdict(list)
    tum_gercek = tum_bulunan = 0
    for v, p in gecerli:
        tahmin_hepsi = p["temel"] + p["sik"] + p["bazen"]
        tahmin_ts = p["temel"] + p["sik"]
        for ad, d in desenler.items():
            gA = any(esles(m, d) for m in v["malz"])
            ipucu_satirlari = [m for m in v["malz"] if ipucu_var(m, ad) and not esles(m, d)]
            gB = gA or bool(ipucu_satirlari)
            if ipucu_satirlari:
                eksik_gercek[ad].append((v["ad"], ipucu_satirlari[:3]))
            tH = any(esles(m, d) for m in tahmin_hepsi)
            tT = any(esles(m, d) for m in tahmin_ts)
            for gk, g in (("A", gA), ("B", gB)):
                for tk, t in (("H", tH), ("T", tT)):
                    s = say[ad][gk]
                    s[f"{tk}tp"] += g and t
                    s[f"{tk}fp"] += (not g) and t
                    s[f"{tk}fn"] += g and (not t)
                s["gercek"] += g
            if gA and not tH:
                kacan.append((v["ad"], ad, "bazen dahil bile yok"))
            elif gA and not tT:
                kacan_eslestirici[ad].append(v["ad"])  # yalnız "bazen"de var
        tg = {t for m in v["malz"] for t in belirtec_kumesi(m)}
        tt = {t for m in tahmin_hepsi for t in belirtec_kumesi(m)}
        tum_gercek += len(tg)
        tum_bulunan += len(tg & tt)

    def oran(a, b):
        return "—" if b == 0 else f"{100 * a / b:.0f}% ({a}/{b})"

    n = len(veri)
    s = [f"# Görev 74 — tipik içerik doğruluğu (ön ölçüm)\n",
         f"Model: `{model}` · girdi: {sum(1 for v in veri if v['kaynak'] == 'standart')} standart yemek + "
         f"{sum(1 for v in veri if v['kaynak'] == 'tarif')} hazır tarif · modele yalnız yemek adı gitti. **Eşik konmadı.**\n",
         "## Cevap sağlığı",
         f"- Cevap yok (API hatası): {len(cevapsiz)}/{n} · şema bozuk: {len(bozuk)}/{n} · geçerli: {len(gecerli)}/{n}",
         f"- Başarısız yemekler: {', '.join(cevapsiz + bozuk) or '—'}\n",
         "## Alerjen grubu bazında (yalnız geçerli cevaplar)",
         "Gerçek A = tarif satırlarında mevcut eşleştirici bulur. Gerçek B = A ∪ eşleştiricinin kaçırdığı ama bağımsız ipucu kökü içeren satırlar. "
         "H = model tahmini temel+sık+bazen, T = yalnız temel+sık.\n",
         "| Grup | gerçek A | recall A·H | prec A·H | recall A·T | prec A·T | gerçek B | recall B·H | prec B·H |", "|---|---|---|---|---|---|---|---|---|"]
    for ad in GRUPLAR:
        a, b = say[ad]["A"], say[ad]["B"]
        s.append(f"| {ad} | {a['gercek']} | {oran(a['Htp'], a['Htp'] + a['Hfn'])} | {oran(a['Htp'], a['Htp'] + a['Hfp'])} | "
                 f"{oran(a['Ttp'], a['Ttp'] + a['Tfn'])} | {oran(a['Ttp'], a['Ttp'] + a['Tfp'])} | {b['gercek']} | "
                 f"{oran(b['Htp'], b['Htp'] + b['Hfn'])} | {oran(b['Htp'], b['Htp'] + b['Hfp'])} |")
    s += [f"\n## Genel malzeme recall'u (belirteç bazlı: ≥5 harfli belirteç ilk 5 harfle, kısa belirteç tam)",
          f"- Gerçek belirteçlerin modelde bulunan oranı: {oran(tum_bulunan, tum_gercek)}\n",
          f"## Kaçırılan alerjen vakaları (model hiçbir rolde yazmadı): {len(kacan)}"]
    s += [f"- {ad} — {g}" for ad, g, _ in sorted(kacan, key=lambda x: (x[1], x[0]))] or ["- yok"]
    s.append("\n### Yalnız 'bazen'de bulunan (temel/sık'ta yok), gruba göre")
    s += [f"- {g}: {len(l)} yemek — {', '.join(l[:25])}{' …' if len(l) > 25 else ''}" for g, l in kacan_eslestirici.items()] or ["- yok"]
    s.append("\n## Gerçek değerin kendisi eksik olabilir: eşleştiricinin kaçırdığı satırlar")
    s.append("Bağımsız ipucu kökü içeren ama eşleştiricinin grubu bulamadığı tarif satırları (gerçek değer A bunları saymaz).")
    for g, l in eksik_gercek.items():
        s.append(f"- {g}: {len(l)} yemek. Örnek: " + "; ".join(f"{a} → {', '.join(r)}" for a, r in l[:6]))
    s.append("\n## Yöntem sınırları\n- Eşleştirici `allowed_prefixes` (ör. 'badem sütü') satırı gruptan düşürür; teyit takma adları sayılmadı.\n"
             "- 'Gerçek' tarif listesi taslak/onaylı tariflerdir; mutfakta tipik içerik bundan farklı olabilir.\n"
             "- Precision, modelin tarifte bulunmayan ama mutfakta gerçek olabilecek malzemeyi de yanlış saymasına açıktır.\n"
             "- Tek koşu, sıcaklık 0; tekrarlanabilirlik ayrıca ölçülmedi.")
    tahmin1 = {v["ad"]: p["temel"] + p["sik"] + p["bazen"] for v, p in gecerli}
    s += ikinci_olcum(veri, model, desenler, {a: say[a]["A"] for a in GRUPLAR}, tahmin1)
    RAPOR.parent.mkdir(parents=True, exist_ok=True)
    RAPOR.write_text("\n".join(s) + "\n", encoding="utf-8")
    print(f"geçerli {len(gecerli)}/{n} · cevapsız {len(cevapsiz)} · bozuk {len(bozuk)} · kaçan {len(kacan)} → {RAPOR}")


if __name__ == "__main__":
    main()
