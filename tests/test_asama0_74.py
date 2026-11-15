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
