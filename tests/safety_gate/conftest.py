"""Güvenlik kapısı: dört yol oturum başına bir kez toplanır, sıkılaşma raporu terminale basılır."""
from pathlib import Path

import pytest

from . import gate

_RAPOR: list[str] = []
_RAPOR_DOSYASI = gate.KAPI_DIZINI.parents[1] / ".tmp" / "reports" / "safety_gate_rapor.txt"


@pytest.fixture(scope="session")
def kapi_simdi(tmp_path_factory) -> dict:
    """Dört davranış yolu + veri yolu, oturum başına bir kez (geçici DB, canlı DB'ye dokunmaz)."""
    db_yolu: Path = tmp_path_factory.mktemp("safety_gate") / "gate.db"
    with gate.gecici_ortam(db_yolu):
        gate.fiksturu_db_ye_yaz(gate.fiksturu_yukle())
        return gate.topla()


@pytest.fixture(scope="session")
def kapi_farki(kapi_simdi) -> dict:
    fark = gate.karsilastir(gate.tabani_yukle(), kapi_simdi)
    _RAPOR[:] = gate.rapor_satirlari(fark)
    _RAPOR_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    _RAPOR_DOSYASI.write_text("\n".join(_RAPOR) + "\n", encoding="utf-8")
    return fark


def pytest_terminal_summary(terminalreporter):
    if not _RAPOR:
        return
    terminalreporter.section("safety_gate: tabandan fark")
    for satir in _RAPOR[:30]:
        terminalreporter.write_line(satir)
    if len(_RAPOR) > 30:
        terminalreporter.write_line(f"... ve {len(_RAPOR) - 30} satır daha")
    terminalreporter.write_line(f"Tam liste: {_RAPOR_DOSYASI}")
    terminalreporter.write_line("Sıkılaşmayı tabana almak için: "
                                "python -m tests.safety_gate.update_baseline --reason \"<neden>\"")
