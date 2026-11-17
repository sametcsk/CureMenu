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
    from src.messages import EMIN_DEGIL_YONLENDIRME_BASLIK, karar_kisa_cevabi

    kartlar = _ilacli_kartlar()
    ortak = _ortak_gerekce(kartlar)
    metin = karar_kisa_cevabi([k.sozluk() for k in kartlar])
    assert metin.count(ortak) == 1
    for k in kartlar:
        baslik = EMIN_DEGIL_YONLENDIRME_BASLIK if k.karar == "Emin değilim" else k.karar
        assert f"**{k.yemek}: {baslik}**" in metin  # Görev 76a B.5: "Emin değilim" yönlendirme başlığına döner


def test_kart_olayinda_ortak_not_ayri_kart_karari_degismez() -> None:
    from src.chat_guvenlik import kart_olayi

    kartlar = _ilacli_kartlar()
    ortak = _ortak_gerekce(kartlar)
    olay = kart_olayi(kartlar)
    assert len(olay["ortak_notlar"]) == 1 and ortak in olay["ortak_notlar"][0]
    assert all(ortak not in k["gerekce"] for k in olay["kartlar"])
    assert [(k["yemek"], k["karar"], k["kural_kimlikleri"]) for k in olay["kartlar"]] == \
        [(k.yemek, k.karar, list(k.kural_kimlikleri)) for k in kartlar]


def test_karisik_listede_tekrarlanan_gerekce_adlariyla_bir_kez(monkeypatch) -> None:
    # Kurucunun menüsü: Kaçın kartları farklı gerekçeli, Emin değilim kartları aynı gerekçeli → yine bir kez, adlarıyla.
    # Görev 74 A1: Aşama 0 (hibrit KAPALI): H12 açıkken limon "kısıt yok" olur ve bu fikstürün parçası değildir.
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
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


def test_74_a1_acik_mod_limon_h12_kisit_yok_digerleri_gruplanir(monkeypatch) -> None:
    """Hibrit AÇIK: limon H12 (kısıt yok) kartlanmaz; zeytin/çay aynı gerekçeyle bir kez, adlarıyla."""
    from src.config import settings
    from src.messages import karar_kisa_cevabi
    from src.quality.besin_karari import KISIT_YOK, karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    kartlar = karar_kartlari(resolve_food_constraints({"alerjiler": ["Laktoz intoleransı"]}), [], [], ["zeytin", "limon", "çay", "ayran"])
    assert {k.yemek: k.karar for k in kartlar}["limon"] == KISIT_YOK
    gorunen = [k for k in kartlar if k.karar != KISIT_YOK]
    metin = karar_kisa_cevabi([k.sozluk() for k in gorunen])
    assert "zeytin, çay" in metin and "limon" not in metin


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


# ── (d) kaynak_etiketi: kartın dayanağı veriden (kural kaydının onayı + standart tarifin durumu). Seviye değişmez. ──

def _kart(profil: dict, ad: str):
    from src.quality.besin_karari import karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    return karar_kartlari(resolve_food_constraints(profil), profil.get("ilaclar", []), profil.get("hastaliklar", []), [ad])[0]


def _besin_kurali(rule_id: str) -> dict:
    import json

    from src.rules.registry import FOOD_CONSTRAINT_RULE_PATH

    kurallar = json.loads(FOOD_CONSTRAINT_RULE_PATH.read_text(encoding="utf-8"))["profile_rules"]
    return next(r for r in kurallar if r["rule_id"] == rule_id)


def test_onayli_besin_kurali_diyetisyen_onayli_etiketi() -> None:
    from src.messages import KAYNAK_ONAYLI_KURAL

    kural = _besin_kurali("disease-gout-offal:v1")
    assert kural["durum"] == "diyetisyen_onayli" and kural["onaylayan"]  # fikstür verisi
    k = _kart({"hastaliklar": ["gut"]}, "ciğer")
    assert k.kural_kimlikleri == ("disease-gout-offal:v1",)
    assert k.sozluk()["kaynak_etiketi"] == KAYNAK_ONAYLI_KURAL


def test_onaysiz_intolerans_kurali_kayit_etiketi_seviye_aynen() -> None:
    # Kurucu kararı (15 Kas): onaysız alerji/intolerans kuralında "Taslak kural" da "Diyetisyen onaylı" da yazılmaz;
    # etiket kuralın `kisit_turu` alanından. İç durum (provenance: uzman onayı bekliyor) değişmez.
    from src.messages import KAYNAK_KAYIT_ETIKETLERI
    from src.quality.besin_karari import KACIN

    kural = _besin_kurali("sensitivity-lactose-dairy:v1")
    assert not kural.get("onaylayan") and kural["kisit_turu"] == "intolerans"  # fikstür verisi
    k = _kart({"alerjiler": ["Laktoz intoleransı"]}, "ayran")
    assert k.karar == KACIN and k.kural_kimlikleri == ("sensitivity-lactose-dairy:v1",)
    etiket = k.sozluk()["kaynak_etiketi"]
    assert etiket.split(" · ")[0] == KAYNAK_KAYIT_ETIKETLERI["intolerans"]  # ayran standart yemek: tarif eki olabilir
    assert "Taslak kural" not in etiket and "onaylı" not in etiket


def test_onaysiz_alerji_kurali_kayit_etiketi() -> None:
    from src.messages import KAYNAK_KAYIT_ETIKETLERI
    from src.quality.besin_karari import KACIN

    kural = _besin_kurali("allergy-hazelnut:v1")
    assert not kural.get("onaylayan") and kural["kisit_turu"] == "alerji"  # fikstür verisi
    k = _kart({"alerjiler": ["fındık"]}, "fındık")
    assert k.karar == KACIN and "allergy-hazelnut:v1" in k.kural_kimlikleri
    etiket = k.sozluk()["kaynak_etiketi"]
    assert KAYNAK_KAYIT_ETIKETLERI["alerji"] in etiket
    assert "Taslak kural" not in etiket and "onaylı" not in etiket


def test_kayit_etiketi_taslak_ilac_kuraliyla_birlikte_taslak_kalir() -> None:
    # En zayıf halka: kayıt etiketi onaylı kuralı ezer ama taslak ilaç kuralını gizlemez.
    from src.messages import KAYNAK_KAYIT_ETIKETLERI, KAYNAK_KURAL_YOK, KAYNAK_TASLAK_KURAL
    from src.quality.besin_karari import KACIN
    from src.quality.kaynak_etiketi import kaynak_etiketi

    sut, ilac, gut = "sensitivity-lactose-dairy:v1", "simvastatin-grapefruit-juice:v1", "disease-gout-offal:v1"
    assert kaynak_etiketi("x", (sut, ilac), KACIN) == KAYNAK_TASLAK_KURAL
    assert kaynak_etiketi("x", (sut, gut), KACIN) == KAYNAK_KAYIT_ETIKETLERI["intolerans"]
    assert kaynak_etiketi("x", (sut, "medication:unknown"), KACIN) == KAYNAK_KURAL_YOK


def test_taslak_ilac_kurali_taslak_etiketi() -> None:
    from src.medical_knowledge.medication_rules import kural_taslak_mi
    from src.messages import KAYNAK_TASLAK_KURAL

    k = _kart({"ilaclar": ["simvastatin"]}, "greyfurt")
    ilac_kurallari = [r for r in k.kural_kimlikleri if ":" in r and r.split(":")[0].startswith("simvastatin")]
    assert ilac_kurallari and all(kural_taslak_mi(r) for r in ilac_kurallari)  # fikstür: simvastatin kuralı taslak
    assert k.sozluk()["kaynak_etiketi"] == KAYNAK_TASLAK_KURAL


def test_onaylayani_olmayan_ilac_kurali_onayli_etiketi_almaz() -> None:
    # Bağımsız inceleme YÜKSEK-1: `kural_taslak_mi` anahtarsız kaydı karar kapsamı için "eski onaylı" sayar; etiket bunu
    # "Diyetisyen onaylı" diye söyleyemez. Değişmez: onaylı etiketli her ilaç kuralının kaydında `onaylayan` dolu.
    from src.medical_knowledge.provenance import get_rule_provenance, load_rule_provenance
    from src.messages import KAYNAK_ECZACI_BEKLIYOR, KAYNAK_ONAYLI_KURAL, KAYNAK_TASLAK_KURAL
    from src.quality.besin_karari import DIKKAT
    from src.quality.kaynak_etiketi import kaynak_etiketi

    assert "onaylayan" not in get_rule_provenance("warfarin-vitamin-k-consistency:v2")  # fikstür verisi
    assert kaynak_etiketi("x", ("warfarin-vitamin-k-consistency:v2",), DIKKAT) == KAYNAK_TASLAK_KURAL
    for kimlik, kayit in load_rule_provenance()["rules"].items():
        if kaynak_etiketi("x", (kimlik,), DIKKAT) in (KAYNAK_ONAYLI_KURAL, KAYNAK_ECZACI_BEKLIYOR):
            assert str(kayit.get("onaylayan") or "").strip(), kimlik


def test_eczaci_onayi_bekleyen_kural_tam_onayli_gibi_gosterilmez() -> None:
    # Bağımsız inceleme ORTA-1: diyetisyen onaylı ama eczacı incelemesi süren kural ayrı etiket alır ve tam onaylıdan zayıftır.
    from src.medical_knowledge.medication_rules import eczaci_onayi_bekliyor_mu
    from src.medical_knowledge.provenance import load_rule_provenance
    from src.messages import KAYNAK_ECZACI_BEKLIYOR, KAYNAK_ONAYLI_KURAL, KAYNAK_TASLAK_KURAL
    from src.quality.besin_karari import DIKKAT
    from src.quality.kaynak_etiketi import kaynak_etiketi

    bekleyen = [k for k in load_rule_provenance()["rules"] if eczaci_onayi_bekliyor_mu(k)]
    assert bekleyen  # fikstür verisi
    for k in bekleyen:
        assert kaynak_etiketi("x", (k,), DIKKAT) == KAYNAK_ECZACI_BEKLIYOR
    assert kaynak_etiketi("x", (bekleyen[0], "disease-gout-offal:v1"), DIKKAT) == KAYNAK_ECZACI_BEKLIYOR
    assert kaynak_etiketi("x", ("warfarin-vitamin-k-consistency:v2", bekleyen[0]), DIKKAT) == KAYNAK_TASLAK_KURAL
    assert KAYNAK_ECZACI_BEKLIYOR != KAYNAK_ONAYLI_KURAL


def test_kural_kaydi_olmayan_karar_kural_yok_etiketi() -> None:
    from src.messages import KAYNAK_KURAL_YOK

    k = _kart({"hastaliklar": ["Hipertansiyon"], "ilaclar": ["Amlodipin"]}, "elma")
    assert "medication:unknown" in k.kural_kimlikleri
    assert k.sozluk()["kaynak_etiketi"] == KAYNAK_KURAL_YOK
    assert k.sozluk(llm=True)["kaynak_etiketi"] == KAYNAK_KURAL_YOK


def test_standart_tarif_icerigi_taslak_tarif_etiketi_alir() -> None:
    from src.messages import KAYNAK_KURAL_YOK, KAYNAK_STANDART_TARIF
    from src.standart_yemek import yemekler

    yemek = next(y for y in yemekler() if y["durum"] == "taslak" and y["malzemeler"])
    k = _kart({}, yemek["ad"])
    assert k.sozluk()["kaynak_etiketi"] == f"{KAYNAK_KURAL_YOK} · {KAYNAK_STANDART_TARIF.format(durum=yemek['durum'])}"


def test_icerikten_bagimsiz_kbh_kartina_tarif_eki_eklenmez() -> None:
    # KBH genel kuralı her besinde tetiklenir (içerikten bağımsız): tarif içeriği kararı belirlemez → ek yok.
    from src.messages import KAYNAK_ONAYLI_KURAL
    from src.quality.besin_karari import KBH_KURAL_KIMLIGI
    from src.standart_yemek import yemekler

    assert _besin_kurali(KBH_KURAL_KIMLIGI)["ingredient_group"] is None  # fikstür: içerikten bağımsız kural
    profil = {"hastaliklar": ["kronik böbrek hastalığı"]}
    adlar = [y["ad"] for y in yemekler() if y["durum"] == "taslak" and y["malzemeler"]]
    kbh_yalniz = [k for k in (_kart(profil, a) for a in adlar) if k.kural_kimlikleri == (KBH_KURAL_KIMLIGI,)]
    assert kbh_yalniz, "fikstür: en az bir standart yemek yalnız KBH genel kuralını almalı"
    assert all(k.sozluk()["kaynak_etiketi"] == KAYNAK_ONAYLI_KURAL for k in kbh_yalniz)


def test_her_kart_sozlugunde_kaynak_etiketi_var() -> None:
    from src.chat_guvenlik import kart_olayi

    olay = kart_olayi(_ilacli_kartlar())
    assert all(k.get("kaynak_etiketi") for k in olay["kartlar"])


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
