"""Görev 74 Aşama 1 adım 4 (KIRMIZI, tasarım kilidi): modelden gelen tipik içerik alerjeni yalnız EKLEYEBİLİR.

Arayüz önerisi: `src.hibrit.tipik_icerik.alerjen_karari(grup, tipik, sorgu) -> "kacin" | "teyit"`.
  tipik = {"temel": [...], "sik": [...], "bazen": [...]} ya da None (cevapsız/şema bozuk)
  sorgu = {grup: "evet"|"hayır"|"olabilir", ...} ya da None.
Dönüş değerlerinde "kısıt yok" YOKTUR: alerjik profilde model içeriğinden "kısıt yok" çıkamaz (kurucu kararı b, 17 Kas 2026).
Fixture: 18-19 kaçırılan vakadan 5'i (ikinci ölçümde model "hayır" dedi, tarifte alerjen var).
"""
import json
from pathlib import Path

import pytest

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "tipik_kacan_vakalar_74.json").read_text(encoding="utf-8"))["vakalar"]
YASAK = {"kisit_yok", "kısıt yok", "Kayıtlı kısıt bulunmadı"}


def _karar(grup, tipik, sorgu):
    from src.hibrit.tipik_icerik import alerjen_karari

    return alerjen_karari(grup, tipik, sorgu)


def test_fixture_bes_vaka() -> None:
    assert len(FIXTURE) == 5


@pytest.mark.parametrize("vaka", FIXTURE, ids=lambda v: f"{v['yemek']}|{v['grup']}")
def test_kacan_vaka_alerjik_profilde_kisit_yok_vermez(vaka) -> None:
    sonuc = _karar(vaka["grup"], vaka["tipik"], vaka["sorgu"])
    assert sonuc in {"kacin", "teyit"} and sonuc not in YASAK


@pytest.mark.parametrize("tipik", [None, {"temel": [], "sik": [], "bazen": []}])
@pytest.mark.parametrize("sorgu", [None, {}])
def test_cevapsiz_bozuk_ya_da_bos_cevap_teyittir_asla_kisit_yok_degil(tipik, sorgu) -> None:
    assert _karar("süt", tipik, sorgu) == "teyit"


def test_temel_sik_rolde_ya_da_sorguda_evet_kacin() -> None:
    assert _karar("süt", {"temel": ["süt"], "sik": [], "bazen": []}, None) == "kacin"
    assert _karar("gluten", {"temel": [], "sik": ["buğday unu"], "bazen": []}, {"gluten": "hayır"}) == "kacin"  # birleşim: biri yeter
    assert _karar("yumurta", None, {"yumurta": "evet"}) == "kacin"


def test_yalniz_bazen_ya_da_olabilir_teyittir() -> None:
    assert _karar("süt", {"temel": ["un"], "sik": [], "bazen": ["süt"]}, {"süt": "hayır"}) == "teyit"
    assert _karar("susam", {"temel": ["un"], "sik": [], "bazen": []}, {"susam": "olabilir"}) == "teyit"


def test_model_hayir_der_ve_listede_yoksa_bile_gevsemez() -> None:
    assert _karar("soya", {"temel": ["un"], "sik": ["su"], "bazen": []}, {"soya": "hayır"}) == "teyit"
