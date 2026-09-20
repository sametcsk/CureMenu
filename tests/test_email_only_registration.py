"""E-posta ile kayıt: kimlik dikişinin (Faz A) sözleşmesi.

0007 sonrası `profiles` birincil anahtarı `account_id`, `telefon` yalnızca
nullable bir UNIQUE kolon. Ama yazma yolu (`profil_kaydet_db`,
`sifre_hash_kaydet`) hâlâ `WHERE telefon = ?` ile çalışıyordu. Bu dosyanın asıl
işi e-posta kaydını sınamak değil -- **telefonsuz bir hesabın sessizce
bozulmadığını** sınamak. Buradaki üç test (`_sessiz_kalmaz`, `_ikinci_satir`,
`_yetim_hesap`) hata *vermeyen* ama yanlış olan davranışları kovalar; e-posta
kaydı bunların yalnızca görünen yüzü.

Telefonla kayıt yolunun **birebir** aynı kalması da burada sınanır: sahadaki
tüm hesaplar ve tokenlar o yoldan geçiyor.
"""

import sqlite3

import pytest

from src.database import profil_kaydet_db, sifre_hash_getir, sifre_hash_kaydet
from src.db.profiles import account_id_cozumle, profil_getir_by_account_db
from src.models import KullaniciProfili


def _kayit(client, **alanlar):
    """Kayıt isteği. `telefon`/`email` yalnızca verildiyse gövdeye girer."""
    govde = {"kullanici_adi": "Eposta Test", "sifre": "123456"}
    govde.update(alanlar)
    return client.post("/api/register", json=govde)


def _profil_satir_sayisi(db_path: str, email: str) -> int:
    with sqlite3.connect(db_path) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM profiles WHERE LOWER(email) = LOWER(?)", (email,)
        ).fetchone()[0]


# ---------------------------------------------------------------------------
# Kayıt yüzeyi
# ---------------------------------------------------------------------------


def test_eposta_sadece_kayit_ve_giris_uctan_uca(client):
    """E-posta ile kaydolan kullanıcı aynı e-postayla giriş yapabilir.

    Kurucu'nun kararı: e-posta hesabı telefonla **eşdeğer** tam erişimdir.
    Yarım bir hesap (kaydolup giremeyen) bu karardan daha kötüdür -- kullanıcıya
    kaydı başarılı göstermek ama kapıyı kapalı tutmak sessiz bir arızadır.
    """
    kayit = _kayit(client, email="eposta.sadece@ornek.com")

    assert kayit.status_code == 200, kayit.text
    assert kayit.json()["success"] is True
    client.post("/api/logout")

    giris = client.post(
        "/api/login", json={"email": "eposta.sadece@ornek.com", "sifre": "123456"}
    )

    assert giris.status_code == 200, giris.text
    assert "access_token" in giris.headers.get("set-cookie", "")


def test_eposta_sadece_hesap_korumali_uca_erisebilir(client):
    """Tam erişim şartı: oturum gerçekten çalışıyor mu, yoksa yalnızca çerez mi verildi.

    `get_current_account_id` JWT `sub`'ını kimlik çözümlemesinden geçirir. `sub`
    e-posta taşıdığında bu çözümleme tutmazsa kullanıcı giriş yapmış görünür ama
    her korumalı istekte 401 alır.
    """
    _kayit(client, email="korumali@ornek.com")

    yanit = client.get("/api/profile/me")

    assert yanit.status_code == 200, yanit.text


def test_telefon_sadece_kayit_aynen_calisir(client):
    """Regresyon kapısı: sahadaki tüm hesaplar bu yoldan geçti."""
    kayit = _kayit(client, telefon="5557100001")

    assert kayit.status_code == 200, kayit.text
    client.post("/api/logout")

    giris = client.post("/api/login", json={"telefon": "5557100001", "sifre": "123456"})

    assert giris.status_code == 200, giris.text


def test_telefon_ve_eposta_birlikte_her_iki_kimlikle_giris_verir(client):
    """İki kimlik tek hesaba çözülür; ikisi de giriş kapısını açar."""
    _kayit(client, telefon="5557100002", email="ikisi.birden@ornek.com")
    client.post("/api/logout")

    with_telefon = client.post(
        "/api/login", json={"telefon": "5557100002", "sifre": "123456"}
    )
    client.post("/api/logout")
    with_email = client.post(
        "/api/login", json={"email": "ikisi.birden@ornek.com", "sifre": "123456"}
    )

    assert with_telefon.status_code == 200, with_telefon.text
    assert with_email.status_code == 200, with_email.text
    assert account_id_cozumle("5557100002") == account_id_cozumle(
        "ikisi.birden@ornek.com"
    )


def test_kimliksiz_kayit_422_dondurur(client):
    """Ne telefon ne e-posta: kayıt doğrulama katmanında durur.

    Bu satır gevşerse `profil_kaydet_db` NULL telefon ve NULL e-postayla
    çağrılır ve hiçbir kimliğe çözülemeyen bir hesap açılır.
    """
    yanit = _kayit(client)

    assert yanit.status_code == 422


def test_ayni_eposta_ikinci_kez_409_dondurur(client):
    """`idx_profiles_email` UNIQUE; çakışma ham IntegrityError (500) olmamalı."""
    _kayit(client, email="cift@ornek.com")
    client.post("/api/logout")

    ikinci = _kayit(client, email="cift@ornek.com")

    assert ikinci.status_code == 409


def test_eposta_buyuk_kucuk_harf_ayrimi_yapmadan_cakisir(client):
    """Adres kullanıcı için büyük/küçük harfe duyarlı değildir.

    Çözümleme `LOWER(email)` ile eşleştiği için kayıt da aynı kuralı
    uygulamalı; aksi halde `Cift@...` ikinci bir satır açar ve o adres
    **iki hesaba birden** çözülebilir hale gelir.
    """
    _kayit(client, email="karma@ornek.com")
    client.post("/api/logout")

    ikinci = _kayit(client, email="KARMA@ornek.com")

    assert ikinci.status_code == 409


def test_ayni_telefon_ikinci_kez_409_dondurur(client):
    """Regresyon: telefon çakışması yolu değişmedi."""
    _kayit(client, telefon="5557100003")
    client.post("/api/logout")

    ikinci = _kayit(client, telefon="5557100003")

    assert ikinci.status_code == 409


# ---------------------------------------------------------------------------
# Sessiz arıza kapıları — bu dosyanın asıl gerekçesi
# ---------------------------------------------------------------------------


def test_sifre_hash_kaydet_cozulemeyen_kimlikte_sessiz_kalmaz(client):
    """Var olmayan bir kimliğe şifre yazmak **yükselmeli**, 0 satır güncelleyip commit etmemeli.

    Eski davranış: `UPDATE ... WHERE telefon = ?` hiçbir satıra denk gelmez,
    `rowcount` kontrol edilmez, `commit()` yine de çağrılır. Çağıran şifrenin
    yazıldığını sanır. Kayıt akışında bu **şifresiz bir hesap** demektir --
    hesap açılmıştır, şifre hiçbir yerde yoktur.
    """
    with pytest.raises(ValueError):
        sifre_hash_kaydet("5559999999", "pbkdf2_sha256$100000$salt$key")


def test_profil_kaydet_db_telefonsuz_hesapta_ikinci_satir_acmaz(client, test_db_path):
    """Güncelleme kimliğe gider, `ON CONFLICT(telefon)` dalına değil.

    SQLite'ta UNIQUE indeks çok sayıda NULL'a izin verir, bu yüzden telefonsuz
    bir hesapta `ON CONFLICT(telefon)` **hiç ateşlemez**: her profil güncellemesi
    yeni bir `account_id` ile yeni bir satır açardı. Kullanıcının hedefleri,
    aboneliği ve kotası eski satırda kalır -- yetim veri.
    """
    _kayit(client, email="tek.satir@ornek.com")
    account_id = account_id_cozumle("tek.satir@ornek.com")
    assert account_id

    profil = KullaniciProfili()
    profil_kaydet_db("tek.satir@ornek.com", "Guncel Ad", profil)

    assert _profil_satir_sayisi(test_db_path, "tek.satir@ornek.com") == 1
    assert account_id_cozumle("tek.satir@ornek.com") == account_id


def test_eposta_sadece_kayit_yetim_hesap_uretmez(client, test_db_path):
    """Kayıt tam olarak bir satır bırakır ve o satırda şifre vardır.

    Eski yazma yolunda telefonsuz kayıt iki ayrı sessiz arızayı birden
    üretiyordu: `profil_kaydet_db` bir satır, hemen ardından `sifre_hash_kaydet`
    hiçbir satır. Sonuç: şifresiz, girilemeyen bir hesap.
    """
    _kayit(client, email="yetim.degil@ornek.com")

    account_id = account_id_cozumle("yetim.degil@ornek.com")
    assert account_id
    assert _profil_satir_sayisi(test_db_path, "yetim.degil@ornek.com") == 1
    assert profil_getir_by_account_db(account_id) is not None

    with sqlite3.connect(test_db_path) as connection:
        sifre_hash = connection.execute(
            "SELECT sifre_hash FROM profiles WHERE account_id = ?", (account_id,)
        ).fetchone()[0]
    assert sifre_hash, "telefonsuz hesap sifresiz kaldi"


def test_sifre_hash_getir_eposta_kimligiyle_de_calisir(client):
    """Okuma yolu da kimlik çözümlemesinden geçer, ham telefondan değil."""
    _kayit(client, email="okuma@ornek.com")

    assert sifre_hash_getir("okuma@ornek.com")
