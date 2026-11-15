"""Görev 73: (1) çok sözcüklü üye adında tek bir üyeye özgü ad sözcüğü kişi kanıtıdır; ortak sözcük (soyad) değildir.
(2) Menü URL yolu tanınmayan ilaç uyarısını K3'ün tek kaynağından (messages.py) üretir."""
import re
from pathlib import Path

import pytest

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.target_resolution import resolve_target_from_message


def _uye(i, ad, yakinlik="eş", yas=30):
    return AileUyesi(id=i, ad=ad, yas=yas, cinsiyet=Cinsiyet.KADIN, yakinlik=yakinlik)


def _profil(*uyeler, ana="Mehmet Demir"):
    return KullaniciProfili(
        ana_kullanici=AileUyesi(id="own", ad=ana, yas=40, cinsiyet=Cinsiyet.ERKEK),
        aile_uyeleri=list(uyeler),
    )


@pytest.fixture
def demirler():
    return _profil(_uye("m1", "Ayşe Demir", "anne", 60), _uye("m2", "Ece Demir", "kız", 8))


@pytest.mark.parametrize("mesaj", ["Ece süt içebilir mi?", "Ece'ye süt verebilir miyim?", "Ece'nin sütü uygun mu"])
def test_tek_uyeye_ozgu_ad_sozcugu_uyeyi_cozer(demirler, mesaj):
    r = resolve_target_from_message(demirler, mesaj, "kendim", None)
    assert not r.needs_clarification and r.member_ids == ("m2",), (mesaj, r)


def test_ortak_soyad_kisi_kaniti_sayilmaz(demirler):
    r = resolve_target_from_message(demirler, "Demir süt içebilir mi?", "kendim", None)
    assert r.member_ids != ("m2",) and r.member_ids != ("m1",)


def test_iki_uyenin_ayni_ilk_adi_sorulur():
    profil = _profil(_uye("m1", "Ece Demir", "kız", 8), _uye("m2", "Ece Yılmaz", "eş"), ana="Mehmet Kaya")
    r = resolve_target_from_message(profil, "Ece süt içebilir mi?", "kendim", None)
    assert r.member_ids not in {("m1",), ("m2",)}


def test_tam_ad_eskisi_gibi_cozer(demirler):
    r = resolve_target_from_message(demirler, "Ece Demir süt içebilir mi?", "kendim", None)
    assert not r.needs_clarification and r.member_ids == ("m2",)


def test_menu_url_yolu_uyari_tek_kaynaktan():
    """tools.py `scan_menu` kendi metnini üretmez: `cozumsuz_profil_mesaji(..., ILAC_TANINMADI_MENU)`."""
    kaynak = Path("src/routers/tools.py").read_text(encoding="utf-8")
    govde = kaynak.split("async def scan_menu", 1)[1].split("\n@router", 1)[0]
    assert "unresolved_profil_hatasi" not in govde
    assert re.search(r"cozumsuz_profil_mesaji\([\s\S]{0,300}?ILAC_TANINMADI_MENU", govde)


def test_tools_py_tum_cozumsuz_profil_uyarilari_tek_kaynaktan():
    """Görev 73-2b: scan_menu_image / fridge_scan / tarif-alternatif-atıştırmalık yolları da `cozumsuz_profil_mesaji` kullanır."""
    kaynak = Path("src/routers/tools.py").read_text(encoding="utf-8")
    assert "unresolved_profil_hatasi" not in kaynak
    assert kaynak.count("unresolved_medication_items") >= 5


def test_src_altinda_unresolved_profil_hatasi_dogrudan_kullanici_metni_degil():
    """Tanım + messages.py içi birleştirici dışında doğrudan kullanım yok (besin_karari yalnız hastalık gerekçesi, cozumsuz_profil_mesaji üzerinden)."""
    kullananlar = sorted(
        str(p).replace("\\", "/") for p in Path("src").rglob("*.py") if "unresolved_profil_hatasi" in p.read_text(encoding="utf-8")
    )
    assert kullananlar == ["src/messages.py"], kullananlar
