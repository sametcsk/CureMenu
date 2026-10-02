"""Kota (429) mesajı: tarih "31 Ekim 2026" biçiminde, mevcut plan ekrandan silinmez."""
from pathlib import Path

from src.messages import kota_asildi_metni, tr_tarih


def test_tarih_turkce_gun_ay_yil():
    assert tr_tarih("2026-10-31") == "31 Ekim 2026"
    assert tr_tarih("2027-01-05") == "5 Ocak 2027"
    assert tr_tarih("bozuk") == "bozuk"


def test_kota_metni_turkce_tarih_tasir():
    metin = kota_asildi_metni("plan", "2026-10-31T00:00:00")
    assert "31 Ekim 2026" in metin and "2026-10-31" not in metin


def test_429_planı_silmez_mesaj_planin_ustunde():
    js = (Path(__file__).resolve().parents[1] / "frontend" / "modules" / "weekly-plan-manager.js").read_text(encoding="utf-8")
    assert "res?.status === 429" in js and "showQuotaNotice" in js
    govde = js[js.index("async showQuotaNotice"):js.index("showError(message) {")]
    assert "renderPlan(plan)" in govde and "insertAdjacentHTML('afterbegin'" in govde
