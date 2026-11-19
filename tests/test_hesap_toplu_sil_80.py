"""Görev 80: silme defteri (sıfır-PHI) + toplu/kayıtlı hesap silme betiği (kuru çalıştırma varsayılan)."""
from __future__ import annotations

import json
import re
import sqlite3

import pytest

from src.db.baglanti import kimlik_cozumle
from src.db.profiles import profil_kaydet_db
from src.llm_telemetry import anonymize_account
from src.memory import build_account_memory_key, build_memory_namespace
from src.models import AileUyesi, KullaniciProfili

TEL_A, TEL_B = "5559000001", "5559000002"
AD_A, AD_B = "Gizli Ad Bir", "Gizli Ad Iki"


def _profil() -> KullaniciProfili:
    return KullaniciProfili(ana_kullanici=AileUyesi(id="ana00001", ad="Kisi", yas=40, cinsiyet="erkek"), aile_uyeleri=[])


@pytest.fixture()
def iki_hesap(test_db_path):
    import src.database as db

    db._ensure_db()
    baglanti = sqlite3.connect(test_db_path)
    for tel, ad in ((TEL_A, AD_A), (TEL_B, AD_B)):
        profil_kaydet_db(tel, ad, _profil(), conn=baglanti)
    kimlikler = {tel: kimlik_cozumle(baglanti, tel) for tel in (TEL_A, TEL_B)}
    for tel, aid in kimlikler.items():
        baglanti.execute(
            "INSERT INTO consent_records (user_id, consent_type, version, granted, created_at, source) "
            "VALUES (?, 'saglik', 'riza-saglik-v1', 1, '2026-11-15T10:00:00', 'kayit')",
            (aid,),
        )
        baglanti.execute(
            "INSERT INTO media_assets (account_id, target_key, media_type, content_type, data, byte_size, created_at) "
            "VALUES (?, 'kendim', 'foto', 'image/png', ?, 1, '2026-11-15T10:00:00')",
            (aid, b"x"),
        )
    baglanti.commit()
    from src.memory import geri_bildirim_ekle

    for tel, aid in kimlikler.items():
        geri_bildirim_ekle(build_memory_namespace(aid, f"kendim:{tel}"), "tercih notu", account_id=aid)
    yield baglanti, kimlikler
    baglanti.close()


def _say(baglanti, tablo: str, aid: str, sutun: str = "account_id") -> int:
    return baglanti.execute(f"SELECT COUNT(*) FROM {tablo} WHERE {sutun} = ?", (aid,)).fetchone()[0]


def _hafiza_sayisi(aid: str) -> int:
    import src.memory as memory

    kol = memory._get_vector_db()._collection
    return len(kol.get(where={"account_key": build_account_memory_key(aid)}, include=[])["ids"])


# --- defter tablosu ---------------------------------------------------------------------------------------------

def test_defter_tablosu_sutunlari_ve_kisitlari(test_db_path):
    import src.database as db

    db._ensure_db()
    with sqlite3.connect(test_db_path) as c:
        sutunlar = [r[1] for r in c.execute("PRAGMA table_info(silme_defteri)")]
        assert sutunlar == ["id", "ozet_hmac", "silme_tarihi", "neden", "yontem", "silinen_turler_json"]
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO silme_defteri (ozet_hmac, silme_tarihi, neden, yontem, silinen_turler_json) "
                      "VALUES ('x', '2026-11-19', 'serbest metin gecersiz', 'betik', '{}')")
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO silme_defteri (ozet_hmac, silme_tarihi, neden, yontem, silinen_turler_json) "
                      "VALUES ('x', '2026-11-19', 'test_hesabi', 'elle', '{}')")


def test_defter_yaz_sifir_phi_ve_yalniz_pozitif_sayilar(test_db_path):
    import src.database as db
    from src.db.silme_defteri import silme_defteri_yaz

    db._ensure_db()
    with sqlite3.connect(test_db_path) as c:
        silme_defteri_yaz(c, "acc-defter-1", "pilot_oncesi_temizlik", "betik", {"profiles": 1, "media_assets": 0, "consent_records": 4})
        satir = c.execute("SELECT ozet_hmac, silme_tarihi, neden, yontem, silinen_turler_json FROM silme_defteri").fetchone()
    assert satir[0] == anonymize_account("acc-defter-1")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T.*", satir[1])
    assert (satir[2], satir[3]) == ("pilot_oncesi_temizlik", "betik")
    assert json.loads(satir[4]) == {"profiles": 1, "consent_records": 4}
    assert "acc-defter-1" not in " ".join(map(str, satir))


def test_defter_gecersiz_neden_reddedilir(test_db_path):
    import src.database as db
    from src.db.silme_defteri import silme_defteri_yaz

    db._ensure_db()
    with sqlite3.connect(test_db_path) as c, pytest.raises(ValueError):
        silme_defteri_yaz(c, "acc", "ali veli gercek isim", "betik", {})


# --- betik ------------------------------------------------------------------------------------------------------

def test_kuru_calisma_hicbir_sey_yazmaz(iki_hesap):
    from scripts.hesap_toplu_sil import kuru_calisma

    c, ids = iki_hesap
    ozet = anonymize_account(ids[TEL_A])[:8]
    rapor = kuru_calisma(c, [ozet])
    assert rapor[ozet]["tablolar"]["profiles"] == 1
    assert rapor[ozet]["tablolar"]["consent_records"] == 1
    assert rapor[ozet]["tablolar"]["media_assets"] == 1
    assert rapor[ozet]["hafiza_kaydi"] == 1
    assert _say(c, "profiles", ids[TEL_A]) == 1
    assert _hafiza_sayisi(ids[TEL_A]) == 1
    assert c.execute("SELECT COUNT(*) FROM silme_defteri").fetchone()[0] == 0
    assert AD_A not in json.dumps(rapor, ensure_ascii=False) and TEL_A not in json.dumps(rapor)


def test_apply_yalniz_secilen_hesabi_siler_ve_deftere_yazar(iki_hesap):
    from scripts.hesap_toplu_sil import uygula

    c, ids = iki_hesap
    ozet = anonymize_account(ids[TEL_A])[:8]
    sonuc = uygula(c, [ozet], "pilot_oncesi_temizlik", onay="SIL 1 HESAP")
    assert sonuc[ozet]["silindi"] is True
    a, b = ids[TEL_A], ids[TEL_B]
    assert (_say(c, "profiles", a), _say(c, "consent_records", a, "user_id"), _say(c, "media_assets", a)) == (0, 0, 0)
    assert _hafiza_sayisi(a) == 0
    assert (_say(c, "profiles", b), _say(c, "consent_records", b, "user_id"), _say(c, "media_assets", b)) == (1, 1, 1)
    assert _hafiza_sayisi(b) == 1
    satirlar = c.execute("SELECT ozet_hmac, neden, yontem, silinen_turler_json FROM silme_defteri").fetchall()
    assert len(satirlar) == 1
    assert satirlar[0][0] == anonymize_account(a) and satirlar[0][1:3] == ("pilot_oncesi_temizlik", "betik")
    assert json.loads(satirlar[0][3])["profiles"] == 1
    metin = " ".join(map(str, satirlar))
    assert AD_A not in metin and TEL_A not in metin and a not in metin


@pytest.mark.parametrize("onay", [None, "", "evet", "SIL 2 HESAP", "sil 1 hesap"])
def test_apply_dogru_onay_cumlesi_olmadan_calismaz(iki_hesap, onay):
    from scripts.hesap_toplu_sil import OnayGerekli, uygula

    c, ids = iki_hesap
    with pytest.raises(OnayGerekli):
        uygula(c, [anonymize_account(ids[TEL_A])[:8]], "pilot_oncesi_temizlik", onay=onay)
    assert _say(c, "profiles", ids[TEL_A]) == 1


def test_bilinmeyen_ve_belirsiz_ozet_reddedilir(iki_hesap):
    from scripts.hesap_toplu_sil import OzetHatasi, kuru_calisma

    c, ids = iki_hesap
    with pytest.raises(OzetHatasi):
        kuru_calisma(c, ["00000000"])
    with pytest.raises(OzetHatasi):
        kuru_calisma(c, [""])  # boş önek her hesapla eşleşir: belirsiz
    with pytest.raises(OzetHatasi):
        kuru_calisma(c, [anonymize_account(ids[TEL_A])[:3]])  # çok kısa önek


def test_hafiza_silinemezse_hesap_silinmez_ve_deftere_yazilmaz(iki_hesap, monkeypatch):
    import scripts.hesap_toplu_sil as betik

    c, ids = iki_hesap
    monkeypatch.setattr(betik, "delete_account_memory", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("chroma")))
    ozet = anonymize_account(ids[TEL_A])[:8]
    sonuc = betik.uygula(c, [ozet], "pilot_oncesi_temizlik", onay="SIL 1 HESAP")
    assert sonuc[ozet]["silindi"] is False
    assert _say(c, "profiles", ids[TEL_A]) == 1
    assert c.execute("SELECT COUNT(*) FROM silme_defteri").fetchone()[0] == 0


def test_gecersiz_neden_apply_oncesi_reddedilir(iki_hesap):
    from scripts.hesap_toplu_sil import uygula

    c, ids = iki_hesap
    with pytest.raises(ValueError):
        uygula(c, [anonymize_account(ids[TEL_A])[:8]], "serbest", onay="SIL 1 HESAP")
    assert _say(c, "profiles", ids[TEL_A]) == 1


def test_listele_kisi_adini_yalniz_dondurur_dosyaya_yazmaz(iki_hesap, tmp_path, monkeypatch):
    from scripts.hesap_toplu_sil import listele

    c, ids = iki_hesap
    bos = tmp_path / "bos_calisma_dizini"
    bos.mkdir()
    monkeypatch.chdir(bos)
    satirlar = listele(c)
    assert {s["kullanici_adi"] for s in satirlar} == {AD_A, AD_B}
    assert all(set(s) >= {"ozet", "kullanici_adi", "kayit", "etkilesim", "riza"} for s in satirlar)
    assert list(bos.iterdir()) == []


# --- sahipsiz hafıza -----------------------------------------------------------------------------------------------

@pytest.fixture()
def sahipsiz_kayitli(iki_hesap):
    """Bir ESKİ BİÇİMLİ kayıt (opak ad alanı değil, account_key yok) ve hiçbir hesaba atfedilemeyen bir opak ad alanı kaydı."""
    import src.memory as memory
    from src.memory import geri_bildirim_ekle

    memory._get_vector_db().add_texts(texts=["eski kayit"], metadatas=[{"kullanici_id": "eski-id-1"}])
    geri_bildirim_ekle(build_memory_namespace("bilinmeyen-hesap", "kendim:x"), "belirsiz kayit")
    return iki_hesap


def _kol():
    import src.memory as memory

    return memory._get_vector_db()._collection


def test_sahipsiz_rapor_eski_bicim_ve_belirsizi_ayirir_icerik_gostermez(sahipsiz_kayitli):
    from scripts.hesap_toplu_sil import sahipsiz_rapor

    c, _ = sahipsiz_kayitli
    rapor = sahipsiz_rapor(c)
    assert rapor == {"eski_bicim": 1, "belirsiz": 1}
    assert "eski kayit" not in json.dumps(rapor) and "eski-id-1" not in json.dumps(rapor)


def test_apply_sahipsiz_bayragi_yalniz_eski_bicimliyi_siler(sahipsiz_kayitli):
    from scripts.hesap_toplu_sil import uygula

    c, ids = sahipsiz_kayitli
    toplam_once = _kol().count()
    sonuc = uygula(c, [anonymize_account(ids[TEL_A])[:8]], "pilot_oncesi_temizlik", onay="SIL 1 HESAP", sahipsiz=True)
    assert sonuc["sahipsiz_hafiza"] == {"silindi": 1}
    assert _kol().count() == toplam_once - 1 - 1  # A'nın kaydı + eski biçimli; B'nin ve belirsiz kayıt kalır
    assert len(_kol().get(where={"kullanici_id": "eski-id-1"}, include=[])["ids"]) == 0
    assert _hafiza_sayisi(ids[TEL_B]) == 1
    from scripts.hesap_toplu_sil import sahipsiz_rapor

    assert sahipsiz_rapor(c) == {"eski_bicim": 0, "belirsiz": 1}
    satirlar = c.execute("SELECT neden, yontem, silinen_turler_json, ozet_hmac FROM silme_defteri ORDER BY id").fetchall()
    assert [s[3] for s in satirlar][-1] == "sahipsiz_hafiza"
    assert satirlar[-1][:3] == ("pilot_oncesi_temizlik", "betik", '{"kullanici_hafizasi": 1}')


def test_belirsiz_hafiza_acikca_dahil_edilirse_silinir_hesaplara_dokunmaz_deftere_yazar(sahipsiz_kayitli):
    from scripts.hesap_toplu_sil import sahipsiz_rapor, uygula

    c, ids = sahipsiz_kayitli
    sonuc = uygula(c, [], "pilot_oncesi_temizlik", onay="SIL 0 HESAP", sahipsiz=True, belirsiz_dahil=True)
    assert sonuc["sahipsiz_hafiza"] == {"silindi": 2}
    assert sahipsiz_rapor(c) == {"eski_bicim": 0, "belirsiz": 0}
    assert _hafiza_sayisi(ids[TEL_A]) == 1 and _hafiza_sayisi(ids[TEL_B]) == 1
    satir = c.execute("SELECT ozet_hmac, neden, yontem, silinen_turler_json FROM silme_defteri").fetchall()
    assert satir == [("sahipsiz_hafiza", "pilot_oncesi_temizlik", "betik", '{"kullanici_hafizasi": 2}')]


def test_belirsiz_hafiza_bayraksiz_silinmez(sahipsiz_kayitli):
    from scripts.hesap_toplu_sil import sahipsiz_rapor, uygula

    c, _ = sahipsiz_kayitli
    uygula(c, [], "pilot_oncesi_temizlik", onay="SIL 0 HESAP", sahipsiz=True)
    assert sahipsiz_rapor(c) == {"eski_bicim": 0, "belirsiz": 1}


def test_apply_sahipsiz_bayragi_olmadan_eski_biçimliye_dokunmaz(sahipsiz_kayitli):
    from scripts.hesap_toplu_sil import uygula

    c, ids = sahipsiz_kayitli
    uygula(c, [anonymize_account(ids[TEL_A])[:8]], "pilot_oncesi_temizlik", onay="SIL 1 HESAP")
    assert len(_kol().get(where={"kullanici_id": "eski-id-1"}, include=[])["ids"]) == 1


# --- API yolu deftere yazar ---------------------------------------------------------------------------------------

def test_api_hesap_silme_deftere_yazar(client, monkeypatch, test_db_path):
    monkeypatch.setattr("src.routers.privacy.delete_account_memory", lambda *_a, **_k: 0)
    r = client.post("/api/register", json={"telefon": "5559000099", "kullanici_adi": "Api Silme", "sifre": "123456"})
    assert r.status_code == 200
    with sqlite3.connect(test_db_path) as c:
        aid = kimlik_cozumle(c, "5559000099")
    cevap = client.request("DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"})
    assert cevap.status_code == 200
    with sqlite3.connect(test_db_path) as c:
        satir = c.execute("SELECT ozet_hmac, neden, yontem, silinen_turler_json FROM silme_defteri").fetchone()
    assert satir[0] == anonymize_account(aid)
    assert satir[1:3] == ("kullanici_istegi", "api")
    assert json.loads(satir[3])["profiles"] == 1
    assert "5559000099" not in " ".join(map(str, satir)) and "Api Silme" not in " ".join(map(str, satir))
