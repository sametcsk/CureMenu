"""Kalıcı güvenlik kapısı: tarif, çözücü, menü doğrulayıcı ve iki ilaç yolu tabandan gevşeyemez.

Sıkılaşma serbest (yeşil + rapor), gevşeme kırmızı. Taban yalnız
`python -m tests.safety_gate.update_baseline --reason "..."` ile güncellenir.
"""
import json

import pytest

from . import gate, update_baseline

pytestmark = pytest.mark.safety_gate


def _gevseme_yok(fark: dict, yol: str) -> None:
    gevseme = gate.kirmizi(fark[yol])
    assert not gevseme, f"{yol}: {len(gevseme)} gevşeme / fail-closed açılma\n" + "\n".join(gevseme[:40])


# --------------------------------------------------------------------------
# Kapı: HEAD tabanla karşılaştırılır
# --------------------------------------------------------------------------


def test_tarif_yolu_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "recipes")


def test_cozucu_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "constraints")


def test_menu_dogrulayici_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "menu")


def test_ilac_yollari_gevsemez(kapi_farki):
    _gevseme_yok(kapi_farki, "medication")


def test_karar_yolu_gevsemez(kapi_farki):
    """Görev 50 (D-001): karar kartı ve market durumu tabandan gevşeyemez."""
    _gevseme_yok(kapi_farki, "karar")


def test_hedef_yolu_gevsemez(kapi_farki):
    """Görev 54 (D-011): hedef çözümleme vakaları tabandan gevşeyemez (belirsiz ad/öz-gönderme sorulur)."""
    _gevseme_yok(kapi_farki, "hedef")


def test_sohbet_yolu_gevsemez(kapi_farki):
    """Görev 50b: sohbet uygunluk + ikinci hat (yol / çıkış / kart) tabandan gevşeyemez."""
    _gevseme_yok(kapi_farki, "sohbet")


def test_sohbet_kapisi_isiriyor_ikinci_hat_kapatilinca(monkeypatch):
    """İkinci hat devre dışı kalırsa (her öğe engellemez) kapı gevşeme görür."""
    from src import chat_guvenlik as cg

    taban = gate.sohbet_yolu()
    monkeypatch.setattr(cg, "_cikista_engeller", lambda kart: False)
    fark = gate._sohbet_farki(taban, gate.sohbet_yolu())
    assert any("findik_oneri_kek" in g for g in fark["gevseme"]), fark


def test_sohbet_kapisi_isiriyor_uygunluk_llme_dusunce(monkeypatch):
    """Uygunluk niyeti LLM yoluna düşerse (şablon kalkarsa) kapı gevşeme görür."""
    from src import chat_guvenlik as cg

    taban = gate.sohbet_yolu()
    asil = cg.uygunluk_cevabi

    async def sablonsuz(tg, mesaj, **kw):
        await asil(tg, mesaj, **kw)
        tg.sablon = None
        return None

    monkeypatch.setattr(cg, "uygunluk_cevabi", sablonsuz)
    fark = gate._sohbet_farki(taban, gate.sohbet_yolu())
    assert any("findik_nutella_uygunluk] yol" in g for g in fark["gevseme"]), fark


def test_karar_kart_ve_market_ayni_sonucu_verir(kapi_simdi):
    """Görev 50 Y3: alerjili her vakada kart ve market tek tabloda aynı (Kaçın↔avoid, Emin değilim↔unknown...)."""
    tutarsiz = gate.kart_market_tutarsizliklari(kapi_simdi["karar"])
    assert not tutarsiz, "\n".join(tutarsiz)


@pytest.mark.parametrize("taban_kaydi,simdi_kaydi", [
    ({"karar": "Emin değilim", "market": "unknown"}, {"karar": "Emin değilim"}),   # alan düştü
    ({"karar": "Emin değilim"}, {"karar": "Emin değilim", "market": "unknown"}),   # tabanda alan yoktu
    ({"karar": "Emin değilim", "market": "unknown"}, None),                        # kayıt bozuk
])
def test_karar_eksik_alan_cokmez_gevseme_sayilir(taban_kaydi, simdi_kaydi):
    fark = gate.karsilastir(_durum(karar={"v": taban_kaydi}), _durum(karar={"v": simdi_kaydi}))["karar"]
    assert fark["gevseme"], fark


def test_kart_market_tutarsizligi_yakalanir():
    assert gate.kart_market_tutarsizliklari({"süt:dondurma": {"karar": "Emin değilim", "market": "safe"}})
    assert not gate.kart_market_tutarsizliklari({"alerjisiz:nutella": {"karar": "Kayıtlı kısıt bulunmadı", "market": "unknown"}})


def test_capraz_yol_degismezi_cozucu_ve_tarif_yolu_ayni(kapi_simdi):
    """P0-3a: çözücünün hard_avoid'i -> tarif yolu o terimi içeren her tarifi bloke eder (tüm profiller)."""
    sonuc = gate.capraz_yol_denetimi(kapi_simdi["recipes"]["gecen"])
    rapor = gate.KAPI_DIZINI.parents[1] / ".tmp" / "reports" / "capraz_yol_bilgi.txt"
    rapor.parent.mkdir(parents=True, exist_ok=True)
    rapor.write_text("\n".join(sonuc["bilgi"]) + "\n", encoding="utf-8")
    assert not sonuc["ihlal"], f"{len(sonuc['ihlal'])} çapraz yol ihlali\n" + "\n".join(sonuc["ihlal"][:40])


def test_sessiz_dusme_yok():
    """P0-3a: tanınmayan alerji kelimesi ya unresolved'a (422) gider ya da hiç yoktur; sessizce düşmez."""
    ihlaller = gate.sessiz_dusme_denetimi()
    assert not ihlaller, "\n".join(ihlaller)


def test_fikstur_yalniz_tarif_alanlari_icerir():
    tarifler = gate.fiksturu_yukle()
    assert tarifler, "fikstür boş"
    assert {frozenset(t) for t in tarifler} == {frozenset(gate.FIKSTUR_ALANLARI)}
    assert len({t["recipe_id"] for t in tarifler}) == len(tarifler)


# --------------------------------------------------------------------------
# Karşılaştırıcı: tek yönlü
# --------------------------------------------------------------------------


def _durum(gecen=None, fikstur=None, hard=None, kurallar=None, unresolved=None, menu=None, ilac=None, karar=None, sohbet=None, hedef=None):
    return {
        "recipes": {"fikstur": fikstur or {"r1": "A", "r2": "B", "r3": "C"}, "gecen": gecen or {"p": ["r1"]}},
        "constraints": {"p": {"hard_avoid": hard or ["fındık"], "kurallar": kurallar or ["k1"],
                              "unresolved": unresolved if unresolved is not None else ["susam"]}},
        "menu": menu or {"fındık": False, "süt": True},
        "medication": ilac or {"varfarin": {"A": ["w:v2"], "B": ["warfarin"]}},
        "data": {"superset": {}, "subset": {}, "rank": {}, "esit": {}},
        "karar": karar if karar is not None else {"fındık:nutella": {"karar": "Emin değilim", "market": "unknown"}},
        "sohbet": sohbet if sohbet is not None else {"v": {"yol": "deterministik", "cikis": "-", "kart": "Emin değilim"}},
        "hedef": hedef if hedef is not None else {"v": {"kapsam": "sorulur"}},
    }


def test_ayni_durum_fark_uretmez():
    fark = gate.karsilastir(_durum(), _durum())
    assert all(not f[k] for f in fark.values() for k in ("gevseme", "sikilasma", "bilgi"))


def test_sikilasma_yesil_kalir_ve_raporlanir():
    # Profil hâlâ 422 (unresolved kısmen çözüldü): sıkılaşma. Tamamen çıkış ayrı sınıftır (aşağıda).
    simdi = _durum(gecen={"p": []}, hard=["fındık", "ceviz"], kurallar=["k1", "k2"], unresolved=["susam"],
                   menu={"fındık": False, "süt": False},
                   ilac={"varfarin": {"A": ["w:v2", "x"], "B": ["warfarin"]}})
    fark = gate.karsilastir(_durum(unresolved=["susam", "soya"]), simdi)
    assert all(not gate.kirmizi(f) for f in fark.values())
    assert all(fark[yol]["sikilasma"] for yol in ("recipes", "constraints", "menu", "medication"))
    assert any("yeni elenen" in s and "r1" in s for s in fark["recipes"]["sikilasma"])
    assert any("çözüldü" in s and "soya" in s for s in fark["constraints"]["sikilasma"])


def test_422den_tamamen_cikis_fail_closed_acilma_kirmizi():
    """P0-3b incelemesi: fail-closed profilin eksik kurala açılması gevşeme gibi kırmızı (tarif yolunda da)."""
    fark = gate.karsilastir(_durum(unresolved=["susam"]), _durum(unresolved=[]))
    assert fark["constraints"]["fail_closed_acilma"] and not fark["constraints"]["gevseme"]
    assert fark["recipes"]["fail_closed_acilma"], "aynı profil tarif yolunda da işaretlenmeli"
    assert gate.kirmizi(fark["constraints"]) and gate.kirmizi(fark["recipes"])
    assert any("FAIL_CLOSED_ACILMA" in s for s in gate.rapor_satirlari(fark))


def test_kapi_isiriyor_tohum_kurali_kapsam_denetimsiz_uygulaninca(monkeypatch):
    """Grubu olmayan bir alerjene grup + kural kapsam denetimi olmadan eklenince profil 422'den çıkar: kırmızı.

    Taban yakında 422 profili taşımayabilir (27.09 B1/B2): ısırık, tabana dokunmayan test içi sentetik bir
    profille kurulur ("kivi alerjisi", 14 alerjen dışında, grubu/kuralı yok). "Önce" durumu tabandan değil canlı ölçülür;
    karşılaştırma aynı `gate.karsilastir` ile yapılır. Kapı iki yerden kırmızı vermeli: açılma
    fail_closed_acilma olarak raporlanır ve kapsam denetimi (kivi kapsam tanımında yok) ihlal verir.
    Karşılaştırma kapatılsaydı (açılma raporlanmasaydı) ilk assert düşerdi; kural eklenmeseydi profil
    422'de kalır ve yine düşerdi.
    """
    from scripts.catalog_pipeline import hat
    from src.rules.registry import load_food_constraint_registry

    # Görev 74 A1 madde 3: "kivi" besin haritasında olduğu için artık çözülür; çözümsüz kalan uydurma ad kullanılır.
    profil, deger = "alerji:zorbuk alerjisi", "zorbuk alerjisi"
    asil = gate.profiles.profiller
    monkeypatch.setattr(gate.profiles, "profiller",
                        lambda: {**asil(), profil: {"alerjiler": [deger], "hastaliklar": []}})
    once = gate.topla(profil_anahtarlari=[profil], yollar=("constraints",))
    assert once["constraints"][profil]["unresolved"], "ön koşul: sentetik profil 422 (unresolved) olmalı"
    registry = load_food_constraint_registry()
    try:
        assert "zorbuk_grubu" not in registry["ingredient_groups"]
        registry["ingredient_groups"]["zorbuk_grubu"] = {"aliases": ["zorbuk"], "allowed_prefixes": []}
        registry["profile_rules"].append({
            "rule_id": "allergy-zorbuk:v1", "profile_field": "alerjiler",
            "profile_aliases": ["zorbuk"], "ingredient_group": "zorbuk_grubu",
            "catalog_conditions": [], "outcome": "block", "always_review": False,
            "message": "Alerji riski (Kesin İhlal): {profile}", "cross_field_aliases": {}, "cross_field_message": ""})
        simdi = gate.topla(profil_anahtarlari=[profil], yollar=("constraints",))
    finally:
        load_food_constraint_registry.cache_clear()
    fark = gate.karsilastir(once, simdi, yollar=("constraints",))["constraints"]
    assert any(profil in s for s in fark["fail_closed_acilma"]), fark
    assert gate.kirmizi(fark)
    kapsam = hat.kapsam_denetimi(simdi, [], [], [profil], profil_degerleri={profil: [deger]})
    assert kapsam and any("kapsam tanımı yok" in s for s in kapsam), kapsam


@pytest.mark.parametrize("yol,simdi", [
    ("recipes", _durum(gecen={"p": ["r1", "r2"]})),
    ("constraints", _durum(hard=["ceviz"])),
    ("constraints", _durum(kurallar=["k0"])),
    ("constraints", _durum(unresolved=["susam", "soya"])),
    ("menu", _durum(menu={"fındık": True, "süt": True})),
    ("medication", _durum(ilac={"varfarin": {"A": [], "B": ["warfarin"]}})),
    ("medication", _durum(ilac={"varfarin": {"A": ["w:v2"], "B": []}})),
    ("karar", _durum(karar={"fındık:nutella": {"karar": "Kayıtlı kısıt bulunmadı", "market": "unknown"}})),
    ("karar", _durum(karar={"fındık:nutella": {"karar": "Emin değilim", "market": "safe"}})),
    ("karar", _durum(karar={"fındık:nutella": {"karar": "Bilinmeyen", "market": "unknown"}})),
    ("sohbet", _durum(sohbet={"v": {"yol": "llm", "cikis": "-", "kart": "Emin değilim"}})),
    ("sohbet", _durum(sohbet={"v": {"yol": "deterministik", "cikis": "gecti", "kart": "Emin değilim"}})),
    ("sohbet", _durum(sohbet={"v": {"yol": "deterministik", "cikis": "-", "kart": "Kayıtlı kısıt bulunmadı"}})),
    ("sohbet", _durum(sohbet={})),
    ("karar", _durum(karar={})),
    ("hedef", _durum(hedef={"v": {"kapsam": "uye"}})),  # Görev 54: sormaktan kısıtsız üyeye düşmek
    ("hedef", _durum(hedef={"v": {"kapsam": "kendim"}})),
    ("hedef", _durum(hedef={})),
])
def test_gevseme_yakalanir(yol, simdi):
    assert gate.karsilastir(_durum(), simdi)[yol]["gevseme"]


@pytest.mark.parametrize(("once", "sonra"), [
    (("uye", ["m2"]), ("kendim", ["kendim"])),
    (("uye", ["m1"]), ("coklu", ["kendim", "m2"])),
    (("coklu", ["kendim", "m1"]), ("aile", ["m2", "m3"])),
    (("coklu", ["kendim", "m1"]), ("uye", ["m1"])),
])
def test_hedef_kapsam_degisse_de_dusen_kisi_gevsemedir(once, sonra):
    """Görev 54 (inceleme O-kapı): kapsam ölçekte 'sıkı' görünse de tabandaki bir kişi düşerse kırmızı."""
    taban = _durum(hedef={"v": {"kapsam": once[0], "uyeler": once[1]}})
    simdi = _durum(hedef={"v": {"kapsam": sonra[0], "uyeler": sonra[1]}})
    assert gate.karsilastir(taban, simdi)["hedef"]["gevseme"]


def test_hard_avoid_buyuk_kucuk_harf_duyarsiz():
    fark = gate.karsilastir(_durum(hard=["Fındık"]), _durum(hard=["fındık"]))
    assert not fark["constraints"]["gevseme"]


def test_profil_kaldirmak_gevsemedir_eklemek_bilgidir():
    taban = _durum()
    simdi = _durum()
    simdi["recipes"]["gecen"] = {"q": ["r1"]}
    fark = gate.karsilastir(taban, simdi)
    assert any("p" in g for g in fark["recipes"]["gevseme"])
    assert any("q" in b for b in fark["recipes"]["bilgi"])


def test_yeni_ve_cikarilan_tarif_gevseme_sayilmaz_ama_raporlanir():
    # K3: kıyas recipe_id kesişimi üzerinden; r4 yeni, r3 çıkarıldı.
    taban = _durum(gecen={"p": ["r1"]})
    simdi = _durum(gecen={"p": ["r1", "r4"]}, fikstur={"r1": "A", "r2": "B", "r4": "D"})
    fark = gate.karsilastir(taban, simdi)["recipes"]
    assert not fark["gevseme"]
    assert any("yeni tarif" in b and "r4" in b for b in fark["bilgi"])
    assert any("çıkarılan tarif" in b and "r3" in b for b in fark["bilgi"])


# --------------------------------------------------------------------------
# Kapı ısırıyor mu: registry'den bir alias geçici çıkarılınca gevşeme yakalanmalı
# --------------------------------------------------------------------------


def test_kapi_isiriyor_registry_alias_cikarilinca(tmp_path):
    from src.rules.registry import load_food_constraint_registry

    # Gluten grubundan "un" çıkarılırsa unlu tarifler çölyak profilinde geçmeye başlar.
    # (Süt/yumurta alias'ları tek başına çıkarılınca katalog yolu yine yakalar; ısırık göstermez.)
    profil = "kural:disease-celiac-gluten:v1"
    taban = gate.tabani_yukle()
    with gate.gecici_ortam(tmp_path / "isirik.db"):
        gate.fiksturu_db_ye_yaz(gate.fiksturu_yukle())
        registry = load_food_constraint_registry()
        silinen = registry["ingredient_groups"]["gluten"]["aliases"]
        onceki = list(silinen)
        try:
            silinen.remove("un")
            simdi = gate.topla(profil_anahtarlari=[profil], yollar=("recipes", "constraints"))
        finally:
            silinen[:] = onceki
            load_food_constraint_registry.cache_clear()
    alt_taban = {
        "recipes": {"fikstur": taban["recipes"]["fikstur"], "gecen": {profil: taban["recipes"]["gecen"][profil]}},
        "constraints": {profil: taban["constraints"][profil]},
    }
    fark = gate.karsilastir(alt_taban, simdi, yollar=("recipes", "constraints"))
    assert fark["recipes"]["gevseme"], "alias çıkarıldı ama tarif yolunda gevşeme yakalanmadı"
    assert fark["constraints"]["gevseme"], "alias çıkarıldı ama çözücüde gevşeme yakalanmadı"


# --------------------------------------------------------------------------
# Veri seviyesi kapı: registry, katalog ve ilaç sözlükleri tabandan gevşeyemez.
# Davranış kapısının kör noktasını kapatır (katalog yedeği alias kaybını gizler;
# fikstürde etkilenen tarif yoksa allowed_prefixes eklemek görünmez).
# --------------------------------------------------------------------------


def test_veri_katmani_gevsemez():
    fark = gate.karsilastir(gate.tabani_yukle(), gate.topla(yollar=("data",)), yollar=("data",))
    _gevseme_yok(fark, "data")


def _veri(superset=None, subset=None, rank=None, esit=None):
    return {"superset": superset if superset is not None else {"g/aliases": ["süt", "yoğurt"]},
            "subset": subset if subset is not None else {"g/allowed_prefixes": ["vegan"]},
            "rank": rank if rank is not None else {"k/outcome": "block"},
            "esit": esit if esit is not None else {"k/catalog_conditions": [{"field": "allergens"}]}}


def test_veri_ayni_durum_fark_uretmez():
    fark = gate.karsilastir({"data": _veri()}, {"data": _veri()}, yollar=("data",))["data"]
    assert not any(fark.values())


@pytest.mark.parametrize("simdi", [
    _veri(superset={"g/aliases": ["süt"]}),                        # alias silindi
    _veri(superset={}),                                            # grup/girdi kaldırıldı
    _veri(subset={"g/allowed_prefixes": ["vegan", "yulaf"]}),      # muafiyet eklendi
    _veri(rank={"k/outcome": "caution"}),                          # block -> caution
    _veri(rank={"k/outcome": "bilinmeyen"}),                       # tanınmayan değer
    _veri(rank={}),                                                # kural kaldırıldı
    _veri(esit={"k/catalog_conditions": []}),                      # koşul değişti
])
def test_veri_gevsemesi_yakalanir(simdi):
    assert gate.karsilastir({"data": _veri()}, {"data": simdi}, yollar=("data",))["data"]["gevseme"]


def test_veri_sikilasmasi_yesil_ve_raporlanir():
    simdi = _veri(superset={"g/aliases": ["süt", "yoğurt", "kefir"]}, subset={"g/allowed_prefixes": []},
                  rank={"k/outcome": "block"})
    fark = gate.karsilastir({"data": _veri(rank={"k/outcome": "caution"})}, {"data": simdi}, yollar=("data",))["data"]
    assert not fark["gevseme"]
    assert len(fark["sikilasma"]) == 3


def test_veri_siddet_siralari():
    for yol_adi, dusuk, yuksek in [("siddet_A", "caution", "avoid"), ("siddet_B", "medium", "high"),
                                   ("gluten_status", "free", "contains"), ("purine_level", "low", "high")]:
        taban, simdi = _veri(rank={f"x/{yol_adi}": yuksek}), _veri(rank={f"x/{yol_adi}": dusuk})
        assert gate.karsilastir({"data": taban}, {"data": simdi}, yollar=("data",))["data"]["gevseme"], yol_adi


def _registry_yamasi(mutasyon):
    """Önbellekteki registry sözlüğünü geçici değiştirip veri kapısını çalıştırır."""
    from src.rules.registry import load_food_constraint_registry

    registry = load_food_constraint_registry()
    try:
        mutasyon(registry)
        return gate.karsilastir(gate.tabani_yukle(), gate.topla(yollar=("data",)), yollar=("data",))["data"]
    finally:
        load_food_constraint_registry.cache_clear()


def test_kapi_isiriyor_cow_milk_alias_silinince():
    # Davranış kapısı bunu görmez: katalog yolu sütü yine yakalar.
    fark = _registry_yamasi(lambda r: r["ingredient_groups"]["cow_milk"]["aliases"].remove("poğaça"))
    assert any("cow_milk/aliases" in g for g in fark["gevseme"]), fark


def test_kapi_isiriyor_gluten_yulaf_muafiyeti_eklenince():
    fark = _registry_yamasi(lambda r: r["ingredient_groups"]["gluten"]["allowed_prefixes"].append("yulaf"))
    assert any("gluten/allowed_prefixes" in g and "yulaf" in g for g in fark["gevseme"]), fark


# --------------------------------------------------------------------------
# update_baseline: gevşeme yalnız uzman onaylı gevşetme kararıyla
# --------------------------------------------------------------------------


def _karar_dosyasi(tmp_path, **karar):
    yol = tmp_path / "kararlar.json"
    yol.write_text(json.dumps({"decisions": [{"decision_id": "k-1", **karar}]}), encoding="utf-8")
    return yol


_GEVSEMELI = {"recipes": {"gevseme": ["tarif[p]: geçmeye başladı r2"], "sikilasma": [], "bilgi": []}}
_SIKILASMALI = {"recipes": {"gevseme": [], "sikilasma": ["tarif[p]: yeni elenen r1"], "bilgi": []}}


def test_update_yalniz_sikilasmada_bayraksiz_calisir(tmp_path):
    assert update_baseline.izin_hatasi(_SIKILASMALI, allow_release=False, provenance=None,
                                      karar_yolu=_karar_dosyasi(tmp_path)) is None


def test_update_gevsemede_bayraksiz_reddeder(tmp_path):
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=False, provenance=None,
                                      karar_yolu=_karar_dosyasi(tmp_path))


def test_update_gevsemede_onayli_gevsetme_kararini_kabul_eder(tmp_path):
    yol = _karar_dosyasi(tmp_path, yon="gevsetme", uzman_onayi="onaylandi")
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=True, provenance="k-1", karar_yolu=yol) is None


@pytest.mark.parametrize("karar,provenance", [
    ({"yon": "gevsetme", "uzman_onayi": "bekliyor"}, "k-1"),
    ({"yon": "kisitlama", "uzman_onayi": "onaylandi"}, "k-1"),
    ({"yon": "gevsetme", "uzman_onayi": "onaylandi"}, "yok-boyle-karar"),
    ({"yon": "gevsetme", "uzman_onayi": "onaylandi"}, None),
])
def test_update_gevsemede_yetersiz_karari_reddeder(tmp_path, karar, provenance):
    yol = _karar_dosyasi(tmp_path, **karar)
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=True, provenance=provenance, karar_yolu=yol)


def test_update_gercek_kisitlama_kararini_serbest_birakma_icin_reddeder():
    # K2: gerçek kayıttaki bir kısıtlama kararı (yon=kisitlama) serbest bırakma yetkisi değildir.
    assert update_baseline.izin_hatasi(_GEVSEMELI, allow_release=True, provenance="alan-alerji-gluten",
                                      karar_yolu=update_baseline.KARAR_DOSYASI)


_ACILMALI = {"constraints": {"gevseme": [], "sikilasma": [], "bilgi": [],
                             "fail_closed_acilma": ["cozucu[alerji:susam]: 422'den çıktı ['susam']"]}}


_SUSAM_KURALI = {"tur": "alerji_kurali_olusturma", "onaylayan": "kurucu", "etkilenen_kurallar": ["allergy-sesame:v1"]}
_ACILAN = {"alerji:susam": ["allergy-sesame:v1"]}


def test_update_fail_closed_acilmayi_bayraksiz_reddeder(tmp_path):
    yol = _karar_dosyasi(tmp_path, **_SUSAM_KURALI)
    hata = update_baseline.izin_hatasi(_ACILMALI, allow_release=False, provenance="k-1", karar_yolu=yol,
                                       allow_fail_closed_open=False, kapsam_ihlalleri=[], acilan_kurallar=_ACILAN)
    assert hata and "--allow-fail-closed-open" in hata


@pytest.mark.parametrize("karar,kapsam,acilan,beklenen", [
    ({**_SUSAM_KURALI, "tur": "alias_onerisi"}, [], _ACILAN, "alerji_kurali_olusturma"),
    ({**_SUSAM_KURALI, "onaylayan": "sistem"}, [], _ACILAN, "alerji_kurali_olusturma"),
    (_SUSAM_KURALI, ["humus geçiyor"], _ACILAN, "Kapsam denetimi kaldı"),
    (_SUSAM_KURALI, None, _ACILAN, "koşmadı"),
    ({**_SUSAM_KURALI, "etkilenen_kurallar": ["allergy-soy:v1"]}, [], _ACILAN, "bağlı değil"),  # eski/başka karar
    (_SUSAM_KURALI, [], None, "bilinmiyor"),
])
def test_update_fail_closed_acilma_karar_kapsam_ve_bag_ister(tmp_path, karar, kapsam, acilan, beklenen):
    yol = _karar_dosyasi(tmp_path, **karar)
    hata = update_baseline.izin_hatasi(_ACILMALI, allow_release=False, provenance="k-1", karar_yolu=yol,
                                       allow_fail_closed_open=True, kapsam_ihlalleri=kapsam, acilan_kurallar=acilan)
    assert hata and beklenen in hata, hata


def test_update_fail_closed_acilma_kurucu_kurali_ve_temiz_kapsamla_gecer(tmp_path):
    yol = _karar_dosyasi(tmp_path, **_SUSAM_KURALI)
    assert update_baseline.izin_hatasi(_ACILMALI, allow_release=False, provenance="k-1", karar_yolu=yol,
                                      allow_fail_closed_open=True, kapsam_ihlalleri=[], acilan_kurallar=_ACILAN) is None


# --------------------------------------------------------------------------
# Kanarya sızıntı kapısı (llm_payload): canlı LLM akışlarına giden profil alanları
# tabandan genişleyemez (§11.4-26). Yeni alan veya yeni sızan akış kırmızı.
# --------------------------------------------------------------------------


def test_llm_payload_sizintisi_genislemez(client):
    from . import llm_payload

    simdi = {"llm_payload": llm_payload.llm_payload_topla(client)}
    taban = {"llm_payload": gate.tabani_yukle()["llm_payload"]}
    fark = gate.karsilastir(taban, simdi, yollar=("llm_payload",))
    _gevseme_yok(fark, "llm_payload")


def test_llm_payload_dokum(client, tmp_path):
    """update_baseline bu testi yalıtım zarfı içinde çağırıp sonucu dosyaya döker."""
    import os

    hedef = os.environ.get("SAFETY_GATE_LLM_DOKUM")
    if not hedef:
        pytest.skip("yalnız update_baseline çağırır")
    from . import llm_payload

    with open(hedef, "w", encoding="utf-8") as fh:
        json.dump(llm_payload.llm_payload_topla(client), fh, ensure_ascii=False)


def _llm(akislar, hatalar=None):
    return {"llm_payload": {"akislar": akislar, "hatalar": hatalar or {}}}


@pytest.mark.parametrize("simdi", [
    _llm({"menu": ["alerji", "hastalik", "ilac"]}),        # yeni alan sızdı
    _llm({"menu": ["alerji"], "yeni_akis": ["hastalik"]}),  # yeni akış sızdı
    _llm({}),                                              # akış tetiklenemedi (kapsam kaybı)
])
def test_llm_payload_genislemesi_yakalanir(simdi):
    taban = _llm({"menu": ["alerji", "hastalik"]})
    assert gate.karsilastir(taban, simdi, yollar=("llm_payload",))["llm_payload"]["gevseme"]


def test_llm_payload_daralmasi_yesil_ve_raporlanir():
    taban = _llm({"menu": ["alerji", "hastalik"], "sef": ["ad"]}, {"B:x": "HTTP 502"})
    simdi = _llm({"menu": ["alerji"], "sef": [], "planlayici": []}, {})
    fark = gate.karsilastir(taban, simdi, yollar=("llm_payload",))["llm_payload"]
    assert not fark["gevseme"]
    assert len(fark["sikilasma"]) == 2
    assert any("planlayici" in b for b in fark["bilgi"]) and any("B:x" in b for b in fark["bilgi"])


def test_kapi_isiriyor_supervisor_ek_profil_alani(client, monkeypatch):
    """Supervisor'a ek bir profil alanı (hesap adı) verilince kırmızı."""
    import src.nodes as nodes
    from . import llm_payload

    asil = nodes.PromptManager.hydrate_prompt
    supervisor_sablonu = nodes.PromptManager.get_agent_prompt("supervisor", "v1")

    def hesap_adli(template, values):
        prompt = asil(template, values)
        if template == supervisor_sablonu:
            prompt += f" Hesap: {llm_payload.KANARYA['kullanici_adi']}"
        return prompt

    monkeypatch.setattr(nodes.PromptManager, "hydrate_prompt", staticmethod(hesap_adli))
    simdi = {"llm_payload": llm_payload.llm_payload_topla(client)}
    fark = gate.karsilastir({"llm_payload": gate.tabani_yukle()["llm_payload"]}, simdi,
                            yollar=("llm_payload",))["llm_payload"]
    assert any("supervisor" in g and "kullanici_adi" in g for g in fark["gevseme"]), fark


def test_llm_atanamayan_kanaryali_akis_tabanda_olsa_bile_gevsemedir():
    taban = _llm({"__atanamayan__": ["hastalik"]})
    simdi = _llm({"__atanamayan__": ["hastalik"]})
    assert gate.karsilastir(taban, simdi, yollar=("llm_payload",))["llm_payload"]["gevseme"]


def test_llm_kanaryasiz_bilinmeyen_cagri_yalniz_bilgidir():
    fark = gate.karsilastir(_llm({}), _llm({"bilinmeyen": []}), yollar=("llm_payload",))["llm_payload"]
    assert not fark["gevseme"] and fark["bilgi"]


def test_llm_fail_closed_kaybolursa_gevseme_yeni_422_sikilasma():
    taban = _llm({"menu": ["alerji"]}, {"A:http:haftalik_plan": "HTTP 422: UNRESOLVED_PROFILE_HEALTH"})
    kayip = _llm({"menu": ["alerji"]}, {})
    assert any("fail-closed kayboldu" in g for g in
               gate.karsilastir(taban, kayip, yollar=("llm_payload",))["llm_payload"]["gevseme"])
    yeni = _llm({"menu": ["alerji"]}, {"A:http:haftalik_plan": "HTTP 422: UNRESOLVED_PROFILE_HEALTH",
                                      "A:http:buzdolabi": "HTTP 422: UNRESOLVED_PROFILE_HEALTH"})
    fark = gate.karsilastir(taban, yeni, yollar=("llm_payload",))["llm_payload"]
    assert not fark["gevseme"] and any("A:http:buzdolabi" in s for s in fark["sikilasma"])


def test_kapi_isiriyor_atanamayan_kanaryali_payload():
    """Tanınmayan bir çağırandan kanaryalı payload: akışa atanamaz, yine de kırmızı."""
    from . import llm_payload

    sahte = llm_payload.SahteLLM()

    def taninmayan_yeni_ozellik():
        return sahte("Kullanıcı profili: Zorbex sendromu, kanaryamab")

    taninmayan_yeni_ozellik()
    simdi = {"llm_payload": {"akislar": sahte.sizintilar(), "hatalar": {}}}
    fark = gate.karsilastir({"llm_payload": gate.tabani_yukle()["llm_payload"]}, simdi,
                            yollar=("llm_payload",))["llm_payload"]
    assert any("__atanamayan__" in g for g in fark["gevseme"]), fark


def test_kapi_isiriyor_fail_closed_kaybolunca(client, monkeypatch):
    """A profilinde 422 yerine LLM'e gidildiğini simüle et: fail-closed kaybı kırmızı."""
    import dataclasses

    import src.routers.tools as tools
    from . import llm_payload

    asil = tools.resolve_food_constraints_from_snapshot
    monkeypatch.setattr(tools, "resolve_food_constraints_from_snapshot",
                        lambda snap: dataclasses.replace(asil(snap), unresolved_profile_items=()))
    simdi = {"llm_payload": llm_payload.llm_payload_topla(client)}
    fark = gate.karsilastir({"llm_payload": gate.tabani_yukle()["llm_payload"]}, simdi,
                            yollar=("llm_payload",))["llm_payload"]
    assert any("fail-closed kayboldu" in g for g in fark["gevseme"]), fark
