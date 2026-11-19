"""Görev 82: testler gerçek `healmenu.db`'yi kopyalamaz, `.tmp/backups`'a yazmaz; yedek aracı test ortamında fail-closed.

Kök neden (Görev 80 envanteri): `test_tarif_rol_hazirlik` gerçek DB'yi (tüm kullanıcı verisiyle) `shutil.copy2` ile kopyalıyor ve
`calistir(apply=True)` dizinsiz `create_db_backup` çağırarak kopyayı repodaki `.tmp/backups`'a bırakıyordu (her koşuda 2 dosya).
Kanarya yalnız `healmenu.db`, `chroma_db` ve `pre0012` yedeğini izlediği için bunu görmedi: gerçek DB DEĞİŞMİYOR (yalnız okunuyor),
sızıntı yeni dosya olarak izlenmeyen bir dizine düşüyor."""
from __future__ import annotations

import ast
import shutil
import sqlite3
import uuid
from pathlib import Path

import pytest

import tests.conftest as zarf
from scripts.backfill_recipe_macros import create_db_backup

TESTLER = Path(__file__).resolve().parent
KOPYA_FONKSIYONLARI = {"copy", "copy2", "copyfile", "copyfileobj", "copytree", "move"}


def _kucuk_db(yol: Path) -> Path:
    with sqlite3.connect(yol) as c:
        c.execute("CREATE TABLE t (a INTEGER)")
        c.execute("INSERT INTO t VALUES (1)")
    return yol


def test_create_db_backup_test_ortaminda_varsayilan_dizinle_hata_verir(tmp_path):
    db = _kucuk_db(tmp_path / "x.db")
    with pytest.raises(RuntimeError, match="yedek dizini"):
        create_db_backup(str(db))
    with pytest.raises(RuntimeError, match="yedek dizini"):
        create_db_backup(str(db), backup_dir=str(zarf.REPO_ROOT / ".tmp" / "backups"))


def test_create_db_backup_acik_gecici_dizinle_calisir(tmp_path):
    db = _kucuk_db(tmp_path / "x.db")
    yol = create_db_backup(str(db), backup_dir=str(tmp_path / "yedek"))
    assert Path(yol).parent == tmp_path / "yedek"
    with sqlite3.connect(yol) as c:
        assert c.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1


def test_calistir_yedek_dizini_ister_ve_varsayilanla_hata_verir(tmp_path):
    from scripts.tarif_rol_ve_porsiyon_hazirla import calistir

    db = tmp_path / "bos.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE verified_recipes (recipe_id TEXT PRIMARY KEY, ad TEXT, kategori TEXT, porsiyon TEXT, kalori REAL, besin_kaynagi TEXT, malzemeler_json TEXT)")
    with pytest.raises(TypeError):
        calistir(db_path=str(db), apply=True, yedek_dizini=None, bilinmeyen=1)  # imza: yedek_dizini parametresi VAR, başka yok
    import inspect

    assert "yedek_dizini" in inspect.signature(calistir).parameters


def test_kanarya_yedek_dizinini_de_izler(monkeypatch):
    dizin = zarf.REPO_ROOT / ".tmp" / f"yalitim_82_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(zarf, "GERCEK_YEDEK_DIZINI", dizin)
    once = zarf._gercek_depo_parmak_izi()
    dizin.mkdir(parents=True)
    try:
        (dizin / "backup_x.db").write_bytes(b"x")
        sonra = zarf._gercek_depo_parmak_izi()
    finally:
        shutil.rmtree(dizin, ignore_errors=True)
    assert once != sonra, "kanarya yedek dizinine düşen yeni dosyayı görmüyor"


def _gercek_db_adi_mi(dugum: ast.AST) -> bool:
    if isinstance(dugum, ast.Constant) and isinstance(dugum.value, str):
        return dugum.value.replace("\\", "/").rstrip("/").endswith("healmenu.db")
    return isinstance(dugum, ast.Name) and dugum.id in {"GERCEK_DB"}


def test_hicbir_test_gercek_healmenu_db_yi_kopyalamaz():
    ihlaller: list[str] = []
    for yol in sorted(TESTLER.rglob("test_*.py")):
        if yol.name == Path(__file__).name:
            continue
        for dugum in ast.walk(ast.parse(yol.read_text(encoding="utf-8-sig"))):
            if not isinstance(dugum, ast.Call):
                continue
            ad = getattr(dugum.func, "attr", None) or getattr(dugum.func, "id", None)
            if ad in KOPYA_FONKSIYONLARI and any(_gercek_db_adi_mi(a) for a in dugum.args):
                ihlaller.append(f"{yol.relative_to(TESTLER)}:{dugum.lineno} {ad}(... healmenu.db ...)")
    assert not ihlaller, "Gerçek DB (kullanıcı verisi) kopyalanıyor:\n" + "\n".join(ihlaller)


def test_tarif_rol_testi_kullanici_tablosu_tasimayan_db_ile_calisir():
    """Düzeltmenin kanıtı: test DB'si yalnız katalog/tarif tablolarını taşır (profiles yok)."""
    kaynak = (TESTLER / "test_tarif_rol_hazirlik.py").read_text(encoding="utf-8")
    assert "profiles" not in kaynak and 'copy2("healmenu.db"' not in kaynak
    assert "yedek_dizini" in kaynak
