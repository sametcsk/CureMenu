"""Görev 79 Adım B: verified_recipes dışa/içe aktarma betik çifti. Yalnız o tablo; icerik_kaynagi korunur; tekrar çalıştırılabilir."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from src.db.sema_tablolar import _VERIFIED_RECIPES_DDL

KOK = Path(__file__).resolve().parents[1]


def _db(yol: Path, satirlar: list[tuple]) -> Path:
    con = sqlite3.connect(yol)
    con.execute(_VERIFIED_RECIPES_DDL)
    con.execute("CREATE TABLE profiles (telefon TEXT, profil_data TEXT)")
    con.execute("INSERT INTO profiles VALUES ('5550000000', 'GIZLI-PROFIL')")
    for rid, ad, kaynak in satirlar:
        con.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, icerik_kaynagi, created_at) VALUES (?,?,?,?,?)",
            (rid, ad, "ana_yemek", kaynak, "2026-01-01"),
        )
    con.commit()
    con.close()
    return yol


def _calistir(betik: str, *argumanlar: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(KOK / "scripts" / betik), *argumanlar],
        capture_output=True, text=True, cwd=KOK, encoding="utf-8",
    )


def test_disa_aktarim_yalniz_tarif_tablosunu_yazar_ve_kaynagi_korur(tmp_path):
    kaynak = _db(tmp_path / "a.db", [("r1", "Mercimek", "tiktok:@x"), ("r2", "Salata", "")])
    cikti = tmp_path / "t.json"
    sonuc = _calistir("tarif_disa_aktar.py", "--db-path", str(kaynak), "--cikti", str(cikti))
    assert sonuc.returncode == 0, sonuc.stderr
    metin = cikti.read_text(encoding="utf-8")
    assert "GIZLI-PROFIL" not in metin and "5550000000" not in metin
    veri = json.loads(metin)
    assert {s["recipe_id"]: s["icerik_kaynagi"] for s in veri["satirlar"]} == {"r1": "tiktok:@x", "r2": ""}


def test_ice_aktarim_kuru_calisma_yazmaz_apply_yazar_ve_tekrari_cift_kayit_uretmez(tmp_path):
    kaynak = _db(tmp_path / "a.db", [("r1", "Mercimek", "tiktok:@x")])
    cikti = tmp_path / "t.json"
    _calistir("tarif_disa_aktar.py", "--db-path", str(kaynak), "--cikti", str(cikti))
    hedef = _db(tmp_path / "b.db", [])

    kuru = _calistir("tarif_ice_aktar.py", "--db-path", str(hedef), "--girdi", str(cikti))
    assert kuru.returncode == 0, kuru.stderr
    assert sqlite3.connect(hedef).execute("SELECT COUNT(*) FROM verified_recipes").fetchone()[0] == 0

    for _ in range(2):
        son = _calistir("tarif_ice_aktar.py", "--db-path", str(hedef), "--girdi", str(cikti), "--apply")
        assert son.returncode == 0, son.stderr
    satirlar = sqlite3.connect(hedef).execute("SELECT recipe_id, icerik_kaynagi FROM verified_recipes").fetchall()
    assert satirlar == [("r1", "tiktok:@x")]


def test_ice_aktarim_bilinmeyen_sutunu_reddeder(tmp_path):
    hedef = _db(tmp_path / "b.db", [])
    girdi = tmp_path / "t.json"
    girdi.write_text(json.dumps({"tablo": "verified_recipes", "kolonlar": ["recipe_id", "telefon"],
                                 "satirlar": [{"recipe_id": "r9", "telefon": "5551112233"}]}), encoding="utf-8")
    sonuc = _calistir("tarif_ice_aktar.py", "--db-path", str(hedef), "--girdi", str(girdi), "--apply")
    assert sonuc.returncode != 0
    assert sqlite3.connect(hedef).execute("SELECT COUNT(*) FROM verified_recipes").fetchone()[0] == 0


def test_ice_aktarim_baska_tablo_adini_reddeder(tmp_path):
    hedef = _db(tmp_path / "b.db", [])
    girdi = tmp_path / "t.json"
    girdi.write_text(json.dumps({"tablo": "profiles", "kolonlar": ["telefon"], "satirlar": [{"telefon": "1"}]}), encoding="utf-8")
    assert _calistir("tarif_ice_aktar.py", "--db-path", str(hedef), "--girdi", str(girdi), "--apply").returncode != 0


def test_tarif_aktarim_ciktisi_gitignorda():
    govde = (KOK / ".gitignore").read_text(encoding="utf-8")
    assert "tarif_aktarim" in govde
