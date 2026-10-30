"""Hastalık bazlı günlük sınır tablosu (Görev 23a ADIM 2). Sentetik profiller, gerçek kullanıcı verisi yok."""
from __future__ import annotations

import copy
import json

import pytest

from src.rules.daily_limits import (
    DAILY_LIMITS_PATH,
    gunluk_sinir_tablosu_dogrula,
    gunluk_sinirlari_coz,
    hastalik_kodlari,
    yukle_gunluk_sinirlar,
)
from src.rules.registry import RuleRegistryError, load_food_constraint_registry

BILINEN = set(load_food_constraint_registry()["condition_aliases"])


def _tablo() -> dict:
    return copy.deepcopy(json.loads(DAILY_LIMITS_PATH.read_text(encoding="utf-8")))


def test_tablo_taslak_ve_gecerli() -> None:
    tablo = yukle_gunluk_sinirlar()
    assert tablo["durum"] == "taslak_diyetisyen_onayi_bekliyor"


def test_varsayilan_profil() -> None:
    s = gunluk_sinirlari_coz([], 2000)
    assert s["sodyum_mg_ust"]["deger"] == 2000 and s["sodyum_mg_ust"]["kaynak_turu"] == "varsayilan"
    assert s["eklenmis_seker_g_ust"]["deger"] == 50.0  # 2000 kcal * %10 / 4
    assert s["potasyum_mg_ust"]["deger"] is None and s["potasyum_mg_ust"]["durum"] == "sinir_belirlenmedi"


def test_hipertansiyon_sodyum_1500_seker_varsayilan() -> None:
    s = gunluk_sinirlari_coz(["Hipertansiyon"], 2000)
    assert s["sodyum_mg_ust"]["deger"] == 1500 and s["sodyum_mg_ust"]["kaynak"] == "aha_2021"
    assert s["eklenmis_seker_g_ust"]["kalori_yuzdesi"] == 10


@pytest.mark.parametrize("metin", ["tip 1 diyabet", "Tip 2 Diyabet", "diyabet"])
def test_diyabet_seker_yuzde_5(metin: str) -> None:
    s = gunluk_sinirlari_coz([metin], 2000)
    assert s["eklenmis_seker_g_ust"]["deger"] == 25.0
    assert s["sodyum_mg_ust"]["deger"] == 2000


def test_coklu_hastalik_en_siki() -> None:
    s = gunluk_sinirlari_coz(["hipertansiyon", "tip 2 diyabet"], 2000)
    assert s["sodyum_mg_ust"]["deger"] == 1500  # min(1500, 2000, 2000)
    assert s["eklenmis_seker_g_ust"]["deger"] == 25.0  # min(%10, %5)
    assert set(s["eslesen_hastaliklar"]) == {"hypertension", "diabetes"}


def test_kbh_potasyum_sinir_belirlenmedi_ve_not() -> None:
    s = gunluk_sinirlari_coz(["kronik böbrek hastalığı"], None)
    assert s["sodyum_mg_ust"]["deger"] == 2000
    assert s["potasyum_mg_ust"]["deger"] is None and s["potasyum_mg_ust"]["durum"] == "sinir_belirlenmedi"
    assert "diyetisyen/hekim" in s["notlar"]["kidney"]
    assert s["eklenmis_seker_g_ust"]["deger"] is None  # kcal yok -> gram uydurulmaz


def test_gut_sayisal_sinir_eklemez() -> None:
    s = gunluk_sinirlari_coz(["gut"], 2000)
    assert s["sodyum_mg_ust"]["deger"] == 2000 and "gout" in s["notlar"]


def test_override_oncelik_ve_gevsek_olabilir() -> None:
    s = gunluk_sinirlari_coz(["hipertansiyon"], 2000, override={"sodyum_mg_ust": 2300, "potasyum_mg_ust": 3000})
    assert s["sodyum_mg_ust"] == {"deger": 2300.0, "kaynak": "diyetisyen", "kaynak_turu": "diyetisyen", "taslak": False}
    assert s["potasyum_mg_ust"]["kaynak"] == "diyetisyen" and s["potasyum_mg_ust"]["deger"] == 3000.0
    # override olmayan alan tabloyu korur
    assert s["eklenmis_seker_g_ust"]["kaynak_turu"] == "varsayilan"


def test_override_gecersiz_reddedilir() -> None:
    with pytest.raises(ValueError):
        gunluk_sinirlari_coz([], 2000, override={"sodyum_mg_ust": -1})
    with pytest.raises(ValueError):
        gunluk_sinirlari_coz([], 2000, override={"bilinmeyen": 5})


def test_yanlis_pozitif_siki_yonde() -> None:
    assert "hypertension" in hastalik_kodlari(["düşük tansiyon"])  # geniş eşleşme: yalnız sıkılaştırır


@pytest.mark.parametrize(
    "bozucu",
    [
        lambda t: t["varsayilan"]["sodyum_mg_ust"].update({"deger": -5}),
        lambda t: t["varsayilan"]["sodyum_mg_ust"].pop("kaynak"),
        lambda t: t["varsayilan"]["sodyum_mg_ust"].update({"kaynak": "yok_boyle_kaynak"}),
        lambda t: t["hastaliklar"]["diabetes"].update({"bilinmeyen_alan": 1}),
        lambda t: t["hastaliklar"].update({"uydurma_hastalik": {"not": "x"}}),
        lambda t: t.update({"ekstra": 1}),
        lambda t: t.update({"schema_version": 2}),
        lambda t: t["varsayilan"].pop("potasyum_mg_ust"),
    ],
)
def test_yukleyici_fail_closed(bozucu) -> None:
    tablo = _tablo()
    bozucu(tablo)
    with pytest.raises(RuleRegistryError):
        gunluk_sinir_tablosu_dogrula(tablo, BILINEN)


@pytest.mark.parametrize(
    "metin, kod",
    [("KBH", "kidney"), ("HİPERTANSİYON", "hypertension"), ("DİYABET", "diabetes"), ("diyabetik", "diabetes"),
     ("DM", "diabetes"), ("HT", "hypertension"), ("hipertansif", "hypertension"), ("Kronik Böbrek Hastalığı", "kidney")],
)
def test_turkce_katlama_ve_kisaltmalar(metin: str, kod: str) -> None:
    assert kod in hastalik_kodlari([metin])


def test_hipertansif_buyuk_harf_sodyum_1500() -> None:
    assert gunluk_sinirlari_coz(["HİPERTANSİYON"], 2000)["sodyum_mg_ust"]["deger"] == 1500


def test_cozulemeyen_metin_sessiz_dusmez() -> None:
    s = gunluk_sinirlari_coz(["bilinmeyen_bir_rahatsizlik", "hipertansiyon"], 2000)
    assert s["cozulemeyen_hastaliklar"] == ["bilinmeyen_bir_rahatsizlik"]


def test_eslesen_ama_siniri_tanimsiz_gorunur() -> None:
    s = gunluk_sinirlari_coz(["çölyak"], 2000)  # celiac: kural motorunda var, sınır tablosunda yok
    assert s["siniri_tanimsiz_hastaliklar"] == ["celiac"] and s["sodyum_mg_ust"]["deger"] == 2000


@pytest.mark.parametrize("kotu", [float("nan"), float("inf"), True, 0, -5, 10**9])
def test_override_sonsuz_nan_bool_sifir_reddedilir(kotu) -> None:
    with pytest.raises(ValueError):
        gunluk_sinirlari_coz([], 2000, override={"sodyum_mg_ust": kotu})


@pytest.mark.parametrize("kcal", [-100, 0, float("nan"), float("inf"), True, 100, 10**6, None])
def test_gecersiz_kcal_gram_uretmez(kcal) -> None:
    assert gunluk_sinirlari_coz([], kcal)["eklenmis_seker_g_ust"]["deger"] is None


def test_taslak_etiketi_alan_bazinda_korunur() -> None:
    s = gunluk_sinirlari_coz([], 2000)
    assert s["tablo_durumu"].startswith("taslak")
    # Görev 41: varsayılan sodyum (form madde 15) onaylı; varsayılan şeker %10 ve potasyum hâlâ taslak.
    assert s["sodyum_mg_ust"]["taslak"] is False
    assert all(s[a]["taslak"] is True for a in ("eklenmis_seker_g_ust", "potasyum_mg_ust"))


def test_husna_onayli_degerler_taslak_degil_digerleri_taslak_41() -> None:
    assert gunluk_sinirlari_coz(["Hipertansiyon"], 2000)["sodyum_mg_ust"]["taslak"] is False  # madde 16
    dm = gunluk_sinirlari_coz(["Diyabet"], 2000)
    assert dm["sodyum_mg_ust"]["taslak"] is False and dm["eklenmis_seker_g_ust"]["taslak"] is False  # madde 17
    assert dm["eklenmis_seker_g_ust"]["deger"] == 25.0  # 2000 kcal * %5 / 4
    tablo = yukle_gunluk_sinirlar()
    assert tablo["durum"].startswith("taslak")  # tablo geneli taslak kalır; onay değer bazındadır
    assert "form madde 15" in tablo["varsayilan"]["sodyum_mg_ust"]["onaylayan"]


def test_esit_degerde_onaysiz_aday_taslak_etiketini_korur_41() -> None:
    # KBH sodyumu (2000, onaysız) varsayılanla (2000, onaylı) eşit: etiket taslak kalmalı.
    s = gunluk_sinirlari_coz(["kbh"], 2000)
    assert s["sodyum_mg_ust"]["deger"] == 2000 and s["sodyum_mg_ust"]["taslak"] is True


def test_potasyum_sinir_belirlenmedi_serbest_degil_ve_kbh_yonlendirme() -> None:
    p = gunluk_sinirlari_coz(["kbh"], 2000)["potasyum_mg_ust"]
    assert p["serbest_degil"] is True and p["diyetisyen_hekime_yonlendir"] is True
    assert gunluk_sinirlari_coz([], 2000)["potasyum_mg_ust"]["diyetisyen_hekime_yonlendir"] is False


def test_uclu_kombinasyon_en_siki() -> None:
    s = gunluk_sinirlari_coz(["hipertansiyon", "diyabet", "kbh"], 2000)
    assert s["sodyum_mg_ust"]["deger"] == 1500 and s["eklenmis_seker_g_ust"]["deger"] == 25.0


@pytest.mark.parametrize(
    "bozucu",
    [
        lambda t: t["varsayilan"].update({"sodyum_mg_ust": None}),
        lambda t: t["varsayilan"].update({"eklenmis_seker_kcal_yuzdesi": None}),
        lambda t: t["varsayilan"]["sodyum_mg_ust"].update({"deger": float("nan")}),
        lambda t: t["varsayilan"]["sodyum_mg_ust"].update({"deger": float("inf")}),
        lambda t: t["varsayilan"]["sodyum_mg_ust"].update({"deger": 10**7}),
        lambda t: t["varsayilan"]["sodyum_mg_ust"].update({"deger": True}),
        lambda t: t["kaynaklar"].update({"who_sodyum_2012": ""}),
        lambda t: t["kaynaklar"].update({"who_sodyum_2012": None}),
        lambda t: t.update({"durum": "onayli"}),
        lambda t: t.update({"ek_takma_adlar": {"uydurma": ["x"]}}),
    ],
)
def test_yukleyici_ek_fail_closed(bozucu) -> None:
    tablo = _tablo()
    bozucu(tablo)
    with pytest.raises(RuleRegistryError):
        gunluk_sinir_tablosu_dogrula(tablo, BILINEN)


def test_json_nan_literali_yuklenmez(monkeypatch, tmp_path) -> None:
    import src.rules.daily_limits as dl

    dosya = tmp_path / "dl.json"
    dosya.write_text(DAILY_LIMITS_PATH.read_text(encoding="utf-8").replace('"deger": 2000', '"deger": NaN', 1), encoding="utf-8")
    monkeypatch.setattr(dl, "DAILY_LIMITS_PATH", dosya)
    dl.yukle_gunluk_sinirlar.cache_clear()
    try:
        with pytest.raises(RuleRegistryError):
            dl.yukle_gunluk_sinirlar()
    finally:
        monkeypatch.undo()
        dl.yukle_gunluk_sinirlar.cache_clear()
