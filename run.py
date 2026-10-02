"""
CureMenu — Tek giriş noktası
FastAPI sunucusunu başlatır (web arayüzü + API).
"""
import os
import socket
import sys

import uvicorn


def reload_acik_mu(debug: bool) -> bool:
    """`--reload` varsayılanı: Windows'ta kapalı (yetim çocuk süreçler portu tutuyor).

    `RELOAD=true|false` ortam değişkeni her platformda varsayılanı ezer.
    """
    ayar = os.getenv("RELOAD", "").strip().lower()
    if ayar in {"1", "true", "yes"}:
        return True
    if ayar in {"0", "false", "no"}:
        return False
    return debug and os.name != "nt"


def port_bos_mu(host: str, port: int) -> bool:
    """Port dinlemeye alınabiliyorsa True. Başlatmadan önce çağrılır."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            # Windows'ta SO_REUSEADDR başka sürecin portunu çalmaya izin verir; bilerek kullanılmaz.
            sock.bind((host, port))
        except OSError:
            return False
    return True


if __name__ == "__main__":
    debug = os.getenv("DEBUG", "true").lower() == "true"
    host = "127.0.0.1" if debug else "0.0.0.0"
    port = int(os.getenv("PORT", "8000"))
    if not port_bos_mu(host, port):
        print(
            f"HATA: {host}:{port} zaten kullanımda. Önceki sunucu kapanmamış olabilir.\n"
            f"Portu tutan süreç ağacını kapatmak için: python scripts/port_temizle.py --port {port}",
            file=sys.stderr,
        )
        sys.exit(1)
    uvicorn.run(
        "api:app",
        host=host,
        port=port,
        reload=reload_acik_mu(debug),
        reload_excludes=["*.db", "*.sqlite3", "*.db-wal", "*.db-shm", ".venv", "venv", "__pycache__"]
    )
