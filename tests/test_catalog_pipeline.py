"""P0-3b alias öneri hattı: onay kriteri, konsensüs, --apply geri alma, girdi sınırı (ağsız)."""
import builtins
import copy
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


def test_tohum_disinda_hicbir_sey_llmsiz_onayli_sayilmaz(tmp_path, tarifler):
    reg, _ = _kopyala(tmp_path)  # canlı registry'de tohumların hepsi uygulanmış olabilir
    oneriler = _oneriler(reg, tarifler)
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
    bas, son = yumurta_satiri.rsplit('"]', 1)
    beklenen = f'{bas}", "ev yapımı mayonez"]{son}'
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


def test_grup_oneri_kaydindan_degil_tanim_tablosundan_gelir(tmp_path):
    """Bayat ya da elle düzenlenmiş kayıttaki `grup` alanı hedef grubu değiştiremez."""
    reg, _ = _kopyala(tmp_path)
    oneri = hat._oneri("susam", "tahin", "tohum", konsensus="tohum", gerekce="test")
    oneri["grup"] = "fish"
    yeni, _ = hat.registry_uygula_ayrintili(json.loads(reg.read_text(encoding="utf-8")), [oneri])
    assert "tahin" in yeni["ingredient_groups"]["sesame"]["aliases"]
    assert "tahin" not in yeni["ingredient_groups"]["fish"]["aliases"]
    with pytest.raises(ValueError, match="bilinmeyen alerjen"):
        hat.registry_uygula_ayrintili(yeni, [{**oneri, "alerjen": "uydurma"}])


def test_yeni_kural_katalog_alerjen_kosulunu_tasir(tmp_path):
    """Katalog kodu olan alerjen (soya) mevcut alerji kuralları gibi katalog yolundan da tetiklenir."""
    from src.rules import registry as reg_mod

    reg, _ = _kopyala(tmp_path)
    ham = json.loads(reg.read_text(encoding="utf-8"))
    ham["ingredient_groups"].pop("soy", None)
    ham["profile_rules"] = [r for r in ham["profile_rules"] if r.get("ingredient_group") != "soy"]
    oneriler = [hat._oneri("soya", "soya sosu", "tohum", konsensus="tohum", gerekce="test"),
                hat._oneri("susam", "tahin", "tohum", konsensus="tohum", gerekce="test")]
    yeni = hat._surum_artir(hat.registry_uygula(ham, oneriler))
    kurallar = {r["rule_id"]: r for r in yeni["profile_rules"]}
    assert kurallar["allergy-soy:v1"]["catalog_conditions"] == [
        {"field": "allergens", "operator": "contains", "value": "soy"}]
    assert kurallar["allergy-sesame:v1"]["catalog_conditions"] == []  # katalogda susam kodu yok
    reg.write_text(json.dumps(yeni, ensure_ascii=False, indent=2), encoding="utf-8")
    asil = reg_mod.FOOD_CONSTRAINT_RULE_PATH
    try:
        reg_mod.FOOD_CONSTRAINT_RULE_PATH = reg
        reg_mod.load_food_constraint_registry.cache_clear()
        yuklenen = {r["rule_id"]: r for r in reg_mod.load_food_constraint_registry()["profile_rules"]}
        assert yuklenen["allergy-soy:v1"]["catalog_conditions"][0]["value"] == "soy"
    finally:
        reg_mod.FOOD_CONSTRAINT_RULE_PATH = asil
        reg_mod.load_food_constraint_registry.cache_clear()


@pytest.fixture
def apply_ortami(tmp_path, monkeypatch):
    """--apply için: susamsız registry kopyası, geçici çıktı dizini, uygula() yakalanır (dosya yazmaz)."""
    reg, _ = _kopyala(tmp_path)
    cikti = tmp_path / "cikti"
    cikti.mkdir()
    monkeypatch.setattr(hat, "REGISTRY", reg)
    monkeypatch.setattr(hat, "CIKTI", cikti)
    yakalanan: dict = {}

    def sahte_uygula(idler, oneriler, **_k):
        yakalanan.update(idler=list(idler), oneriler=copy.deepcopy(oneriler))
        secili = [o for o in oneriler if o["oneri_id"] in idler]
        if len(secili) != len(set(idler)):
            raise ValueError(f"bilinmeyen öneri: {sorted(set(idler) - {o['oneri_id'] for o in secili})}")
        return {"uygulandi": True, "gevseme": [], "kapi": {"cozulen_422": ["alerji:susam"], "gevseme": []}}

    monkeypatch.setattr(hat, "uygula", sahte_uygula)
    return cikti, yakalanan


def _kayit_yaz(cikti, oneriler):
    (cikti / "oneriler.json").write_text(json.dumps({"istatistik": {}, "simulasyon": None, "oneriler": oneriler},
                                                    ensure_ascii=False), encoding="utf-8")


def test_apply_onerileri_bayat_kayittan_degil_yeniden_uretir(apply_ortami, capsys):
    cikti, yakalanan = apply_ortami
    bayat = hat._oneri("susam", "tahin", "tohum", konsensus="tohum", gerekce="bayat")
    bayat.update(grup="fish", supheli=False, otomatik_uygun=True, etkilenen_tarif=999)
    _kayit_yaz(cikti, [bayat])
    assert hat.main(["--apply", "susam:tahin"]) == 0
    tahin = next(o for o in yakalanan["oneriler"] if o["oneri_id"] == "susam:tahin")
    assert tahin["grup"] == "sesame" and tahin["yeni_kural"]
    assert tahin["etkilenen_tarif"] != 999 and "bayat" not in tahin["gerekce"]
    cikis = capsys.readouterr().out
    assert "UYARI: 1 fikstür profili artık 422 değil" in cikis and "422 KALKTI: alerji:susam" in cikis


def test_apply_guncel_setta_olmayan_idyi_reddeder(apply_ortami, capsys):
    cikti, _ = apply_ortami
    _kayit_yaz(cikti, [hat._oneri("susam", "fikstürde olmayan helva", "llm", konsensus="tek_aile 5/5",
                                  aile_sayisi=1)])
    assert hat.main(["--apply", "susam:fiksturde-olmayan-helva"]) == 2
    assert "bilinmeyen öneri" in capsys.readouterr().out


def test_apply_kayitli_llm_onerisini_saglayiciya_gitmeden_yeniden_kurar(apply_ortami, tarifler):
    cikti, yakalanan = apply_ortami
    ad = next(a for a in hat.malzeme_adlari(tarifler) if a == "domates")
    kayitli = hat._oneri("hardal", ad, "llm", konsensus="tek_aile 4/5", aile_sayisi=1)
    kayitli["grup"] = "fish"
    _kayit_yaz(cikti, [kayitli])
    assert hat.main(["--apply", kayitli["oneri_id"]]) == 0
    o = next(o for o in yakalanan["oneriler"] if o["oneri_id"] == kayitli["oneri_id"])
    assert o["kaynak"] == ["llm"] and o["grup"] == "mustard" and not o["otomatik_uygun"]


def test_cozulen_uyarisi_yalniz_uygulanan_ve_422_kaldiran_sonucta():
    assert hat._cozulen_uyarisi({"uygulandi": False, "kapi": {"cozulen_422": ["x"]}}) == []
    assert hat._cozulen_uyarisi({"uygulandi": True, "kapi": {"cozulen_422": []}}) == []
    assert hat._cozulen_uyarisi({"uygulandi": True, "gevseme": []}) == []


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


# --- Fail-closed açılma (kurucu kararı 26.09, madde 1): 422 kaldıran uygulama izin + temiz kapsam ister ---

@pytest.mark.parametrize("kapi_sonucu,izin", [
    ({"gevseme": [], "fail_closed_acilma": ["cozucu[alerji:susam]: 422'den çıktı"]}, False),
    ({"gevseme": [], "fail_closed_acilma": ["x"], "kapsam_ihlalleri": ["humus geçiyor"]}, True),
    ({"gevseme": [], "fail_closed_acilma": ["x"], "kapsam_ihlalleri": None}, True),
])
def test_apply_fail_closed_acilmada_izin_ya_da_kapsam_yoksa_geri_alir(tmp_path, tarifler, kapi_sonucu, izin):
    reg, prov = _kopyala(tmp_path)
    once = (reg.read_bytes(), prov.read_bytes())
    oneriler = _oneriler(reg, tarifler)
    tahin = next(o for o in oneriler if o["alias"] == "tahin")
    sonuc = hat.uygula([tahin["oneri_id"]], oneriler, registry_yolu=reg, provenans_yolu=prov,
                       kapi=lambda: kapi_sonucu, fail_closed_izni=izin)
    assert sonuc["uygulandi"] is False and sonuc["gevseme"]
    assert (reg.read_bytes(), prov.read_bytes()) == once


def test_apply_fail_closed_acilma_izin_ve_temiz_kapsamla_yazar(tmp_path, tarifler):
    reg, prov = _kopyala(tmp_path)
    oneriler = _oneriler(reg, tarifler)
    tahin = next(o for o in oneriler if o["alias"] == "tahin")
    sonuc = hat.uygula([tahin["oneri_id"]], oneriler, registry_yolu=reg, provenans_yolu=prov,
                       kapi=lambda: {"gevseme": [], "fail_closed_acilma": ["x"], "kapsam_ihlalleri": []},
                       fail_closed_izni=True)
    assert sonuc["uygulandi"] is True


_HUMUSLU = {"recipe_id": "r-humus", "ad": "Humuslu Tabak", "kategori": "x", "hazirlanis": "",
            "malzemeler_json": json.dumps([{"ad": "humus", "ham_ad": "humus"}])}
_KAYIT = [{"alerjen": "susam", "alias": "humus", "kaynak": ["llm"]}]
_DEGERLER = {"alerji:susam, soya": ["susam, soya"], "alerji:lupin": ["lupin alerjisi"]}


def _kapsam(gecen, menu=None, kayit=_KAYIT, acilan=("alerji:susam, soya",)):
    menu_temiz = {v: False for v in hat.KAPSAM_MENU_VAKALARI}
    kayit = kayit + [{"alerjen": "soya", "alias": "miso", "kaynak": ["llm"]}] if kayit else kayit
    return hat.kapsam_denetimi({"recipes": {"gecen": gecen}, "menu": {**menu_temiz, **(menu or {})}},
                               [_HUMUSLU], kayit, list(acilan), _DEGERLER)


def test_kapsam_denetimi_acilan_profili_kendi_alerjenleriyle_denetler():
    """İnceleme ajanının senaryosu: "susam, soya" 422'den çıkınca humus içeren tarif o profilde geçemez."""
    assert any("humus" in s for s in _kapsam({"alerji:susam, soya": ["r-humus"]}))
    assert _kapsam({"alerji:susam, soya": []}) == []
    assert any("menu[susam alerjisi]" in s for s in _kapsam({"alerji:susam, soya": []}, {"susam alerjisi": True}))


def test_kapsam_denetimi_tanimsiz_alerjen_acilirsa_ihlal():
    assert any("kapsam tanımı yok" in s for s in _kapsam({"alerji:lupin": []}, acilan=("alerji:lupin",)))


def test_kapsam_denetimi_llm_listesi_yoksa_kosmadi_sayilir():
    assert _kapsam({"alerji:susam, soya": []}, kayit=[]) is None


# Kurucu kararı 27.09 öğlen, B2 (a): "LLM'e soruldu, sonuç çıkmadı" ≠ "hiç sorulmadı".
_TOHUMLU = {"recipe_id": "r-tohum", "ad": "Tohumlu Tabak", "kategori": "x", "hazirlanis": "",
            "malzemeler_json": json.dumps([{"ad": "tahin", "ham_ad": "tahin"}])}


def _sorulan_kapsam(gecen, sorulan):
    menu_temiz = {v: False for v in hat.KAPSAM_MENU_VAKALARI}
    return hat.kapsam_denetimi({"recipes": {"gecen": gecen}, "menu": menu_temiz}, [_TOHUMLU], [],
                               ["alerji:susam"], {"alerji:susam": ["susam"]}, sorulan_kodlar=sorulan)


def test_kapsam_sorulan_ama_satirsiz_kod_kurucu_tohumuyla_denetlenir():
    assert _sorulan_kapsam({"alerji:susam": []}, set()) is None  # hiç sorulmadı: koşmadı
    assert _sorulan_kapsam({"alerji:susam": []}, {"susam"}) == []  # soruldu, tohum tarifi geçmiyor: temiz
    ihlal = _sorulan_kapsam({"alerji:susam": ["r-tohum"]}, {"susam"})  # tohum ("tahin") içeren tarif geçiyor
    assert ihlal and "tahin" in ihlal[0]


def test_profil_alerjenleri_en_uzun_eslesmeyi_kullanir():
    """Motor gibi: "antep fıstığı" profili yalnız Antep'tir; içindeki "fıstık" çam/yer fıstığına atfedilmez.
    Yalın "fıstık" ise üst kümedir (kurucu kararı 27.09 B2)."""
    antep = hat._profil_alerjenleri(["antep fıstığı alerjisi"])
    assert "antep_fistigi" in antep and not antep & {"cam_fistigi", "yer_fistigi"}
    cam = hat._profil_alerjenleri(["çam fıstığı"])
    assert "cam_fistigi" in cam and not cam & {"antep_fistigi", "yer_fistigi"}
    assert {"antep_fistigi", "cam_fistigi"} <= hat._profil_alerjenleri(["fıstık alerjisi"])
    assert {"susam", "antep_fistigi"} <= hat._profil_alerjenleri(["susam, antep fıstığı"])


def test_sorulan_kodlar_yalniz_ayristirilan_yanit_varsa_sayilir():
    kosu = {"istatistik": {"llm": {"istek": 140, "ayristirilamayan": 41, "yeni_kodlar": ["antep_fistigi"]}}}
    assert hat._sorulan_kodlar(kosu) == {"antep_fistigi"}
    hepsi_bozuk = {"istatistik": {"llm": {"istek": 10, "ayristirilamayan": 10, "yeni_kodlar": ["cam_fistigi"]}}}
    assert hat._sorulan_kodlar(hepsi_bozuk) == set()
    assert hat._sorulan_kodlar({"sorulan_kodlar": ["susam"], **kosu}) == {"susam", "antep_fistigi"}
    assert hat._sorulan_kodlar(None) == set()
    # Parti bazlı ölçü varsa: her partide ≥ KONSENSUS_ESIGI ayrışmış yanıt yoksa eşik satırı çıkamazdı.
    zayif = {"istatistik": {"llm": {"istek": 5, "ayristirilamayan": 2, "min_parti_ayristirilan": 3,
                                    "yeni_kodlar": ["cam_fistigi"]}}}
    assert hat._sorulan_kodlar(zayif) == set()
    saglam = {"istatistik": {"llm": {"istek": 5, "ayristirilamayan": 1, "min_parti_ayristirilan": 4,
                                     "yeni_kodlar": ["cam_fistigi"]}}}
    assert hat._sorulan_kodlar(saglam) == {"cam_fistigi"}


def test_llm_oneriler_parti_bazli_ayristirma_olcusu(registry_ham):
    from langchain_core.messages import AIMessage

    cevaplar = iter(["{}", "bozuk", "{}", "{}", "{}", "{}"])  # sıra: tur×parti; 2. parti 1 kez bozuk

    def invoke(_istem, **_kwargs):
        return AIMessage(content=next(cevaplar))

    _, ist = hat.llm_oneriler([f"ad{i}" for i in range(4)], registry_ham, ornek=3, invoke=invoke, parti_boyu=2)
    assert ist["min_parti_ayristirilan"] == 2


def test_diyetisyen_paketi_baslik_notlar_ve_sorular_her_yazimda_uretilir(tmp_path, monkeypatch):
    """Elle eklenen not/soru --apply ile silinmişti; artık koddan üretilir (kalıcı)."""
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    baklava = hat._oneri("antep_fistigi", "baklava", "tohum", konsensus="tohum",
                         gerekce=next(s["gerekce"] for s in hat.TOHUM if s["urun"] == "baklava"))
    hat.ciktilari_yaz([baklava], None, {})
    metin = (tmp_path / "diyetisyen_paketi.csv").read_text(encoding="utf-8-sig")
    satirlar = metin.splitlines()
    assert satirlar[0].startswith(hat.DIYETISYEN_BASLIK)
    assert "fazla engelleme olabilir" in next(s for s in satirlar if s.startswith("antep_fistigi:baklava"))
    for soru in hat.DIYETISYEN_SORULARI:
        assert soru in metin
    assert "fıstık ezmesi" in metin and "teriyaki" in metin
    assert hat.DIYETISYEN_BASLIK not in (tmp_path / "bekleyen.csv").read_text(encoding="utf-8-sig")


def _paket_idleri(yol) -> list[str]:
    import csv
    with yol.open(encoding="utf-8-sig", newline="") as fh:
        return [s[0] for s in csv.reader(fh, delimiter=";") if s]


def test_diyetisyen_paketi_her_uygulanmis_provenans_kaydini_bir_kez_icerir(tmp_path, monkeypatch):
    """26.09 B1 (susam/soya/hardal/kereviz) uygulanınca grup kapsadığı için öneri olarak düşüyordu."""
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    kayitlar = [k for k in json.loads(hat.PROVENANS.read_text(encoding="utf-8"))["decisions"]
                if k["tur"] in ("alias_onerisi", "alerji_kurali_olusturma") and k["uzman_onayi"] == "bekliyor"]
    assert {k["kanonik"] for k in kayitlar} >= {"susam", "soya", "hardal", "kereviz"}
    hat.ciktilari_yaz([], None, {})
    idler = _paket_idleri(tmp_path / "diyetisyen_paketi.csv")
    for k in kayitlar:
        assert idler.count(k["decision_id"]) == 1, k["decision_id"]
    assert "provenans" not in (tmp_path / "bekleyen.csv").read_text(encoding="utf-8-sig")


def test_diyetisyen_paketi_ayni_kosuda_uygulanan_oneriyi_iki_kez_yazmaz(tmp_path, monkeypatch):
    provenans = tmp_path / "prov.json"
    ortak = {"tur": "alias_onerisi", "uzman_onayi": "bekliyor", "kanonik": "susam", "tarih": "2026-09-26", "gerekce": "g"}
    provenans.write_text(json.dumps({"decisions": [
        {**ortak, "decision_id": "alias-susam-tahin", "alias": "tahin"},
        {**ortak, "decision_id": "alias-susam-simit", "alias": "simit"},
        {**ortak, "decision_id": "alias-susam-helva", "alias": "helva", "uzman_onayi": "onaylandi"},
        {**ortak, "decision_id": "ilac-x", "tur": "ilac_ad_eslemesi", "alias": "x"},
    ]}), encoding="utf-8")
    monkeypatch.setattr(hat, "PROVENANS", provenans)
    cikti = tmp_path / "cikti"
    monkeypatch.setattr(hat, "CIKTI", cikti)
    tahin = {**hat._oneri("susam", "tahin", "tohum"), "durum": "uygulandı (--apply)"}
    hat.ciktilari_yaz([tahin], None, {})
    idler = _paket_idleri(cikti / "diyetisyen_paketi.csv")
    assert "susam:tahin" in idler and "alias-susam-tahin" not in idler
    assert idler.count("alias-susam-simit") == 1
    assert "alias-susam-helva" not in idler and "ilac-x" not in idler


def test_ciktilari_yaz_sorulan_kodlari_biriktirir(tmp_path, monkeypatch):
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    hat.ciktilari_yaz([], None, {"llm": {"istek": 4, "ayristirilamayan": 1, "yeni_kodlar": ["cam_fistigi"]}})
    hat.ciktilari_yaz([], None, {"llm": {"kayittan": 3}})  # LLM'siz sonraki yazım silmez
    kayit = json.loads((tmp_path / "oneriler.json").read_text(encoding="utf-8"))
    assert kayit["sorulan_kodlar"] == ["cam_fistigi"]


@pytest.mark.parametrize("urun,alerjen", [
    ("şam fıstığı", "antep_fistigi"), ("fıstıklı baklava", "antep_fistigi"), ("baklava", "antep_fistigi"),
    ("künefe", "antep_fistigi"), ("fıstıklı lokum", "antep_fistigi"), ("fıstıklı dondurma", "antep_fistigi"),
    ("dolmalık fıstık", "cam_fistigi"), ("iç pilav", "cam_fistigi"), ("dolma", "cam_fistigi"),
    ("midye dolma", "cam_fistigi"), ("pesto", "cam_fistigi"),
])
def test_b2_kurucu_genisletilmis_tohum(urun, alerjen):
    satir = next(s for s in hat.TOHUM if s["urun"] == urun and s["alerjen"] == alerjen)
    assert "27.09" in satir["gerekce"] and "kısıtlama yönü" in satir["gerekce"]


def test_cikolatali_muz_toplari_ceviz_boyut_deyimi_supheli_bloke_degil(tarifler):
    """Görev 4 ölçümü: "ceviz büyüklüğünde parçalar" bir boyut deyimidir, malzeme değil. Hazırlanıştaki bu
    geçiş şüpheli işaretlenir (insan incelemesi) ama tarif içerik olarak ceviz içermez."""
    tarif = next(t for t in tarifler if t["ad"] == "Çikolatalı Muz Topları")
    assert "ceviz buyuklugunde" in hat._norm(tarif["hazirlanis"])  # normalize: ü->u, ğ->g
    assert not any(hat._desen("ceviz").search(hat._norm(m)) for m in hat._malzemeler(tarif))
    sonuc = hat.yanlis_pozitif("ceviz", tarifler)
    assert sonuc["supheli"] and "Çikolatalı Muz Topları" in sonuc["supheli_ornek"]


@pytest.mark.parametrize("urun,alerjen", [("baharatlar", "hardal"), ("baharatlar", "kereviz"),
                                          ("çikolata", "soya"), ("bitter çikolata", "soya")])
def test_kurucu_karari_27_09_b1_tohum_satirlari(urun, alerjen, registry_ham):
    """Kurucu kararı 27.09 B1 (seçenek a): baharat karışımında hardal/kereviz, çikolatada soya lesitini
    yaygın; kısıtlama yönü. Satır şüpheli olsa da tohum kaynağı olarak öneri setinde yer alır."""
    satir = next(s for s in hat.TOHUM if s["urun"] == urun and s["alerjen"] == alerjen)
    assert "27.09" in satir["gerekce"] and "B1" in satir["gerekce"]
    assert "kısıtlama yönü" in satir["gerekce"] and "diyetisyen gevşetebilir" in satir["gerekce"]
    oneri_id = f"{alerjen}:{hat._slug(urun)}"
    assert any(o["oneri_id"] == oneri_id and "tohum" in o["kaynak"] for o in hat.tohum_oneriler(registry_ham)) \
        or urun in hat._grup_aliaslari(registry_ham, hat.ALERJENLER[alerjen]["grup"])


# Hazırlanış ölçümünün (.tmp/reports/hazirlanis_olcum.json) yanlış pozitifleri: hazırlanıştaki geçiş
# malzeme değildir ("hamur kıvamına", "un haline getirin", "lavaş için yulaf unu", "yulaf sütü").
# Şüpheli işaretlenir (insan incelemesi) ama tarif içerik olarak o malzemeyi içermez: engelleme yok.
# Kurucu kararı 27.09 B3 yalnız iki gerçek servis vakasını (tiramisu kreması, Coco Pops sütü) düzeltir.
@pytest.mark.parametrize("tarif_adi,alias", [
    ("2 Malzemeli Cennet Hurmalı Kurabiye", "hamur"), ("Leblebi Topları", "un"),
    ("Kakaolu Muz Topları", "hamur"), ("Tahinli Kurabiye", "hamur"), ("Elmalı Çörekler", "hamur"),
    ("Fit Yağlama", "lavaş"), ("Ev Yapımı Coco Pops", "hamur"), ("Ev Yapımı Yulaf Sütü", "süt"),
])
def test_hazirlanis_yanlis_pozitifleri_supheli_bloke_degil(tarifler, tarif_adi, alias):
    tarif = next(t for t in tarifler if t["ad"] == tarif_adi)
    desen = hat._desen(alias)
    assert desen.search(hat._norm(tarif["hazirlanis"])), "hazırlanışta geçiş var (şüpheli)"
    assert not any(desen.search(hat._norm(m)) for m in hat._malzemeler(tarif)), "malzeme listesinde yok"
    assert tarif["ad"] in hat.yanlis_pozitif(alias, [tarif])["supheli_ornek"]


@pytest.mark.parametrize("urun,alerjen", [("baharat", "hardal"), ("baharat", "kereviz"), ("hummus", "susam")])
def test_b1_inceleme_tohum_satirlari(urun, alerjen):
    satir = next(s for s in hat.TOHUM if s["urun"] == urun and s["alerjen"] == alerjen)
    assert "B1" in satir["gerekce"]


# --------------------------------------------------------------------------
# Kurucu kararı 27.09 B2: yalın "fıstık" = yer fıstığı + Antep fıstığı + çam fıstığı (üst küme)
# --------------------------------------------------------------------------

def _fistiksiz_registry() -> dict:
    """Canlı registry'den pistachio/pine_nut ve peanut kuralındaki "fıstık" yazımı çıkarılmış kopya."""
    ham = json.loads(hat.REGISTRY.read_text(encoding="utf-8"))
    for grup in ("pistachio", "pine_nut"):
        ham["ingredient_groups"].pop(grup, None)
    ham["profile_rules"] = [r for r in ham["profile_rules"] if r.get("ingredient_group") not in ("pistachio", "pine_nut")]
    for r in ham["profile_rules"]:
        if r["rule_id"] == "allergy-peanut:v1":
            r["profile_aliases"] = [a for a in r["profile_aliases"] if a != "fıstık"]
    return ham


def _b2_onerileri(ham: dict) -> list[dict]:
    return [hat._oneri("antep_fistigi", "antep fıstığı", "tohum", konsensus="tohum", gerekce="test"),
            hat._oneri("cam_fistigi", "çam fıstığı", "tohum", konsensus="tohum", gerekce="test"),
            *hat.profil_tohum_oneriler(ham)]


@pytest.mark.parametrize("kod,grup", [("antep_fistigi", "pistachio"), ("cam_fistigi", "pine_nut")])
def test_b2_yeni_alerjen_kodlari_yeni_grup_ve_kapsamda(kod, grup):
    tanim = hat.ALERJENLER[kod]
    assert tanim["grup"] == grup and tanim["yeni_grup"] is True
    assert "fıstık" in tanim["profil_aliaslari"]
    assert kod in hat.KAPSAM_ALERJENLERI
    assert hat.KAPSAM_MENU_VAKALARI.get("fıstık alerjisi") == "antep_fistigi"


@pytest.mark.parametrize("urun,alerjen", [("fıstık", "antep_fistigi"), ("fıstık", "cam_fistigi"),
                                          ("antep fıstığı", "antep_fistigi"), ("çam fıstığı", "cam_fistigi")])
def test_b2_tohum_satirlari(urun, alerjen):
    satir = next(s for s in hat.TOHUM if s["urun"] == urun and s["alerjen"] == alerjen)
    assert "27.09 B2" in satir["gerekce"]


def test_b2_yer_fistigi_kuralina_profil_yazimi_onerilir_ve_uygulanir():
    ham = _fistiksiz_registry()
    oneriler = hat.profil_tohum_oneriler(ham)
    assert [(o["oneri_id"], o["hedef"]) for o in oneriler] == [("yer_fistigi:profil:fistik", "profil_aliasi")]
    assert "27.09 B2" in oneriler[0]["gerekce"]
    yeni, eklemeler = hat.registry_uygula_ayrintili(ham, oneriler)
    peanut = next(r for r in yeni["profile_rules"] if r["rule_id"] == "allergy-peanut:v1")
    assert "fıstık" in peanut["profile_aliases"]
    assert "fıstık" not in yeni["ingredient_groups"]["peanut"]["aliases"]  # yalnız profil tarafı
    assert eklemeler == [{"tur": "profil_aliasi", "grup": "peanut", "alias": "fıstık", "rule_id": "allergy-peanut:v1",
                          "alerjen": "yer_fistigi", "gerekce": oneriler[0]["gerekce"]}]
    kayit = hat._provenans_kaydi(eklemeler[0], yeni)
    assert (kayit["decision_id"], kayit["tur"], kayit["etkilenen_kurallar"]) == \
        ("profil-yer_fistigi-fistik", "profil_aliasi_ekleme", ["allergy-peanut:v1"])
    # Kural zaten yazımı taşıyorsa öneri üretilmez.
    assert hat.profil_tohum_oneriler(yeni) == []


def test_b2_registry_metni_mevcut_kurala_profil_yazimini_bicim_koruyarak_ekler():
    import difflib

    ham = _fistiksiz_registry()
    metin = json.dumps(ham, ensure_ascii=False, indent=2)
    yeni = hat._surum_artir(hat.registry_uygula(ham, hat.profil_tohum_oneriler(ham)))
    sonra = hat._registry_metni(metin, ham, yeni)
    assert json.loads(sonra) == yeni
    fark = [s for s in difflib.unified_diff(metin.splitlines(), sonra.splitlines(), lineterm="")
            if s[:1] in "+-" and s[:3] not in ("+++", "---")]
    assert len([s for s in fark if s.startswith("-")]) == 2  # sürüm + peanut profile_aliases satırı


def test_b2_fistik_ust_kume_cozumu(tmp_path, monkeypatch):
    """Yalın fıstık üç kuralı da tetikler; Antep/çam/yer yalnız kendi kuralını. Antep daraltması yok."""
    from src.quality.food_constraints import resolve_food_constraints
    from src.rules import registry as reg_mod

    ham = _fistiksiz_registry()
    yeni = hat._surum_artir(hat.registry_uygula(ham, _b2_onerileri(ham)))
    yol = tmp_path / "food_constraints.json"
    yol.write_text(json.dumps(yeni, ensure_ascii=False, indent=2), encoding="utf-8")
    monkeypatch.setattr(reg_mod, "FOOD_CONSTRAINT_RULE_PATH", yol)
    reg_mod.load_food_constraint_registry.cache_clear()
    try:
        def kurallar(deger):
            fc = resolve_food_constraints({"alerjiler": [deger], "hastaliklar": []})
            assert fc.unresolved_profile_items == (), deger
            # Görev 41: çapraz bulaş Dikkat kuralı (form madde 5) bu testin ölçtüğü engelleyici kural çözümü değil.
            return {e["rule_id"] for e in fc.evidence if e.get("rule_id")} - {"allergy-nut-cross-contact:v1", "allergy-pistachio-cashew-cross-reaction:v1"}

        ucu = {"allergy-peanut:v1", "allergy-pistachio:v1", "allergy-pine_nut:v1"}
        assert kurallar("fıstık") == ucu
        assert kurallar("fıstık alerjisi") == ucu
        assert kurallar("antep fıstığı") == {"allergy-pistachio:v1"}
        assert kurallar("antep fıstığı alerjisi") == {"allergy-pistachio:v1"}
        assert kurallar("çam fıstığı") == {"allergy-pine_nut:v1"}
        assert kurallar("yer fıstığı") == {"allergy-peanut:v1"}
    finally:
        monkeypatch.undo()
        reg_mod.load_food_constraint_registry.cache_clear()


def test_llm_kayitla_birlestir_diger_alerjenlerin_kayitli_satirlarini_korur():
    """--llm yeni kodlar için koşar; diğer alerjenlerin kayıttaki LLM satırları silinmez ve ezilmez."""
    kayitli = [hat._oneri("soya", "bisküvi", "llm", konsensus="tek_aile 5/5", aile_sayisi=1),
               hat._oneri("hardal", "turşu", "llm", konsensus="tek_aile 4/5", aile_sayisi=1)]
    yeni = [hat._oneri("antep_fistigi", "baklava", "llm", konsensus="tek_aile 5/5", aile_sayisi=1),
            hat._oneri("soya", "kraker", "llm", konsensus="tek_aile 5/5", aile_sayisi=1)]
    cagri = []

    def sahte_llm(adlar, reg):
        cagri.append(len(adlar))
        return copy.deepcopy(yeni), {"istek": 1}

    birlesik = hat.llm_kayitla_birlestir(sahte_llm, kayitli, ["antep_fistigi", "cam_fistigi"])
    oneriler, ist = birlesik(["bisküvi", "turşu", "baklava", "kraker"], {"ingredient_groups": {}})
    assert cagri == [4]
    assert sorted(o["oneri_id"] for o in oneriler) == ["antep_fistigi:baklava", "hardal:tursu", "soya:biskuvi"]
    assert ist["kayittan"] == 2 and ist["yeni_kodlar"] == ["antep_fistigi", "cam_fistigi"] and ist["istek"] == 1


def test_oner_llm_kayitli_satirlari_silmez(tmp_path, monkeypatch, tarifler):
    """--oner --llm çıktısı eski oneriler.json'daki diğer alerjenlerin LLM satırlarını korur (ağsız)."""
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    ad = next(a for a in hat.malzeme_adlari(tarifler) if a == "domates")
    _kayit_yaz(tmp_path, [hat._oneri("hardal", ad, "llm", konsensus="tek_aile 4/5", aile_sayisi=1)])
    monkeypatch.setattr(hat, "llm_oneriler", lambda adlar, reg, **_k: (
        [hat._oneri("antep_fistigi", ad, "llm", konsensus="tek_aile 5/5", aile_sayisi=1)], {"istek": 1}))
    monkeypatch.setattr(hat, "simulasyon", lambda adaylar: None)
    assert hat.main(["--oner", "--llm", "--llm-alerjen", "antep_fistigi", "cam_fistigi"]) == 0
    kayit = json.loads((tmp_path / "oneriler.json").read_text(encoding="utf-8"))
    llm_idleri = {o["oneri_id"] for o in kayit["oneriler"] if "llm" in o["kaynak"]}
    assert {f"hardal:{hat._slug(ad)}", f"antep_fistigi:{hat._slug(ad)}"} <= llm_idleri


def test_ciktilari_yaz_llm_kaydini_biriktirir(tmp_path, monkeypatch):
    """Grubun artık kapsadığı (uygulanmış) LLM satırı öneri listesinden düşse de kayıttan silinmez."""
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    eski = hat._oneri("soya", "bisküvi", "llm", konsensus="tek_aile 5/5", aile_sayisi=1)
    _kayit_yaz(tmp_path, [eski])
    yeni = hat._oneri("antep_fistigi", "baklava", "llm", konsensus="tek_aile 5/5", aile_sayisi=1)
    hat.ciktilari_yaz([yeni], None, {})
    kayit = json.loads((tmp_path / "oneriler.json").read_text(encoding="utf-8"))
    assert [o["oneri_id"] for o in kayit["llm_kaydi"]] == ["antep_fistigi:baklava", "soya:biskuvi"]
    assert {o["oneri_id"] for o in hat._kayitli_oneriler()} == {"antep_fistigi:baklava", "soya:biskuvi"}
    hat.ciktilari_yaz([], None, {})  # ikinci yazım da korur
    assert len(json.loads((tmp_path / "oneriler.json").read_text(encoding="utf-8"))["llm_kaydi"]) == 2


def test_llm_alerjen_bayragi_yalniz_llm_ile():
    with pytest.raises(SystemExit):
        hat.main(["--oner", "--llm-alerjen", "antep_fistigi"])
    with pytest.raises(SystemExit):
        hat.main(["--oner", "--llm-parti", "10"])


def test_llm_parti_boyu_istek_sayisini_belirler(registry_ham):
    invoke, kayit = _sahte_llm(lambda _n, _istem: {})
    adlar = [f"ad{i}" for i in range(25)]
    _, ist = hat.llm_oneriler(adlar, registry_ham, ornek=2, invoke=invoke, parti_boyu=10)
    assert ist["istek"] == 6 and len(kayit["istemler"]) == 6  # 3 parti x 2 tur


def test_oner_llm_parti_bayragi_iletilir(tmp_path, monkeypatch):
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    gorulen = {}
    monkeypatch.setattr(hat, "llm_oneriler", lambda adlar, reg, **k: (gorulen.update(k) or [], {"istek": 0}))
    monkeypatch.setattr(hat, "simulasyon", lambda adaylar: None)
    assert hat.main(["--oner", "--llm", "--llm-alerjen", "antep_fistigi", "--llm-parti", "10"]) == 0
    assert gorulen["parti_boyu"] == 10


def test_ciktilari_yaz_yamalanan_cikti_dizinine_yazar(tmp_path, monkeypatch):
    """Varsayılan dizin çağrı anında çözülür: testler gerçek .tmp/catalog_proposals'ı ezemez."""
    monkeypatch.setattr(hat, "CIKTI", tmp_path)
    once = (hat.REPO / ".tmp" / "catalog_proposals" / "oneriler.json")
    damga = once.stat().st_mtime if once.exists() else None
    hat.ciktilari_yaz([], None, {})
    assert (tmp_path / "oneriler.json").exists()
    assert (once.stat().st_mtime if once.exists() else None) == damga
    assert json.loads((tmp_path / "oneriler.json").read_text(encoding="utf-8"))["uretim"]["llm_kosuldu"] is False
