"""Maliyet raporu: fiyatı olmayan model için uyarı satırı çıkar."""
from pathlib import Path
import json

import pytest

from src.database import _ensure_db, get_connection


def test_fiyatsiz_model_uyarisi(tmp_path, monkeypatch, capsys):
    import scripts.cost_report as cr

    monkeypatch.setattr(cr, "_ensure_db", lambda: None)
    monkeypatch.setattr(cr, "per_feature_averages", lambda: {})

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *_a, **_k):
            class _R:
                @staticmethod
                def fetchall():
                    return [("gemini-3.5-flash",), ("model-fiyatsiz-x",)]

            return _R()

    monkeypatch.setattr(cr, "get_connection", lambda *_a, **_k: _Conn())
    assert cr.fiyatsiz_modeller() == ["model-fiyatsiz-x"]
    monkeypatch.setattr("sys.argv", ["cost_report"])
    cr.main()
    assert "UYARI: 'model-fiyatsiz-x'" in capsys.readouterr().out


def test_pricing_json_gemini_25_flash_kaynakli():
    veri = json.loads(Path("config/pricing.json").read_text(encoding="utf-8"))
    m = veri["models"]["gemini-2.5-flash"]
    assert m["input_price"] == 0.30 and m["output_price"] == 2.50
    assert m["source"].startswith("https://ai.google.dev/") and m["effective_date"]
    assert "gemini-flash-latest" not in veri["models"]
