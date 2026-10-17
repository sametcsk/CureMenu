"""Admin destekli şifre sıfırlama kodu üretir (Görev 28-3). E-posta altyapısı YOK: kod ve bağlantı yalnız TERMİNALE yazılır.

Kullanıcıyı e-postayla bulur, 24 saat geçerli TEK KULLANIMLIK kod üretir (veritabanında yalnız HMAC'i durur), kullanıcıya özel
bir kanaldan iletmen için bağlantıyı basar. Kullanıcı /sifre-sifirla sayfasında kodla yeni şifresini belirler.

    python -m scripts.admin_sifre_sifirla kullanici@ornek.com --taban-url https://curemenu-samet-closed-beta.onrender.com

Kurallar: --taban-url ZORUNLU (varsayılan yok); `https` olmak zorunda (yalnız localhost/127.0.0.1 için `http` serbest, geliştirme).
Kod/e-posta/bağlantı hiçbir loga yazılmaz; terminal geçmişini ve kayan ekranı iletimden sonra temizle. Yeni kod üretince eski açık kod iptal olur.
Bağlantıdaki bilgiler `#` parçasındadır: tarayıcı bunu sunucuya göndermez (erişim logu/Referer'a düşmez).
"""
from __future__ import annotations

import argparse
import sys
from urllib.parse import quote, urlsplit

from src.db.profiles import account_id_cozumle, sifirlama_kodu_uret_db

_YEREL = {"localhost", "127.0.0.1", "::1"}


def taban_url_dogrula(taban_url: str) -> str:
    """`https://alan` biçimi; `http` yalnız yerel geliştirme için. Yol/sorgu/parça kabul edilmez. Sondaki eğik çizgi atılır."""
    parca = urlsplit((taban_url or "").strip())
    if parca.scheme not in {"https", "http"} or not parca.hostname:
        raise ValueError("--taban-url https://alan.adi biçiminde olmalı")
    if parca.scheme == "http" and parca.hostname not in _YEREL:
        raise ValueError("--taban-url https olmalı (http yalnız localhost/127.0.0.1 için)")
    if parca.path not in ("", "/") or parca.query or parca.fragment or parca.username or parca.password:
        raise ValueError("--taban-url yalnız şema ve alan adı içermeli")
    return f"{parca.scheme}://{parca.netloc}"


def uret(eposta: str, taban_url: str, *, conn=None) -> dict:
    """Hesabı bulur, kod üretir. Hesap yoksa LookupError. Dönen `kod` ve `baglanti` yalnız çağıranın terminaline yazılmalı."""
    taban = taban_url_dogrula(taban_url)
    eposta = (eposta or "").strip().lower()
    if "@" not in eposta:
        raise ValueError("geçerli bir e-posta ver")
    account_id = account_id_cozumle(eposta, conn=conn)
    if account_id is None:
        raise LookupError("Bu e-postayla kayıtlı hesap yok")
    kod = sifirlama_kodu_uret_db(account_id, conn=conn)
    return {"kod": kod, "baglanti": f"{taban}/sifre-sifirla#e={quote(eposta, safe='')}&k={kod}", "gecerlilik_saat": 24}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("eposta", help="kullanıcının kayıtlı e-postası; '-' verirsen stdin'den okunur (komut satırı geçmişine/süreç listesine düşmez)")
    p.add_argument("--taban-url", required=True, help="https://alan.adi (zorunlu; http yalnız localhost)")
    a = p.parse_args(argv)
    try:
        sonuc = uret(sys.stdin.readline() if a.eposta == "-" else a.eposta, a.taban_url)
    except (ValueError, LookupError) as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        return 1
    print(f"Kod (24 saat, tek kullanım): {sonuc['kod']}")
    print(f"Bağlantı: {sonuc['baglanti']}")
    print("Bunu kullanıcıya özel bir kanaldan ilet; bu çıktıyı başka yere yapıştırma, terminal geçmişini temizle.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
