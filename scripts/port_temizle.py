"""Bir portu (varsayılan 8000) dinleyen süreçleri ağaçlarıyla birlikte kapatır.

Windows'ta `uvicorn --reload` ebeveyni kapansa da çocuk süreç portu tutmaya devam
edebilir; bu betik dinleyen süreci ve tüm alt süreçlerini (`taskkill /T /F`) kapatır.

    python scripts/port_temizle.py              # 8000
    python scripts/port_temizle.py --port 8001
    python scripts/port_temizle.py --dry-run    # yalnız listeler
"""
import argparse
import os
import re
import signal
import subprocess
import sys


def dinleyen_pidler(port: int) -> set[int]:
    """Yalnız LISTENING durumundaki süreçler; bağlı istemciler hedef alınmaz."""
    if os.name == "nt":
        cikti = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True).stdout
        desen = re.compile(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING\s+(\d+)\s*$", re.MULTILINE)
        return {int(pid) for pid in desen.findall(cikti)}
    cikti = subprocess.run(["lsof", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
    return {int(satir) for satir in cikti.split() if satir.isdigit()}


def agaci_kapat(pid: int) -> bool:
    if os.name == "nt":
        return subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True).returncode == 0
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except OSError:
        return False
    return True


def main() -> int:
    ayri = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayri.add_argument("--port", type=int, default=8000)
    ayri.add_argument("--dry-run", action="store_true", help="yalnız listele, kapatma")
    arg = ayri.parse_args()

    pidler = dinleyen_pidler(arg.port) - {os.getpid()}
    if not pidler:
        print(f"Port {arg.port} boş.")
        return 0
    for pid in sorted(pidler):
        if arg.dry_run:
            print(f"[dry-run] port {arg.port}: PID {pid} kapatılacaktı")
        else:
            print(f"port {arg.port}: PID {pid} ağacı {'kapatıldı' if agaci_kapat(pid) else 'KAPATILAMADI'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
