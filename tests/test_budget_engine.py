"""Günlük bütçe motoru: saf hesap testleri (Görev 23a ADIM 4). Sentetik profiller; DB/HTTP/LLM yok."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from src.budget.aliskanlik import gunde_gecerli_mi, yerlestir
from src.budget.durum import gun_indeksi, gunluk_durum, ogun_degerleri
from src.budget.haftalik import haftalik_ozet
from src.budget.hedef import gunluk_hedef
from src.budget.oneri import atistirmalik_etkisi
from src.quality.metabolic import KaloriSinirlari

SINIRLAR = KaloriSinirlari(
    alt_sinir_kadin_kcal=1200, alt_sinir_erkek_kcal=1500, haftalik_degisim_siniri_kg=0.75,
    fazla_kcal={"kilo_al": {"hafif": 250, "normal": 400, "hizli": 600}, "kas_kazan": {"hafif": 200, "normal": 300, "hizli": 500}},
)


def _uye(**ek) -> dict:
    temel = {"ad": "Test", "yas": 30, "cinsiyet": "kadin", "boy": 165, "kilo": 60, "aktivite_duzeyi": "orta",
             "hastaliklar": [], "alerjiler": [], "ilaclar": []}
    return {**temel, **ek}


def _slot(ogun: str, kalori, sodyum=None, durum=None, oran=1.0, recipe="r", var=True) -> dict:
    return {"gun": 0, "ogun": ogun, "ad": ogun.title(), "durum": durum, "porsiyon_orani": oran, "recipe_id": f"{recipe}-{ogun}",
            "kalori": kalori, "sodyum_mg": sodyum, "yaklasik": False, "dogrulanmis_tarif": var}


def _durum(hedef: dict, slotlar: list[dict], kalemler=None, makro=None, aliskanliklar=None) -> dict:
    return gunluk_durum("2026-10-07", hedef, slotlar, makro, kalemler or [], aliskanliklar or [])


# ── Hedef ──


def test_ht_ve_diyabet_sodyum_1500_seker_yuzde_5() -> None:
    h = gunluk_hedef(_uye(hastaliklar=["hipertansiyon", "tip 2 diyabet"]), SINIRLAR)
    assert h["kcal"] and h["sodyum_mg_ust"]["deger"] == 1500
    assert h["eklenmis_seker_g_ust"]["deger"] == round(h["kcal"] * 5 / 100 / 4, 1)


def test_kbh_kalori_belirlenmedi_sodyum_siniri_var_potasyum_sinir_belirlenmedi() -> None:
    h = gunluk_hedef(_uye(hastaliklar=["kronik böbrek hastalığı"]), SINIRLAR)
    assert h["kcal"] is None and h["kcal_belirlendi"] is False
    assert "diyetisyen ya da hekimle" in h["kcal_mesaj"]  # Görev 74 (a): engel koduna göre (böbrek → uzman)
    assert h["sodyum_mg_ust"]["deger"] == 2000
    assert h["potasyum_mg_ust"]["deger"] is None and "belirlenmedi" in h["potasyum_mesaj"]


def test_diyetisyen_override_tablonun_yerine_gecer() -> None:
    h = gunluk_hedef(_uye(hastaliklar=["hipertansiyon"]), SINIRLAR, override={"sodyum_mg_ust": 1800})
    assert h["sodyum_mg_ust"]["deger"] == 1800 and h["sodyum_mg_ust"]["kaynak"] == "diyetisyen"


def test_kalori_formulden_gelir_motor_sayiyi_degistirmez() -> None:
    from src.quality.metabolic import hesapla_metabolik_hedef

    uye = _uye()
    assert gunluk_hedef(uye, SINIRLAR)["kcal"] == hesapla_metabolik_hedef(uye, SINIRLAR).hedef_kcal


# ── Tüketim: bilinmeyen 0 sayılmaz ──


def test_bilinmeyen_sodyum_sifir_sayilmaz() -> None:
    hedef = gunluk_hedef(_uye(), SINIRLAR)
    d = _durum(hedef, [_slot("breakfast", 400, sodyum=None, durum="yedim"), _slot("lunch", 500, sodyum=300, durum="yedim")])
    t = d["tuketilen"]
    assert t["sodyum_mg"] == 300 and t["sodyum_bilinmeyen_kalem"] == 1 and t["alt_sinir"] is True
    assert t["kalori"] == 900 and t["kalori_bilinmeyen_kalem"] == 0


def test_farkli_yenen_ogun_bilinmiyor_yemedim_sifir() -> None:
    hedef = gunluk_hedef(_uye(), SINIRLAR)
    d = _durum(hedef, [_slot("breakfast", 400, 100, durum="farkli"), _slot("lunch", 500, 100, durum="yemedim")])
    t = d["tuketilen"]
    assert t["kalori"] == 0 and t["kalori_bilinmeyen_kalem"] == 1 and t["sodyum_bilinmeyen_kalem"] == 1


def test_takip_karti_kayitlari_kaloriye_girer_sodyumu_bilinmiyor() -> None:
    hedef = gunluk_hedef(_uye(), SINIRLAR)
    makro = {"kayit_sayisi": 2, "toplam_kalori": 700.0, "hesaplanamayan_alanlar": {"kalori": 0}}
    t = _durum(hedef, [], makro=makro)["tuketilen"]
    assert t["kalori"] == 700 and t["sodyum_mg"] == 0 and t["sodyum_bilinmeyen_kalem"] == 2


def test_potasyum_ve_eklenmis_seker_tuketimi_bilinmiyor_sifir_degil() -> None:
    d = _durum(gunluk_hedef(_uye(), SINIRLAR), [])
    assert d["potasyum"] == {"durum": "bilinmiyor", "tuketilen_mg": None}
    assert d["eklenmis_seker"] == {"durum": "bilinmiyor", "tuketilen_g": None}


def test_yaklasik_bayragi_tasinir() -> None:
    hedef = gunluk_hedef(_uye(), SINIRLAR)

    def cozucu(ad):
        return {"recipe_id": "x", "kalori": 400, "sodyum_mg": 100, "icerik_kaynagi": "llm_estimate"}

    yuvalar = [{"gun": 0, "ogun": "lunch", "ad": "Çorba", "malzemeler": []}]
    (o,) = ogun_degerleri(yuvalar, 0, {(0, "lunch"): "yedim"}, {(0, "lunch"): 0.8}, cozucu)
    assert o["yaklasik"] is True and o["kalori"] == 320.0 and o["sodyum_mg"] == 80.0  # tarif değeri × oran
    assert _durum(hedef, [o])["tuketilen"]["yaklasik"] is True


def test_asim_yalniz_bilgi_ertesi_gun_hedefi_degismez() -> None:
    uye = _uye()
    bugun_oncesi = gunluk_hedef(uye, SINIRLAR)
    d = _durum(bugun_oncesi, [_slot("lunch", bugun_oncesi["kcal"] + 800, 100, durum="yedim")])
    assert d["asim"]["kalori"] == 800 and d["kalan"]["kalori"] < 0
    assert gunluk_hedef(uye, SINIRLAR) == bugun_oncesi  # hedef girdisi aşımı görmez: telafi/kısıtlama yok


# ── Atıştırmalık etkisi ──


def _senaryo(delta: float, sodyum_snack=None, slot_sodyum=(None, None, None), sinirlar_uye=None):
    """Kahvaltı + öğle yenmiş (500 + 700), akşam bekliyor (600): tüketim+plan = 1800. Aşım = delta."""
    hedef = gunluk_hedef(sinirlar_uye or _uye(), SINIRLAR)
    slotlar = [
        _slot("breakfast", 500, slot_sodyum[0], durum="yedim"),
        _slot("lunch", 700, slot_sodyum[1], durum="yedim"),
        _slot("dinner", 600, slot_sodyum[2]),
    ]
    snack = hedef["kcal"] - 1800 + delta
    return _durum(hedef, slotlar), {"ad": "Kek", "kalori": snack, "sodyum_mg": sodyum_snack}


def _aday_yok(slot):
    raise AssertionError("aday aranmamalıydı")


def test_kucuk_fark_porsiyon_oneri_alt_sinir_yuzde_70() -> None:
    durum, kalem = _senaryo(delta=100)
    s = atistirmalik_etkisi(durum, kalem, _aday_yok)
    assert s["tur"] == "porsiyon_kucult"
    (d,) = s["degisiklikler"]
    assert d["ogun"] == "dinner" and 0.70 <= d["yeni_oran"] < 1.0
    assert s["durum_sonrasi"]["asim_kalori"] == 0.0 and s["telafi_onerilmez"] is True


def test_sinirda_porsiyon_tam_yuzde_70_kabul() -> None:
    durum, kalem = _senaryo(delta=180)  # 180/600 = %30 -> oran tam 0.70
    s = atistirmalik_etkisi(durum, kalem, _aday_yok)
    assert s["tur"] == "porsiyon_kucult" and s["degisiklikler"][0]["yeni_oran"] == 0.70


def test_buyuk_fark_daha_hafif_yemek_ve_deterministik_secim() -> None:
    durum, kalem = _senaryo(delta=300)
    adaylar = [
        {"recipe_id": "b", "ad": "B", "kalori": 250, "sodyum_mg": 50, "malzemeler": ["x"]},
        {"recipe_id": "a", "ad": "A", "kalori": 250, "sodyum_mg": 50, "malzemeler": ["x"]},
        {"recipe_id": "c", "ad": "C", "kalori": 150, "sodyum_mg": 50, "malzemeler": ["x"]},
        {"recipe_id": "dinner-dinner", "ad": "Aynı", "kalori": 100, "sodyum_mg": 1, "malzemeler": ["x"]},  # mevcut yemek elenir
    ]
    s1 = atistirmalik_etkisi(durum, kalem, lambda slot: list(adaylar))
    s2 = atistirmalik_etkisi(durum, kalem, lambda slot: list(reversed(adaylar)))
    assert s1["tur"] == "yemek_degistir" and s1 == s2  # sıralamadan bağımsız
    assert s1["degisiklikler"][0]["yeni_recipe_id"] == "a"  # sığan en büyük; eşitlikte id sırası
    assert s1["durum_sonrasi"]["asim_kalori"] == 0.0


def test_asiri_fark_yalniz_bilgi_telafi_yok() -> None:
    durum, kalem = _senaryo(delta=900)
    s = atistirmalik_etkisi(durum, kalem, lambda slot: [{"recipe_id": "z", "ad": "Z", "kalori": 250, "sodyum_mg": 5, "malzemeler": ["x"]}])
    assert s["tur"] == "bilgi" and s["neden"] == "asim_olacak" and s["degisiklikler"] == []
    assert s["durum_sonrasi"]["asim_kalori"] > 0 and s["telafi_onerilmez"] is True


def test_butce_icinde_oneri_yok() -> None:
    hedef = gunluk_hedef(_uye(), SINIRLAR)
    d = _durum(hedef, [_slot("lunch", 700, 300, durum="yedim"), _slot("dinner", 600, 400)])
    s = atistirmalik_etkisi(d, {"ad": "Elma", "kalori": 80, "sodyum_mg": 2}, _aday_yok)
    assert s["neden"] == "butce_icinde" and s["alt_sinir"] is False


def test_butce_icinde_ama_bilinmeyen_deger_varsa_alt_sinir_isaretlenir() -> None:
    durum, kalem = _senaryo(delta=-200)  # kalemin sodyumu girilmemiş, öğün sodyumları bilinmiyor
    s = atistirmalik_etkisi(durum, kalem, _aday_yok)
    assert s["neden"] == "butce_icinde_alt_sinir" and s["alt_sinir"] is True


@pytest.mark.parametrize("ilac", ["insülin glarjin", "Amaryl 2 mg", "glimepirid"])
def test_diyabet_ve_hipoglisemi_riskli_ilacta_kucultme_onerilmez(ilac) -> None:
    durum, kalem = _senaryo(delta=100, sinirlar_uye=_uye(hastaliklar=["tip 2 diyabet"], ilaclar=[ilac]))
    s = atistirmalik_etkisi(durum, kalem, _aday_yok)
    assert s["tur"] == "bilgi" and s["neden"] == "hipoglisemi_riskli_ilac" and s["degisiklikler"] == []


def test_diyabet_metformin_tek_basina_kucultmeyi_engellemez() -> None:
    durum, kalem = _senaryo(delta=100, sinirlar_uye=_uye(hastaliklar=["tip 2 diyabet"], ilaclar=["metformin"]))
    assert atistirmalik_etkisi(durum, kalem, _aday_yok)["tur"] == "porsiyon_kucult"


def test_porsiyon_degisikligi_yaklasik_bayragini_tasir() -> None:
    durum, kalem = _senaryo(delta=100)
    durum["planlanan_kalan"]["ogunler"][0]["yaklasik"] = True
    assert atistirmalik_etkisi(durum, kalem, _aday_yok)["degisiklikler"][0]["yaklasik"] is True


def test_tuzlu_atistirmalik_aksam_sodyumunu_kucultur() -> None:
    # sodyum sınırı 2000; yenen 400+600, akşam 800 planlı -> 1800; tuzlu kalem 380 mg -> 180 aşım
    durum, kalem = _senaryo(delta=-300, sodyum_snack=380, slot_sodyum=(400, 600, 800))
    s = atistirmalik_etkisi(durum, kalem, _aday_yok)
    assert s["tur"] == "porsiyon_kucult"
    assert s["degisiklikler"][0]["ogun"] == "dinner" and s["degisiklikler"][0]["yeni_oran"] < 1.0
    assert s["durum_sonrasi"]["asim_sodyum_mg"] == 0.0


def test_sodyum_asimi_bilinmeyen_sodyumlu_aday_sigdigi_kanitlanamaz() -> None:
    durum, kalem = _senaryo(delta=-300, sodyum_snack=500, slot_sodyum=(400, 600, 800))  # 0.625 -> porsiyon yetmez
    bilinmeyen = [{"recipe_id": "u", "ad": "U", "kalori": 100, "sodyum_mg": None, "malzemeler": ["x"]}]
    s = atistirmalik_etkisi(durum, kalem, lambda slot: bilinmeyen)
    assert s["tur"] == "bilgi"  # sodyum aşılırken sodyumu bilinmeyen yemek önerilmez
    bilinen = [{"recipe_id": "k", "ad": "K", "kalori": 100, "sodyum_mg": 300, "malzemeler": ["x"]}]
    assert atistirmalik_etkisi(durum, kalem, lambda slot: bilinen)["tur"] == "yemek_degistir"


def test_kalori_hedefi_yoksa_porsiyon_ve_yemek_onerisi_yok_yalniz_sodyum_bilgisi() -> None:
    hedef = gunluk_hedef(_uye(hastaliklar=["kronik böbrek hastalığı"]), SINIRLAR)
    slotlar = [_slot("lunch", 700, 1900, durum="yedim"), _slot("dinner", 600, 800)]
    s = atistirmalik_etkisi(_durum(hedef, slotlar), {"ad": "Cips", "kalori": 300, "sodyum_mg": 600}, _aday_yok)
    assert s["tur"] == "bilgi" and s["neden"] == "kalori_hedefi_yok" and s["degisiklikler"] == []
    assert s["durum_sonrasi"]["asim_sodyum_mg"] == 1900 + 800 + 600 - 2000  # sodyum durumu yine verilir


def test_kalem_kalorisi_bilinmiyorsa_oneri_yok() -> None:
    durum, _ = _senaryo(delta=100)
    s = atistirmalik_etkisi(durum, {"ad": "Bilinmeyen", "kalori": None, "sodyum_mg": 100}, _aday_yok)
    assert s["tur"] == "bilgi" and s["neden"] == "kalem_kalorisi_bilinmiyor"


def test_kalan_ogun_yoksa_asim_bilgi() -> None:
    hedef = gunluk_hedef(_uye(), SINIRLAR)
    d = _durum(hedef, [_slot("lunch", hedef["kcal"], 100, durum="yedim")])
    s = atistirmalik_etkisi(d, {"ad": "Kek", "kalori": 300, "sodyum_mg": 10}, lambda slot: [])
    assert s["tur"] == "bilgi" and s["neden"] == "asim_olacak"


# ── Porsiyon alt sınırı: veritabanı da zorlar ──


def test_porsiyon_alt_siniri_python_ve_db_de_zorlanir(test_db_path) -> None:
    from src.db.budget import porsiyon_yaz_db
    from src.db.core import _ensure_db, get_connection

    _ensure_db()
    with pytest.raises(ValueError):
        porsiyon_yaz_db("a", "kendim", "ref", 0, "dinner", 0.69, "2026-10-07")
    with get_connection() as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO budget_portions (account_id, target_key, plan_ref, gun, ogun, oran, updated_at) "
                     "VALUES ('a','kendim','ref',0,'dinner',0.5,'2026-10-07')")


# ── Alışkanlık, gün eşleme, haftalık ──


def test_aliskanlik_sikligi() -> None:
    cumartesi, pazartesi = date(2026, 10, 10), date(2026, 10, 5)
    assert gunde_gecerli_mi("her_gun", pazartesi) and gunde_gecerli_mi("hafta_sonu", cumartesi)
    assert not gunde_gecerli_mi("hafta_sonu", pazartesi) and not gunde_gecerli_mi("hafta_ici", cumartesi)


def test_yerlestir_engelli_alışkanlık_kural_idsi_doner() -> None:
    habits = [{"habit_id": "1", "ad": "kahve", "siklik": "her_gun"}, {"habit_id": "2", "ad": "greyfurt suyu", "siklik": "her_gun"}]

    def denetle(ad):
        return {"blocked": ad == "greyfurt suyu", "kural_idleri": ["medication_food:atorvastatin"], "nedenler": ["etkileşim"]}

    yerlesen, reddedilen = yerlestir(habits, date(2026, 10, 5), denetle)
    assert [h["habit_id"] for h in yerlesen] == ["1"]
    assert reddedilen == [{"habit_id": "2", "ad": "greyfurt suyu", "kural_idleri": ["medication_food:atorvastatin"], "nedenler": ["etkileşim"]}]


def test_gun_indeksi_ad_ve_sira() -> None:
    plan = {"days": [{"day": "Pazartesi"}, {"day": "Salı"}, {"day": "Çarşamba"}]}
    assert gun_indeksi(plan, date(2026, 10, 6)) == 1  # Salı
    assert gun_indeksi({"days": [{}, {}]}, date(2026, 10, 7)) is None  # plana sığmıyor


def _gun(tarih, tuketilen, kcal=2000, asim=0, veri=True, sodyum_asim=0, dilim="aksam"):
    dilimler = {d: {"kalori": 0.0, "sodyum_mg": 0.0} for d in ("sabah", "ogle", "aksam", "ara", "bilinmiyor")}
    dilimler[dilim]["kalori"] = float(tuketilen)
    return {"tarih": tarih, "hedef": {"kcal": kcal, "sodyum_mg_ust": {"deger": 2000.0}},
            "asim": {"kalori": asim, "sodyum_mg": sodyum_asim},
            "sodyum_asimi": {"durum": "kesin" if sodyum_asim else "yok", "alt_sinir_mg": None},
            "dilimler": dilimler,
            "tuketilen": {"kalori": tuketilen, "alt_sinir": False, "yaklasik": False, "sodyum_mg": 0.0, "sodyum_bilinmeyen_kalem": 0,
                          "kalemler": [{"sodyum_mg": 0.0}] if veri else []}}


def test_haftalik_tekrarlayan_asim_sinyali_mesaj_yok() -> None:
    gunler = [_gun(f"2026-10-0{i}", 2400, asim=400) for i in range(1, 5)] + [_gun("2026-10-05", 1900), _gun("2026-10-06", 0, veri=False)]
    o = haftalik_ozet(gunler)
    assert o["sinyal"]["tekrarlayan_asim"] is True and o["kalori_asim_gunu"] == 4 and o["veri_gunu"] == 5
    assert o["sapma_yuzdesi"] == round((o["ortalama_kalori"] - 2000) / 2000 * 100, 1)
    assert not any(isinstance(v, str) and len(v) > 40 for v in o.values())  # mesaj metni üretilmez


def test_haftalik_veri_azsa_sinyal_yok() -> None:
    o = haftalik_ozet([_gun("2026-10-01", 3000, asim=1000), _gun("2026-10-02", 3000, asim=1000)])
    assert o["sinyal"]["tekrarlayan_asim"] is False
