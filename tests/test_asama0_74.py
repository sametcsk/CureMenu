"""Görev 74 Aşama 0: seviye değiştirmeyen kullanılabilirlik düzeltmeleri.

(a) Bütçe kalori mesajı engel koduna göre (yalnız biyometri eksikse profil güncelleme yönlendirmesi; uzman gerektiren
engel her zaman kazanır). Kalori ASLA uydurulmaz: kcal None kalır.
"""
from __future__ import annotations

from src.budget.hedef import gunluk_hedef
from src.messages import HEDEF_ENGEL_METINLERI, HEDEF_UZMANLA_BELIRLE, hedef_engel_metni
from src.quality.metabolic import ENGEL_BIYOMETRI_ONAYSIZ, ENGEL_PEDIATRIK_YAS, KaloriSinirlari

SINIRLAR = KaloriSinirlari(
    alt_sinir_kadin_kcal=1200, alt_sinir_erkek_kcal=1500, haftalik_degisim_siniri_kg=0.75,
    fazla_kcal={"kilo_al": {"hafif": 250, "normal": 400, "hizli": 600}, "kas_kazan": {"hafif": 200, "normal": 300, "hizli": 500}},
)


def _uye(**ek) -> dict:
    temel = {"ad": "Test", "yas": 45, "cinsiyet": "kadin", "boy": 165, "kilo": 70, "aktivite_duzeyi": "orta",
             "hastaliklar": [], "alerjiler": [], "ilaclar": []}
    return {**temel, **ek}


# ── (a) kalori mesajı ──

def test_biyometri_onaysiz_kalori_mesaji_profil_guncellemeye_yonlendirir() -> None:
    h = gunluk_hedef(_uye(aktivite_duzeyi=None, hastaliklar=["tip 2 diyabet", "hipertansiyon"]), SINIRLAR)
    assert h["kcal"] is None and h["kcal_belirlendi"] is False
    assert h["kcal_mesaj"] == HEDEF_ENGEL_METINLERI[ENGEL_BIYOMETRI_ONAYSIZ]
    assert "hekim/diyetisyen" not in h["kcal_mesaj"]
    assert h["kcal_eylem"] == "profil_guncelle"


def test_bobrek_beyaninda_uzman_mesaji_eylem_yok() -> None:
    h = gunluk_hedef(_uye(hastaliklar=["kronik böbrek hastalığı"]), SINIRLAR)
    assert h["kcal"] is None
    assert h["kcal_mesaj"] == HEDEF_UZMANLA_BELIRLE
    assert h["kcal_eylem"] is None


def test_uzman_gerektiren_engel_biyometriden_once_gelir() -> None:
    # Çocukta "boy/kilonu güncelle" demek yanlış yönlendirir: güncellense de hedef hesaplanmaz.
    assert hedef_engel_metni([ENGEL_BIYOMETRI_ONAYSIZ, ENGEL_PEDIATRIK_YAS]) == HEDEF_UZMANLA_BELIRLE
    h = gunluk_hedef(_uye(yas=12, aktivite_duzeyi=None), SINIRLAR)
    assert h["kcal_mesaj"] == HEDEF_UZMANLA_BELIRLE and h["kcal_eylem"] is None


def test_hesaplanan_hedefte_mesaj_ve_eylem_yok() -> None:
    h = gunluk_hedef(_uye(), SINIRLAR)
    assert h["kcal"] and h["kcal_mesaj"] is None and h["kcal_eylem"] is None


# ── (c) profil notu bir kez ──
# Yapısal kural: ≥2 kartın HEPSİNDE birebir aynı gerekçe = besine özgü değil → bir kez "ortak not". Seviye/kimlik aynen.

def _ilacli_kartlar(adlar=("elma", "muz", "yoğurt")):
    from src.quality.besin_karari import karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    profil = {"hastaliklar": ["Hipertansiyon"], "ilaclar": ["Amlodipin"]}  # tanınmayan ilaç: her kart aynı gerekçe
    return karar_kartlari(resolve_food_constraints(profil), profil["ilaclar"], profil["hastaliklar"], list(adlar))


def _ortak_gerekce(kartlar) -> str:
    ortak = set(kartlar[0].gerekce)
    for k in kartlar[1:]:
        ortak &= set(k.gerekce)
    assert len(ortak) == 1, ortak  # fikstür varsayımı: tek ortak (ilaç) gerekçesi
    return next(iter(ortak))


def test_kisa_cevapta_ortak_gerekce_bir_kez() -> None:
    from src.messages import karar_kisa_cevabi

    kartlar = _ilacli_kartlar()
    ortak = _ortak_gerekce(kartlar)
    metin = karar_kisa_cevabi([k.sozluk() for k in kartlar])
    assert metin.count(ortak) == 1
    for k in kartlar:
        assert f"**{k.yemek}: {k.karar}**" in metin  # her kartın kararı yerinde


def test_kart_olayinda_ortak_not_ayri_kart_karari_degismez() -> None:
    from src.chat_guvenlik import kart_olayi

    kartlar = _ilacli_kartlar()
    ortak = _ortak_gerekce(kartlar)
    olay = kart_olayi(kartlar)
    assert len(olay["ortak_notlar"]) == 1 and ortak in olay["ortak_notlar"][0]
    assert all(ortak not in k["gerekce"] for k in olay["kartlar"])
    assert [(k["yemek"], k["karar"], k["kural_kimlikleri"]) for k in olay["kartlar"]] == \
        [(k.yemek, k.karar, list(k.kural_kimlikleri)) for k in kartlar]


def test_karisik_listede_tekrarlanan_gerekce_adlariyla_bir_kez() -> None:
    # Kurucunun menüsü: Kaçın kartları farklı gerekçeli, Emin değilim kartları aynı gerekçeli → yine bir kez, adlarıyla.
    from src.messages import karar_kisa_cevabi
    from src.quality.besin_karari import karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    profil = {"alerjiler": ["Laktoz intoleransı"]}
    kartlar = karar_kartlari(resolve_food_constraints(profil), [], [], ["zeytin", "limon", "çay", "ayran"])
    tekrar = [g for g in kartlar[0].gerekce if sum(g in k.gerekce for k in kartlar) >= 2]
    assert tekrar, "fikstür: zeytin/limon/çay aynı gerekçeyi taşımalı"
    metin = karar_kisa_cevabi([k.sozluk() for k in kartlar])
    assert metin.count(tekrar[0]) == 1
    assert "zeytin, limon, çay" in metin
    assert [k.karar for k in kartlar] == [k.karar for k in karar_kartlari(resolve_food_constraints(profil), [], [],
                                                                           ["zeytin", "limon", "çay", "ayran"])]


def test_tek_kartta_ayirma_yok() -> None:
    from src.chat_guvenlik import kart_olayi

    kartlar = _ilacli_kartlar(("elma",))
    olay = kart_olayi(kartlar)
    assert olay.get("ortak_notlar", []) == [] and olay["kartlar"][0]["gerekce"] == list(kartlar[0].gerekce)


def test_menu_kutusunda_ortak_gerekce_bir_kez() -> None:
    from src.presentation import menu_guvenlik_kutusu

    kartlar = _ilacli_kartlar()
    ortak = _ortak_gerekce(kartlar)
    kutu = menu_guvenlik_kutusu("analiz", {"reasons": ["x"], "kartlar": [k.sozluk() for k in kartlar]})
    assert kutu.count(ortak) == 1
    for k in kartlar:
        assert f"{k.yemek}: {k.karar}" in kutu


# ── (f) LLM hatası → teknik hata mesajı (P4: erişilemezlik ≠ bilgi eksikliği). Fail-closed aynen: karar/öneri yok. ──

def test_sohbet_ayristirma_hatasi_teknik_hata_der_bilgi_eksikligi_demez() -> None:
    # Ayrıştırıcı None yalnız zaman aşımı / şema / sağlayıcı hatasında döner (sohbet_ayristirici.ayristir);
    # akışın bu sabiti döndürdüğü tests/test_sohbet_uygunluk_50b.py:131 ve :604'te kilitli.
    from src.messages import SOHBET_AYRISTIRILAMADI

    assert not SOHBET_AYRISTIRILAMADI.startswith("Emin değilim")  # "Emin değilim" bir karar seviyesidir, hata değil
    assert "teknik" in SOHBET_AYRISTIRILAMADI.casefold()
    assert "öneri ya da uygunluk kararı" in SOHBET_AYRISTIRILAMADI  # fail-closed: karar verilmediği açık


def test_menu_sema_hatasi_teknik_hata_okunamadi_beyani_aynen() -> None:
    from types import SimpleNamespace
    from unittest.mock import patch

    from src.llm import StructuredOutputError
    from src.menu_agent import menu_markdown, menu_yapisal_analiz
    from src.messages import MENU_ANALIZ_DOGRULANAMADI, MENU_TEKNIK_HATA
    from src.models import MenuAnalizi

    snap = SimpleNamespace(diseases=("Çölyak",), allergies=("Gluten",), medications=())
    with patch("src.menu_agent.invoke_with_model_fallback", side_effect=StructuredOutputError("x")):
        sonuc = menu_yapisal_analiz("Mercimek çorbası, Sütlaç", snap)
    md = menu_markdown(sonuc)
    assert sonuc.durum == "dogrulanamadi" and not sonuc.yemekler  # fail-closed aynen
    assert MENU_TEKNIK_HATA in md and MENU_ANALIZ_DOGRULANAMADI not in md and "🟢" not in md
    # Dolu menüde "okunamadı" beyanı enjeksiyon olabilir: teknik hata DEĞİL, eski metin.
    with patch("src.menu_agent.invoke_with_model_fallback", return_value=MenuAnalizi(menu_okunamadi=True)):
        sonuc = menu_yapisal_analiz("Mercimek çorbası, Sütlaç, Izgara köfte", snap)
    md = menu_markdown(sonuc)
    assert MENU_ANALIZ_DOGRULANAMADI in md and MENU_TEKNIK_HATA not in md
