"""P0-3b alias öneri hattı: onay kriteri, konsensüs, --apply geri alma, girdi sınırı (ağsız)."""
import builtins
import json
import pathlib
import shutil

import pytest

from scripts.catalog_pipeline import hat


@pytest.fixture(scope="module")
def tarifler():
    return hat.fikstur_oku()


@pytest.fixture(scope="module")
def registry_ham():
    return json.loads(hat.REGISTRY.read_text(encoding="utf-8"))


def _sahte_llm(yanit_uretici):
    kayit = {"istemler": []}

    def invoke(istem, **_kwargs):
        from langchain_core.messages import AIMessage

        kayit["istemler"].append(istem)
        return AIMessage(content=json.dumps(yanit_uretici(len(kayit["istemler"]), istem), ensure_ascii=False))

    return invoke, kayit


def test_tohum_disinda_hicbir_sey_llmsiz_onayli_sayilmaz(tarifler, registry_ham):
    oneriler, _ = hat.oneri_uret(tarifler, registry_ham)
    assert oneriler
    for o in oneriler:
        if o["otomatik_uygun"]:
            assert "tohum" in o["kaynak"], o
    assert any("deterministik" in o["kaynak"] and not o["otomatik_uygun"] for o in oneriler)


def test_yeni_kural_isteyen_oneri_otomatik_uygulanmaz(tmp_path, tarifler):
    """Yeni grup + kural alerjeni tanınır yapar ve 422'yi kaldırır: tohum bile olsa kurucu onayı ister."""
    reg, _ = _kopyala(tmp_path)
    tahin = next(o for o in _oneriler(reg, tarifler) if o["alias"] == "tahin")
    assert "tohum" in tahin["kaynak"] and tahin["yeni_kural"]
    assert not tahin["otomatik_uygun"]
    assert "422" in tahin["neden"]


def test_mevcut_gruba_tohum_alias_otomatik_uygun_olabilir(tmp_path, tarifler):
    """Mevcut gruba alias eklemek 422 kaldırmaz; tohum ve şüphesizse otomatik adaydır."""
    reg, _ = _kopyala(tmp_path)
    ham = json.loads(reg.read_text(encoding="utf-8"))
    ham["ingredient_groups"]["egg"]["aliases"].remove("mayonez")  # tohum satırı yeniden aday olsun
    reg.write_text(json.dumps(ham, ensure_ascii=False, indent=2), encoding="utf-8")
    mayonez = next(o for o in _oneriler(reg, tarifler) if o["alias"] == "mayonez")
    assert not mayonez["yeni_kural"] and mayonez["otomatik_uygun"] is (not mayonez["supheli"])


def test_tek_aile_llm_konsensusu_otomatik_onayli_sayilmaz(tarifler, registry_ham):
    # 5 örnekten 4'ünde "badem unu" -> sert_kabuklu; tek aile olduğu için otomatik değil.
    def uretici(sira, istem):
        return {"badem unu": ["sert_kabuklu"]} if "badem unu" in istem and sira % 5 != 0 else {}

    invoke, kayit = _sahte_llm(uretici)
    adlar = ["badem unu", "domates"]
    oneriler, ist = hat.llm_oneriler(adlar, registry_ham, ornek=5, invoke=invoke)
    assert ist["istek"] == 5
    badem = [o for o in oneriler if o["alias"] == "badem unu"]
    assert not badem or badem[0]["konsensus"].startswith("tek_aile")  # kök kapsıyorsa hiç önerilmez
    tum, _ = hat.oneri_uret(tarifler, registry_ham, llm_oner=lambda a, r: (
        [hat._oneri("soya", "soya fasulyesi", "llm", konsensus="tek_aile 5/5", aile_sayisi=1)], {}))
    llm_satiri = next(o for o in tum if o["alias"] == "soya fasulyesi")
    assert not llm_satiri["otomatik_uygun"]
    # İsteğe yalnız malzeme adları girer.
    for istem in kayit["istemler"]:
        assert set(json.loads(istem.rsplit("Malzemeler: ", 1)[1])) <= set(adlar)


def test_konsensus_esigi_altindaki_llm_onerisi_atilir(registry_ham):
    invoke, _ = _sahte_llm(lambda sira, istem: {"kinoa": ["susam"]} if sira <= 3 else {})
    oneriler, _ = hat.llm_oneriler(["kinoa"], registry_ham, ornek=5, invoke=invoke)
    assert oneriler == []


def _kopyala(tmp_path):
    """Canlı registry'den susam grubu ve kuralı çıkarılmış kopya: sonuç canlı dosyanın durumuna bağlı
    olmasın ve yeni grup + kural oluşturma yolu hep sınansın."""
    ham = json.loads(hat.REGISTRY.read_text(encoding="utf-8"))
    ham["ingredient_groups"].pop("sesame", None)
    ham["profile_rules"] = [r for r in ham["profile_rules"] if r.get("ingredient_group") != "sesame"]
    reg = tmp_path / "food_constraints.json"
    prov = tmp_path / "provenance.json"
    reg.write_text(json.dumps(ham, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copy(hat.PROVENANS, prov)
    return reg, prov


def _oneriler(reg, tarifler):
    return hat.oneri_uret(tarifler, json.loads(reg.read_text(encoding="utf-8")))[0]


def test_apply_gevsemede_iki_dosyayi_da_geri_alir(tmp_path, tarifler, registry_ham):
    reg, prov = _kopyala(tmp_path)
    once = (reg.read_bytes(), prov.read_bytes())
    oneriler = _oneriler(reg, tarifler)
    tahin = next(o for o in oneriler if o["alias"] == "tahin")
    sonuc = hat.uygula([tahin["oneri_id"]], oneriler, registry_yolu=reg, provenans_yolu=prov,
                       kapi=lambda: {"gevseme": ["tarif[x]: geçmeye başladı"]})
    assert sonuc == {"uygulandi": False, "gevseme": ["tarif[x]: geçmeye başladı"]}
    assert (reg.read_bytes(), prov.read_bytes()) == once


def test_apply_sikilasmada_yazar_ve_registry_gecerli_kalir(tmp_path, monkeypatch, tarifler, registry_ham):
    from src.rules import registry as reg_mod

    reg, prov = _kopyala(tmp_path)
    eski_surum = json.loads(reg.read_text(encoding="utf-8"))["version"]
    oneriler = _oneriler(reg, tarifler)
    tahin = next(o for o in oneriler if o["alias"] == "tahin")
    sonuc = hat.uygula([tahin["oneri_id"]], oneriler, registry_yolu=reg, provenans_yolu=prov,
                       kapi=lambda: {"gevseme": []})
    assert sonuc["uygulandi"] is True
    yeni = json.loads(reg.read_text(encoding="utf-8"))
    assert "tahin" in yeni["ingredient_groups"]["sesame"]["aliases"]
    assert any(r["rule_id"] == "allergy-sesame:v1" for r in yeni["profile_rules"])
    assert yeni["version"] != eski_surum
    karar = json.loads(prov.read_text(encoding="utf-8"))
    kayit = next(k for k in karar["decisions"] if k["alias"] == "tahin")
    assert (kayit["tur"], kayit["yon"], kayit["onaylayan"], kayit["onay_turu"], kayit["gerekli_uzman"]) == \
        ("alias_onerisi", "kisitlama", "kurucu", "gecici_kisitlama", "diyetisyen")
    assert "alias_onerisi" in karar["alan_degerleri"]["tur"]
    monkeypatch.setattr(reg_mod, "FOOD_CONSTRAINT_RULE_PATH", reg)
    reg_mod.load_food_constraint_registry.cache_clear()
    try:
        yuklenen = reg_mod.load_food_constraint_registry()  # ürünün doğrulayıcısı
        assert "tahin" in yuklenen["ingredient_groups"]["sesame"]["aliases"]
    finally:
        monkeypatch.undo()
        reg_mod.load_food_constraint_registry.cache_clear()


def test_apply_registry_bicimini_korur_yalniz_ekler(tmp_path, tarifler, registry_ham):
    """Klinik dosya incelemesi için: sürüm satırı dışında hiçbir satır silinmez/yeniden biçimlenmez."""
    import difflib

    _, prov = _kopyala(tmp_path)
    reg = tmp_path / "gercek_bicim.json"
    shutil.copy(hat.REGISTRY, reg)  # gerçek dosyanın biçimi
    once = reg.read_text(encoding="utf-8").splitlines()
    eski_surum = json.loads(reg.read_text(encoding="utf-8"))["version"]
    oneriler = _oneriler(reg, tarifler)
    # Mevcut gruba alias (yumurta) + canlı durumda varsa bir yeni grup/kural yolu birlikte.
    oneriler.append(hat._oneri("yumurta", "ev yapımı mayonez", "tohum", konsensus="tohum", gerekce="test"))
    yeni_kural = [o["oneri_id"] for o in oneriler if o.get("yeni_kural")][:1]
    idler = [o["oneri_id"] for o in oneriler if o["alias"] == "ev yapımı mayonez"] + yeni_kural
    assert hat.uygula(idler, oneriler, registry_yolu=reg, provenans_yolu=prov,
                      kapi=lambda: {"gevseme": []})["uygulandi"]
    sonra = reg.read_text(encoding="utf-8")
    fark = list(difflib.unified_diff(once, sonra.splitlines(), lineterm=""))
    silinen = [s for s in fark if s.startswith("-") and not s.startswith("---")]
    eklenen = [s for s in fark if s.startswith("+") and not s.startswith("+++")]
    yumurta_satiri = next(s for s in once if '"aliases"' in s and '"mayonez"' in s)
    # Yalnız sürüm satırı ve alias eklenen liste satırı değişir; o satır yalnız yeni öğeyi alır.
    assert silinen == [f'-  "version": "{eski_surum}",', f"-{yumurta_satiri}"], silinen
    beklenen = yumurta_satiri.replace('"mayonez"]', '"mayonez", "ev yapımı mayonez"]')
    assert f"+{beklenen}" in eklenen
    assert "ev yapımı mayonez" in json.loads(sonra)["ingredient_groups"]["egg"]["aliases"]


def test_registry_metni_bos_listeye_virgulsuz_ekler():
    eski = {"version": "x:v1", "ingredient_groups": {"g": {"aliases": [], "allowed_prefixes": []}},
            "profile_rules": []}
    metin = json.dumps(eski, indent=2)
    yeni = {**eski, "version": "x:v2", "ingredient_groups": {"g": {"aliases": ["a"], "allowed_prefixes": []}}}
    assert json.loads(hat._registry_metni(metin, eski, yeni)) == yeni


def test_her_registry_eklemesi_icin_provenans_kaydi_var(tmp_path, tarifler):
    """Katalogdan gelen alias'lar (soya sütü, tofu...) ve yeni kural da ayrı karar kaydı alır."""
    reg, prov = _kopyala(tmp_path)
    ham = json.loads(reg.read_text(encoding="utf-8"))
    ham["ingredient_groups"].pop("soy", None)
    ham["profile_rules"] = [r for r in ham["profile_rules"] if r.get("ingredient_group") != "soy"]
    reg.write_text(json.dumps(ham, ensure_ascii=False, indent=2), encoding="utf-8")
    oneriler = _oneriler(reg, tarifler)
    soya_sosu = next(o for o in oneriler if o["alias"] == "soya sosu")
    assert hat.uygula([soya_sosu["oneri_id"]], oneriler, registry_yolu=reg, provenans_yolu=prov,
                      kapi=lambda: {"gevseme": []})["uygulandi"]
    grup = json.loads(reg.read_text(encoding="utf-8"))["ingredient_groups"]["soy"]["aliases"]
    kararlar = json.loads(prov.read_text(encoding="utf-8"))["decisions"]
    kayitli = {k["alias"] for k in kararlar if k["tur"] == "alias_onerisi"}
    assert {"tofu", "soya sütü", "soya sosu", "soya"} <= set(grup)
    assert set(grup) <= kayitli, sorted(set(grup) - kayitli)
    assert any(k["tur"] == "alerji_kurali_olusturma" and k["alias"] == "allergy-soy:v1" for k in kararlar)


def test_girdi_fikstur_disindan_veri_okumaz(monkeypatch, registry_ham):
    import sqlite3

    okunan: list[str] = []
    asil_open, asil_read = builtins.open, pathlib.Path.read_text

    def kayitli_open(yol, *a, **k):
        okunan.append(str(yol))
        return asil_open(yol, *a, **k)

    def kayitli_read(self, *a, **k):
        okunan.append(str(self))
        return asil_read(self, *a, **k)

    def db_yasak(*_a, **_k):
        raise AssertionError("hat veritabanına dokunmamalı")

    monkeypatch.setattr(builtins, "open", kayitli_open)
    monkeypatch.setattr(pathlib.Path, "read_text", kayitli_read)
    monkeypatch.setattr(sqlite3, "connect", db_yasak)
    tarifler = hat.fikstur_oku()
    hat.oneri_uret(tarifler, registry_ham)
    izinli = {str(hat.FIKSTUR), str(hat.KATALOG), str(hat.REGISTRY)}
    disari = [y for y in okunan if y.endswith((".json", ".db", ".csv", ".yaml")) and y not in izinli]
    assert not disari, disari
    assert str(hat.FIKSTUR) in okunan
