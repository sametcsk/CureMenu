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
    # Depoda olmayan nesne commit'e çözülemez: fail-closed ret (Görev 65).
    depo = _depo(tmp_path)
    sonuc = _calistir(depo, f"refs/heads/main {'1' * 40} refs/heads/main {'0' * 40}\n")
    assert sonuc.returncode == 1 and "commit'e çözülemedi" in sonuc.stderr


# --- Görev 65: gönderilen nesne önce commit'e çözülür (açıklamalı etiket) ---
# Kapı testleri venv'siz geçici depoda koşar: HEAD denetimini geçen push bir sonraki adımda
# "venv'i bulunamadı" ile durur. Bu ileti HEAD denetiminin geçildiğinin kanıtıdır.

def _git(depo: Path, *komut: str) -> str:
    return subprocess.run([GIT, *komut], cwd=depo, check=True, capture_output=True, text=True).stdout.strip()


def _ikinci_commit(depo: Path) -> tuple[str, str]:
    """(eski, head): eski HEAD olmayan bir commit, head yeni HEAD."""
    eski = _git(depo, "rev-parse", "HEAD")
    (depo / "b.txt").write_text("b\n", encoding="utf-8")
    _git(depo, "add", "b.txt")
    _git(depo, "commit", "-q", "-m", "iki")
    return eski, _git(depo, "rev-parse", "HEAD")


def _head_denetimini_gecti(sonuc: subprocess.CompletedProcess) -> bool:
    return "HEAD değil" not in sonuc.stderr and "venv'i bulunamadı" in sonuc.stderr


def test_head_i_gosteren_aciklamali_etiket_head_denetimini_gecer(tmp_path):
    depo = _depo(tmp_path)
    _git(depo, "tag", "-a", "v1", "-m", "etiket")
    nesne = _git(depo, "rev-parse", "refs/tags/v1")
    assert nesne != _git(depo, "rev-parse", "HEAD")  # etiket nesnesi commit değil
    sonuc = _calistir(depo, f"refs/tags/v1 {nesne} refs/tags/v1 {'0' * 40}\n")
    assert sonuc.returncode == 1 and _head_denetimini_gecti(sonuc)


def test_head_disi_commiti_gosteren_aciklamali_etiket_reddedilir(tmp_path):
    depo = _depo(tmp_path)
    eski, _ = _ikinci_commit(depo)
    _git(depo, "tag", "-a", "v0", "-m", "eski", eski)
    nesne = _git(depo, "rev-parse", "refs/tags/v0")
    sonuc = _calistir(depo, f"refs/tags/v0 {nesne} refs/tags/v0 {'0' * 40}\n")
    assert sonuc.returncode == 1 and "HEAD değil" in sonuc.stderr


def test_head_disi_commiti_gosteren_hafif_etiket_reddedilir(tmp_path):
    depo = _depo(tmp_path)
    eski, _ = _ikinci_commit(depo)
    _git(depo, "tag", "v0", eski)
    sonuc = _calistir(depo, f"refs/tags/v0 {eski} refs/tags/v0 {'0' * 40}\n")
    assert sonuc.returncode == 1 and "HEAD değil" in sonuc.stderr


def test_head_disi_gercek_commit_dal_pushu_reddedilir(tmp_path):
    depo = _depo(tmp_path)
    eski, _ = _ikinci_commit(depo)
    sonuc = _calistir(depo, f"refs/heads/main {eski} refs/heads/main {'0' * 40}\n")
    assert sonuc.returncode == 1 and "HEAD değil" in sonuc.stderr


def test_head_dal_pushu_head_denetimini_gecer(tmp_path):
    depo = _depo(tmp_path)
    head = _git(depo, "rev-parse", "HEAD")
    sonuc = _calistir(depo, f"refs/heads/main {head} refs/heads/main {'0' * 40}\n")
    assert sonuc.returncode == 1 and _head_denetimini_gecti(sonuc)


def test_commit_olmayan_nesneyi_gosteren_etiket_reddedilir(tmp_path):
    # Blob'a etiket: commit'e soyulamaz → fail-closed.
    depo = _depo(tmp_path)
    blob = _git(depo, "rev-parse", "HEAD:a.txt")
    _git(depo, "tag", "-a", "blobetiket", "-m", "blob", blob)
    nesne = _git(depo, "rev-parse", "refs/tags/blobetiket")
    sonuc = _calistir(depo, f"refs/tags/blobetiket {nesne} refs/tags/blobetiket {'0' * 40}\n")
    assert sonuc.returncode == 1 and "commit'e çözülemedi" in sonuc.stderr


def test_silme_sifir_sha_atlanir(tmp_path):
    depo = _depo(tmp_path)
    head = _git(depo, "rev-parse", "HEAD")
    sonuc = _calistir(depo, f"(delete) {'0' * 40} refs/tags/v0 {head}\n")
    assert sonuc.returncode == 1 and _head_denetimini_gecti(sonuc)


def test_karisik_gonderimde_tek_head_disi_ref_tumunu_reddeder(tmp_path):
    depo = _depo(tmp_path)
    eski, head = _ikinci_commit(depo)
    _git(depo, "tag", "-a", "v1", "-m", "etiket")  # HEAD'de
    nesne = _git(depo, "rev-parse", "refs/tags/v1")
    stdin = (f"refs/heads/main {head} refs/heads/main {'0' * 40}\n"
             f"refs/tags/v1 {nesne} refs/tags/v1 {'0' * 40}\n"
             f"refs/heads/eski {eski} refs/heads/eski {'0' * 40}\n")
    sonuc = _calistir(depo, stdin)
    assert sonuc.returncode == 1 and "HEAD değil" in sonuc.stderr
