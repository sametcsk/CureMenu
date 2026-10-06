"""E2E sunucu süreci için dış ağ gözlemcisi (yalnız test ortamı; PYTHONPATH ile enjekte edilir).

Sunucudan çıkan her DNS çözümlemesini ve loopback dışı bağlantıyı `CUREMENU_E2E_DISAG_LOG` dosyasına
`<unix_zaman>\t<host>` olarak yazar. İçerik/payload ASLA yazılmaz; yalnız host.
"""
import os
import socket
import time

_LOG = os.environ.get("CUREMENU_E2E_DISAG_LOG")
_LOOPBACK = {"127.0.0.1", "localhost", "::1", "0.0.0.0", ""}


def _yaz(host) -> None:
    if not _LOG:
        return
    try:
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.time():.3f}\t{host}\n")
    except OSError:
        pass


if _LOG:
    _getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        if isinstance(host, bytes):
            host = host.decode("ascii", "ignore")
        if host not in _LOOPBACK:
            _yaz(host)
        return _getaddrinfo(host, *args, **kwargs)

    socket.getaddrinfo = getaddrinfo
