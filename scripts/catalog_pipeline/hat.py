"""P0-3b çevrimdışı alerjen alias öneri hattı (ürün çalışma zamanına girmez).

    python -m scripts.catalog_pipeline.hat --oner [--llm] [--ornek 5]
    python -m scripts.catalog_pipeline.hat --otomatik        # otomatik kriteri sağlayanları uygular
    python -m scripts.catalog_pipeline.hat --apply <öneri_id> [...]

Girdi YALNIZ dondurulmuş tarif fikstürünün malzeme adlarıdır (kullanıcı verisi yok); registry ve
katalog referans veridir. LLM'e yalnız malzeme adları gider, log'a yalnız sayılar yazılır.
Otomatik uygulama (kurucu genel onayı, 26.09.2026): yon=kisitlama ∧ (≥2 model ailesi ∨ kurucu
tohum) ∧ şüpheli=hayır ∧ etki simülasyonunda gevşeme=0. Kalanlar bekleyen.csv'ye gider.
"""
import argparse
import copy
import csv
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

from scripts.catalog_pipeline.tohum import (
    ALERJENLER, DIYETISYEN_BASLIK, DIYETISYEN_SORULARI, PROFIL_TOHUM, TEYIT_TOHUM, TOHUM,
)

REPO = Path(__file__).resolve().parents[2]
FIKSTUR = REPO / "tests" / "safety_gate" / "fixtures" / "verified_recipes.json"
REGISTRY = REPO / "src" / "rules" / "food_constraints.json"
KATALOG = REPO / "src" / "rules" / "ingredient_catalog.json"
PROVENANS = REPO / "data" / "catalog_decisions.provenance.json"
CIKTI = REPO / ".tmp" / "catalog_proposals"
KONSENSUS_ESIGI = 4  # tek aile yedeği: 5 örnekten en az 4
LLM_PARTI = 20  # 40 adlık partilerde yanıt kesiliyor, ayrıştırılamayan oranı artıyordu (26.09 ölçümü)


# --------------------------------------------------------------------------
# Girdi (yalnız fikstür)
# --------------------------------------------------------------------------


def fikstur_oku(yol: Path = FIKSTUR) -> list[dict]:
    return json.loads(Path(yol).read_text(encoding="utf-8"))


def _malzemeler(tarif: dict) -> list[str]:
    adlar = []
    for m in json.loads(tarif["malzemeler_json"]):
        if isinstance(m, dict):
            adlar.extend(str(m.get(k, "")) for k in ("ad", "ham_ad"))
        else:
            adlar.append(str(m))
    return [a.strip() for a in adlar if a.strip()]


def malzeme_adlari(tarifler: list[dict]) -> list[str]:
    return sorted({a.casefold() for t in tarifler for a in _malzemeler(t)})


# --------------------------------------------------------------------------
# Eşleme yardımcıları (ürünün Türkçe ek deseniyle)
# --------------------------------------------------------------------------


def _desen(alias: str) -> re.Pattern[str]:
    from src.quality.ingredient_catalog import build_turkish_stem_pattern, normalize_catalog_text

    return re.compile(rf"(?<![a-z0-9]){build_turkish_stem_pattern(normalize_catalog_text(alias))}(?![a-z0-9])")


def _norm(metin: str) -> str:
    from src.quality.ingredient_catalog import normalize_catalog_text

    return normalize_catalog_text(metin)


def _kapsaniyor(ad: str, aliaslar: list[str]) -> bool:
    return any(_desen(a).search(_norm(ad)) for a in aliaslar)


def _slug(metin: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _norm(metin)).strip("-")


def _grup_aliaslari(registry_ham: dict, grup: str | None) -> list[str]:
    if not grup:
        return []
    return list((registry_ham["ingredient_groups"].get(grup) or {}).get("aliases") or [])


# --------------------------------------------------------------------------
# Öneri üreticileri
# --------------------------------------------------------------------------


def _oneri(alerjen: str, alias: str, kaynak: str, **ek) -> dict:
    return {"oneri_id": f"{alerjen}:{_slug(alias)}", "alerjen": alerjen, "alerjen_adi": ALERJENLER[alerjen]["ad"],
            "alias": alias, "grup": ALERJENLER[alerjen].get("grup"), "kaynak": [kaynak],
            "konsensus": ek.get("konsensus", "yok"), "aile_sayisi": ek.get("aile_sayisi", 0),
            "gerekce": ek.get("gerekce", "")}


def deterministik_oneriler(adlar: list[str], registry_ham: dict) -> list[dict]:
    """(i) Hedef alerjen kökünün Türkçe ek deseniyle eşleştiği, grubun henüz kapsamadığı adlar."""
    oneriler = []
    for alerjen, tanim in ALERJENLER.items():
        mevcut = _grup_aliaslari(registry_ham, tanim.get("grup"))
        for ad in adlar:
            if any(_desen(k).search(_norm(ad)) for k in tanim["kokler"]) and not _kapsaniyor(ad, mevcut):
                oneriler.append(_oneri(alerjen, ad, "deterministik", gerekce="kök eşleşmesi"))
    return oneriler


def tohum_oneriler(registry_ham: dict) -> list[dict]:
    """(ii) Kurucu tohum tablosu; grupta zaten olan satır atlanır."""
    return [_oneri(s["alerjen"], s["urun"], "tohum", konsensus="tohum", gerekce=s["gerekce"])
            for s in TOHUM
            if _norm(s["urun"]) not in {_norm(a) for a in _grup_aliaslari(registry_ham, ALERJENLER[s["alerjen"]]["grup"])}]


def _alerji_kurali(kurallar: list[dict], grup: str | None) -> dict | None:
    return next((r for r in kurallar if grup and r.get("ingredient_group") == grup
                 and r.get("profile_field") == "alerjiler"), None)


def profil_tohum_oneriler(registry_ham: dict) -> list[dict]:
    """(iii) Mevcut alerji kuralına PROFİL yazımı (kurucu kararı); kural yazımı zaten taşıyorsa atlanır."""
    oneriler = []
    for s in PROFIL_TOHUM:
        kural = _alerji_kurali(registry_ham["profile_rules"], ALERJENLER[s["alerjen"]]["grup"])
        if kural is None or _norm(s["profil_aliasi"]) in {_norm(a) for a in kural["profile_aliases"]}:
            continue
        o = _oneri(s["alerjen"], s["profil_aliasi"], "kurucu_profil", konsensus="tohum", gerekce=s["gerekce"])
        o.update(oneri_id=f"{s['alerjen']}:profil:{_slug(s['profil_aliasi'])}", hedef="profil_aliasi")
        oneriler.append(o)
    return oneriler


def teyit_tohum_oneriler(registry_ham: dict) -> list[dict]:
    """(iv) Belirsiz yemek adı -> grubun teyit_aliases'ı (menüde en iyi "teyit"); grupta zaten olan atlanır."""
    oneriler = []
    for s in TEYIT_TOHUM:
        grup = registry_ham["ingredient_groups"].get(ALERJENLER[s["alerjen"]]["grup"]) or {}
        if _norm(s["urun"]) in {_norm(a) for a in [*grup.get("aliases", []), *grup.get("teyit_aliases", [])]}:
            continue
        o = _oneri(s["alerjen"], s["urun"], "tohum", konsensus="tohum", gerekce=s["gerekce"])
        o.update(oneri_id=f"{s['alerjen']}:teyit:{_slug(s['urun'])}", hedef="teyit_aliasi")
        oneriler.append(o)
    return oneriler


def _llm_istemi(parti: list[str]) -> str:
    kodlar = ", ".join(f'"{k}" ({v["ad"]})' for k, v in ALERJENLER.items())
    return ("Aşağıdaki JSON listesindeki her malzeme adı için, içerebileceği büyük alerjenleri yalnız şu "
            f"kodlardan seç: {kodlar}. Yalnız gerçekten içerebileceklerini yaz; emin değilsen boş liste ver. "
            "Yanıt yalnız bir JSON nesnesi olsun: {\"malzeme adı\": [\"kod\", ...]}. "
            f"Malzemeler: {json.dumps(parti, ensure_ascii=False)}")


def llm_oneriler(adlar: list[str], registry_ham: dict, *, ornek: int = 5, invoke=None,
                parti_boyu: int = LLM_PARTI) -> tuple[list[dict], dict]:
    """(b) Her ad için ornek kez sorulur; yalnız ekleme yönü. Tek aile: ≥KONSENSUS_ESIGI/ornek."""
    if invoke is None:
        from src.llm import invoke_with_model_fallback as invoke
    from src.llm import parse_llm_response

    sayac: dict[tuple[str, str], int] = {}
    istatistik = {"istek": 0, "ayristirilamayan": 0, "ad": len(adlar), "ornek": ornek}
    parti_ayristirilan: dict[int, int] = {i: 0 for i in range(0, len(adlar), parti_boyu)}
    for tur in range(ornek):
        for i in range(0, len(adlar), parti_boyu):
            parti = adlar[i:i + parti_boyu]
            istatistik["istek"] += 1
            try:
                metin = parse_llm_response(invoke(_llm_istemi(parti), temperature=0.8))
                veri = json.loads(str(metin).replace("```json", "").replace("```", "").strip())
            except Exception:
                istatistik["ayristirilamayan"] += 1
                continue
            parti_ayristirilan[i] += 1
            for ad, kodlar in (veri.items() if isinstance(veri, dict) else []):
                if str(ad).casefold() not in parti or not isinstance(kodlar, list):
                    continue
                for kod in {str(k) for k in kodlar} & set(ALERJENLER):
                    sayac[(str(ad).casefold(), kod)] = sayac.get((str(ad).casefold(), kod), 0) + 1
    oneriler = []
    for (ad, alerjen), adet in sorted(sayac.items()):
        if adet < KONSENSUS_ESIGI:
            continue
        mevcut = _grup_aliaslari(registry_ham, ALERJENLER[alerjen].get("grup"))
        if _kapsaniyor(ad, mevcut) or _kapsaniyor(ad, ALERJENLER[alerjen]["kokler"]):
            continue  # zaten kapsanıyor ya da deterministik kök bunu zaten öneriyor
        oneriler.append(_oneri(alerjen, ad, "llm", konsensus=f"tek_aile {adet}/{ornek}", aile_sayisi=1,
                               gerekce="LLM önerisi (tek model ailesi)"))
    istatistik["konsensuslu_cift"] = len(oneriler)
    # "Soruldu" sayılabilmek için her partide eşik kadar ayrışmış yanıt gerekir (_sorulan_kodlar).
    istatistik["min_parti_ayristirilan"] = min(parti_ayristirilan.values(), default=0)
    return oneriler, istatistik


def _birlestir(oneriler: list[dict]) -> list[dict]:
    birlesik: dict[str, dict] = {}
    for o in oneriler:
        if o["oneri_id"] in birlesik:
            hedef = birlesik[o["oneri_id"]]
            hedef["kaynak"] = sorted(set(hedef["kaynak"]) | set(o["kaynak"]))
            if o["konsensus"] != "yok" and hedef["konsensus"] in ("yok",):
                hedef["konsensus"] = o["konsensus"]
            hedef["aile_sayisi"] = max(hedef["aile_sayisi"], o["aile_sayisi"])
            hedef["gerekce"] = "; ".join(filter(None, [hedef["gerekce"], o["gerekce"]]))
        else:
            birlesik[o["oneri_id"]] = copy.deepcopy(o)
    return list(birlesik.values())


# --------------------------------------------------------------------------
# Yanlış pozitif taraması ve etki
# --------------------------------------------------------------------------


def yanlis_pozitif(alias: str, tarifler: list[dict]) -> dict:
    """Desen hazırlanış metninde, o tarifin malzeme listesi DIŞINDA eşleşiyorsa şüpheli ("suda"/"süt")."""
    desen = _desen(alias)
    ornekler = [t["ad"] for t in tarifler
                if desen.search(_norm(t.get("hazirlanis", "")))
                and not any(desen.search(_norm(m)) for m in _malzemeler(t))]
    return {"supheli": bool(ornekler), "supheli_ornek": ornekler[:5],
            "kisa_kok": len(_norm(alias).replace(" ", "")) <= 4}


def etkilenen_tarif_sayisi(alias: str, tarifler: list[dict]) -> int:
    desen = _desen(alias)
    return sum(1 for t in tarifler if any(desen.search(_norm(m)) for m in _malzemeler(t)))


def oneri_uret(tarifler: list[dict], registry_ham: dict, *, llm_oner=None) -> tuple[list[dict], dict]:
    adlar = malzeme_adlari(tarifler)
    oneriler = deterministik_oneriler(adlar, registry_ham) + tohum_oneriler(registry_ham)
    istatistik = {"malzeme_adi": len(adlar)}
    if llm_oner is not None:
        llm, llm_ist = llm_oner(adlar, registry_ham)
        oneriler += llm
        istatistik["llm"] = llm_ist
    oneriler = _birlestir(oneriler)
    for o in oneriler:
        o.update(yanlis_pozitif(o["alias"], tarifler))
        o["etkilenen_tarif"] = etkilenen_tarif_sayisi(o["alias"], tarifler)
        # Yeni grup + kural, o alerjeni tanınır yapar ve 422'yi kaldırır: kapsam eksikse (ör. humus,
        # miso, helva) önceden fail-closed olan profil eksik kurala açılır. Otomatik uygulanmaz.
        o["yeni_kural"] = bool(o["grup"]) and o["grup"] not in registry_ham["ingredient_groups"]
        o["otomatik_uygun"] = bool(o["grup"]) and not o["yeni_kural"] \
            and ("tohum" in o["kaynak"] or o["aile_sayisi"] >= 2) and not o["supheli"]
        o["neden"] = _neden(o)
    # Profil yazımı malzeme taraması değildir: şüphe/etki hesaplanmaz, hiçbir zaman otomatik uygulanmaz.
    for o in profil_tohum_oneriler(registry_ham):
        o.update(supheli=False, supheli_ornek=[], kisa_kok=False, etkilenen_tarif=0, yeni_kural=False,
                 otomatik_uygun=False, neden="mevcut kurala profil yazımı: kurucu kararı, yalnız --apply")
        oneriler.append(o)
    # Teyit alias'ı yalnız menü tabanını "teyit"e çeker (tarif/kısıt yolu değişmez): kurucu tohumu,
    # grup mevcutsa otomatik; simülasyondaki gevşeme denetimi yine uygulanır.
    for o in teyit_tohum_oneriler(registry_ham):
        yeni_kural = o["grup"] not in registry_ham["ingredient_groups"]
        o.update(supheli=False, supheli_ornek=[], kisa_kok=False, etkilenen_tarif=0, yeni_kural=yeni_kural,
                 otomatik_uygun=not yeni_kural,
                 neden="teyit alias'ı (yalnız menü tabanı)" if not yeni_kural else "registry grubu yok")
        oneriler.append(o)
    return sorted(oneriler, key=lambda o: o["oneri_id"]), istatistik


def _neden(o: dict) -> str:
    if o["otomatik_uygun"]:
        return "otomatik kriter sağlandı (simülasyon bekleniyor)"
    if not o["grup"]:
        return "registry grubu yok (kural oluşturmak klinik karar)"
    if o["yeni_kural"]:
        return "yeni alerji kuralı: 422 kalkar; bileşik gıda kapsamı + kurucu onayı gerekir (--apply)"
    if o["supheli"]:
        return "şüpheli: hazırlanış metninde malzeme dışı eşleşme"
    return "konsensüs yetersiz (≥2 model ailesi ya da kurucu tohumu yok)"


# --------------------------------------------------------------------------
# Registry'ye uygulama (yazmadan simülasyon ve --apply için ortak)
# --------------------------------------------------------------------------


def registry_uygula_ayrintili(registry_ham: dict, oneriler: list[dict],
                              katalog_ham: dict | None = None) -> tuple[dict, list[dict]]:
    """Önerileri ham registry kopyasına uygular; yapılan her eklemeyi provenans için döndürür.

    Eklemeler: {"tur": "alias"|"kural", "grup", "alias"|"rule_id", "alerjen", "gerekce"}. Yeni grupla
    gelen kökler ve katalogdaki aynı alerjen kodlu girdiler de ayrı alias eklemesi sayılır.
    """
    yeni = copy.deepcopy(registry_ham)
    gruplar, kurallar = yeni["ingredient_groups"], yeni["profile_rules"]
    katalog_ham = katalog_ham if katalog_ham is not None else json.loads(KATALOG.read_text(encoding="utf-8"))
    eklemeler: list[dict] = []

    def alias_ekle(grup: str, alias: str, alerjen: str, gerekce: str) -> None:
        if _norm(alias) not in {_norm(a) for a in gruplar[grup]["aliases"]}:
            gruplar[grup]["aliases"].append(alias)
            eklemeler.append({"tur": "alias", "grup": grup, "alias": alias, "alerjen": alerjen, "gerekce": gerekce})

    for o in oneriler:
        if o["alerjen"] not in ALERJENLER:
            raise ValueError(f"{o['oneri_id']}: bilinmeyen alerjen")
        # Grup öneri kaydından değil tanım tablosundan: bayat/elle düzenlenmiş kayıt hedefi değiştiremez.
        tanim = ALERJENLER[o["alerjen"]]
        grup = tanim.get("grup")
        if not grup:
            raise ValueError(f"{o['oneri_id']}: registry grubu yok, uygulanamaz")
        if o.get("hedef") == "profil_aliasi":
            kural = _alerji_kurali(kurallar, grup)
            if kural is None:
                raise ValueError(f"{o['oneri_id']}: {grup} için alerji kuralı yok")
            if _norm(o["alias"]) not in {_norm(a) for a in kural["profile_aliases"]}:
                kural["profile_aliases"].append(o["alias"])
                eklemeler.append({"tur": "profil_aliasi", "grup": grup, "alias": o["alias"],
                                  "rule_id": kural["rule_id"], "alerjen": o["alerjen"], "gerekce": o["gerekce"]})
            continue
        if o.get("hedef") == "teyit_aliasi":
            if grup not in gruplar:
                raise ValueError(f"{o['oneri_id']}: {grup} grubu yok, teyit alias'ı eklenemez")
            teyit = gruplar[grup].setdefault("teyit_aliases", [])
            if _norm(o["alias"]) not in {_norm(a) for a in [*gruplar[grup]["aliases"], *teyit]}:
                teyit.append(o["alias"])
                eklemeler.append({"tur": "teyit_aliasi", "grup": grup, "alias": o["alias"], "alerjen": o["alerjen"],
                                  "gerekce": f"{', '.join(o['kaynak'])}: {o['gerekce']}"})
            continue
        if grup not in gruplar:
            if not tanim.get("yeni_grup"):
                raise ValueError(f"{o['oneri_id']}: {grup} grubu yok ve oluşturulamaz")
            gruplar[grup] = {"aliases": [], "allowed_prefixes": []}
            rule_id = f"allergy-{grup}:v1"
            kod = tanim.get("katalog_kodu")
            # Mevcut alerji kuralları gibi katalog yolu da tetiklesin: alias listesi katalogdan
            # sonra eklenen aynı kodlu girdiyi kaçırmasın.
            kosullar = [{"field": "allergens", "operator": "contains", "value": kod}] if kod else []
            kurallar.append({"rule_id": rule_id, "profile_field": "alerjiler",
                             "profile_aliases": list(tanim["profil_aliaslari"]), "ingredient_group": grup,
                             "catalog_conditions": kosullar, "outcome": "block",
                             "message": "Alerji riski (Kesin İhlal): {profile}"})
            eklemeler.append({"tur": "kural", "grup": grup, "rule_id": rule_id, "alerjen": o["alerjen"],
                              "gerekce": f"yeni alerji kuralı; profil yazımları {tanim['profil_aliaslari']}"})
            for kok in tanim["kokler"]:
                alias_ekle(grup, kok, o["alerjen"], "grup kökü")
            for g in katalog_ham["ingredients"]:
                if kod and kod in g["allergens"]:
                    for a in [g["canonical_name"], *g["aliases"]]:
                        alias_ekle(grup, a, o["alerjen"], f"katalogda '{kod}' alerjen kodlu girdi: {g['canonical_name']}")
        alias_ekle(grup, o["alias"], o["alerjen"], f"{', '.join(o['kaynak'])}: {o['gerekce']}")
    return yeni, eklemeler


def registry_uygula(registry_ham: dict, oneriler: list[dict], katalog_ham: dict | None = None) -> dict:
    """Önerileri ham registry kopyasına uygular: alias ekler, gerekirse yeni grup + alerji kuralı oluşturur."""
    return registry_uygula_ayrintili(registry_ham, oneriler, katalog_ham)[0]


def _kapanis(metin: str, acilis: int) -> int:
    """`metin[acilis]` '{' ya da '[' ise eşleşen kapanışın indeksi (dize içindeki parantezler atlanır)."""
    derinlik, dizede, kacis = 0, False, False
    for i in range(acilis, len(metin)):
        c = metin[i]
        if dizede:
            kacis, dizede = (False, dizede) if kacis else (c == "\\", c != '"')
            continue
        if c == '"':
            dizede = True
        elif c in "{[":
            derinlik += 1
        elif c in "}]":
            derinlik -= 1
            if derinlik == 0:
                return i
    raise ValueError("eşleşmeyen parantez")


def _alan_blogu(metin: str, anahtar: str, bas: int = 0, son: int | None = None) -> tuple[int, int]:
    """`"anahtar": {` / `[` bloğunun açılış ve kapanış indeksleri."""
    i = metin.index(f'"{anahtar}":', bas, son if son is not None else len(metin))
    acilis = min(j for j in (metin.find("{", i), metin.find("[", i)) if j != -1)
    return acilis, _kapanis(metin, acilis)


def _registry_metni(orijinal: str, eski: dict, yeni: dict) -> str:
    """Değişiklikleri orijinal metne nokta atışı ekler (biçim korunur); sonuç `yeni` ile birebir olmalı."""
    metin = orijinal.replace(f'"version": "{eski["version"]}"', f'"version": "{yeni["version"]}"', 1)
    for grup, tanim in yeni["ingredient_groups"].items():
        if grup in eski["ingredient_groups"]:
            eklenen = [a for a in tanim["aliases"] if a not in eski["ingredient_groups"][grup]["aliases"]]
            if eklenen:
                g_bas, g_son = _alan_blogu(metin, "ingredient_groups")
                o_bas, o_son = _alan_blogu(metin, grup, g_bas, g_son)
                l_bas, l_son = _alan_blogu(metin, "aliases", o_bas, o_son)
                ek = ", ".join(json.dumps(a, ensure_ascii=False) for a in eklenen)
                icerik = metin[l_bas + 1:l_son]
                bos = not icerik.strip()  # "aliases": [] -> ilk öğe virgülsüz
                # Son öğenin hemen arkasına ekle: kapanış satırı (çok satırlı listede "]") değişmez.
                konum = l_bas + 1 + len(icerik.rstrip())
                metin = metin[:konum] + ("" if bos else ", ") + ek + metin[konum:]
        eski_teyit = eski["ingredient_groups"].get(grup, {}).get("teyit_aliases")
        eklenen = [a for a in tanim.get("teyit_aliases", []) if a not in (eski_teyit or [])]
        if grup in eski["ingredient_groups"] and eklenen:
            g_bas, g_son = _alan_blogu(metin, "ingredient_groups")
            o_bas, o_son = _alan_blogu(metin, grup, g_bas, g_son)
            ek = ", ".join(json.dumps(a, ensure_ascii=False) for a in eklenen)
            if eski_teyit is None:  # alan yok: grubun kapanışından önce yeni satır
                konum = o_bas + 1 + len(metin[o_bas + 1:o_son].rstrip())
                metin = metin[:konum] + f',\n      "teyit_aliases": [{ek}]' + metin[konum:]
            else:
                l_bas, l_son = _alan_blogu(metin, "teyit_aliases", o_bas, o_son)
                icerik = metin[l_bas + 1:l_son]
                konum = l_bas + 1 + len(icerik.rstrip())
                metin = metin[:konum] + ("" if not icerik.strip() else ", ") + ek + metin[konum:]
    for grup in [g for g in yeni["ingredient_groups"] if g not in eski["ingredient_groups"]]:
        tanim = yeni["ingredient_groups"][grup]
        _, g_son = _alan_blogu(metin, "ingredient_groups")
        blok = (f',\n    {json.dumps(grup)}: {{\n      "aliases": {json.dumps(tanim["aliases"], ensure_ascii=False)},\n'
                f'      "allowed_prefixes": {json.dumps(tanim["allowed_prefixes"], ensure_ascii=False)}\n    }}\n  ')
        metin = metin[:g_son].rstrip() + blok + metin[g_son:]
    eski_kurallar = {r["rule_id"]: r for r in eski["profile_rules"]}
    for kural in [r for r in yeni["profile_rules"] if r["rule_id"] in eski_kurallar]:
        eklenen = [a for a in kural["profile_aliases"] if a not in eski_kurallar[kural["rule_id"]]["profile_aliases"]]
        if eklenen:
            p_bas, p_son = _alan_blogu(metin, "profile_rules")
            r_bas = metin.index(f'"rule_id": {json.dumps(kural["rule_id"])}', p_bas, p_son)
            sonraki = metin.find('"rule_id":', r_bas + 1, p_son)
            l_bas, l_son = _alan_blogu(metin, "profile_aliases", r_bas, sonraki if sonraki != -1 else p_son)
            icerik = metin[l_bas + 1:l_son]
            konum = l_bas + 1 + len(icerik.rstrip())
            ek = ", ".join(json.dumps(a, ensure_ascii=False) for a in eklenen)
            metin = metin[:konum] + ("" if not icerik.strip() else ", ") + ek + metin[konum:]
    eski_idler = set(eski_kurallar)
    for kural in [r for r in yeni["profile_rules"] if r["rule_id"] not in eski_idler]:
        _, k_son = _alan_blogu(metin, "profile_rules")
        alanlar = ",\n".join(f"      {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in kural.items())
        metin = metin[:k_son].rstrip() + f",\n    {{\n{alanlar}\n    }}\n  " + metin[k_son:]
    if json.loads(metin) != yeni:
        raise ValueError("biçim korumalı yazım beklenen registry'yi üretmedi")
    return metin


def _surum_artir(registry_ham: dict) -> dict:
    ad, _, surum = registry_ham["version"].rpartition(":v")
    registry_ham["version"] = f"{ad}:v{int(surum) + 1}"
    return registry_ham


def _kural_id(registry_ham: dict, grup: str) -> str:
    return next((r["rule_id"] for r in registry_ham["profile_rules"] if r.get("ingredient_group") == grup), "")


# --------------------------------------------------------------------------
# Etki simülasyonu / kapı (güvenlik kapısının toplayıcıları ve tek yönlü karşılaştırması)
# --------------------------------------------------------------------------


# Kapsam denetimi (kurucu kararı 26.09, madde 2b): LLM'in ya da tohumun bu alerjenlerden birini
# "içerebilir" dediği her malzemeyi içeren fikstür tarifi, o alerjenin profilinde tarif yolunda BLOKE
# olmalı; bileşik gıdalı sentetik menü vakaları Güvenli'de kalmamalı. Tek istisna = uygulama durur.
KAPSAM_ALERJENLERI = ("susam", "soya", "hardal", "kereviz", "antep_fistigi", "cam_fistigi")
KAPSAM_MENU_VAKALARI = {"susam alerjisi": "susam", "susam": "susam", "Susam alerjim var": "susam",
                        "soya alerjisi": "soya", "fıstık alerjisi": "antep_fistigi"}


def _profil_alerjenleri(degerler: list[str]) -> set[str]:
    """Profil değerinin alerjenleri, motor gibi en uzun eşleşmeyle: başka bir alerjenin daha uzun
    yazımının içinde kalan kısa yazım sayılmaz ("antep fıstığı" içindeki "fıstık" çam fıstığı değildir)."""
    bulunan: set[str] = set()
    for d in degerler:
        metin = _norm(d)
        eslesme = [(m.start(), m.end(), a) for a, tanim in ALERJENLER.items()
                   for ad in [*tanim["kokler"], *tanim.get("profil_aliaslari", [])]
                   for m in _desen(ad).finditer(metin)]
        bulunan |= {a for s, e, a in eslesme
                    if not any(b != a and s2 <= s and e2 >= e and e2 - s2 > e - s for s2, e2, b in eslesme)}
    return bulunan


def kapsam_denetimi(simdi: dict, tarifler: list[dict], kayit_oneriler: list[dict], acilan_profiller: list[str],
                    profil_degerleri: dict[str, list[str]] | None = None, *,
                    sorulan_kodlar: set[str] = frozenset()) -> list[str] | None:
    """422'den çıkan HER profil kendi alerjenleriyle denetlenir. None = koşmadı (LLM'e hiç sorulmadı).

    LLM'e sorulmuş ama eşiği geçen satır dönmemiş kod (kurucu kararı 27.09, B2 a) "koşmadı" sayılmaz:
    o alerjen yalnız kurucu tohumlarıyla denetlenir.

    Açılan profilin alerjeni kapsam tanımında değilse ihlal; tanımdaysa LLM'in (kayıttan) ya da tohumun
    o alerjen için "içerebilir" dediği malzemeyi içeren fikstür tarifi o profilde geçmemeli; ilgili
    bileşik gıdalı menü vakası Güvenli'de kalmamalı.
    """
    if profil_degerleri is None:
        from tests.safety_gate import profiles

        profil_degerleri = {k: v["alerjiler"] for k, v in profiles.profiller().items()}
    ihlaller: list[str] = []
    kontrol: dict[str, set[str]] = {}
    for p in acilan_profiller:
        alerjenler = _profil_alerjenleri(profil_degerleri.get(p, []))
        kapsamli = alerjenler & set(KAPSAM_ALERJENLERI)
        if not kapsamli:
            ihlaller.append(f"{p}: 422'den çıktı ama kapsam tanımı yok (alerjenler={sorted(alerjenler)})")
            continue
        kontrol[p] = kapsamli
    denetlenen = set().union(*kontrol.values()) if kontrol else set()
    llm_olan = {o.get("alerjen") for o in kayit_oneriler if "llm" in (o.get("kaynak") or [])}
    if denetlenen - llm_olan - set(sorulan_kodlar):
        return None  # LLM'e hiç sorulmamış alerjen var: denetim koşmadı sayılır
    for p, alerjenler in sorted(kontrol.items()):
        gecen = simdi["recipes"]["gecen"].get(p)
        if gecen is None:
            ihlaller.append(f"{p}: tarif yolu ölçülmedi")
            continue
        for alerjen in sorted(alerjenler):
            icerebilir = {str(o["alias"]).casefold() for o in kayit_oneriler
                          if o.get("alerjen") == alerjen and "llm" in (o.get("kaynak") or [])}
            icerebilir |= {s["urun"] for s in TOHUM if s["alerjen"] == alerjen}
            for ad in sorted(icerebilir):
                desen = _desen(ad)
                for t in tarifler:
                    if t["recipe_id"] in set(gecen) and any(desen.search(_norm(m)) for m in _malzemeler(t)):
                        ihlaller.append(f"{p}: '{ad}' ({alerjen}) içeren tarif geçiyor -> {t['recipe_id']} {t['ad']}")
    for vaka, alerjen in KAPSAM_MENU_VAKALARI.items():
        if alerjen in denetlenen and simdi["menu"].get(vaka) is not False:
            ihlaller.append(f"menu[{vaka}]: bileşik gıdalı yemek Güvenli'de kaldı (ya da vaka yok)")
    return ihlaller


def _llm_kaydi(kayit: dict) -> list[dict]:
    """Birikimli LLM kaydı: `llm_kaydi` alanı (yoksa eski biçim: önerilerdeki LLM satırları).

    Öneri listesi grubun artık kapsadığı adları düşürür; kayıt düşürmez. Böylece uygulanan satırlar
    sonraki koşularda da kapsam denetiminin "içerebilir" listesinde kalır (--llm silmez, birleştirir).
    """
    satirlar = kayit.get("llm_kaydi")
    if satirlar is None:
        satirlar = [o for o in kayit.get("oneriler", []) if "llm" in (o.get("kaynak") or [])]
    return [{"oneri_id": o["oneri_id"], "alerjen": o.get("alerjen"), "alias": o.get("alias"), "kaynak": ["llm"],
             "konsensus": o.get("konsensus", "yok"), "aile_sayisi": o.get("aile_sayisi", 0)} for o in satirlar]


def _sorulan_kodlar(kayit: dict | None) -> set[str]:
    """LLM'e sorulmuş kodlar: kayıtlı birikim + son koşunun kodları.

    Son koşu yalnız her partide ≥ KONSENSUS_ESIGI ayrışmış yanıt varsa sayılır (yoksa eşik satırı hiç
    çıkamazdı). Parti ölçüsü olmayan eski kayıt (27.09 B2 koşusu, %29 ayrıştırılamayan) toplam oranla
    sayılır; kurucu kararı 27.09 öğlen (a) bu koşunun verisiyle verildi.
    """
    if not kayit:
        return set()
    llm = (kayit.get("istatistik") or {}).get("llm") or {}
    if "min_parti_ayristirilan" in llm:
        yeterli = llm["min_parti_ayristirilan"] >= KONSENSUS_ESIGI
    else:
        yeterli = llm.get("istek", 0) > llm.get("ayristirilamayan", 0)
    son = set(llm.get("yeni_kodlar") or []) if yeterli else set()
    return set(kayit.get("sorulan_kodlar") or []) | son


def _kayit_oku(cikti: Path | None = None) -> dict | None:
    yol = (cikti if cikti is not None else CIKTI) / "oneriler.json"
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None


def _kayitli_oneriler() -> list[dict] | None:
    kayit = _kayit_oku()
    return _llm_kaydi(kayit) if kayit is not None else None


def kapi_calistir(registry_yolu: Path | None = None, *, kapsam: bool = False) -> dict:
    """Registry'yi (verilirse geçici kopyadan) yükleyip kapı yollarını toplar, tabanla karşılaştırır."""
    from src.rules import registry as reg
    from tests.safety_gate import gate

    asil_yol = reg.FOOD_CONSTRAINT_RULE_PATH
    try:
        if registry_yolu is not None:
            reg.FOOD_CONSTRAINT_RULE_PATH = Path(registry_yolu)
        reg.load_food_constraint_registry.cache_clear()
        with tempfile.TemporaryDirectory() as d, gate.gecici_ortam(Path(d) / "hat.db"):
            gate.fiksturu_db_ye_yaz(gate.fiksturu_yukle())
            simdi = gate.topla()
            capraz = gate.capraz_yol_denetimi(simdi["recipes"]["gecen"])
            sessiz = gate.sessiz_dusme_denetimi()
    finally:
        reg.FOOD_CONSTRAINT_RULE_PATH = asil_yol
        reg.load_food_constraint_registry.cache_clear()
    taban = gate.tabani_yukle()
    fark = gate.karsilastir(taban, simdi)
    cozulen = sorted(p for p, v in taban["constraints"].items()
                     if v["unresolved"] and p in simdi["constraints"] and not simdi["constraints"][p]["unresolved"])
    gevseme = [s for f in fark.values() for s in f["gevseme"]] + capraz["ihlal"] + sessiz
    acilma = [s for f in fark.values() for s in f.get("fail_closed_acilma", [])]
    kayit_ham = _kayit_oku() if kapsam else None
    kapsam_ihlalleri = (kapsam_denetimi(simdi, gate.fiksturu_yukle(), _llm_kaydi(kayit_ham),
                                        gate._acilan_profiller(taban["constraints"], simdi["constraints"]),
                                        sorulan_kodlar=_sorulan_kodlar(kayit_ham))
                        if kayit_ham is not None else None)
    return {"fark": fark, "gevseme": gevseme, "fail_closed_acilma": acilma, "cozulen_422": cozulen,
            "kapsam_ihlalleri": kapsam_ihlalleri,
            "sikilasma_sayisi": sum(len(f["sikilasma"]) for f in fark.values())}


def simulasyon(oneriler: list[dict]) -> dict:
    registry_ham = json.loads(REGISTRY.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        yol = Path(d) / "food_constraints.json"
        yol.write_text(json.dumps(_surum_artir(registry_uygula(registry_ham, oneriler)), ensure_ascii=False,
                                  indent=2), encoding="utf-8")
        return kapi_calistir(yol)


# --------------------------------------------------------------------------
# --apply: yazar, kapıyı çalıştırır, gevşemede geri alır
# --------------------------------------------------------------------------


PROVENANS_TURLERI = ("alias_onerisi", "alerji_kurali_olusturma", "profil_aliasi_ekleme", "teyit_aliasi_ekleme")


def _provenans_kaydi(ekleme: dict, registry_ham: dict) -> dict:
    """Registry'ye yapılan HER ekleme için bir karar kaydı (katalogdan gelen alias'lar ve kurallar dahil)."""
    ortak = {"yon": "kisitlama", "yetki_alani": "TR", "onaylayan": "kurucu", "onay_turu": "gecici_kisitlama",
             "uzman_onayi": "bekliyor", "gerekli_uzman": "diyetisyen", "tarih": date.today().isoformat(),
             "yeniden_inceleme": "acik_beta_oncesi", "kurucu_genel_onay": "2026-09-26",
             "test_ids": ["tests/safety_gate", "tests/test_catalog_pipeline.py"], "gerekce": ekleme["gerekce"],
             "kanonik": ALERJENLER[ekleme["alerjen"]]["ad"]}
    if ekleme["tur"] == "kural":
        return {"decision_id": f"kural-{ekleme['rule_id']}", "tur": "alerji_kurali_olusturma",
                "alias": ekleme["rule_id"], "hedefler": ["src/rules/food_constraints.json:profile_rules"],
                "etkilenen_kurallar": [ekleme["rule_id"]], **ortak}
    if ekleme["tur"] == "profil_aliasi":
        return {"decision_id": f"profil-{ekleme['alerjen']}-{_slug(ekleme['alias'])}", "tur": "profil_aliasi_ekleme",
                "alias": ekleme["alias"],
                "hedefler": [f"src/rules/food_constraints.json:profile_rules.{ekleme['rule_id']}.profile_aliases"],
                "etkilenen_kurallar": [ekleme["rule_id"]], **ortak}
    if ekleme["tur"] == "teyit_aliasi":
        return {"decision_id": f"teyit-{ekleme['alerjen']}-{_slug(ekleme['alias'])}", "tur": "teyit_aliasi_ekleme",
                "alias": ekleme["alias"],
                "hedefler": [f"src/rules/food_constraints.json:ingredient_groups.{ekleme['grup']}.teyit_aliases"],
                "etkilenen_kurallar": [_kural_id(registry_ham, ekleme["grup"])], **ortak}
    return {"decision_id": f"alias-{ekleme['alerjen']}-{_slug(ekleme['alias'])}", "tur": "alias_onerisi",
            "alias": ekleme["alias"],
            "hedefler": [f"src/rules/food_constraints.json:ingredient_groups.{ekleme['grup']}.aliases"],
            "etkilenen_kurallar": [_kural_id(registry_ham, ekleme["grup"])], **ortak}


def uygula(oneri_idleri: list[str], oneriler: list[dict], *, registry_yolu: Path = REGISTRY,
           provenans_yolu: Path = PROVENANS, kapi=None, fail_closed_izni: bool = False) -> dict:
    """Seçili önerileri registry'ye ve provenans kaydına yazar; kapı kırmızıysa iki dosyayı geri alır.

    Kırmızı: gevşeme her zaman; fail-closed açılma (profil 422'den çıktı) izin yoksa; izin varsa kapsam
    denetimi koşmamış ya da ihlal vermişse.
    """
    secili = [o for o in oneriler if o["oneri_id"] in set(oneri_idleri)]
    if eksik := sorted(set(oneri_idleri) - {o["oneri_id"] for o in secili}):
        raise ValueError(f"bilinmeyen öneri: {eksik}")
    registry_yolu, provenans_yolu = Path(registry_yolu), Path(provenans_yolu)
    yedek = {registry_yolu: registry_yolu.read_bytes(), provenans_yolu: provenans_yolu.read_bytes()}
    try:
        eski_ham = json.loads(yedek[registry_yolu])
        registry_ham, eklemeler = registry_uygula_ayrintili(eski_ham, secili)
        registry_ham = _surum_artir(registry_ham)
        # Biçim korumalı: yalnız eklenen satırlar diff'te görünür (klinik dosya incelemesi için).
        registry_yolu.write_bytes(_registry_metni(yedek[registry_yolu].decode("utf-8"), eski_ham,
                                                  registry_ham).encode("utf-8"))
        provenans = json.loads(yedek[provenans_yolu])
        for tur in PROVENANS_TURLERI:
            if tur not in provenans["alan_degerleri"]["tur"]:
                provenans["alan_degerleri"]["tur"].append(tur)
        mevcut = {k["decision_id"] for k in provenans["decisions"]}
        provenans["decisions"].extend(k for k in (_provenans_kaydi(e, registry_ham) for e in eklemeler)
                                      if k["decision_id"] not in mevcut)
        provenans_yolu.write_text(json.dumps(provenans, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sonuc = (kapi or (lambda: kapi_calistir(registry_yolu, kapsam=fail_closed_izni)))()
        gevseme = list(sonuc["gevseme"]) if isinstance(sonuc, dict) else list(sonuc)
        acilma = list(sonuc.get("fail_closed_acilma") or []) if isinstance(sonuc, dict) else []
        if acilma and not fail_closed_izni:
            gevseme += [f"fail-closed açılma (izin yok): {s}" for s in acilma]
        elif acilma:
            kapsam_ihlalleri = sonuc.get("kapsam_ihlalleri")
            if kapsam_ihlalleri is None:
                gevseme.append("fail-closed açılma: kapsam denetimi koşmadı")
            gevseme += [f"kapsam: {s}" for s in kapsam_ihlalleri or []]
    except BaseException:
        for yol, icerik in yedek.items():
            yol.write_bytes(icerik)
        raise
    if gevseme:
        for yol, icerik in yedek.items():
            yol.write_bytes(icerik)
        return {"uygulandi": False, "gevseme": gevseme}
    return {"uygulandi": True, "gevseme": [], **({"kapi": sonuc} if isinstance(sonuc, dict) else {})}


# --------------------------------------------------------------------------
# Çıktılar
# --------------------------------------------------------------------------

_CSV_SUTUNLARI = [("oneri_id", "Öneri"), ("alerjen_adi", "Alerjen"), ("alias", "Ürün / yazım"),
                  ("kaynak", "Kaynak"), ("konsensus", "Konsensüs"), ("supheli", "Şüpheli"),
                  ("kisa_kok", "Kısa kök (≤4)"), ("etkilenen_tarif", "Etkilenen tarif"),
                  ("durum", "Durum"), ("neden", "Neden")]


def _csv_yaz(yol: Path, oneriler: list[dict], *, baslik: str | None = None, sorular: list[str] = ()) -> None:
    with yol.open("w", encoding="utf-8-sig", newline="") as fh:
        yazici = csv.writer(fh, delimiter=";")
        if baslik:
            yazici.writerow([baslik])
        yazici.writerow([b for _, b in _CSV_SUTUNLARI] + ["Diyetisyen onayı (E/H)", "Not"])
        for o in oneriler:
            satir = [", ".join(o[k]) if isinstance(o.get(k), list) else ("evet" if o.get(k) is True else
                     "hayır" if o.get(k) is False else o.get(k, "")) for k, _ in _CSV_SUTUNLARI]
            yazici.writerow(satir + ["", "fazla engelleme olabilir" if "fazla engelleme" in str(o.get("gerekce", "")) else ""])
        if sorular:
            yazici.writerow([])
            yazici.writerow(["Diyetisyen soruları"])
            yazici.writerows([s] for s in sorular)


def _uygulanmis_satirlar(oneriler: list[dict]) -> list[dict]:
    """Registry'ye uygulanmış, uzman onayı bekleyen her provenans kaydı için bir CSV satırı.

    Uygulanan alias grubun kapsamına girdiği için yeniden öneri olarak üretilmez; bu satırlar
    olmadan diyetisyen paketi uygulanmış kararları kaybeder (26.09 B1 susam/soya/hardal/kereviz).
    """
    gorulen = {(o.get("alerjen_adi"), _norm(str(o.get("alias", "")))) for o in oneriler}
    satirlar = []
    for k in json.loads(PROVENANS.read_text(encoding="utf-8"))["decisions"]:
        if k.get("tur") not in PROVENANS_TURLERI or k.get("uzman_onayi") != "bekliyor":
            continue
        if (k.get("kanonik"), _norm(str(k.get("alias", "")))) in gorulen:
            continue  # aynı koşuda uygulanan öneri zaten kendi satırında
        satirlar.append({"oneri_id": k["decision_id"], "alerjen_adi": k.get("kanonik", ""), "alias": k.get("alias", ""),
                         "kaynak": "provenans", "konsensus": k.get("tur", ""),
                         "durum": f"uygulandı ({k.get('tarih', '')}), uzman onayı bekliyor",
                         "neden": k.get("gerekce", ""), "gerekce": k.get("gerekce", "")})
    return satirlar


def ciktilari_yaz(oneriler: list[dict], sim: dict | None, istatistik: dict, cikti: Path | None = None) -> None:
    # Varsayılan çağrı anında çözülür: testler modül CIKTI'sini yamalayabilsin, gerçek dosyaya yazmasın.
    cikti = cikti if cikti is not None else CIKTI
    cikti.mkdir(parents=True, exist_ok=True)
    llm = istatistik.get("llm") or {}
    onceki = _kayit_oku(cikti) or {}
    kayit = {o["oneri_id"]: o for o in _llm_kaydi(onceki)}
    kayit.update((o["oneri_id"], o) for o in _llm_kaydi({"oneriler": oneriler}))
    uretim = {"tarih": date.today().isoformat(), "llm_kosuldu": "istek" in llm,
              "llm_satiri": sum("llm" in (o.get("kaynak") or []) for o in oneriler),
              "llm_kaydi_satiri": len(kayit),
              "registry_surumu": json.loads(REGISTRY.read_text(encoding="utf-8")).get("version")}
    (cikti / "oneriler.json").write_text(json.dumps(
        {"uretim": uretim, "istatistik": istatistik, "llm_kaydi": sorted(kayit.values(), key=lambda o: o["oneri_id"]),
         "sorulan_kodlar": sorted(_sorulan_kodlar(onceki) | _sorulan_kodlar({"istatistik": istatistik})),
         "simulasyon": sim and {k: v for k, v in sim.items() if k != "fark"},
         "oneriler": oneriler}, ensure_ascii=False, indent=1), encoding="utf-8")
    _csv_yaz(cikti / "diyetisyen_paketi.csv", oneriler + _uygulanmis_satirlar(oneriler),
             baslik=DIYETISYEN_BASLIK, sorular=DIYETISYEN_SORULARI)
    _csv_yaz(cikti / "bekleyen.csv", [o for o in oneriler if o.get("durum") != "otomatik uygulandı"])


def _oner(args) -> tuple[list[dict], dict | None, dict]:
    """Önerileri baştan üretir, otomatik adayları simüle eder, çıktıları yazar.

    Simülasyonda gevşeme VEYA herhangi bir 422'nin kalkması otomatik uygulamayı tamamen durdurur:
    fail-closed bir profilin eksik kapsamlı bir kurala açılması kapıda "sıkılaşma" görünür ama
    ürün için gevşemedir (P0-3b bağımsız inceleme, 26.09.2026).
    """
    tarifler = fikstur_oku()
    registry_ham = json.loads(REGISTRY.read_text(encoding="utf-8"))
    llm = None
    if args.llm:
        llm = llm_kayitla_birlestir(lambda adlar, reg: llm_oneriler(adlar, reg, ornek=args.ornek,
                                                                         parti_boyu=args.llm_parti),
                                    _llm_kaydi(_kayit_oku() or {}), args.llm_alerjen)
    oneriler, istatistik = oneri_uret(tarifler, registry_ham, llm_oner=llm)
    adaylar = [o for o in oneriler if o["otomatik_uygun"]]
    sim = simulasyon(adaylar) if adaylar else None
    if sim and (sim["gevseme"] or sim["cozulen_422"]):
        neden = "simülasyonda gevşeme: hat durdu" if sim["gevseme"] else "simülasyonda 422 kalkıyor: kurucu onayı gerekir"
        for o in adaylar:
            o["otomatik_uygun"], o["neden"] = False, neden
    for o in oneriler:
        o["durum"] = "otomatik uygun" if o["otomatik_uygun"] else "kurucu onayı bekler"
    ciktilari_yaz(oneriler, sim, istatistik)
    print(f"öneri: {len(oneriler)}, otomatik uygun: {sum(o['otomatik_uygun'] for o in oneriler)}, "
          f"şüpheli: {sum(o['supheli'] for o in oneriler)}, yeni kural isteyen: {sum(o['yeni_kural'] for o in oneriler)}")
    if sim:
        print(f"simülasyon: gevşeme {len(sim['gevseme'])}, sıkılaşma {sim['sikilasma_sayisi']}, "
              f"çözülen 422: {len(sim['cozulen_422'])}")
    return oneriler, sim, istatistik


def _cozulen_uyarisi(sonuc: dict) -> list[str]:
    """Uygulama bir 422'yi kaldırdıysa açık uyarı: kapı bunu sıkılaşma sayar, ürün için kapsam sorusudur."""
    cozulen = (sonuc.get("kapi") or {}).get("cozulen_422") or []
    if not sonuc.get("uygulandi") or not cozulen:
        return []
    return [f"UYARI: {len(cozulen)} fikstür profili artık 422 değil; yeni kuralın bileşik gıda kapsamını "
            "(ör. humus, miso, helva) diyetisyenle doğrula:"] + [f"  422 KALKTI: {p}" for p in cozulen[:20]]


def _kayitli_llm_tekrari(kayitli: list[dict]):
    """Kayıttaki LLM önerilerini sağlayıcıya gitmeden yeniden kurar (oneri_uret'in llm_oner imzası).

    Kayıttan yalnız (alerjen, alias, konsensüs) alınır; grup, şüphe ve etki güncel fikstür/registry'den
    yeniden hesaplanır. Fikstürde artık olmayan ya da grubun zaten kapsadığı ad düşer.
    """
    def llm_oner(adlar: list[str], registry_ham: dict) -> tuple[list[dict], dict]:
        oneriler = []
        for o in kayitli:
            alerjen, alias = o.get("alerjen"), str(o.get("alias", "")).casefold()
            if "llm" not in (o.get("kaynak") or []) or alerjen not in ALERJENLER or alias not in adlar:
                continue
            if _kapsaniyor(alias, _grup_aliaslari(registry_ham, ALERJENLER[alerjen].get("grup"))):
                continue
            oneriler.append(_oneri(alerjen, alias, "llm", konsensus=str(o.get("konsensus", "yok")),
                                   aile_sayisi=int(o.get("aile_sayisi", 0)), gerekce="LLM önerisi (kayıttan)"))
        return oneriler, {"kayittan": len(oneriler)}

    return llm_oner


def llm_kayitla_birlestir(llm_oner, kayitli: list[dict], hedef_kodlar: list[str] | None = None):
    """Gerçek LLM önerisini kayıtla birleştirir (oneri_uret'in llm_oner imzası).

    Hedef kodlar (verilmezse kayıtta hiç LLM satırı olmayan alerjenler) yeni koşudan, diğer bütün
    alerjenler kayıttan gelir: yeni koşu önceki satırları silemez ve ezemez.
    """
    def birlesik(adlar: list[str], registry_ham: dict) -> tuple[list[dict], dict]:
        eski, _ = _kayitli_llm_tekrari(kayitli)(adlar, registry_ham)
        kayitli_kodlar = {o.get("alerjen") for o in kayitli if "llm" in (o.get("kaynak") or [])}
        hedef = set(hedef_kodlar) if hedef_kodlar else set(ALERJENLER) - kayitli_kodlar
        yeni, istatistik = llm_oner(adlar, registry_ham)
        korunan = [o for o in eski if o["alerjen"] not in hedef]
        return korunan + [o for o in yeni if o["alerjen"] in hedef], \
            {**istatistik, "kayittan": len(korunan), "yeni_kodlar": sorted(hedef)}

    return birlesik


def _guncel_oneriler() -> tuple[list[dict], dict, dict]:
    """--apply için: öneriler güncel fikstür + registry'den baştan üretilir, LLM satırları kayıttan."""
    kayit = _kayit_oku() or {}
    registry_ham = json.loads(REGISTRY.read_text(encoding="utf-8"))
    oneriler, istatistik = oneri_uret(fikstur_oku(), registry_ham,
                                      llm_oner=_kayitli_llm_tekrari(_llm_kaydi(kayit)))
    for o in oneriler:
        o["durum"] = "kurucu onayı bekler"
    return oneriler, istatistik, kayit


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.catalog_pipeline.hat")
    ap.add_argument("--oner", action="store_true")
    ap.add_argument("--llm", action="store_true", help="çevrimdışı LLM önerisi (gerçek sağlayıcı çağrısı)")
    ap.add_argument("--ornek", type=int, default=5)
    ap.add_argument("--llm-alerjen", nargs="+", choices=sorted(ALERJENLER), metavar="KOD",
                    help="--llm ile: yalnız bu kodların LLM satırları yenilenir, diğerleri kayıttan korunur")
    ap.add_argument("--llm-parti", type=int, default=LLM_PARTI, metavar="N",
                    help="--llm ile: istek başına malzeme adı (ayrıştırılamayan oranı yüksekse küçült)")
    ap.add_argument("--otomatik", action="store_true",
                    help="önerileri baştan üretip simüle eder, otomatik kriteri sağlayanları uygular")
    ap.add_argument("--apply", nargs="+", metavar="ONERI_ID", help="kurucunun açıkça seçtiği öneriler")
    ap.add_argument("--allow-fail-closed-open", action="store_true",
                    help="--apply ile: 422 kaldıran kural uygulamasına izin (kapsam denetimi temizse)")
    args = ap.parse_args(argv)
    if args.allow_fail_closed_open and (args.otomatik or not args.apply):
        ap.error("--allow-fail-closed-open yalnız kurucunun açık --apply seçimiyle kullanılır")
    if (args.llm_alerjen or args.llm_parti != LLM_PARTI) and not args.llm:
        ap.error("--llm-alerjen / --llm-parti yalnız --llm ile kullanılır")

    if args.oner or args.otomatik:
        oneriler, sim, istatistik = _oner(args)
        if not args.otomatik:
            return 1 if sim and sim["gevseme"] else 0
        idler = [o["oneri_id"] for o in oneriler if o["otomatik_uygun"]]
        if not idler:
            print("otomatik uygulanacak öneri yok.")
            return 0
        sim_ozet = sim
    else:
        idler = args.apply or []
        if idler:
            # Bayat oneriler.json'a güvenilmez: registry o dosyadan sonra değişmiş olabilir.
            oneriler, istatistik, kayit = _guncel_oneriler()
            sim_ozet = kayit.get("simulasyon")
    if idler:
        try:
            sonuc = uygula(idler, oneriler, fail_closed_izni=args.allow_fail_closed_open)
        except ValueError as hata:
            print(f"uygulanmadı: {hata}")
            return 2
        for o in oneriler:
            if o["oneri_id"] in idler and sonuc["uygulandi"]:
                o["durum"] = "otomatik uygulandı" if args.otomatik else "uygulandı (--apply)"
        ciktilari_yaz(oneriler, sim_ozet, istatistik)
        print(f"uygulandı: {sonuc['uygulandi']}, öneri: {len(idler)}, gevşeme: {len(sonuc['gevseme'])}")
        for satir in sonuc["gevseme"][:20]:
            print(f"  GEVŞEME: {satir}")
        if sonuc["gevseme"]:
            ihlal_dosyasi = CIKTI / "apply_ihlaller.txt"
            ihlal_dosyasi.write_text("\n".join(sonuc["gevseme"]) + "\n", encoding="utf-8")
            print(f"  tam liste ({len(sonuc['gevseme'])}): {ihlal_dosyasi}")
        for satir in _cozulen_uyarisi(sonuc):
            print(satir)
        return 0 if sonuc["uygulandi"] else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
