"""Görev 62 K5 — menü "Profil İçin Zorunlu Güvenlik Uyarıları" kutusu.

Kök neden (teşhis `.tmp/teshis62/menu_kutu.py`): kutu üç tipsiz kanaldan kuruluyordu — tipli bulgular (`render_finding`),
`reasons` dizgileri (aynı eşleşmenin kart metni "yemek: gerekçe") ve rehber metni; tekilleştirme yalnız birebir metin
(`tools.py` `_prepend_menu_safety_alerts`). Aynı bulgu kimliği iki kez, aynı yemek üç dizgiyle yazılıyor; iç etiket
("Kesin İhlal") bulgu açıklamasından kullanıcıya gidiyor; ön yüz satırları tek paragrafa birleştiriyordu.
Mekanizma: satır anahtarı tipli — kart (yemek) başına bir satır (kart tek karar kaynağı, Görev 53), kartın kapsamadığı
bulgu kimliği başına bir satır; rehber paragrafları ayrı satır; ön yüz satırları liste olarak korur.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.routers import tools

MENU = ("MENÜ\nMercimek çorbası\nIzgara tavuk + salata\nFıstıklı baklava\nIspanaklı börek\nSucuklu yumurta\n"
        "Greyfurt suyu\n")


@pytest.fixture(scope="module")
def kutu():
    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, hastaliklar=["hipertansiyon", "tip 2 diyabet"],
                    alerjiler=["fıstık"], ilaclar=["warfarin"])
    snap = resolve_profile_snapshot_from_profile("acct62k5", KullaniciProfili(ana_kullanici=uye), "kendim")
    # Görev 74: modül kapsamlı fixture, işlev kapsamlı DB yalıtımından ÖNCE çalışır; hibrit önbellek/sayaç gerçek DB'ye dokunmasın.
    mp = pytest.MonkeyPatch()
    mp.setattr("src.hibrit.depo.onbellek_oku", lambda *a, **k: None)
    mp.setattr("src.hibrit.depo._artir", lambda *a, **k: None)
    try:
        safety = tools._check_tool_output_safety(snap, MENU)
    finally:
        mp.undo()
    metin = tools._prepend_menu_safety_alerts("(analiz)", safety)
    return safety, metin, [s[2:] for s in metin.split("(analiz)")[0].splitlines() if s.startswith("- ")]


def test_ic_etiket_kullaniciya_gitmez(kutu):
    assert "Kesin İhlal" not in kutu[1]


def test_yemek_basina_tek_satir_ve_bilgi_kaybi_yok(kutu):
    _, _, satirlar = kutu
    baklava = [s for s in satirlar if "baklava" in s.casefold()]
    assert len(baklava) == 1, satirlar
    # Kartın bütün gerekçeleri (tür belirsizliği + diyabet + alerji eşleşmesi) aynı satırda kalır.
    assert "Kaçın" in baklava[0] and "Fıstık türü belirtilmemiş" in baklava[0] and "Diyabette" in baklava[0]
    assert len(satirlar) == len(set(satirlar))


def test_kartin_kapsamadigi_bulgu_kalir_kapsadigi_tekrar_edilmez(kutu):
    safety, _, satirlar = kutu
    kart_adlari = [k["yemek"].casefold() for k in safety["kartlar"]]
    assert kart_adlari  # kartlar safety çıktısında (kutu kart başına satır yazar)
    for satir in satirlar:
        if "içeriği ile kayıtlı" in satir:  # bulgu satırı: eşleşen malzeme hiçbir kartın adında geçmemeli
            malzeme = satir.split(" içeriği ile kayıtlı")[0].casefold()
            assert not any(malzeme in ad for ad in kart_adlari), satir


def test_rehber_paragraflari_ayri_satir(kutu):
    _, metin, satirlar = kutu
    assert sum("Warfarin kullanıyorsanız" in s for s in satirlar) <= 2  # bulgu/kart + rehber; üç-dört tekrar yok
    assert "\n\n- " not in metin.split("(analiz)")[0].rstrip()  # kutu içi boş satırla bölünmez (tek liste)


def _bulgu(seviye, aciklama="Alerji riski (Kesin İhlal): süt"):
    return {"restriction_type": "allergy", "restriction_identifier": "süt", "matched_ingredient": "süt",
            "evidence_level": seviye, "evidence_source": "deterministic_rule", "explanation": aciklama}


def test_onek_eslesmesi_bulguyu_baska_karta_yutturmaz():
    """İnceleme O1: "süt" bulgusu "sütlaç" kartının adında ÖNEK olarak geçiyor diye düşmemeli."""
    safety = {"reasons": ["Alerji riski (Kesin İhlal): süt"], "warning": "",
              "kartlar": [{"yemek": "sütlaç", "karar": "Dikkat", "gerekce": ["Şekerli tatlı."]}],
              "evidence_findings": [_bulgu("CONFIRMED")]}
    kutu = tools._prepend_menu_safety_alerts("(analiz)", safety)
    assert "süt içeriği ile kayıtlı süt kısıtı" in kutu and "Kesin İhlal" not in kutu


def test_ayni_kimlikte_agir_seviye_kazanir():
    """İnceleme O2: aynı kimlik önce UNKNOWN sonra CONFIRMED gelirse kutu CONFIRMED (eşleşme bulundu) yazar."""
    safety = {"reasons": ["x"], "warning": "", "kartlar": [],
              "evidence_findings": [_bulgu("UNKNOWN", ""), _bulgu("CONFIRMED")]}
    assert "arasında eşleşme bulundu" in tools._prepend_menu_safety_alerts("(analiz)", safety)


def test_on_yuz_uyari_satirlarini_birlestirmez():
    js = Path("frontend/modules/menu-scanner.js").read_text(encoding="utf-8")
    assert "warningParts.join(' ')" not in js
    assert "warnings.map(" in js
