"""KVKK (Görev 21b ADIM 1): Gemini'ye giden bağlamda kimlik verisi yok.

Klinik karar maskelemeden etkilenmez: kısıtlar maskesiz profilden deterministik motorda çıkar.
"""
import re
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

import src.llm as llm_modulu
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.privacy.llm_context import (
    LLM_ALAN_SINIFI,
    llm_icin_maskele,
    llm_payload_maskele,
    yas_araligi,
)
from src.profile_context import resolve_profile_snapshot_from_profile
from src.profil_utils import aile_profil_ozeti_olustur, profil_ozeti_olustur

# Sentetik, gerçek olmayan değerler. Yasaklı değer LLM metninde GEÇMEMELİ.
ANA_AD = "Zorbelia Kanaryaoglu"
UYE_AD = "Mirvanek"
YASAKLI = (
    "Zorbelia", "Kanaryaoglu", UYE_AD, "GENETIKSENTINEL", "kanarya@example.test",
    "05559990097", "5559990097", "187.3", "211 cm",
)


def _profil() -> KullaniciProfili:
    ana = AileUyesi(
        id="ana-1", ad=ANA_AD, yas=64, cinsiyet=Cinsiyet.KADIN, boy=211, kilo=187.3,
        hastaliklar=["diyabet"], alerjiler=["fıstık"],
        tibbi_gecmis="Operasyon yok, iletişim kanarya@example.test 05559990097",
        notlar="Adım Zorbelia Kanaryaoglu, sabah yürüyüşü severim",
    )
    uye = AileUyesi(id="uye-1", ad=UYE_AD, yas=9, cinsiyet=Cinsiyet.ERKEK, yakinlik="ogul", alerjiler=["süt"])
    return KullaniciProfili(ana_kullanici=ana, aile_uyeleri=[uye])


def _yok(metin: str) -> None:
    for yasakli in YASAKLI:
        assert yasakli.casefold() not in metin.casefold(), f"{yasakli!r} LLM bağlamında"


def test_profil_ozeti_kimlik_tasimaz():
    profil = _profil()
    _yok(profil_ozeti_olustur(profil.ana_kullanici))
    _yok(profil_ozeti_olustur(profil.aile_uyeleri[0]))
    _yok(aile_profil_ozeti_olustur(profil))


@pytest.mark.parametrize("hedef", ["kendim", "aile", "uye-1", "multi:kendim+uye-1"])
def test_snapshot_ozeti_kimlik_tasimaz(hedef):
    snap = resolve_profile_snapshot_from_profile("hesap-1", _profil(), hedef)
    _yok(snap.profile_summary)
    _yok(llm_payload_maskele(str(snap.quality_profile())))  # JSON olarak çıkış kapısından geçer


def test_klinik_kisitlar_maskeden_etkilenmez():
    snap = resolve_profile_snapshot_from_profile("hesap-1", _profil(), "kendim")
    assert "diyabet" in snap.diseases and "fıstık" in snap.allergies


def test_ozet_rol_ve_yas_araligi_icerir():
    ozet = aile_profil_ozeti_olustur(_profil())
    assert "kullanıcı" in ozet and "ogul" in ozet
    assert "60-69" in ozet and "5-9" in ozet


def test_yas_araligi():
    assert yas_araligi(64) == "60-69"
    assert yas_araligi(18) == "18-19"
    assert yas_araligi(9) == "5-9"


def test_model_alanlari_bilincli_siniflandirilmis():
    """AileUyesi'ye yeni alan eklenirse bu test kırılır: LLM'e girer mi diye karar verilmeli."""
    assert "genetik_hastaliklar" not in AileUyesi.model_fields  # Görev 21b: alan kaldırıldı
    assert set(AileUyesi.model_fields) == set(LLM_ALAN_SINIFI)
    for kimlik_alani in ("ad", "id", "boy", "kilo"):
        assert LLM_ALAN_SINIFI[kimlik_alani] is False


def test_maskeleme_kaliplari():
    metin = llm_icin_maskele(
        "Hasta Adı Soyadı: Ayşe Yılmaz TC 12345678901 ayse@example.test 0555 999 00 97 adım Ali Veli", ("Mirvanek",)
    )
    for sizan in ("Ayşe", "Yılmaz", "12345678901", "ayse@example.test", "999 00 97", "Ali Veli"):
        assert sizan not in metin
    assert llm_icin_maskele("Mirvanek için tarif", ("Mirvanek",)) == "[AD] için tarif"
    assert llm_icin_maskele("Kahvaltıda yumurta öner") == "Kahvaltıda yumurta öner"


class _SahteIstemci:
    gorulen: list = []

    def invoke(self, payload):
        _SahteIstemci.gorulen.append(payload)
        return AIMessage(content="tamam")


@pytest.fixture
def yakalayici(monkeypatch):
    _SahteIstemci.gorulen = []
    monkeypatch.setattr(llm_modulu, "build_llm", lambda *a, **k: _SahteIstemci())
    return _SahteIstemci.gorulen


def _metin(payload) -> str:
    if isinstance(payload, str):
        return payload
    return " ".join(str(m.content) for m in payload)  # parça listesi de str() ile düzleşir


def test_cikis_kapisi_mesaj_listesini_maskeler(yakalayici):
    from src.routers.tools import _build_health_report_messages

    rapor = "Hasta Adı Soyadı: Ayşe Yılmaz\nTC: 12345678901\nGlukoz 95 mg/dL"
    llm_modulu.invoke_with_model_fallback(_build_health_report_messages(rapor))
    llm_modulu.invoke_with_model_fallback(
        [SystemMessage(content="s"), HumanMessage(content="ayse@example.test adresime yaz, adım Ali Veli")]
    )
    llm_modulu.invoke_with_model_fallback(
        [HumanMessage(content=[{"type": "text", "text": "tel 05559990097"}, {"type": "image_url", "image_url": "x"}])]
    )
    llm_modulu.invoke_with_model_fallback("Sayın Ayşe Yılmaz, 05559990097")
    tum = " ".join(_metin(p) for p in yakalayici)
    for sizan in ("Ayşe", "Yılmaz", "12345678901", "ayse@example.test", "05559990097", "Ali Veli"):
        assert sizan not in tum
    assert "Glukoz 95 mg/dL" in tum  # klinik içerik korunur


def test_orijinal_payload_degismez():
    mesaj = HumanMessage(content="ayse@example.test")
    kopya = llm_payload_maskele([mesaj])
    assert mesaj.content == "ayse@example.test" and "example" not in kopya[0].content


def test_llm_istemcisi_yalniz_llm_modulunde():
    """Yeni bir çağrı yolu cikis kapisini (maskeleme) atlayamaz."""
    kok = Path(__file__).resolve().parents[1] / "src"
    desen = re.compile(r"\b(?:vision_llm|fast_llm|eval_llm|build_llm)\b|\bllm\.(?:invoke|stream|astream|ainvoke)\(")
    ihlal = [
        str(p.relative_to(kok))
        for p in kok.rglob("*.py")
        if p.name != "llm.py" and desen.search(p.read_text(encoding="utf-8"))
    ]
    assert ihlal == []
