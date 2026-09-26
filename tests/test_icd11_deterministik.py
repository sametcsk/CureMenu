"""icd_11_cevir canlı akışta yalnız deterministik: LLM'e hastalık adı gitmez (§11.4-24).

`tests/conftest.py` autouse fixture'ı `src.profil_utils.icd_11_cevir`'i her testte
yamalar; gerçek fonksiyon burada modül import anında yakalanır.
"""
import pytest

import src.profil_utils as profil_utils
from src.profil_utils import icd_11_cevir as gercek_icd_11_cevir


@pytest.fixture(autouse=True)
def llm_yasak(monkeypatch):
    """LLM'e herhangi bir çağrı testi düşürür."""
    cagrilar = []

    def _yasak(*args, **kwargs):
        cagrilar.append(args)
        raise AssertionError("icd_11_cevir LLM'i çağırdı")

    monkeypatch.setattr("src.llm.invoke_with_model_fallback", _yasak)
    monkeypatch.setattr(profil_utils, "invoke_with_model_fallback", _yasak, raising=False)
    yield cagrilar
    assert not cagrilar, "icd_11_cevir LLM'i çağırdı"


def test_bos_liste():
    assert gercek_icd_11_cevir([]) == "Bilinen hastalık yok"


@pytest.mark.parametrize("ad,kod", [
    ("Hipertansiyon", "BA00 Essential Hypertension"),
    ("çölyak", "DA94 Celiac disease"),
    ("gut", "FA25 Gout"),
])
def test_haritadaki_ad_kodlanir(ad, kod):
    assert gercek_icd_11_cevir([ad]) == f"[{kod}] ({ad})"


@pytest.mark.parametrize("ad", ["kronik böbrek hastalığı", "haşimato", "tip 2 diyabet"])
def test_haritada_olmayan_ad_kodsuz_ve_ham(ad):
    assert gercek_icd_11_cevir([ad]) == ad


def test_karisik_liste_sirayi_korur_uydurma_kod_yok():
    sonuc = gercek_icd_11_cevir(["çölyak", "kronik böbrek hastalığı", "Gut"])
    assert sonuc == "[DA94 Celiac disease] (çölyak), kronik böbrek hastalığı, [FA25 Gout] (Gut)"


def test_profil_ozeti_bicimi_korunur(monkeypatch):
    from src.models import AileUyesi, Cinsiyet

    monkeypatch.setattr(profil_utils, "icd_11_cevir", gercek_icd_11_cevir)
    uye = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
                    hastaliklar=["çölyak", "kronik böbrek hastalığı"], alerjiler=[])
    ozet = profil_utils.profil_ozeti_olustur(uye)
    assert "Hastalıklar (ICD-11 Standart): [DA94 Celiac disease] (çölyak), kronik böbrek hastalığı, " in ozet
