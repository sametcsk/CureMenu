"""Admin destekli şifre sıfırlama (Görev 28-3): kod üretimi (betik), tek kullanım, 24 saat, deneme sınırları, genel 400, oturumların düşmesi."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from scripts import admin_sifre_sifirla as betik
from src.db.core import get_connection
from src.db.profiles import account_id_cozumle, sifirlama_dene_db, sifirlama_kodu_uret_db, sifirlama_retention_db

UC = "/api/sifre-sifirla"
TABAN = "https://beta.ornek.com"
ESKI, YENI = "123456", "yeniSifre789"


def _kayit(client, no: int) -> str:
    eposta = f"sifirla{no}@ornek.com"
    r = client.post("/api/register", json={"telefon": f"55500030{no:02d}", "email": eposta, "kullanici_adi": "Sifirla Kisi", "sifre": ESKI})
    assert r.status_code == 200, r.text
    return eposta


def _istek(client, eposta, kod, sifre=YENI, xff=None):
    return client.post(UC, json={"eposta": eposta, "kod": kod, "yeni_sifre": sifre}, headers={"X-Forwarded-For": xff} if xff else {})


def _kod_uret(eposta):
    return betik.uret(eposta, TABAN)["kod"]


GENEL = None


# --- betik ---------------------------------------------------------------------------------------------------------
def test_taban_url_zorunlu(capsys):
    with pytest.raises(SystemExit) as c:
        betik.main(["a@b.com"])
    assert c.value.code == 2 and "--taban-url" in capsys.readouterr().err


@pytest.mark.parametrize("url", ["http://beta.ornek.com", "ftp://x.com", "beta.ornek.com", "https://x.com/yol", "https://x.com?a=1", "https://u:p@x.com", "", "https://"])
def test_taban_url_gecersiz_reddedilir(url):
    with pytest.raises(ValueError):
        betik.taban_url_dogrula(url)


@pytest.mark.parametrize("url", ["https://beta.ornek.com", "https://beta.ornek.com/", "http://localhost:8000", "http://127.0.0.1:8000"])
def test_taban_url_gecerli(url):
    assert betik.taban_url_dogrula(url).startswith(("https://", "http://localhost", "http://127.0.0.1"))


def test_betik_kod_ve_baglanti_yalniz_terminale_yazar(client, capsys, caplog):
    eposta = _kayit(client, 1)
    with caplog.at_level("DEBUG"):
        assert betik.main([eposta, "--taban-url", TABAN]) == 0
    cikti = capsys.readouterr().out
    kod = cikti.split("Kod (24 saat, tek kullanım): ")[1].split("\n")[0]
    assert len(kod.replace("-", "")) == 12 and kod.count("-") == 2
    assert f"{TABAN}/sifre-sifirla#e=sifirla1%40ornek.com&k={kod}" in cikti  # parça (#) sunucuya gitmez
    assert kod not in caplog.text and eposta not in caplog.text


def test_betik_bilinmeyen_eposta_hata_kodu_1(client, capsys):
    assert betik.main(["yok@ornek.com", "--taban-url", TABAN]) == 1
    assert "kayıtlı hesap yok" in capsys.readouterr().err


def test_veritabaninda_kodun_kendisi_yok_yalniz_hmac(client):
    eposta = _kayit(client, 2)
    kod = _kod_uret(eposta)
    with get_connection(None) as c:
        satirlar = c.execute("SELECT * FROM sifre_sifirlama").fetchall()
    ham = kod.replace("-", "")
    assert len(satirlar) == 1 and ham not in str(satirlar) and kod not in str(satirlar)
    assert len(satirlar[0][2]) == 64  # kod_hash = HMAC-SHA256 onaltılık


# --- akış ----------------------------------------------------------------------------------------------------------
def test_basarili_sifirlama_yeni_sifre_acar_eskisini_kapatir(client):
    eposta = _kayit(client, 3)
    kod = _kod_uret(eposta)
    assert _istek(client, eposta, kod).json() == {"success": True}
    client.cookies.clear()
    assert client.post("/api/login", json={"email": eposta, "sifre": ESKI}).status_code == 401
    assert client.post("/api/login", json={"email": eposta, "sifre": YENI}).status_code == 200


def test_kod_tek_kullanimlik(client):
    eposta = _kayit(client, 4)
    kod = _kod_uret(eposta)
    assert _istek(client, eposta, kod).status_code == 200
    assert _istek(client, eposta, kod, sifre="baskaSifre1").status_code == 400


def test_kod_kucuk_harf_tire_ve_bosluklu_yazilabilir(client):
    eposta = _kayit(client, 5)
    kod = _kod_uret(eposta)
    assert _istek(client, eposta.upper(), "  " + kod.lower().replace("-", " ") + " ").status_code == 200


def test_yeni_kod_eskisini_iptal_eder(client):
    eposta = _kayit(client, 6)
    eski = _kod_uret(eposta)
    yeni = _kod_uret(eposta)
    assert _istek(client, eposta, eski).status_code == 400
    assert _istek(client, eposta, yeni).status_code == 200


def test_24_saat_sonra_kod_gecersiz(client, sabit_saat):
    eposta = _kayit(client, 7)
    kod = _kod_uret(eposta)
    sabit_saat.ayarla(sabit_saat.an + timedelta(hours=23, minutes=59))
    assert sifirlama_dene_db(account_id_cozumle(eposta), "yanlisyanlis1") is False  # süre içinde ama yanlış
    sabit_saat.ayarla(sabit_saat.an + timedelta(minutes=2))  # 24 saati geçti
    assert _istek(client, eposta, kod).status_code == 400


def test_tum_basarisizliklar_ayni_400_govdesi(client, sabit_saat):
    var = _kayit(client, 8)
    kod = _kod_uret(var)
    govdeler = {
        "bilinmeyen_eposta": _istek(client, "hic.yok@ornek.com", kod),
        "yanlis_kod": _istek(client, var, "ABCD-EFGH-JKMN"),
        "kod_yok": _istek(client, _kayit(client, 9), kod),  # başka hesap, kodu yok
    }
    assert _istek(client, var, kod).status_code == 200
    govdeler["kullanilmis"] = _istek(client, var, kod)
    yeni = _kod_uret(var)
    sabit_saat.ayarla(sabit_saat.an + timedelta(hours=25))
    govdeler["suresi_dolmus"] = _istek(client, var, yeni)
    assert {k: (r.status_code, r.json()) for k, r in govdeler.items()} == {k: (400, {"detail": govdeler["yanlis_kod"].json()["detail"]}) for k in govdeler}


def test_koda_5_yanlis_deneme_kodu_yakar(client):
    eposta = _kayit(client, 10)
    kod = _kod_uret(eposta)
    for _ in range(5):
        assert _istek(client, eposta, "ABCD-EFGH-JKMN").status_code == 400
    assert _istek(client, eposta, kod).status_code == 400  # doğru kod da artık geçmez


def test_hesap_basina_saatlik_sinir_yeni_kodla_da_sifirlanmaz(client, sabit_saat):
    eposta = _kayit(client, 11)
    ilk = _kod_uret(eposta)
    for _ in range(3):
        _istek(client, eposta, "ABCD-EFGH-JKMN")
    yeni = _kod_uret(eposta)  # kod başına sayaç sıfırlandı ama hesap saatlik sınırı sürüyor
    for _ in range(2):
        _istek(client, eposta, "ABCD-EFGH-JKMN")
    assert _istek(client, eposta, yeni).status_code == 400  # 5 deneme doldu: doğru kod bile değerlendirilmez
    assert ilk != yeni
    sabit_saat.ayarla(sabit_saat.an + timedelta(minutes=61))  # pencere kaydı
    assert _istek(client, eposta, yeni).status_code == 200


def test_x_forwarded_for_taklidi_hesap_sinirini_asamaz(client):
    """Sınır IP'ye bağlı değil: her denemede farklı (taklit) istemci adresi gönderilse de hesap başına 5'te kapanır."""
    eposta = _kayit(client, 12)
    kod = _kod_uret(eposta)
    for i in range(5):
        assert _istek(client, eposta, "ABCD-EFGH-JKMN", xff=f"203.0.113.{i + 1}").status_code == 400
    assert _istek(client, eposta, kod, xff="198.51.100.77").status_code == 400  # doğru kod, yepyeni "IP": yine reddedilir
    with get_connection(None) as c:
        assert c.execute("SELECT kullanildi FROM sifre_sifirlama").fetchone()[0] is None  # tüketilmedi


def test_x_forwarded_for_taklidi_yeni_kodla_hesap_saatlik_sinirini_da_asamaz(client):
    """Kod başına sayaç tek başına yetmez (yeni kod sayacı sıfırlar): hesap saatlik sınırı taklit adreslerle de tetiklenir."""
    eposta = _kayit(client, 17)
    _kod_uret(eposta)
    for i in range(3):
        _istek(client, eposta, "ABCD-EFGH-JKMN", xff=f"203.0.113.{i + 1}")
    yeni = _kod_uret(eposta)
    for i in range(2):
        _istek(client, eposta, "ABCD-EFGH-JKMN", xff=f"203.0.113.{i + 50}")
    assert _istek(client, eposta, yeni, xff="198.51.100.200").status_code == 400
    with get_connection(None) as c:
        assert c.execute("SELECT kullanildi FROM sifre_sifirlama WHERE kullanildi IS NULL").fetchone() is not None  # yeni kod tüketilmedi


def test_sifirlama_tum_oturumlarin_yenileme_jetonunu_iptal_eder(client):
    eposta = _kayit(client, 13)
    eski_refresh = [c.value for c in client.cookies.jar if c.name == "refresh_token"][-1]
    assert _istek(client, eposta, _kod_uret(eposta)).status_code == 200
    client.cookies.clear()
    client.cookies.set("refresh_token", eski_refresh, path="/api")
    assert client.post("/api/refresh").status_code == 401


def test_kod_eposta_ve_sifre_yanitta_ve_logda_gorunmez(client, caplog):
    eposta = _kayit(client, 14)
    kod = _kod_uret(eposta)
    with caplog.at_level("DEBUG"):
        r1 = _istek(client, eposta, "ABCD-EFGH-JKMN")
        r2 = _istek(client, eposta, kod)
    for metin in (r1.text, r2.text, caplog.text):
        assert kod not in metin and "yeniSifre789" not in metin and eposta not in metin


@pytest.mark.parametrize("govde", [
    {"eposta": "gecersiz", "kod": "ABCD-EFGH-JKMN", "yeni_sifre": YENI},
    {"eposta": "a@b.com", "kod": "kisa", "yeni_sifre": YENI},
    {"eposta": "a@b.com", "kod": "ABCD-EFGH-JKMN", "yeni_sifre": "kisa"},
    {"eposta": "a@b.com", "kod": "x" * 41, "yeni_sifre": YENI},
])
def test_gecersiz_govde_422(client, govde):
    assert client.post(UC, json=govde).status_code == 422


# --- KVKK / saklama / sayfa ----------------------------------------------------------------------------------------
def test_hesap_silme_sifirlama_satirlarini_siler(client):
    eposta = _kayit(client, 15)
    _kod_uret(eposta)
    r = client.request("DELETE", "/api/account", json={"sifre": ESKI, "confirmation": "DELETE"})
    assert r.status_code == 200, r.text
    with get_connection(None) as c:
        assert c.execute("SELECT COUNT(*) FROM sifre_sifirlama").fetchone()[0] == 0


def test_saklama_suresi_dolali_7_gunu_gecen_kodlari_siler(client, sabit_saat):
    eposta = _kayit(client, 16)
    sifirlama_kodu_uret_db(account_id_cozumle(eposta))
    simdi = sabit_saat.an.replace(tzinfo=None) + timedelta(hours=3)  # APP_TZ yerel saat (naive); kod 24 saat sonra dolar
    assert sifirlama_retention_db((simdi + timedelta(days=7)).isoformat(), apply=False) == 1  # kuru çalıştırma silmez
    with get_connection(None) as c:
        assert c.execute("SELECT COUNT(*) FROM sifre_sifirlama").fetchone()[0] == 1
    assert sifirlama_retention_db((simdi + timedelta(days=8)).isoformat(), apply=True) == 1


def test_sayfa_sunulur_onbellek_yok_csp_var_ve_guvenli_dom(client):
    r = client.get("/sifre-sifirla")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-store" and "content-security-policy" in r.headers
    html = r.text
    assert "history.replaceState" in html and "location.hash" in html  # bağlantı parçası okunup adres çubuğundan silinir
    assert "innerHTML" not in html and "eval(" not in html
    assert 'name="referrer" content="no-referrer"' in html
    assert 'src="http' not in html and 'href="http' not in html


# --- bağımsız inceleme (tur 1) bulguları ---------------------------------------------------------------------------
def test_ayni_kodla_eszamanli_iki_istek_tam_biri_basarili(client):
    import threading

    eposta = _kayit(client, 18)
    kod = _kod_uret(eposta)
    acc = account_id_cozumle(eposta)
    sonuc: list[bool] = []
    t = [threading.Thread(target=lambda: sonuc.append(sifirlama_dene_db(acc, kod, yeni_sifre_hash="pbkdf2_sha256$600000$s$k"))) for _ in range(6)]
    [x.start() for x in t]
    [x.join() for x in t]
    assert sorted(sonuc) == [False] * 5 + [True]


def test_kilit_alinamazsa_fail_closed_ve_kod_yanmaz(client, monkeypatch):
    import sqlite3 as _sq

    from src.db import profiles

    eposta = _kayit(client, 19)
    kod = _kod_uret(eposta)
    acc = account_id_cozumle(eposta)
    gercek = profiles._siki_islem

    def kilitli(conn=None):
        raise _sq.OperationalError("database is locked")

    monkeypatch.setattr(profiles, "_siki_islem", kilitli)
    assert sifirlama_dene_db(acc, kod) is False  # kilitsiz sürmez, reddeder
    monkeypatch.setattr(profiles, "_siki_islem", gercek)
    assert sifirlama_dene_db(acc, kod) is True  # kod yanmadı, deneme sayılmadı


def test_sifre_yazilamazsa_kod_tuketilmez_tek_islem(client):
    eposta = _kayit(client, 20)
    kod = _kod_uret(eposta)
    acc = account_id_cozumle(eposta)
    with get_connection(None) as c:
        c.execute("UPDATE sifre_sifirlama SET account_id = ? WHERE account_id = ?", ("yetim-hesap", acc))  # profiles satırı eşleşmeyecek
        c.commit()
    with pytest.raises(ValueError, match="hesap güncellenemedi"):
        sifirlama_dene_db("yetim-hesap", kod, yeni_sifre_hash="x")
    with get_connection(None) as c:
        assert c.execute("SELECT kullanildi, deneme FROM sifre_sifirlama").fetchone() == (None, 0)  # tüketim geri alındı


def test_betik_eposta_stdin_den_okunabilir(client, capsys, monkeypatch):
    import io

    eposta = _kayit(client, 21)
    monkeypatch.setattr("sys.stdin", io.StringIO(eposta + "\n"))
    assert betik.main(["-", "--taban-url", TABAN]) == 0
    assert "Kod (24 saat, tek kullanım)" in capsys.readouterr().out
