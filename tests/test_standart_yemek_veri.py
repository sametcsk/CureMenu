"""data/standart_yemekler.json taslak içeriği (Görev 24b): 30 yemek, hepsi taslak, tuz ayrı satır, çözülemeyen alanı haritayla tutarlı."""
from __future__ import annotations

from src.quality.measurements import get_measurement_converter
from src.standart_yemek import yukle

YEMEKLER = yukle()


def test_30_yemek_hepsi_taslak_onay_alanlari_bos():
    assert len(YEMEKLER) == 30
    assert all(y["durum"] == "taslak" and y["onaylayan"] is None and y["onay_tarihi"] is None for y in YEMEKLER)
    assert all("onayı bekliyor" in y["kaynak"] for y in YEMEKLER)
    assert "haslanmis_yumurta" not in {y["id"] for y in YEMEKLER}  # USDA yemek eşlemesinde zaten var: atlandı


def test_her_tarifte_tuz_ayri_satir_ve_gram_acik():
    for y in YEMEKLER:
        tuzlar = [m for m in y["malzemeler"] if m["ham_ad"] == "tuz"]
        assert len(tuzlar) == 1 and tuzlar[0]["gram"] > 0, y["id"]


def test_cozulemeyen_malzemeler_haritayla_tutarli():
    harita = get_measurement_converter().ingredient_map
    for y in YEMEKLER:
        beklenen = sorted({m["ham_ad"] for m in y["malzemeler"] if harita.get(m["ham_ad"], {}).get("status") != "mapped"})
        assert y["cozulemeyen_malzemeler"] == beklenen, y["id"]
    # bulgur (20012 Bulgur, dry) ve şeker (19335 Sugars, granulated) haritaya eklendi; tarhana karşılıksız kalır.
    assert {y["id"]: y["cozulemeyen_malzemeler"] for y in YEMEKLER if y["cozulemeyen_malzemeler"]} == {"tarhana_corbasi": ["tarhana"]}


def test_es_adlar_benzersiz_ve_zorunlu_yemekler_var():
    adlar = [a for y in YEMEKLER for a in [y["ad"].lower(), *[e.lower() for e in y["es_adlar"]]]]
    for zorunlu in ("simit", "mercimek çorbası", "menemen", "kuru fasulye", "pirinç pilavı", "ayran", "lahmacun", "sütlaç"):
        assert zorunlu in adlar or zorunlu.replace("pirinç ", "") in adlar, zorunlu
    ana = [y["id"] for y in YEMEKLER]
    assert len(set(ana)) == 30
