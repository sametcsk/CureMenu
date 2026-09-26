"""`.githooks/pre-push` davranışı: repo venv'i yoksa sistem python'una düşmeden fail-closed.

Geçici bir git deposunda hook'u doğrudan `sh` ile çalıştırır (ağ yok, gerçek push yok).
"""
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-push"
SH = shutil.which("sh")
GIT = shutil.which("git")

pytestmark = pytest.mark.skipif(not (SH and GIT), reason="sh/git yok")


def _depo(tmp_path: Path) -> Path:
    depo = tmp_path / "depo"
    depo.mkdir()
    for komut in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        subprocess.run([GIT, *komut], cwd=depo, check=True)
    (depo / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run([GIT, "add", "a.txt"], cwd=depo, check=True)
    subprocess.run([GIT, "commit", "-q", "-m", "ilk"], cwd=depo, check=True)
    return depo


def _calistir(depo: Path, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run([SH, str(HOOK)], cwd=depo, input=stdin, capture_output=True, text=True,
                          encoding="utf-8")


def test_venv_yoksa_sistem_pythonuna_dusmez_fail_closed(tmp_path):
    depo = _depo(tmp_path)
    head = subprocess.run([GIT, "rev-parse", "HEAD"], cwd=depo, capture_output=True, text=True).stdout.strip()
    sonuc = _calistir(depo, f"refs/heads/main {head} refs/heads/main {'0' * 40}\n")
    assert sonuc.returncode == 1
    assert "venv'i bulunamadı" in sonuc.stderr
    assert "tam güvenlik kapısı çalışıyor" not in sonuc.stdout


def test_kirli_agacta_reddeder(tmp_path):
    depo = _depo(tmp_path)
    (depo / "a.txt").write_text("değişti\n", encoding="utf-8")
    sonuc = _calistir(depo)
    assert sonuc.returncode == 1 and "çalışma ağacı temiz değil" in sonuc.stderr


def test_head_disi_commit_gonderimini_reddeder(tmp_path):
    depo = _depo(tmp_path)
    sonuc = _calistir(depo, f"refs/heads/main {'1' * 40} refs/heads/main {'0' * 40}\n")
    assert sonuc.returncode == 1 and "HEAD değil" in sonuc.stderr
