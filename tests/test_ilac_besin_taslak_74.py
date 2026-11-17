"""Görev 74 A1 madde 2: kuralsız ama tanınan ilaç → model (yalnız etken madde adı) taslak besin listesi; yalnız sıkılaştırır."""
import pytest

from src.config import settings
from src.hibrit import depo, ilac_besin
from src.messages import (ILAC_BESIN_KAYIT_YOK_NOTU, ILAC_BESIN_TASLAK_ETIKETI, KURALSIZ_ILAC_NOTU)
from src.quality import besin_karari as bk
from src.quality.food_constraints import resolve_food_constraints


@pytest.fixture(autouse=True)
def _acik(monkeypatch):
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    kayit = {}
    monkeypatch.setattr(depo, "onbellek_oku", lambda tur, k, s: kayit.get((tur, k, s)))
    monkeypatch.setattr(depo, "onbellek_yaz", lambda tur, k, s, icerik, durum, model:
                        kayit.setdefault((tur, k, s), {"icerik": icerik, "durum": durum, "model": model, "olusturma": ""}))
    return kayit


def _model(monkeypatch, etkilesimler, gelen=None):
    def uret(etken):
        if gelen is not None:
            gelen.append(etken)
        return {"etkilesimler": etkilesimler}

    monkeypatch.setattr(ilac_besin, "_uret", uret)
    ilac_besin.uret_ve_yaz("amlodipine")  # kullanıcı ilacı teyit etti: arka plan üretimi (istek yolunda model çağrılmaz)


def _kart(besin, alerjiler=(), ilac="amlodipine"):
    profil = {"ilaclar": [ilac], "alerjiler": list(alerjiler)}
    return bk.besin_karari(resolve_food_constraints(profil), [ilac], [], besin)


def test_amlodipin_greyfurt_dikkat_ya_da_kacin(monkeypatch):
    gelen = []
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}], gelen)
    kart = _kart("greyfurt")
    assert kart.karar in (bk.DIKKAT, bk.KACIN)
    assert ILAC_BESIN_TASLAK_ETIKETI in kart.gerekce and "medication:taslak_besin" in kart.kural_kimlikleri
    assert gelen == ["amlodipine"]  # modele yalnız etken madde adı gitti


def test_kacin_seviyesi(monkeypatch):
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "kacin"}])
    assert _kart("greyfurt suyu").karar == bk.KACIN


def test_listede_olmayan_besin_not_alir_ve_baslik_kisit_bulunmadi_gerekcesi_degil(monkeypatch):
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}])
    kart = _kart("pirinç")
    assert ILAC_BESIN_KAYIT_YOK_NOTU in kart.gerekce and KURALSIZ_ILAC_NOTU not in kart.gerekce
    assert "amlodipine" not in " ".join(kart.gerekce).casefold()


def test_listede_olmayan_besin_diger_kisitlara_gore_karar_alir(monkeypatch):
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}])
    assert _kart("fıstık ezmesi", alerjiler=["Fıstık alerjisi"]).karar == bk.KACIN


def test_model_erisilemez_eski_davranis_dikkat():
    kart = _kart("pirinç")  # conftest: model kapalı
    assert kart.karar == bk.DIKKAT and kart.gerekce == (KURALSIZ_ILAC_NOTU,)


def test_bozuk_sema_eski_davranis(monkeypatch):
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "serbest"}])
    kart = _kart("pirinç")
    assert kart.karar == bk.DIKKAT and kart.gerekce == (KURALSIZ_ILAC_NOTU,)


def test_model_onayli_kurali_gevsetemez(monkeypatch):
    """Kurallı ilaç (levotiroksin + ceviz Kaçın) yolu bu modüle girmez; model 'listede yok' dese de kart Kaçın kalır."""
    _model(monkeypatch, [])
    profil = {"ilaclar": ["levotiroksin", "amlodipine"]}
    kart = bk.besin_karari(resolve_food_constraints(profil), profil["ilaclar"], [], "ceviz")
    assert kart.karar in (bk.KACIN, bk.DIKKAT, bk.EMIN_DEGIL)
    en_az = bk.besin_karari(resolve_food_constraints({"ilaclar": ["levotiroksin"]}), ["levotiroksin"], [], "ceviz").karar
    sira = {bk.KISIT_YOK: 0, bk.DIKKAT: 1, bk.EMIN_DEGIL: 2, bk.KACIN: 3}
    assert sira[kart.karar] >= sira[en_az]


def test_onbellekten_okur_model_bir_kez(monkeypatch):
    gelen = []
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}], gelen)
    _kart("greyfurt"), _kart("greyfurt"), _kart("elma")
    assert gelen == ["amlodipine"]


def _kart_ilaclar(besin, ilaclar, hastaliklar=()):
    profil = {"ilaclar": list(ilaclar), "hastaliklar": list(hastaliklar)}
    return bk.besin_karari(resolve_food_constraints(profil), list(ilaclar), list(hastaliklar), besin)


def test_y1_kabul_edilen_gevseme_liste_disi_kisit_yok_notla(monkeypatch):
    """Kurucu kararı (17 Kas 2026): yalnız kuralsız ilaç + model listesinde olmayan besin = "Kayıtlı kısıt bulunmadı" + not.
    Bu BİLİNEN gevşemedir (`docs/klinik/bilinen_sorunlar.md` yayın öncesi (e)); bu test onu kilitler, genişlemesini engeller."""
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}])
    kart = _kart_ilaclar("pirinç", ["amlodipine"])
    assert kart.karar == bk.KISIT_YOK and kart.gerekce[0] == ILAC_BESIN_KAYIT_YOK_NOTU


def test_y1_taslak_ilac_maskelenmez_dikkat_ve_dogrulanamadi_notu(monkeypatch):
    """Simvastatin tüm kuralları taslak: kuralsız ilaçla birlikte "doğrulanamadı" sinyali ve Dikkat KORUNUR (maskelenemez)."""
    from src.messages import TASLAK_ILAC_GENEL_NOTU

    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}])
    kart = _kart_ilaclar("pirinç", ["amlodipine", "simvastatin"])
    assert kart.karar == bk.DIKKAT, kart
    assert TASLAK_ILAC_GENEL_NOTU in kart.gerekce and "medication:taslak_genel" in kart.kural_kimlikleri


def test_y1_baska_kisit_varken_liste_disi_gevsemez(monkeypatch):
    """Liste dışı besin diğer kısıtlara göre karar alır: fındık alerjisi + fındık = Kaçın, KBH profili = Emin değilim kalır."""
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}])
    assert _kart("fındık", alerjiler=["Fındık alerjisi"]).karar == bk.KACIN
    assert _kart_ilaclar("pirinç", ["amlodipine"], ["Kronik böbrek hastalığı"]).karar == bk.EMIN_DEGIL


def test_o2_cozumsuz_profilde_taslak_kacin_gevsemez(monkeypatch):
    """Çözümsüz alerji metni ("Emin değilim" tabanı) varken model listesi besini Dikkat'e DÜŞÜREMEZ; Kaçın en ağır kalır."""
    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "kacin"}])
    kart = _kart("greyfurt", alerjiler=["xyzqw tanınmaz madde"])
    assert kart.karar == bk.KACIN, kart
    kbh = _kart_ilaclar("greyfurt", ["amlodipine"], ["Kronik böbrek hastalığı"])
    assert kbh.karar == bk.KACIN, kbh  # KBH "Emin değilim"i Kaçın'ı gevşetmez


def test_istek_yolu_model_cagirmaz_onbellek_bos_dikkat(monkeypatch):
    cagrildi = []
    monkeypatch.setattr(ilac_besin, "_uret", lambda e: cagrildi.append(e) or {"etkilesimler": []})
    kart = _kart("pirinç")
    assert not cagrildi and kart.karar == bk.DIKKAT and kart.gerekce == (KURALSIZ_ILAC_NOTU,)


def test_ilac_notu_baslik_bolgesinde_ilk_gerekce_ve_katlanmaz(monkeypatch):
    """Seviye KISIT_YOK kalır; not kartın ilk gerekçe satırıdır ve ön yüz gerekçeyi başlıktan hemen sonra, katlamadan çizer."""
    from pathlib import Path

    _model(monkeypatch, [{"besin": "greyfurt", "seviye": "dikkat"}])
    kart = _kart("pirinç")
    assert kart.karar == bk.KISIT_YOK and kart.sozluk()["gerekce"][0] == ILAC_BESIN_KAYIT_YOK_NOTU
    js = Path("frontend/modules/chat-widget.js").read_text(encoding="utf-8")
    bolge = js[js.index("const baslik = document.createElement(\"strong\")"):][:700]
    assert bolge.index("satir.appendChild(baslik)") < bolge.index("gerekce.forEach") if "gerekce.forEach" in bolge else \
        bolge.index("satir.appendChild(baslik)") < bolge.index("const gerekce")
    assert "<details" not in bolge and "hidden" not in bolge


def test_teyit_ucu_arka_planda_uretir(monkeypatch):
    from src.routers import profile

    cagri = []
    monkeypatch.setattr("src.hibrit.ilac_besin.uret_ve_yaz", lambda e: cagri.append(e) or True)
    monkeypatch.setattr("src.db.profiles.account_id_cozumle", lambda k: "hesap-1" if k == "5550000001" else None)
    profile._ilac_besin_uret("amlodipine", "5550000001")
    profile._ilac_besin_uret("warfarin", "5550000001")  # kurallı ilaç: taslak üretilmez
    profile._ilac_besin_uret("amlodipine", "bilinmeyen")  # hesap çözülemez: üretilmez
    assert cagri == ["amlodipine"]


def test_arka_plan_rizasiz_hesapta_model_cagirmaz(monkeypatch):
    """Rıza bağlamı açıkça kurulur: rızası eksik hesapta `llm_izni_kontrol` RizaGerekli verir, `_uret` modele ulaşmaz."""
    from src.privacy import consent
    from src.routers import profile

    sonuc = []

    def uret_ve_yaz(etken):  # modele gitmeden önceki kapı: `invoke_with_model_fallback` ilk iş `llm_izni_kontrol` çağırır
        try:
            consent.llm_izni_kontrol()
            sonuc.append("izin-verildi")
        except consent.RizaGerekli:
            sonuc.append("riza-gerekli")
        return False

    monkeypatch.setattr("src.hibrit.ilac_besin.uret_ve_yaz", uret_ve_yaz)
    monkeypatch.setattr("src.db.profiles.account_id_cozumle", lambda k: "hesap-rizasiz")
    monkeypatch.setattr(consent, "eksik_rizalar", lambda hesap, turler: [consent.YURTDISI])
    profile._ilac_besin_uret("amlodipine", "5550000001")
    assert sonuc == ["riza-gerekli"]  # bağlam kuruldu (hesap None değil) ve rıza kapısı çalıştı
    assert consent._llm_hesabi.get() is None  # bağlam geri alındı: sonraki test başka hesabın rıza durumunu devralmaz
