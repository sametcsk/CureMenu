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
    profile._ilac_besin_uret("amlodipine")
    profile._ilac_besin_uret("warfarin")  # kurallı ilaç: taslak üretilmez
    assert cagri == ["amlodipine"]
