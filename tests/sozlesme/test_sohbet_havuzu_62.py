"""Görev 62 K1 sözleşmesi: sohbet aday havuzu (`src.sohbet_oneri.aday_havuzu`).

Havuz, motorun KENDİ kartıyla (`uretim_karari` → `besin_karari`) süzülür; elle liste yok. Havuza yalnız "kısıt yok" ve
Dikkat girer. Bu sözleşme `test_oneri_guvenlik.py` maddelerini (a alerji/Kaçın · b ilaç avoid · c taslak/bilinmeyen ilaç ·
j KBH · k duyarlılık) havuza uygular; `Saglayici` arayüzü (plan kalemi + kcal) sohbet havuzuna uymadığı için ayrı dosya
(kurucu kararı, 13 Kas 2026).
"""
from __future__ import annotations

import pytest

from src.quality import besin_karari as bk
from src.quality.besin_karari import DIKKAT, KISIT_YOK, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.quality.ingredient_catalog import normalize_catalog_text


def _havuz(hastaliklar=(), alerjiler=(), ilaclar=()):
    from src.sohbet_oneri import aday_havuzu

    fc = resolve_food_constraints({"hastaliklar": list(hastaliklar), "alerjiler": list(alerjiler),
                                   "ilaclar": list(ilaclar), "intoleranslar": []})
    return fc, aday_havuzu(fc, list(ilaclar), list(hastaliklar))


def _adlar(havuz) -> set[str]:
    return {normalize_catalog_text(a.ad) for a in havuz}


@pytest.mark.parametrize("profil", [
    {"alerjiler": ["fındık"]}, {"alerjiler": ["süt"]}, {"alerjiler": ["fıstık"]}, {"ilaclar": ["warfarin"]},
    {"hastaliklar": ["gut"]}, {"hastaliklar": ["hipertansiyon", "tip 2 diyabet"], "alerjiler": ["fıstık"], "ilaclar": ["warfarin"]},
])
def test_havuz_yalniz_kisit_yok_ve_dikkat_icerir_karar_motordan(profil):
    fc, havuz = _havuz(**profil)
    assert havuz, "bu profillerde havuz boş olmamalı (teşhis ölçümü: 45–106 aday)"
    for aday in havuz:
        kart = besin_karari(fc, profil.get("ilaclar", []), profil.get("hastaliklar", []), aday.ad)
        assert aday.karar == kart.karar and kart.karar in {KISIT_YOK, DIKKAT}, aday
    assert len({a.kimlik for a in havuz}) == len(havuz)


@pytest.mark.parametrize("profil,yasakli", [
    ({"alerjiler": ["fındık"]}, {"fındık"}),
    ({"alerjiler": ["süt"]}, {"süt", "yoğurt", "peynir"}),
    ({"alerjiler": ["fıstık"]}, {"yer fıstığı", "yer fıstığı ezmesi"}),
    ({"hastaliklar": ["gut"]}, {"sakatat", "ciğer"}),
])
def test_a_alerji_ve_block_hastalik_ogeleri_havuzda_yok(profil, yasakli):
    _, havuz = _havuz(**profil)
    assert not ({normalize_catalog_text(y) for y in yasakli} & _adlar(havuz))


@pytest.mark.parametrize("profil", [
    {"ilaclar": ["xyzbilinmeyenilac"]},            # c: tanınmayan ilaç → her besin "Emin değilim"
    {"alerjiler": ["qwertybilinmeyenalerji"]},     # çözümsüz profil öğesi (alerji kökenli) → "Emin değilim"
    {"hastaliklar": ["kronik böbrek hastalığı"]},  # j2: böbrek profilinde KISIT_YOK verilmez
])
def test_c_j_dogrulanamayan_profilde_havuz_bos(profil):
    _, havuz = _havuz(**profil)
    assert havuz == []


def test_dikkat_adayi_motor_gerekcesini_tasir():
    _, havuz = _havuz(ilaclar=["warfarin"])
    dikkat = [a for a in havuz if a.karar == DIKKAT]
    assert dikkat and all(a.gerekce for a in dikkat)
    assert normalize_catalog_text("Çoban salata") in _adlar(dikkat)  # warfarin K vitamini kuralı (motor)


def test_k_duyarlilik_motor_kisit_yok_derse_yasakli_havuza_girer(monkeypatch):
    """Sözleşme gerçek kapıyı ölçüyor: kart her şeye "kısıt yok" derse alerjenli yemek havuza girer (mutasyon)."""
    gercek = bk.besin_karari

    def gevsek(fc, ilaclar, hastaliklar, ad, **k):
        kart = gercek(fc, ilaclar, hastaliklar, ad, **k)
        return bk.KararKarti(kart.yemek, KISIT_YOK, (), ("rules:no_match",))

    monkeypatch.setattr(bk, "besin_karari", gevsek)
    _, havuz = _havuz(alerjiler=["süt"])
    assert normalize_catalog_text("Poğaça (peynirli)") in _adlar(havuz)


def test_sohbet_oneri_dosyasi_kayitli():
    from tests.sozlesme.test_oneri_guvenlik import KAYITLI_DOSYALAR

    assert "src/sohbet_oneri.py" in KAYITLI_DOSYALAR
