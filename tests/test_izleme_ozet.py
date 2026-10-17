"""scripts/izleme_ozet.py (Görev 28-2/8): sayılar, eşik uyarıları, 5xx log sayımı; çıktıda içerik/PHI yok."""
from datetime import date

import pytest

from scripts import izleme_ozet as iz
from src import saat
from src.database import llm_usage_kaydet

pytestmark = pytest.mark.usefixtures("sabit_saat")


def _satir(ok=1, maliyet=0.01, feature="curebot", ms=500, ts=None):
    llm_usage_kaydet({"ts": (ts or saat.simdi()).isoformat(), "model": "m", "feature": feature, "success": ok,
                      "latency_ms": ms, "estimated_cost": maliyet, "currency": "USD"})


def test_llm_ozeti_sayilar(test_db_path):
    for _ in range(8):
        _satir()
    _satir(ok=0, maliyet=0.0)
    _satir(ok=0, maliyet=None, feature="menu")
    o = iz.llm_ozeti(saat.bugun())
    assert (o["cagri"], o["hata"], o["fiyatsiz_cagri"]) == (10, 2, 1)
    assert o["hata_orani"] == pytest.approx(0.2)
    assert o["maliyet_usd"] == pytest.approx(0.08)
    assert o["ozellik"] == {"curebot": 9, "menu": 1}


def test_gunun_disindaki_kayitlar_sayilmaz(test_db_path):
    _satir()
    assert iz.llm_ozeti(date(2026, 10, 13))["cagri"] == 0


def test_log_5xx_sayimi_icerik_saklamaz():
    satirlar = [
        'INFO:     127.0.0.1:1 - "POST /api/chat HTTP/1.1" 500 Internal Server Error',
        'INFO:     127.0.0.1:1 - "GET /live HTTP/1.1" 200 OK',
        'INFO:     127.0.0.1:1 - "GET /ready HTTP/1.1" 503 Service Unavailable',
        "2026-10-17 [ERROR] api: event=unhandled_request status=failed error_type=ValueError",
        'INFO:     127.0.0.1:1 - "POST /api/x HTTP/1.1" 404 Not Found',
    ]
    assert iz.log_5xx_say(satirlar) == 3


def test_uyarilar_esikleri():
    o = {"cagri": 20, "hata": 8, "hata_orani": 0.4, "maliyet_usd": 1.7, "fiyatsiz_cagri": 1, "5xx": 11}
    u = iz.uyarilar(o, esik_hata_orani=0.2, esik_5xx=10, tavan_usd=2.0)
    assert len(u) == 4
    temiz = {"cagri": 20, "hata": 1, "hata_orani": 0.05, "maliyet_usd": 0.1, "fiyatsiz_cagri": 0, "5xx": 0}
    assert iz.uyarilar(temiz, esik_hata_orani=0.2, esik_5xx=10, tavan_usd=2.0) == []
    az = {**temiz, "cagri": 3, "hata": 3, "hata_orani": 1.0}
    assert iz.uyarilar(az, esik_hata_orani=0.2, esik_5xx=10, tavan_usd=2.0) == []  # az çağrıda oran gürültüdür


def test_cikis_kodu_ve_metin(test_db_path, capsys, tmp_path):
    _satir()
    assert iz.main([]) == 0
    cikti = capsys.readouterr().out
    assert "LLM: 1 çağrı, 0 hata" in cikti and "5xx: log verilmedi" in cikti
    log = tmp_path / "r.log"
    log.write_text('"POST /api/chat HTTP/1.1" 500 x\n' * 3, encoding="utf-8")
    assert iz.main(["--log", str(log), "--esik-5xx", "2"]) == 2
    assert "UYARI: 5xx sayısı 3" in capsys.readouterr().out
