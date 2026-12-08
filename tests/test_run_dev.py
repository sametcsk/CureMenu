"""Geliştirici tarafı: --reload varsayılanı, port ön kontrolü, port temizleme betiği."""
import importlib.util
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]


def _yukle(ad, yol):
    spec = importlib.util.spec_from_file_location(ad, KOK / yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _surec_bilgisi(pidler, port, popen_pid, popen_donus):
    """Görev 83 (kalıcı teşhis): assertion ANINDA portu hâlâ dinleyen süreçlerin PID'i, üst süreci ve komut satırı.
    Yalnız süreç bilgisi (sağlık verisi/ilaç adı yok); komut satırı 300 karakterle kısılır. Teşhis hatası testi gizlemez."""
    satirlar = [f"port={port} Popen_pid={popen_pid} Popen_donus_kodu={popen_donus} dinleyen_pidler={sorted(pidler)}"]
    try:
        if sys.platform == "win32":
            for pid in sorted(pidler):
                cikti = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     f"Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}' | "
                     "ForEach-Object { 'ppid=' + $_.ParentProcessId + ' ad=' + $_.Name + ' cmd=' + $_.CommandLine }"],
                    capture_output=True, text=True, timeout=20).stdout.strip()
                satirlar.append(f"PID {pid}: {cikti[:300] or 'süreç artık yok'}")
            netstat = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=20).stdout
        else:
            for pid in sorted(pidler):
                cikti = subprocess.run(["ps", "-o", "pid=,ppid=,args=", "-p", str(int(pid))],
                                       capture_output=True, text=True, timeout=20).stdout.strip()
                satirlar.append(f"PID {pid}: {cikti[:300] or 'süreç artık yok'}")
            netstat = subprocess.run(["netstat", "-an"], capture_output=True, text=True, timeout=20).stdout
        satirlar += [s.strip() for s in netstat.splitlines() if f":{port} " in s or s.rstrip().endswith(f":{port}")][:8]
    except Exception as hata:  # noqa: BLE001 — teşhis testi gizlemez
        satirlar.append(f"teşhis alınamadı: {type(hata).__name__}")
    return "\n".join(satirlar)


def test_reload_windowsta_varsayilan_kapali(monkeypatch):
    run = _yukle("run_mod", "run.py")
    monkeypatch.delenv("RELOAD", raising=False)
    monkeypatch.setattr(run.os, "name", "nt")
    assert run.reload_acik_mu(True) is False
    monkeypatch.setattr(run.os, "name", "posix")
    assert run.reload_acik_mu(True) is True
    assert run.reload_acik_mu(False) is False
    monkeypatch.setenv("RELOAD", "true")
    monkeypatch.setattr(run.os, "name", "nt")
    assert run.reload_acik_mu(True) is True


def test_port_kontrolu_dolu_portu_yakalar():
    run = _yukle("run_mod2", "run.py")
    with socket.socket() as dinleyici:
        dinleyici.bind(("127.0.0.1", 0))
        dinleyici.listen()
        port = dinleyici.getsockname()[1]
        assert run.port_bos_mu("127.0.0.1", port) is False
    assert run.port_bos_mu("127.0.0.1", port) is True


def test_port_temizle_dinleyen_sureci_kapatir():
    betik = _yukle("port_temizle_mod", "scripts/port_temizle.py")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # POSIX'te `agaci_kapat` süreç GRUBUNU kapatır (`killpg`). Alt süreç pytest ile aynı grupta olursa betik
    # test sürecini (ve CI adımını) de öldürür; bu yüzden alt süreç kendi oturumunda/grubunda başlatılır.
    sunucu = subprocess.Popen([sys.executable, "-c", (
        "import socket,time;s=socket.socket();s.bind(('127.0.0.1',%d));s.listen();time.sleep(60)" % port)],
        start_new_session=(os.name != "nt"))
    try:
        for _ in range(50):
            if betik.dinleyen_pidler(port):
                break
            time.sleep(0.1)
        # venv başlatıcısı yüzünden dinleyen PID, Popen PID'inin çocuğu olabilir: ağaç kapatılmalı.
        assert betik.dinleyen_pidler(port)
        assert subprocess.run([sys.executable, str(KOK / "scripts" / "port_temizle.py"), "--port", str(port), "--dry-run"],
                              capture_output=True).returncode == 0
        assert betik.dinleyen_pidler(port)  # dry-run kapatmaz
        subprocess.run([sys.executable, str(KOK / "scripts" / "port_temizle.py"), "--port", str(port)], check=True,
                       capture_output=True)
        for _ in range(50):
            if not betik.dinleyen_pidler(port):
                break
            time.sleep(0.1)
        kalan = betik.dinleyen_pidler(port)
        assert kalan == set(), _surec_bilgisi(kalan, port, sunucu.pid, sunucu.poll())  # süreç bu noktada hayatta
        assert sunucu.wait(timeout=10) is not None
    finally:
        sunucu.kill()
