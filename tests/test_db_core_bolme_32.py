"""Görev 32: `src/db/core.py` bölmesinin yapısal korumaları (davranış testleri mevcut paketin işi)."""
import ast
from pathlib import Path

import pytest

DB = Path(__file__).resolve().parent.parent / "src" / "db"
YENI = ("baglanti", "sema_tablolar", "sema_kimlik", "sema_ek")


def _importlar(modul: str) -> set[str]:
    agac = ast.parse((DB / f"{modul}.py").read_text(encoding="utf-8"))
    bulunan: set[str] = set()
    for n in ast.walk(agac):
        if isinstance(n, ast.ImportFrom):
            temel = n.module or ""
            bulunan.add(temel)
            bulunan.update(f"{temel}.{a.name}" for a in n.names)
        elif isinstance(n, ast.Import):
            bulunan.update(a.name for a in n.names)
    return bulunan


@pytest.mark.parametrize("modul", YENI)
def test_yeni_modul_core_u_import_etmez(modul):
    # core -> yeni modüller yönü tek yönlüdür; tersi döngüsel import demektir.
    assert not {i for i in _importlar(modul) if i in ("src.db.core", "src.db") or i.startswith("src.db.core.")}


@pytest.mark.parametrize("modul", YENI)
def test_yeni_modul_400_satirdan_kisa(modul):
    satir = len((DB / f"{modul}.py").read_text(encoding="utf-8").splitlines())
    assert satir < 400, f"{modul}.py {satir} satır"


def test_core_400_satirdan_kisa():
    assert len((DB / "core.py").read_text(encoding="utf-8").splitlines()) < 400


def test_core_eski_yollari_yeniden_ihrac_eder():
    from src.db import core

    for ad in (
        "_connect", "get_db", "get_connection", "immediate_transaction", "kimlik_cozumle",
        "_ensure_db", "reset_db_state", "_FAZ0007_SEMA", "_tablo_kolonlari", "_tablo_yeniden_insa",
        "_faz0006_kimlik_genisletme", "_faz0007_kimlik_daraltma", "_faz0011_ogun_durumu_ve_hedef_onayi",
        "_faz0019_porsiyon_tarih", "_BUTCE_DDL",
    ):
        assert hasattr(core, ad), ad
