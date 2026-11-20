"""Görev 83 (kırmızı-önce): KBH durdurma mesajı, nicel günlük-sınır kapısı, ölçülmemiş Na/K rozeti."""
from __future__ import annotations

import json

import pytest

import src.verified_recipes as vr
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.food_constraints import otomatik_uretim_engeli, resolve_food_constraints_from_snapshot
from src.rules.daily_limits import gunluk_sinirlari_coz, olculmemis_kisitlar, tek_basina_asan_alanlar


def _snap(**alanlar):
    uye = AileUyesi(id="own", ad="Deneme", yas=60, cinsiyet=Cinsiyet.ERKEK, **alanlar)
    return resolve_profile_snapshot_from_profile("acct83b", KullaniciProfili(ana_kullanici=uye), "kendim")


# ---------------- Katman 1: KBH durdurma ----------------
def test_kbh_profilinde_otomatik_uretim_durur_ve_neden_yol_soyler():
    mesaj = otomatik_uretim_engeli(resolve_food_constraints_from_snapshot(_snap(hastaliklar=["kronik böbrek hastalığı"])))
    assert mesaj
    assert "evre" in mesaj.lower() and ("diyetisyen" in mesaj or "hekim" in mesaj)


@pytest.mark.parametrize("profil", [{}, {"hastaliklar": ["hipertansiyon"]}, {"hastaliklar": ["diyabet"]}])
def test_kbh_olmayan_profil_durmaz(profil):
    assert otomatik_uretim_engeli(resolve_food_constraints_from_snapshot(_snap(**profil))) == ""


# ---------------- Katman 3: nicel kapı (saf işlev) ----------------
def test_tek_basina_sodyum_siniri_asan_elenir():
    sinir = gunluk_sinirlari_coz(["hipertansiyon"], None)  # 1500 mg
    assert tek_basina_asan_alanlar({"sodyum_mg": 2414.6}, sinir) == ["sodyum_mg"]
    assert tek_basina_asan_alanlar({"sodyum_mg": 300.0}, sinir) == []
    assert tek_basina_asan_alanlar({"sodyum_mg": None, "sodyum_alt_sinir_mg": 1600.0}, sinir) == ["sodyum_mg"]


def test_hastaliksiz_profilde_varsayilan_sinir_eleme_yapmaz():
    assert tek_basina_asan_alanlar({"sodyum_mg": 2414.6}, gunluk_sinirlari_coz([], None)) == []


def test_olculmemis_kisitlar():
    ht = gunluk_sinirlari_coz(["hipertansiyon"], None)
    assert olculmemis_kisitlar({"sodyum_mg": None, "potasyum_mg": None}, ht) == ["sodyum"]
    assert olculmemis_kisitlar({"sodyum_mg": 100.0, "potasyum_mg": None}, ht) == []
    assert olculmemis_kisitlar({"sodyum_mg": None}, gunluk_sinirlari_coz([], None)) == []


# ---------------- Katman 3+4: tarif süzgeci ve rozet ----------------
def _tarif(rid, ad, sodyum, kategori="ara öğün"):
    return {
        "recipe_id": rid, "ad": ad, "kategori": kategori, "malzemeler_json": json.dumps(["su"]), "porsiyon": "1",
        "hazirlanis": "Karıştırın.", "kalori": 100, "protein_g": 1, "karbonhidrat_g": 1, "yag_g": 1,
        "sodyum_mg": sodyum, "potasyum_mg": None, "fosfor_mg": None, "mineral_kaynagi": None,
        "icerik_kaynagi": "", "besin_kaynagi": "usda_full", "besin_detay_json": None,
    }


@pytest.fixture
def _tarifler(monkeypatch):
    satirlar = [_tarif("r1", "Tuzlu Cips", 2414.6), _tarif("r2", "Sade Salata", 300.0), _tarif("r3", "Olculmemis Tost", None)]
    monkeypatch.setattr(vr, "dogrulanmis_tarifleri_getir", lambda *a, **k: [dict(s) for s in satirlar])
    return satirlar


def test_hipertansiyonda_sinir_asan_tarif_elenir_olculmemis_isaretlenir(_tarifler):
    sonuc = {r["ad"]: r for r in vr.suz_tarifleri(_snap(hastaliklar=["hipertansiyon"]), limit=None)}
    assert "Tuzlu Cips" not in sonuc
    assert sonuc["Sade Salata"]["olculmemis_kisit"] == []
    assert sonuc["Olculmemis Tost"]["olculmemis_kisit"] == ["sodyum"]


def test_hastaliksiz_profilde_tarif_elenmez(_tarifler):
    assert {r["ad"] for r in vr.suz_tarifleri(_snap(), limit=None)} == {"Tuzlu Cips", "Sade Salata", "Olculmemis Tost"}


def test_olculmemis_tarif_guvenlik_rozeti_almaz(monkeypatch):
    def havuz(snapshot, conn=None):
        return [{**_tarif(f"r{i}", f"Ad{i}", s), "malzemeler": ["su"], "olculmemis_kisit": o, "uyarilar": []}
                for i, (s, o) in enumerate([(300.0, []), (None, ["sodyum"])])]
    monkeypatch.setattr(vr, "plan_tarif_havuzu", havuz)
    metin, _ = vr.guvenli_atistirmalik_sec_ve_yaz(None, "")
    bolumler = metin.split("### ")[1:]
    olcumlu = next(b for b in bolumler if b.startswith("Ad0"))
    olculmemis = next(b for b in bolumler if b.startswith("Ad1"))
    assert "güvenlik kapısından geçti" in olcumlu
    assert "güvenlik kapısından geçti" not in olculmemis and "ölçülmedi" in olculmemis
