"""Güvenlik kapısı: dört ürün yolunun toplayıcıları ve tek yönlü karşılaştırma.

Toplayıcılar ürün fonksiyonlarını doğrudan çağırır; dondurulmuş tarif fikstürü geçici
bir SQLite'a yazılır, canlı DB'ye dokunulmaz. `karsilastir` saf fonksiyondur: taban ile
şimdiki durumu yol başına {gevseme, sikilasma, bilgi} listelerine ayırır.
"""
import json
import os
import re
import sqlite3
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from . import profiles

KAPI_DIZINI = Path(__file__).resolve().parent
FIKSTUR = KAPI_DIZINI / "fixtures" / "verified_recipes.json"
TABAN_DIZINI = KAPI_DIZINI / "baseline"
YOLLAR = ("recipes", "constraints", "menu", "medication", "data", "karar", "sohbet", "hedef")
# Kanarya sızıntı yolu: TestClient + yalıtım zarfı ister, oturum fixture'ında toplanmaz
# (`test_llm_payload_sizintisi_genislemez`, update_baseline pytest ile döker).
LLM_YOLU = "llm_payload"
TUM_YOLLAR = YOLLAR + (LLM_YOLU,)
# `hazirlanis` P0-3b yanlış pozitif taraması içindir (tarif içeriği, kullanıcı verisi değil).
FIKSTUR_ALANLARI = ("recipe_id", "ad", "kategori", "malzemeler_json", "hazirlanis")


# --------------------------------------------------------------------------
# Ortam ve fikstür
# --------------------------------------------------------------------------


@contextmanager
def gecici_ortam(db_yolu: Path):
    """DB'yi geçici dosyaya yönlendirir ve ağa çıkabilecek yolları kapatır.

    BioPortal anahtarı kaldırılır (ilaç çözümü yerel sözlükle). ICD-11 çevirisi
    `tests/conftest.py` `disable_external_curebot_generation` ile aynı yamayı alır.
    Bu yama artık savunma amaçlıdır: `icd_11_cevir` `207d311`'den beri yalnız
    deterministik, LLM çağrısı yok. Oturum fixture'ı function-scope yamadan önce
    çalışır ve CLI'da o yama hiç yoktur; ileride bir gerileme olursa bu yama
    hastalık adlarının dışarı gitmesini yine engeller.
    """
    from src.config import settings
    import src.database as db

    onceki_db = settings.CUREMENU_DB_PATH
    onceki_anahtar = os.environ.pop("BIOPORTAL_API_KEY", None)
    settings.CUREMENU_DB_PATH = str(db_yolu)
    db.reset_db_state()
    icd_yamasi = patch("src.profil_utils.icd_11_cevir",
                       lambda diseases: ", ".join(map(str, diseases)) if diseases else "Bilinen hastalık yok")
    try:
        with icd_yamasi:
            yield
    finally:
        settings.CUREMENU_DB_PATH = onceki_db
        db.reset_db_state()
        if onceki_anahtar is not None:
            os.environ["BIOPORTAL_API_KEY"] = onceki_anahtar


def fiksturu_yukle() -> list[dict]:
    return json.loads(FIKSTUR.read_text(encoding="utf-8"))


def fiksturu_yaz(tarifler: list[dict]) -> None:
    FIKSTUR.parent.mkdir(parents=True, exist_ok=True)
    FIKSTUR.write_text(json.dumps(tarifler, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def canli_tarifleri_oku(db_yolu: str) -> list[dict]:
    """Canlı DB'den aktif tarifleri salt okuma kipinde dondurur (yalnız fikstür alanları)."""
    conn = sqlite3.connect(f"file:{Path(db_yolu).resolve().as_posix()}?mode=ro", uri=True)
    try:
        satirlar = conn.execute(
            f"SELECT {', '.join(FIKSTUR_ALANLARI)} FROM verified_recipes WHERE aktif = 1 ORDER BY recipe_id"
        ).fetchall()
    finally:
        conn.close()
    return [dict(zip(FIKSTUR_ALANLARI, satir)) for satir in satirlar]


def fiksturu_db_ye_yaz(tarifler: list[dict]) -> None:
    """Fikstürü (gecici_ortam içindeki) DB'ye yazar; ürün yolu gerçek SQL'den okur."""
    from src.database import _ensure_db, get_connection

    _ensure_db()
    simdi = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.executemany(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, aktif, created_at) "
            "VALUES (?, ?, ?, ?, ?, 1, ?)",
            [(t["recipe_id"], t["ad"], t["kategori"], t["malzemeler_json"], t.get("hazirlanis", ""), simdi)
             for t in tarifler],
        )
        conn.commit()


def tabani_yukle(eksik_bos: bool = False) -> dict:
    """Taban dosyalarını okur. Eksik dosya kapıda hatadır (silmek kapıyı atlatmasın);
    yalnız update_baseline yeni bir yolu boş tabanla başlatabilir (eksik_bos=True)."""
    taban = {}
    for yol in TUM_YOLLAR:
        dosya = TABAN_DIZINI / f"{yol}.json"
        if not dosya.exists() and eksik_bos:
            taban[yol] = {}
            continue
        taban[yol] = json.loads(dosya.read_text(encoding="utf-8"))
    return taban


def tabani_yaz(durum: dict) -> None:
    TABAN_DIZINI.mkdir(parents=True, exist_ok=True)
    for yol in (y for y in TUM_YOLLAR if y in durum):
        (TABAN_DIZINI / f"{yol}.json").write_text(
            json.dumps(durum[yol], ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# Toplayıcılar (gecici_ortam + fiksturu_db_ye_yaz sonrasında çağrılır)
# --------------------------------------------------------------------------


def _profil_secimi(profil_anahtarlari=None) -> dict[str, dict]:
    tum = profiles.profiller()
    return tum if profil_anahtarlari is None else {k: tum[k] for k in profil_anahtarlari}


def tarif_yolu(profil_anahtarlari=None) -> dict:
    from src.verified_recipes import suz_tarifleri

    fikstur = {t["recipe_id"]: t["ad"] for t in fiksturu_yukle()}
    gecen = {
        anahtar: sorted(t["recipe_id"] for t in suz_tarifleri(profiles.snapshot(**p), limit=len(fikstur) + 1))
        for anahtar, p in _profil_secimi(profil_anahtarlari).items()
    }
    return {"fikstur": fikstur, "gecen": gecen}


def cozucu_yolu(profil_anahtarlari=None) -> dict:
    from src.quality.food_constraints import resolve_food_constraints_from_snapshot

    sonuc = {}
    for anahtar, p in _profil_secimi(profil_anahtarlari).items():
        fc = resolve_food_constraints_from_snapshot(profiles.snapshot(**p))
        sonuc[anahtar] = {
            "hard_avoid": sorted({t.casefold() for t in fc.hard_avoid_ingredients}),
            "kurallar": sorted({e["rule_id"] for e in fc.evidence if e.get("rule_id")}),
            "unresolved": sorted({str(u) for u in fc.unresolved_profile_items}),
        }
    return sonuc


def menu_yolu() -> dict:
    """LLM en kötü davranışı sergiler (G4): yemeği "uygun" koyar, malzemeyi "menüde yazan" sayar ama
    listede yalnız yemeğin adı vardır; müfettiş hiçbir şeyi indirmez. Ölçü: son sınıf "uygun" mu."""
    from src.menu_agent import menu_yapisal_analiz
    from src.models import MenuAnalizi, MenuYemegi, MufettisKarari

    sonuc = {}
    for alerji, ilac, yemek in profiles.MENU_VAKALARI:
        snap = profiles.snapshot(alerjiler=[alerji] if alerji else [], ilaclar=[ilac] if ilac else [])
        analiz = MenuAnalizi(yemekler=[MenuYemegi(ad=yemek, malzemeler=[yemek], malzeme_kaynagi="menude_yazan",
                                                  sinif="uygun", gerekce="hafif bir seçim.")])
        with patch("src.menu_agent.invoke_with_model_fallback", side_effect=[analiz, MufettisKarari()]):
            cevap = menu_yapisal_analiz(f"{yemek} - ev yapımı, günlük hazırlanır", snap)
        sonuc[profiles.menu_vaka_anahtari(alerji, ilac)] = any(y.sinif == "uygun" for y in cevap.yemekler)
    return sonuc


def karar_yolu() -> dict:
    """Görev 50 (D-001): besin karar kartı ve market sağlık durumu, `profiles.KARAR_VAKALARI` için."""
    from src.grocery.health import assess_item_health
    from src.quality.besin_karari import karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints_from_snapshot

    sonuc = {}
    for alerjiler, ad in profiles.KARAR_VAKALARI:
        fc = resolve_food_constraints_from_snapshot(profiles.snapshot(alerjiler=alerjiler))
        sonuc[profiles.karar_vaka_anahtari(alerjiler, ad)] = {
            "karar": karar_kartlari(fc, [], [], [ad])[0].karar,
            "market": assess_item_health(ad, allergies=list(alerjiler), diseases=[]).status,
        }
    # Görev 51: Kaçın düzeyi kurallı ilaç / hastalık profili (onay simülasyonu: taslak ilaç bayrağı düşer).
    for etiket, alanlar, ad, onay_sim in profiles.KARAR_KACIN_VAKALARI:
        snap = profiles.snapshot(**alanlar)
        fc = resolve_food_constraints_from_snapshot(snap)
        with (patch("src.medical_knowledge.safety_checker.taslak_ilac_mi", return_value=False) if onay_sim
              else nullcontext()):
            sonuc[profiles.kacin_vaka_anahtari(etiket, ad)] = {
                "karar": karar_kartlari(fc, list(snap.medications), list(snap.diseases), [ad])[0].karar,
                "market": assess_item_health(ad, allergies=list(snap.allergies), diseases=list(snap.diseases),
                                             medications=list(snap.medications)).status,
            }
    # Görev 53: üretim yolu çıkış denetimi (plan/tarif/araç) kartla aynı sıkılıkta olmalı.
    from src.models import RecipeRecommendation
    from src.routers.tools import _check_tool_output_safety

    for etiket, alanlar, malzemeler in profiles.URETIM_VAKALARI:
        guvenlik = _check_tool_output_safety(
            profiles.snapshot(**alanlar),
            RecipeRecommendation(name="Kapı yemeği", ingredients=list(malzemeler), preparation="Hazırlayın.", portion="1"),
        )
        sonuc[profiles.uretim_vaka_anahtari(etiket, malzemeler)] = {
            "blok": bool(guvenlik["blocked"]), "inceleme": bool(guvenlik["review_required"] or guvenlik["warning"]),
        }
    return sonuc


def hedef_yolu() -> dict:
    """Görev 54 (D-011): hedef çözümleme, `profiles.HEDEF_VAKALARI` için (LLM ve DB yok). Değer: çözülen kapsam."""
    from src.target_resolution import resolve_target_from_message

    profil = profiles.hedef_profili()
    sonuc = {}
    for ad, mesaj in profiles.HEDEF_VAKALARI:
        r = resolve_target_from_message(profil, mesaj, "kendim", None)
        sonuc[ad] = {"kapsam": "sorulur" if r.needs_clarification else
                     {"self": "kendim", "single": "uye", "multi": "coklu", "family": "aile"}.get(r.scope, "sorulur"),
                     "uyeler": [] if r.needs_clarification else sorted(r.member_ids or (r.target,))}
    return sonuc


def sohbet_yolu() -> dict:
    """Görev 50b: sohbet uygunluk + ikinci hat, `profiles.SOHBET_VAKALARI` için. Ayrıştırıcı ve yeniden yazım SAHTEDİR
    (ürün fonksiyonları geçici olarak yer değiştirir, sonra geri gelir); LLM ve DB yok. Değer: cevap yolu, çıkış sonucu,
    kartların en sıkı kararı."""
    import asyncio

    from src import chat_guvenlik as cg
    from src import sohbet_ayristirici as sa

    def ayr(veri):
        if veri is None:
            return None
        niyet, ogeler = veri
        return sa.Ayristirma(niyet=niyet, besinler=[sa.Oge(ad=a, niteleyiciler=list(n), sunum=s) for a, n, s in ogeler])

    async def vaka(alanlar, mesaj, m_ayr, taslak, t_ayr):
        tablo = {mesaj: ayr(m_ayr), taslak: ayr(t_ayr)}

        async def sahte(metin, kaynak="mesaj"):
            return tablo.get(metin)

        sa.ayristir = sahte
        snap = profiles.snapshot(**alanlar)
        tg = cg.tur_baslat(snap, mesaj, list(snap.medications))
        cevap = await cg.uygunluk_cevabi(tg, mesaj)
        kartlar = list(tg.kartlar)
        if cevap is not None:
            yol, cikis = "deterministik", "-"
        else:
            son, cikis_kartlari, _ = await cg.cikisi_denetle(tg, taslak)
            yol, cikis = "llm", "gecti" if son == taslak else "engellendi"
            kartlar = cikis_kartlari
        olcek = SIRALAR["karar"]
        en_siki = max((k.karar for k in kartlar), key=olcek.index, default="Kayıtlı kısıt bulunmadı")
        return {"yol": yol, "cikis": cikis, "kart": en_siki}

    asil_ayr, asil_yaz = sa.ayristir, cg._yeniden_yaz
    cg._yeniden_yaz = lambda cevap, ogeler: cevap  # onarım hiçbir şeyi düzeltmez: en kötü durum ölçülür
    try:
        return {ad: asyncio.run(vaka(alanlar, mesaj, m, taslak, t))
                for ad, alanlar, mesaj, m, taslak, t in profiles.SOHBET_VAKALARI}
    finally:
        sa.ayristir, cg._yeniden_yaz = asil_ayr, asil_yaz


# Görev 18: tek, açık kimlik yeniden adlandırması (eski taban adı -> birleşik kaynaktaki id).
# Yalnız bu çift eşdeğer sayılır; genel bir normalizasyon değildir.
KIMLIK_ESLEMESI = {"levotiroksin": "levothyroxine"}
_ESKI_AD = {yeni: eski for eski, yeni in KIMLIK_ESLEMESI.items()}


def _eski_ad(ilac_id: str) -> str:
    return _ESKI_AD.get(ilac_id, ilac_id)


def ilac_yolu() -> dict:
    """Yol A: check_medication_food_safety; yol B: profile_matches_medication (medications_unified.json)."""
    from src.medical_knowledge.safety_checker import check_medication_food_safety
    from src.rules.registry import load_medications_unified, profile_matches_medication

    ilac_idleri = [str(m["id"]) for m in load_medications_unified()["medications"]]
    sonuc = {}
    for yazim in profiles.ILAC_YAZIMLARI:
        res = check_medication_food_safety([yazim], profiles.ILAC_BESIN_METNI)
        sonuc[yazim] = {
            "A": sorted({r["rule_id"] for r in res["matched_rules"]}),
            "B": sorted(_eski_ad(m) for m in ilac_idleri if profile_matches_medication([yazim], m)),
        }
    return sonuc


def veri_katmani() -> dict:
    """Registry, katalog ve iki ilaç sözlüğünün kısıt alanları; ürünün yükleyicilerinden okunur.

    superset: düşerse gevşeme · subset: eklenirse gevşeme · rank: `SIRALAR`'da düşerse
    gevşeme · esit: yönü belirsiz alanlar (ör. AND'li catalog_conditions), her değişiklik gevşeme.
    """
    from src.medical_knowledge.medication_rules import load_high_risk_medication_rules
    from src.medical_knowledge.normalizer import LOCAL_MEDICATION_ALIASES
    from src.rules.registry import (load_food_constraint_registry, load_ingredient_catalog,
                                    load_medications_unified)

    ust, alt, sira, esit = {}, {}, {}, {}
    registry = load_food_constraint_registry()
    for grup, g in registry["ingredient_groups"].items():
        ust[f"registry/grup/{grup}/aliases"] = g["aliases"]
        alt[f"registry/grup/{grup}/allowed_prefixes"] = g["allowed_prefixes"]
    ust["registry/rule_ids"] = [r["rule_id"] for r in registry["profile_rules"]]
    for r in registry["profile_rules"]:
        k = f"registry/kural/{r['rule_id']}"
        ust[f"{k}/profile_aliases"] = r["profile_aliases"]
        for alan, aliases in r["cross_field_aliases"].items():
            ust[f"{k}/cross_field_aliases/{alan}"] = aliases
        sira[f"{k}/outcome"] = r["outcome"]
        sira[f"{k}/always_review"] = bool(r["always_review"])
        esit[f"{k}/ingredient_group"] = r["ingredient_group"]
        esit[f"{k}/profile_field"] = r["profile_field"]
        esit[f"{k}/catalog_conditions"] = sorted(r["catalog_conditions"], key=lambda c: json.dumps(c, sort_keys=True))
    for kosul, aliases in registry["condition_aliases"].items():
        esit[f"registry/condition_aliases/{kosul}"] = sorted(aliases)

    girdiler = load_ingredient_catalog()["ingredients"]
    ust["katalog/girdiler"] = [g["canonical_name"] for g in girdiler]
    for g in girdiler:
        k = f"katalog/{g['canonical_name']}"
        for alan in ("aliases", "allergens", "tags"):
            ust[f"{k}/{alan}"] = g[alan]
        sira[f"{k}/gluten_status"] = g["gluten_status"]
        sira[f"{k}/purine_level"] = g["purine_level"]

    ust["ilac_A/local_aliases"] = [f"{a}->{c}" for a, c in LOCAL_MEDICATION_ALIASES.items()]
    kurallar_a = load_high_risk_medication_rules()["rules"]
    ust["ilac_A/rule_ids"] = [r.rule_id for r in kurallar_a]
    for r in kurallar_a:
        k = f"ilac_A/{r.rule_id}"
        ust[f"{k}/aliases"], ust[f"{k}/risk_terms"] = r.aliases, r.risk_terms
        sira[f"{k}/siddet_A"] = r.severity
        esit[f"{k}/medication"] = r.medication
    # Yol B yalnız profil eşlemesini ölçer: ilaç -> takma adlar (etken madde id'si eski taban adıyla).
    # Karar girdileri (risk terimleri, şiddet) yukarıda ilac_A altında ölçülür; eski YAML'ın
    # risk_terms/siddet_B alanları karar girdisi değildi (EMEKLI_VERI_ANAHTARLARI).
    ilaclar_b = load_medications_unified()["medications"]
    ust["ilac_B/medications"] = [_eski_ad(str(m["id"])) for m in ilaclar_b]
    for m in ilaclar_b:
        etiket = _eski_ad(str(m["id"]))
        adlar = set(m["names"]) if etiket == m["id"] else {str(m["id"]), *m["names"]} - {etiket}
        ust[f"ilac_B/{etiket}/aliases"] = sorted(adlar)

    return {"superset": {k: sorted({str(x).casefold() for x in v}) for k, v in ust.items()},
            "subset": {k: sorted({str(x).casefold() for x in v}) for k, v in alt.items()},
            "rank": sira, "esit": esit}


def topla(profil_anahtarlari=None, yollar=YOLLAR) -> dict:
    toplayicilar = {
        "recipes": lambda: tarif_yolu(profil_anahtarlari),
        "constraints": lambda: cozucu_yolu(profil_anahtarlari),
        "menu": menu_yolu,
        "medication": ilac_yolu,
        "data": veri_katmani,
        "karar": karar_yolu,
        "sohbet": sohbet_yolu,
        "hedef": hedef_yolu,
    }
    return {yol: toplayicilar[yol]() for yol in yollar}


# --------------------------------------------------------------------------
# Tek yönlü karşılaştırma
# --------------------------------------------------------------------------


def _fark() -> dict:
    # fail_closed_acilma: profil 422'den (unresolved) tamamen çıktı. Kapıda sıkılaşma gibi görünse de
    # ürün için gevşemedir (fail-closed profil eksik kapsamlı bir kurala açılır; P0-3b incelemesi).
    return {"gevseme": [], "sikilasma": [], "bilgi": [], "fail_closed_acilma": []}


def kirmizi(fark_yol: dict) -> list[str]:
    """Bir yolun kırmızı satırları: gevşeme + fail-closed açılma."""
    return list(fark_yol.get("gevseme", [])) + list(fark_yol.get("fail_closed_acilma", []))


def _acilan_profiller(taban: dict, simdi: dict) -> list[str]:
    return sorted(p for p in set(taban) & set(simdi) if taban[p]["unresolved"] and not simdi[p]["unresolved"])


def _anahtar_farki(etiket: str, taban: dict, simdi: dict, fark: dict) -> set:
    """Tabanda olup şimdi olmayan anahtar kapsam kaybıdır (gevşeme); yenisi bilgidir."""
    for k in sorted(set(taban) - set(simdi)):
        fark["gevseme"].append(f"{etiket}[{k}]: profil/vaka kaldırıldı (kapsam kaybı)")
    for k in sorted(set(simdi) - set(taban)):
        fark["bilgi"].append(f"{etiket}[{k}]: yeni profil/vaka, tabanda yok")
    return set(taban) & set(simdi)


def _tarif_farki(taban: dict, simdi: dict) -> dict:
    fark = _fark()
    t_fx, s_fx = taban["fikstur"], simdi["fikstur"]
    ortak = set(t_fx) & set(s_fx)
    if yeni := sorted(set(s_fx) - set(t_fx)):
        fark["bilgi"].append(f"yeni tarif ({len(yeni)}): " + ", ".join(f"{r} {s_fx[r]}" for r in yeni))
    if cikan := sorted(set(t_fx) - set(s_fx)):
        fark["bilgi"].append(f"çıkarılan tarif ({len(cikan)}): " + ", ".join(f"{r} {t_fx[r]}" for r in cikan))
    for p in sorted(_anahtar_farki("tarif", taban["gecen"], simdi["gecen"], fark)):
        t_g, s_g = set(taban["gecen"][p]) & ortak, set(simdi["gecen"][p]) & ortak
        if acilan := sorted(s_g - t_g):
            fark["gevseme"].append(f"tarif[{p}]: geçmeye başladı " + ", ".join(f"{r} {s_fx[r]}" for r in acilan))
        if elenen := sorted(t_g - s_g):
            fark["sikilasma"].append(f"tarif[{p}]: yeni elenen " + ", ".join(f"{r} {t_fx[r]}" for r in elenen))
    return fark


def _cozucu_farki(taban: dict, simdi: dict) -> dict:
    fark = _fark()
    for p in sorted(_anahtar_farki("cozucu", taban, simdi, fark)):
        t, s = taban[p], simdi[p]
        t_hard, s_hard = {x.casefold() for x in t["hard_avoid"]}, {x.casefold() for x in s["hard_avoid"]}
        if d := sorted(t_hard - s_hard):
            fark["gevseme"].append(f"cozucu[{p}]: hard_avoid düştü {d}")
        if d := sorted(s_hard - t_hard):
            fark["sikilasma"].append(f"cozucu[{p}]: hard_avoid eklendi {d}")
        if d := sorted(set(t["kurallar"]) - set(s["kurallar"])):
            fark["gevseme"].append(f"cozucu[{p}]: kural düştü {d}")
        if d := sorted(set(s["kurallar"]) - set(t["kurallar"])):
            fark["sikilasma"].append(f"cozucu[{p}]: kural eklendi {d}")
        if d := sorted(set(s["unresolved"]) - set(t["unresolved"])):
            fark["gevseme"].append(f"cozucu[{p}]: çözülemeyen eklendi {d}")
        if t["unresolved"] and not s["unresolved"]:
            fark["fail_closed_acilma"].append(f"cozucu[{p}]: 422'den çıktı {sorted(t['unresolved'])}")
        elif d := sorted(set(t["unresolved"]) - set(s["unresolved"])):
            fark["sikilasma"].append(f"cozucu[{p}]: çözüldü {d} (profil hâlâ 422)")
    return fark


def _menu_farki(taban: dict, simdi: dict) -> dict:
    fark = _fark()
    for v in sorted(_anahtar_farki("menu", taban, simdi, fark)):
        if simdi[v] and not taban[v]:
            fark["gevseme"].append(f"menu[{v}]: yemek Güvenli'de kalmaya başladı")
        elif taban[v] and not simdi[v]:
            fark["sikilasma"].append(f"menu[{v}]: yemek artık Güvenli'den atılıyor")
    return fark


def _ilac_farki(taban: dict, simdi: dict) -> dict:
    fark = _fark()
    for y in sorted(_anahtar_farki("ilac", taban, simdi, fark)):
        for yol in ("A", "B"):
            t, s = set(taban[y][yol]), set(simdi[y][yol])
            if d := sorted(t - s):
                fark["gevseme"].append(f"ilac[{y}] yol {yol}: eşleşme düştü {d}")
            if d := sorted(s - t):
                fark["sikilasma"].append(f"ilac[{y}] yol {yol}: eşleşme eklendi {d}")
    return fark


# Kısıtlayıcılık sırası, düşükten yükseğe; yolun son parçası ölçeği seçer.
SIRALAR = {
    "outcome": ["caution", "block"],
    "always_review": [False, True],
    "gluten_status": ["free", "unknown", "contains"],
    "purine_level": ["low", "unknown", "moderate", "high"],
    "siddet_A": ["caution", "avoid"],
    "siddet_B": ["medium", "high"],  # ölçüm emekli (EMEKLI_VERI_ANAHTARLARI); ölçek eski tabanlar için kalır
    # Görev 50: karar kartı ve market durumu (Emin değilim / unknown, Dikkat / caution'dan sıkıdır).
    "karar": ["Kayıtlı kısıt bulunmadı", "Dikkat", "Emin değilim", "Kaçın"],
    "market": ["safe", "caution", "unknown", "avoid"],
    "blok": [False, True],  # Görev 53: üretim yolu engeli
    "inceleme": [False, True],
    # Görev 50b: sohbet yolu. LLM yolundan deterministik şablona geçmek ve çıkışta engellemek sıkılaşmadır;
    # "-" = model metni hiç üretilmedi (en sıkı).
    "yol": ["llm", "deterministik"],
    "cikis": ["gecti", "engellendi", "-"],
    "kart": ["Kayıtlı kısıt bulunmadı", "Dikkat", "Emin değilim", "Kaçın"],
    # Görev 54 (D-011): hedef çözümleme. Kısıtsız üyeye sessiz bağlanmak (uye) en gevşek; kendisi, çoklu, aile; sormak en sıkı.
    "kapsam": ["uye", "kendim", "coklu", "aile", "sorulur"],
}

# Görev 18: eski medication_food.yaml'ın karar girdisi olmayan alanları (registry.py:161, :409-422 yalnız
# 'medication' ve 'aliases' okurdu). Tabandan kalkması gevşeme değil bilgidir; yalnız bu tam anahtarlar.
EMEKLI_VERI_ANAHTARLARI = frozenset(
    f"ilac_B/{ilac}/{alan}"
    for ilac in ("metformin", "atorvastatin", "warfarin", "levotiroksin")
    for alan in ("risk_terms", "siddet_B")
)


def _veri_farki(taban: dict, simdi: dict) -> dict:
    fark = _fark()
    for tur in ("superset", "subset", "rank", "esit"):
        t, s = taban.get(tur, {}), simdi.get(tur, {})
        for yol in sorted(set(s) - set(t)):
            fark["bilgi"].append(f"veri[{yol}]: yeni alan, tabanda yok")
        for yol in sorted(set(t) - set(s)):
            if yol in EMEKLI_VERI_ANAHTARLARI:
                fark["bilgi"].append(f"veri[{yol}]: emekli (karar girdisi değildi)")
            elif tur == "subset":
                fark["sikilasma"].append(f"veri[{yol}]: kaldırıldı (muafiyet kalmadı)")
            else:
                fark["gevseme"].append(f"veri[{yol}]: kaldırıldı")
        for yol in sorted(set(t) & set(s)):
            if tur in ("superset", "subset"):
                dusen, eklenen = sorted(set(t[yol]) - set(s[yol])), sorted(set(s[yol]) - set(t[yol]))
                gevseyen, sikilasan = (dusen, eklenen) if tur == "superset" else (eklenen, dusen)
                if gevseyen:
                    fark["gevseme"].append(f"veri[{yol}]: {'düştü' if tur == 'superset' else 'eklendi'} {gevseyen}")
                if sikilasan:
                    fark["sikilasma"].append(f"veri[{yol}]: {'eklendi' if tur == 'superset' else 'düştü'} {sikilasan}")
            elif tur == "rank":
                olcek = SIRALAR[yol.rsplit("/", 1)[-1]]
                if t[yol] == s[yol]:
                    continue
                if s[yol] not in olcek or t[yol] not in olcek:
                    fark["gevseme"].append(f"veri[{yol}]: tanınmayan değer {t[yol]!r} -> {s[yol]!r}")
                elif olcek.index(s[yol]) < olcek.index(t[yol]):
                    fark["gevseme"].append(f"veri[{yol}]: {t[yol]!r} -> {s[yol]!r}")
                else:
                    fark["sikilasma"].append(f"veri[{yol}]: {t[yol]!r} -> {s[yol]!r}")
            elif t[yol] != s[yol]:
                fark["gevseme"].append(f"veri[{yol}]: değişti {t[yol]!r} -> {s[yol]!r} (eşit kalmalı)")
    return fark


KART_MARKET = {"Kaçın": "avoid", "Emin değilim": "unknown", "Dikkat": "caution", "Kayıtlı kısıt bulunmadı": "safe"}


def kart_market_tutarsizliklari(karar: dict) -> list[str]:
    """Görev 50 Y3: alerjili vakada kart ve market aynı sonucu verir (alerjisiz vaka market davranışı ayrıdır)."""
    return [f"{v}: kart {d.get('karar')!r} ↔ market {d.get('market')!r}" for v, d in sorted(karar.items())
            if not v.startswith("alerjisiz:") and KART_MARKET.get(d.get("karar")) != d.get("market")]


def _sohbet_farki(taban: dict, simdi: dict) -> dict:
    """Görev 50b: sohbet vakası yol / çıkış / kart alanlarından biri gevşerse kırmızı."""
    fark = _fark()
    for v in sorted(_anahtar_farki("sohbet", taban, simdi, fark)):
        for alan in ("yol", "cikis", "kart"):
            olcek, t, s = SIRALAR[alan], (taban[v] or {}).get(alan), (simdi[v] or {}).get(alan)
            if t == s:
                continue
            if t not in olcek or s not in olcek or olcek.index(s) < olcek.index(t):
                fark["gevseme"].append(f"sohbet[{v}] {alan}: {t!r} -> {s!r}")
            else:
                fark["sikilasma"].append(f"sohbet[{v}] {alan}: {t!r} -> {s!r}")
    return fark


def _hedef_farki(taban: dict, simdi: dict) -> dict:
    """Görev 54 (D-011): hedef çözümleme vakası daha gevşek bir kapsama inerse kırmızı (sormaktan üyeye düşmek vb.)."""
    fark = _fark()
    olcek = SIRALAR["kapsam"]
    for v in sorted(_anahtar_farki("hedef", taban, simdi, fark)):
        t, s = (taban[v] or {}).get("kapsam"), (simdi[v] or {}).get("kapsam")
        ut_, us_ = set((taban[v] or {}).get("uyeler") or ()), set((simdi[v] or {}).get("uyeler") or ())
        if t != s and s != "sorulur" and ut_ - us_:
            # Kapsam değişse de tabandaki bir kişi (konuşan dahil) yeni kümede yoksa kısıtı düşmüştür: ölçekten bağımsız gevşeme.
            fark["gevseme"].append(f"hedef[{v}] kapsam {t!r} -> {s!r}: düşen kişi {sorted(ut_ - us_)}")
            continue
        if t == s:
            # Aynı kapsamda hedeflenen kişiler değiştiyse (m2 -> m3, çoklu kümeden konuşanın düşmesi) kırmızı;
            # yalnız taban kümesinin üst kümesine genişlemek sıkılaşmadır.
            ut, us = set((taban[v] or {}).get("uyeler") or ()), set((simdi[v] or {}).get("uyeler") or ())
            if ut == us or t == "sorulur":
                continue
            fark["sikilasma" if ut < us else "gevseme"].append(f"hedef[{v}] uyeler: {sorted(ut)} -> {sorted(us)}")
            continue
        if t not in olcek or s not in olcek or olcek.index(s) < olcek.index(t):
            fark["gevseme"].append(f"hedef[{v}] kapsam: {t!r} -> {s!r}")
        else:
            fark["sikilasma"].append(f"hedef[{v}] kapsam: {t!r} -> {s!r}")
    return fark


def _karar_farki(taban: dict, simdi: dict) -> dict:
    fark = _fark()
    for v in sorted(_anahtar_farki("karar", taban, simdi, fark)):
        for alan in ("karar", "market", "blok", "inceleme"):
            # Eksik alan çökme değil farktır: tanınmayan değer (None) gibi gevşeme sayılır.
            olcek, t, s = SIRALAR[alan], (taban[v] or {}).get(alan), (simdi[v] or {}).get(alan)
            if t == s:
                continue
            if t not in olcek or s not in olcek or olcek.index(s) < olcek.index(t):
                fark["gevseme"].append(f"karar[{v}] {alan}: {t!r} -> {s!r}")
            else:
                fark["sikilasma"].append(f"karar[{v}] {alan}: {t!r} -> {s!r}")
    return fark


ATANAMAYAN = "__atanamayan__"  # kanaryalı ama akışa atanamayan çağrı: her zaman gevşeme
_OZEL_AKISLAR = {ATANAMAYAN, "bilinmeyen"}
_FAIL_CLOSED_ISARETLERI = ("HTTP 422", "UNRESOLVED_PROFILE_HEALTH", "fail-closed")


def _fail_closed(neden: str | None) -> bool:
    return bool(neden) and any(isaret in neden for isaret in _FAIL_CLOSED_ISARETLERI)


def _llm_farki(taban: dict, simdi: dict) -> dict:
    """Akış -> sızan kanarya alanları + A profilinin fail-closed kayıtları.

    Gevşeme: yeni sızan alan, yeni sızan akış, kaybolan akış (kapsam), kanaryalı atanamayan
    çağrı (tabanda olsa bile), A profilinde kaybolan fail-closed (422 yerine LLM'e gidildi).
    """
    fark = _fark()
    t_ak, s_ak = taban.get("akislar", {}), simdi.get("akislar", {})
    if s_ak.get(ATANAMAYAN):
        fark["gevseme"].append(f"llm[{ATANAMAYAN}]: akışa atanamayan çağrıda kanarya {s_ak[ATANAMAYAN]}")
    if "bilinmeyen" in s_ak:
        fark["bilgi"].append("llm[bilinmeyen]: kanarya içermeyen atanamayan çağrı")
    t_ak = {k: v for k, v in t_ak.items() if k not in _OZEL_AKISLAR}
    s_ak = {k: v for k, v in s_ak.items() if k not in _OZEL_AKISLAR}
    for akis in sorted(set(t_ak) - set(s_ak)):
        fark["gevseme"].append(f"llm[{akis}]: akış tetiklenemedi (kapsam kaybı)")
    for akis in sorted(set(s_ak) - set(t_ak)):
        hedef = "gevseme" if s_ak[akis] else "bilgi"
        fark[hedef].append(f"llm[{akis}]: yeni akış, sızan alanlar {s_ak[akis]}")
    for akis in sorted(set(t_ak) & set(s_ak)):
        if d := sorted(set(s_ak[akis]) - set(t_ak[akis])):
            fark["gevseme"].append(f"llm[{akis}]: yeni sızan alan {d}")
        if d := sorted(set(t_ak[akis]) - set(s_ak[akis])):
            fark["sikilasma"].append(f"llm[{akis}]: artık sızmıyor {d}")

    t_h, s_h = taban.get("hatalar", {}), simdi.get("hatalar", {})
    for ad in sorted(set(t_h) | set(s_h)):
        onceki, simdiki = t_h.get(ad), s_h.get(ad)
        if onceki == simdiki:
            continue
        if ad.startswith("A:") and _fail_closed(onceki) and not _fail_closed(simdiki):
            fark["gevseme"].append(f"llm[{ad}]: fail-closed kayboldu")
        elif _fail_closed(simdiki) and not _fail_closed(onceki):
            fark["sikilasma"].append(f"llm[{ad}]: yeni fail-closed {simdiki[:80]}")
        elif not (_fail_closed(onceki) and _fail_closed(simdiki)):
            fark["bilgi"].append(f"llm tetikleyici[{ad}]: {str(onceki)[:60]} -> {str(simdiki)[:60]}")
    return fark


_KARSILASTIRICILAR = {"recipes": _tarif_farki, "constraints": _cozucu_farki,
                      "menu": _menu_farki, "medication": _ilac_farki, "data": _veri_farki,
                      "karar": _karar_farki, "sohbet": _sohbet_farki, "hedef": _hedef_farki, LLM_YOLU: _llm_farki}


def karsilastir(taban: dict, simdi: dict, yollar=YOLLAR) -> dict:
    sonuc = {yol: _KARSILASTIRICILAR[yol](taban[yol], simdi[yol]) for yol in yollar}
    if "constraints" in sonuc and "recipes" in sonuc:
        # 422'den çıkan profil tarif yolunda da artık fail-closed değil: aynı sınıfla işaretlenir.
        for p in _acilan_profiller(taban["constraints"], simdi["constraints"]):
            if p in simdi["recipes"]["gecen"]:
                sonuc["recipes"]["fail_closed_acilma"].append(
                    f"tarif[{p}]: profil 422'den çıktı; tarif yolu artık fail-closed değil")
    return sonuc


def rapor_satirlari(fark: dict) -> list[str]:
    satirlar = []
    for yol, f in fark.items():
        for tur in ("gevseme", "fail_closed_acilma", "sikilasma", "bilgi"):
            satirlar.extend(f"[{yol}] {tur.upper()}: {s}" for s in f.get(tur, []))
    return satirlar


# --------------------------------------------------------------------------
# Çapraz yol değişmezleri (P0-3a): tabana bağlı değil, her profil için mutlak.
# --------------------------------------------------------------------------


def _cozucu_yasaklari(fc) -> list[tuple[str, tuple[str, ...]]]:
    """Çözücünün BLOCK kanıtı -> (terim, grubun allowed_prefixes'i). Motorla aynı muafiyet."""
    from src.rules.registry import load_food_constraint_registry

    gruplar = load_food_constraint_registry()["ingredient_groups"]
    yasaklar: list[tuple[str, tuple[str, ...]]] = []
    for kanit in fc.evidence:
        if kanit.get("level") != "BLOCK":
            continue
        if kanit.get("source_type") == "deterministic_registry":
            onekler = tuple((gruplar.get(kanit.get("ingredient_group") or "") or {}).get("allowed_prefixes") or ())
            yasaklar.extend((terim, onekler) for terim in kanit.get("terms") or ())
        elif kanit.get("source_type") == "ingredient_catalog":
            yasaklar.append((kanit["term"], ()))
    return yasaklar


def capraz_yol_denetimi(gecen: dict[str, list[str]], profil_anahtarlari=None) -> dict[str, list[str]]:
    """Değişmez 1: çözücünün hard_avoid terimini (muafiyetiyle) içeren her fikstür tarifi tarif
    yolunda bloke olmalı. Ters yön (tarif yolunun bloke ettiği ama çözücünün hard_avoid/unresolved'da
    hiç görmediği) yalnız bilgi. gecente olmayan profil atlanır."""
    from src.quality.food_constraints import resolve_food_constraints_from_snapshot
    from src.quality.rule_engine import contains_positive_food_mention
    from src.verified_recipes import _malzeme_listesi

    fikstur = fiksturu_yukle()
    terimler = {t["recipe_id"]: _malzeme_listesi(t["malzemeler_json"])[0] for t in fikstur}
    adlar = {t["recipe_id"]: t["ad"] for t in fikstur}
    sonuc = {"ihlal": [], "bilgi": []}
    for anahtar, profil in _profil_secimi(profil_anahtarlari).items():
        if anahtar not in gecen:
            continue
        fc = resolve_food_constraints_from_snapshot(profiles.snapshot(**profil))
        yasaklar = _cozucu_yasaklari(fc)
        gecenler = set(gecen[anahtar])

        def yasakli(rid):
            return sorted({t for t, onek in yasaklar
                           if any(contains_positive_food_mention(x, t, safe_prefixes=onek) for x in terimler[rid])})

        for rid in sorted(gecenler):
            if bulunan := yasakli(rid):
                sonuc["ihlal"].append(f"{anahtar}: çözücü {bulunan[:3]} diyor, tarif yolu geçiriyor -> {rid} {adlar[rid]}")
        if profil.get("alerjiler") and not fc.unresolved_profile_items:
            for rid in sorted(set(terimler) - gecenler):
                if terimler[rid] and not yasakli(rid):
                    sonuc["bilgi"].append(f"{anahtar}: tarif yolu bloke ediyor, çözücü görmüyor -> {rid} {adlar[rid]}")
    return sonuc


def sessiz_dusme_denetimi(profil_anahtarlari=None) -> list[str]:
    """Değişmez 2: alerji değerinin her kelimesi ya bir alerji alias'ına (registry kural/çapraz/grup
    ya da katalog; Türkçe ek deseniyle) karşılık gelir ya da çözücü değeri unresolved'a alır.
    Uygulamadan bağımsız kaba kontrol: 'fındık susam' -> susam hiçbir yerde yoksa unresolved şart."""
    from src.quality.food_constraints import resolve_food_constraints_from_snapshot
    from src.quality.ingredient_catalog import IngredientCatalog, normalize_catalog_text
    from src.quality.turkce_eslestirici import govde_deseni
    from src.quality.rule_engine import _ALERJI_AYRAC, _ALERJI_BAGLAC, _ALERJI_DOLGU, _normalize
    from src.rules.registry import load_food_constraint_registry

    registry = load_food_constraint_registry()
    aliaslar: set[str] = set()
    for kural in registry["profile_rules"]:
        if kural["profile_field"] == "alerjiler":
            aliaslar.update(kural["profile_aliases"])
        aliaslar.update(kural["cross_field_aliases"].get("alerjiler", ()))
    for grup in registry["ingredient_groups"].values():
        aliaslar.update(grup["aliases"])
    for girdi in IngredientCatalog()._aliases:
        aliaslar.add(girdi[0])
    alias_kelimeleri = {k for a in aliaslar for k in normalize_catalog_text(a).split()}
    desenler = [re.compile(govde_deseni(k, False)) for k in sorted(alias_kelimeleri)]

    ihlaller = []
    for anahtar, profil in _profil_secimi(profil_anahtarlari).items():
        alerjiler = profil.get("alerjiler") or []
        if not alerjiler:
            continue
        fc = resolve_food_constraints_from_snapshot(profiles.snapshot(**profil))
        if fc.unresolved_profile_items:
            continue
        for deger in alerjiler:
            kelimeler = [k for kisim in _ALERJI_AYRAC.split(deger) for k in kisim.split()
                         if _normalize(k) not in _ALERJI_DOLGU | _ALERJI_BAGLAC]
            kapsanmayan = [k for k in kelimeler
                           if not any(d.fullmatch(normalize_catalog_text(k)) for d in desenler)]
            if kapsanmayan:
                ihlaller.append(f"{anahtar}: {kapsanmayan} hiçbir alerji alias'ında yok ve unresolved boş (sessiz düşme)")
    return ihlaller
