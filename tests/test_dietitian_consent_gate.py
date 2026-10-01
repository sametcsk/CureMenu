"""Tests for Faz C: B2B Dietitian Endpoints and KVKK Consent Gate.

Validates the deterministic 9-check consent gate (`danisan_onami_dogrula`: 2 Python guards + 7 SQL clauses),
the anti-enumeration 403 response (`messages.DANISAN_ERISIMI_YOK`),
scope-filtered profile responses, and end-to-end invite/accept/revoke flows.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import sqlite3
import pytest

from src import messages
from src.auth import create_tokens
from src.db.core import _ensure_db, get_connection
from src.db.dietitians import (
    DURUM_BASVURU,
    DURUM_INCELEMEDE,
    DURUM_ONAYLI,
    DURUM_REDDEDILDI,
    danisan_daveti_olustur,
    danisan_onami_dogrula,
    danisan_onami_geri_al_by_consent_id,
    danisan_onami_kaydet,
    danisan_onami_ver,
    danisan_rizalari,
    diyetisyen_by_account_id,
    diyetisyen_danisan_sil,
    diyetisyen_danisanlari,
    diyetisyen_dogrulama_guncelle,
    diyetisyen_kaydet,
    yetkili_durum_mu,
)
from src.db.profiles import profil_kaydet_db
from src.models import AileUyesi, Cinsiyet, KullaniciProfili


def _auth_cookie(kimlik: str) -> dict[str, str]:
    """Generates an access_token cookie for the given identity."""
    access_token, _ = create_tokens(kimlik)
    return {"access_token": access_token}


def _hazirla_kullanici(
    telefon: str, ad: str = "Test Kullanıcı", email: str = None
) -> str:
    """Kullanıcı ve profil oluşturup account_id döndürür."""
    profil = KullaniciProfili()
    profil.ana_kullanici = AileUyesi(
        ad=ad,
        yas=30,
        cinsiyet=Cinsiyet.KADIN,
        boy=168,
        kilo=62.0,
        hastaliklar=["diyabet"],
        alerjiler=["fıstık"],
        ilaclar=["Metformin"],
    )
    profil_kaydet_db(telefon, ad, profil, email=email)
    from src.db.profiles import account_id_cozumle

    return account_id_cozumle(telefon)


def _hazirla_diyetisyen(
    telefon: str,
    ad_soyad: str = "Dyt. Test",
    durum: str = DURUM_ONAYLI,
    aktif: int = 1,
) -> tuple[str, str]:
    """Diyetisyen hesabı ve satırı oluşturup (account_id, dietitian_id) döndürür."""
    account_id = _hazirla_kullanici(telefon, ad=ad_soyad)
    dietitian_id = f"dyt_{telefon[-6:]}"
    diyetisyen_kaydet(
        dietitian_id=dietitian_id,
        telefon=telefon,
        ad_soyad=ad_soyad,
        dogrulama_durumu=durum,
        account_id=account_id,
    )
    if aktif != 1:
        with get_connection() as conn:
            conn.execute(
                "UPDATE dietitians SET aktif = ? WHERE dietitian_id = ?",
                (aktif, dietitian_id),
            )
            conn.commit()
    return account_id, dietitian_id


# ============================================================================
# 1. DB KAPI MATRİSİ: `danisan_onami_dogrula` 7 Koşul Testleri
# ============================================================================


def test_kapi_multi_hedef_ve_aile_uyesi_python_guard_ile_reddedilir(test_db_path):
    """Python Guard 1: 'multi:', 'member:...' ve 'tum_aile' hedefleri doğrudan None döner."""
    _, did = _hazirla_diyetisyen("5551110001", durum=DURUM_ONAYLI)
    cid = _hazirla_kullanici("5552220001", ad="Danışan 1")

    # 'multi:' doğrudan None döner
    assert danisan_onami_dogrula(did, cid, "multi:a+b") is None
    # Aile üyesi ('member:...') doğrudan None döner (v1 single-target sınırı)
    assert danisan_onami_dogrula(did, cid, "member:cocuk") is None
    assert danisan_onami_dogrula(did, cid, "member:anne") is None
    assert danisan_onami_dogrula(did, cid, "tum_aile") is None


def test_kapi_diyetisyen_id_uyusmazliginda_none_doner(test_db_path):
    """Koşul 2: Başka diyetisyenin ID'si ile sorgulanırsa None döner."""
    _, did1 = _hazirla_diyetisyen("5551110002", durum=DURUM_ONAYLI)
    _, did2 = _hazirla_diyetisyen("5551110003", durum=DURUM_ONAYLI)
    cid = _hazirla_kullanici("5552220002", ad="Danışan 2")

    consent_id = danisan_daveti_olustur(
        did1, cid, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, cid)

    # did1 için geçerli, did2 için None
    assert danisan_onami_dogrula(did1, cid, "self") is not None
    assert danisan_onami_dogrula(did2, cid, "self") is None


def test_kapi_danisan_account_id_uyusmazliginda_none_doner(test_db_path):
    """Koşul 3: Yanlış danışan account_id ile sorgulanırsa None döner."""
    _, did = _hazirla_diyetisyen("5551110004", durum=DURUM_ONAYLI)
    cid1 = _hazirla_kullanici("5552220003", ad="Danışan 3")
    cid2 = _hazirla_kullanici("5552220004", ad="Danışan 4")

    consent_id = danisan_daveti_olustur(
        did, cid1, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, cid1)

    assert danisan_onami_dogrula(did, cid1, "self") is not None
    assert danisan_onami_dogrula(did, cid2, "self") is None


def test_kapi_target_key_uyusmazliginda_none_doner(test_db_path):
    """Koşul 4: target_key eşleşmezse None döner."""
    _, did = _hazirla_diyetisyen("5551110005", durum=DURUM_ONAYLI)
    cid = _hazirla_kullanici("5552220005", ad="Danışan 5")

    consent_id = danisan_daveti_olustur(
        did, cid, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, cid)

    assert danisan_onami_dogrula(did, cid, "self") is not None
    assert danisan_onami_dogrula(did, cid, "aile_1") is None


def test_kapi_riza_durumu_pending_veya_revoked_ise_none_doner(test_db_path):
    """Koşul 5: riza_durumu 'granted' değilse (pending veya revoked) None döner."""
    _, did = _hazirla_diyetisyen("5551110006", durum=DURUM_ONAYLI)
    cid = _hazirla_kullanici("5552220006", ad="Danışan 6")

    # Pending iken
    consent_id = danisan_daveti_olustur(
        did, cid, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    assert danisan_onami_dogrula(did, cid, "self") is None

    # Granted yapılınca
    danisan_onami_ver(consent_id, cid)
    assert danisan_onami_dogrula(did, cid, "self") is not None

    # Revoked yapılınca
    danisan_onami_geri_al_by_consent_id(consent_id, cid)
    assert danisan_onami_dogrula(did, cid, "self") is None


def test_kapi_riza_geri_alindi_at_dolu_ise_none_doner(test_db_path):
    """Koşul 6: riza_geri_alindi_at damgalanmışsa kapı açılmaz."""
    _, did = _hazirla_diyetisyen("5551110007", durum=DURUM_ONAYLI)
    cid = _hazirla_kullanici("5552220007", ad="Danışan 7")

    consent_id = danisan_daveti_olustur(
        did, cid, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, cid)
    assert danisan_onami_dogrula(did, cid, "self") is not None

    # Manuel olarak geri alındı damgası
    with get_connection() as conn:
        conn.execute(
            "UPDATE dietitian_clients SET riza_geri_alindi_at = ? WHERE consent_id = ?",
            (datetime.now().isoformat(), consent_id),
        )
        conn.commit()

    assert danisan_onami_dogrula(did, cid, "self") is None


def test_kapi_suresi_dolmus_onam_none_doner(test_db_path):
    """Koşul 7: riza_bitis_at geçmişte ise süresi dolmuş kabul edilir."""
    _, did = _hazirla_diyetisyen("5551110008", durum=DURUM_ONAYLI)
    cid = _hazirla_kullanici("5552220008", ad="Danışan 8")

    gecmis_tarih = (datetime.now() - timedelta(days=1)).isoformat()
    consent_id = danisan_daveti_olustur(
        did,
        cid,
        "self",
        json.dumps({"alanlar": ["hastaliklar"]}),
        "v1",
        riza_bitis_at=gecmis_tarih,
    )
    danisan_onami_ver(consent_id, cid)

    # Süresi geçmiş olduğu için None
    assert danisan_onami_dogrula(did, cid, "self") is None

    # Gelecek tarihli olsaydı geçerli olacaktı
    gelecek_tarih = (datetime.now() + timedelta(days=30)).isoformat()
    consent_id2 = danisan_daveti_olustur(
        did,
        cid,
        "self",
        json.dumps({"alanlar": ["hastaliklar"]}),
        "v1",
        riza_bitis_at=gelecek_tarih,
    )
    danisan_onami_ver(consent_id2, cid)
    assert danisan_onami_dogrula(did, cid, "self") is not None


def test_kapi_askiya_alinan_diyetisyen_icin_none_doner(test_db_path):
    """Koşul 8: Diyetisyenin aktif = 0 olması kapıyı kapatır."""
    _, did = _hazirla_diyetisyen("5551110009", durum=DURUM_ONAYLI, aktif=1)
    cid = _hazirla_kullanici("5552220009", ad="Danışan 9")

    consent_id = danisan_daveti_olustur(
        did, cid, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, cid)
    assert danisan_onami_dogrula(did, cid, "self") is not None

    # Diyetisyeni askıya al (aktif = 0)
    with get_connection() as conn:
        conn.execute("UPDATE dietitians SET aktif = 0 WHERE dietitian_id = ?", (did,))
        conn.commit()

    assert danisan_onami_dogrula(did, cid, "self") is None


def test_kapi_onaysiz_diyetisyen_icin_none_doner(test_db_path):
    """Koşul 9: Diyetisyen dogrulama_durumu != 'verified' ise kapı açılmaz."""
    _, did = _hazirla_diyetisyen("5551110010", durum=DURUM_BASVURU)
    cid = _hazirla_kullanici("5552220010", ad="Danışan 10")

    consent_id = danisan_daveti_olustur(
        did, cid, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, cid)

    # pending iken kapalı
    assert danisan_onami_dogrula(did, cid, "self") is None

    # pending_review iken kapalı
    with get_connection() as conn:
        conn.execute(
            "UPDATE dietitians SET dogrulama_durumu = ? WHERE dietitian_id = ?",
            (DURUM_INCELEMEDE, did),
        )
        conn.commit()
    assert danisan_onami_dogrula(did, cid, "self") is None

    # rejected iken kapalı
    with get_connection() as conn:
        conn.execute(
            "UPDATE dietitians SET dogrulama_durumu = ? WHERE dietitian_id = ?",
            (DURUM_REDDEDILDI, did),
        )
        conn.commit()
    assert danisan_onami_dogrula(did, cid, "self") is None

    # verified olunca AÇIK
    with get_connection() as conn:
        conn.execute(
            "UPDATE dietitians SET dogrulama_durumu = ? WHERE dietitian_id = ?",
            (DURUM_ONAYLI, did),
        )
        conn.commit()
    sonuc = danisan_onami_dogrula(did, cid, "self")
    assert sonuc is not None
    assert sonuc["consent_id"] == consent_id


# ============================================================================
# 2. HTTP B2B ENDPOINTS: /api/dietitians/* & Rıza Akışları
# ============================================================================


def test_diyetisyen_kayit_ve_me_endpointleri(client, test_db_path):
    """POST /api/dietitians/register ve GET /api/dietitians/me akışı."""
    _hazirla_kullanici("5553330001", ad="Ahmet Dyt")
    cookies = _auth_cookie("5553330001")

    # Başlangıçta diyetisyen değil
    res_me_before = client.get("/api/dietitians/me", cookies=cookies)
    assert res_me_before.status_code == 403
    assert res_me_before.json()["detail"] == messages.DIYETISYEN_DEGIL

    # Kayıt ol
    res_reg = client.post(
        "/api/dietitians/register",
        json={"ad_soyad": "Dyt. Ahmet Kaya"},
        cookies=cookies,
    )
    assert res_reg.status_code == 200
    data = res_reg.json()
    assert data["success"] is True
    assert data["dogrulama_durumu"] == DURUM_BASVURU
    assert "dietitian_id" in data

    # Tekrar kayıt olmaya çalışırsa 409
    res_reg2 = client.post(
        "/api/dietitians/register",
        json={"ad_soyad": "Dyt. Ahmet Kaya Tekrar"},
        cookies=cookies,
    )
    assert res_reg2.status_code == 409

    # Şimdi /me 200 döner
    res_me_after = client.get("/api/dietitians/me", cookies=cookies)
    assert res_me_after.status_code == 200
    me_data = res_me_after.json()
    assert me_data["ad_soyad"] == "Dyt. Ahmet Kaya"
    assert me_data["dogrulama_durumu"] == DURUM_BASVURU
    assert me_data["yetkili"] is False


def test_onaysiz_diyetisyen_davet_ve_liste_goremez(client, test_db_path):
    """Doğrulanmamış (pending) diyetisyen davet oluşturamaz ve danışan listeleyemez."""
    _hazirla_kullanici("5553330002", ad="Bekleyen Dyt")
    cookies = _auth_cookie("5553330002")

    client.post(
        "/api/dietitians/register",
        json={"ad_soyad": "Dyt. Bekleyen"},
        cookies=cookies,
    )

    # Davet atamaz -> 403
    res_inv = client.post(
        "/api/dietitians/clients/invite",
        json={
            "kimlik": "5559990001",
            "alanlar": ["hastaliklar"],
        },
        cookies=cookies,
    )
    assert res_inv.status_code == 403

    # Danışan listeleyemez -> 403
    res_list = client.get("/api/dietitians/clients", cookies=cookies)
    assert res_list.status_code == 403


def test_davet_olusturma_ve_danisan_kabul_akisi(client, test_db_path):
    """Diyetisyen davet oluşturur, danışan kabul eder, profil erişimi açılır."""
    dyt_acc, did = _hazirla_diyetisyen(
        "5553330003", ad_soyad="Dyt. Onaylı", durum=DURUM_ONAYLI
    )
    client_acc = _hazirla_kullanici("5554440001", ad="Danışan Fatma")

    dyt_cookies = _auth_cookie("5553330003")
    client_cookies = _auth_cookie("5554440001")

    # 1. Diyetisyen davet oluşturur (POST /api/dietitians/clients/invite)
    res_inv = client.post(
        "/api/dietitians/clients/invite",
        json={
            "kimlik": "5554440001",
            "target_key": "self",
            "alanlar": ["hastaliklar", "alerjiler"],
            "riza_metni_versiyonu": "kvkk_v1",
            "sure_gun": 90,
        },
        cookies=dyt_cookies,
    )
    assert res_inv.status_code == 202
    inv_data = res_inv.json()
    assert inv_data["success"] is True
    consent_id = inv_data["consent_id"]
    assert consent_id

    # Henüz kabul edilmedi; profil erişimi 403 olmalı
    res_prof_before = client.get(
        f"/api/dietitians/clients/{client_acc}/profile",
        cookies=dyt_cookies,
    )
    assert res_prof_before.status_code == 403
    assert res_prof_before.json()["detail"] == messages.DANISAN_ERISIMI_YOK

    # 2. Danışan bekleyen davetleri görür (GET /api/me/consents)
    res_consents = client.get("/api/me/consents", cookies=client_cookies)
    assert res_consents.status_code == 200
    consents_list = res_consents.json()["consents"]
    assert len(consents_list) == 1
    assert consents_list[0]["consent_id"] == consent_id
    assert consents_list[0]["riza_durumu"] == "pending"

    # 3. Danışan daveti kabul eder (POST /api/me/consents/{consent_id}/accept)
    res_accept = client.post(
        f"/api/me/consents/{consent_id}/accept",
        cookies=client_cookies,
    )
    assert res_accept.status_code == 200
    assert res_accept.json()["riza_durumu"] == "granted"

    # 4. Diyetisyen danışan listesinde görür (GET /api/dietitians/clients)
    res_clients = client.get("/api/dietitians/clients", cookies=dyt_cookies)
    assert res_clients.status_code == 200
    clients_list = res_clients.json()["clients"]
    assert len(clients_list) == 1
    assert clients_list[0]["account_id"] == client_acc

    # 5. Diyetisyen danışan profiline erişir (Kapsam Filtreleme Testi!)
    res_prof_after = client.get(
        f"/api/dietitians/clients/{client_acc}/profile",
        cookies=dyt_cookies,
    )
    assert res_prof_after.status_code == 200
    prof_data = res_prof_after.json()["profile"]

    # İstenen alanlar var
    assert "hastaliklar" in prof_data
    assert "alerjiler" in prof_data
    assert prof_data["hastaliklar"] == ["diyabet"]
    assert prof_data["alerjiler"] == ["fıstık"]

    # İstenmeyen/kapsam dışı alanlar (ilaclar) filtrelenmiş / çıkarılmış olmalı!
    assert "ilaclar" not in prof_data or prof_data.get("ilaclar") is None


def test_anti_enumeration_ve_sabit_403_cevabi(client, test_db_path):
    """Tüm yetkisiz/bulunamayan profil istekleri AYNI sabit 403 mesajını döner."""
    _, did = _hazirla_diyetisyen(
        "5553330004", ad_soyad="Dyt. Güvenlik", durum=DURUM_ONAYLI
    )
    cookies = _auth_cookie("5553330004")

    # Var olmayan bir account_id
    res_fake = client.get(
        "/api/dietitians/clients/acc_nonexistent_12345/profile",
        cookies=cookies,
    )
    assert res_fake.status_code == 403
    assert res_fake.json()["detail"] == messages.DANISAN_ERISIMI_YOK

    # Var olan ama rızası olmayan bir account_id
    real_client_acc = _hazirla_kullanici("5554440002", ad="Yabancı Danışan")
    res_unauth = client.get(
        f"/api/dietitians/clients/{real_client_acc}/profile",
        cookies=cookies,
    )
    assert res_unauth.status_code == 403
    assert res_unauth.json()["detail"] == messages.DANISAN_ERISIMI_YOK

    # Yanıtların hata metni harfi harfine aynıdır
    assert res_fake.json() == res_unauth.json()


def test_danisan_onami_iptal_edince_erisim_aninda_kesilir(client, test_db_path):
    """POST /api/me/consents/{consent_id}/revoke çağrıldığında erişim anında kesilir."""
    dyt_acc, did = _hazirla_diyetisyen(
        "5553330005", ad_soyad="Dyt. İptal Test", durum=DURUM_ONAYLI
    )
    client_acc = _hazirla_kullanici("5554440003", ad="Danışan İptalci")

    dyt_cookies = _auth_cookie("5553330005")
    client_cookies = _auth_cookie("5554440003")

    consent_id = danisan_daveti_olustur(
        did, client_acc, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, client_acc)

    # Erişim açık
    res1 = client.get(
        f"/api/dietitians/clients/{client_acc}/profile", cookies=dyt_cookies
    )
    assert res1.status_code == 200

    # Danışan onamı geri alır
    res_revoke = client.post(
        f"/api/me/consents/{consent_id}/revoke", cookies=client_cookies
    )
    assert res_revoke.status_code == 200
    assert res_revoke.json()["riza_durumu"] == "revoked"

    # Erişim anında 403 olur
    res2 = client.get(
        f"/api/dietitians/clients/{client_acc}/profile", cookies=dyt_cookies
    )
    assert res2.status_code == 403
    assert res2.json()["detail"] == messages.DANISAN_ERISIMI_YOK


def test_diyetisyen_danisani_silince_erisim_kesilir(client, test_db_path):
    """DELETE /api/dietitians/clients/{client_account_id} çağrıldığında onam revoked olur."""
    dyt_acc, did = _hazirla_diyetisyen(
        "5553330006", ad_soyad="Dyt. Silici", durum=DURUM_ONAYLI
    )
    client_acc = _hazirla_kullanici("5554440004", ad="Silinecek Danışan")

    dyt_cookies = _auth_cookie("5553330006")
    consent_id = danisan_daveti_olustur(
        did, client_acc, "self", json.dumps({"alanlar": ["hastaliklar"]}), "v1"
    )
    danisan_onami_ver(consent_id, client_acc)

    # Diyetisyen danışanı siler
    res_del = client.delete(
        f"/api/dietitians/clients/{client_acc}", cookies=dyt_cookies
    )
    assert res_del.status_code == 200
    assert res_del.json()["success"] is True

    # Profil erişimi 403
    res_prof = client.get(
        f"/api/dietitians/clients/{client_acc}/profile", cookies=dyt_cookies
    )
    assert res_prof.status_code == 403


def test_davet_wildcard_alan_ve_multi_hedef_reddedilir(client, test_db_path):
    """Davette wildcard '*' veya 'multi:' hedefler 422 ile reddedilir."""
    dyt_acc, did = _hazirla_diyetisyen(
        "5553330007", ad_soyad="Dyt. Validasyon", durum=DURUM_ONAYLI
    )
    dyt_cookies = _auth_cookie("5553330007")

    # Wildcard '*' içeren liste
    res1 = client.post(
        "/api/dietitians/clients/invite",
        json={
            "kimlik": "5559998877",
            "alanlar": ["*"],
        },
        cookies=dyt_cookies,
    )
    assert res1.status_code == 422

    # multi: hedefi
    res2 = client.post(
        "/api/dietitians/clients/invite",
        json={
            "kimlik": "5559998877",
            "target_key": "multi:a+b",
            "alanlar": ["hastaliklar"],
        },
        cookies=dyt_cookies,
    )
    assert res2.status_code == 422

    # Aile üyesi hedefi (v1 kapsam dışı -> 422)
    res_aile = client.post(
        "/api/dietitians/clients/invite",
        json={
            "kimlik": "5559998877",
            "target_key": "member:cocuk",
            "alanlar": ["hastaliklar"],
        },
        cookies=dyt_cookies,
    )
    assert res_aile.status_code == 422
    assert "v1'de yalnızca ana kullanıcı" in res_aile.json()["detail"]

    # Boş alan listesi
    res3 = client.post(
        "/api/dietitians/clients/invite",
        json={
            "kimlik": "5559998877",
            "alanlar": [],
        },
        cookies=dyt_cookies,
    )
    assert res3.status_code == 422


# ============================================================================
# KVKK Paket A1: diyetisyen yanıtları rıza kapsamı izin listesinden kurulur
# ============================================================================


def _rizali_danisan(client, dyt_tel: str, danisan_tel: str, alanlar: list[str]):
    _hazirla_diyetisyen(dyt_tel, ad_soyad="Dyt. Kapsam", durum=DURUM_ONAYLI)
    client_acc = _hazirla_kullanici(danisan_tel, ad="Danışan Kapsam")
    dyt_cookies = _auth_cookie(dyt_tel)
    res = client.post(
        "/api/dietitians/clients/invite",
        json={"kimlik": danisan_tel, "alanlar": alanlar},
        cookies=dyt_cookies,
    )
    consent_id = res.json()["consent_id"]
    client.post(f"/api/me/consents/{consent_id}/accept", cookies=_auth_cookie(danisan_tel))
    return client_acc, dyt_cookies


def test_danisan_listesi_kapsam_disi_alan_ve_telefon_donmez(client, test_db_path):
    """Kırmızı test: kapsamda olmayan hiçbir alan (telefon, kullanıcı adı) listede yer almaz."""
    from src.routers.dietitians import LISTE_SABIT_ALANLAR

    _, cookies = _rizali_danisan(client, "5553330101", "5554440101", ["hastaliklar"])

    res = client.get("/api/dietitians/clients", cookies=cookies)

    assert res.status_code == 200
    kayit = res.json()["clients"][0]
    assert set(kayit) <= set(LISTE_SABIT_ALANLAR) | {"kapsam"}
    assert "telefon" not in kayit and "kullanici_adi" not in kayit
    assert "5554440101" not in res.text
    assert "Danışan Kapsam" not in res.text


def test_danisan_listesi_ad_kapsami_verilince_kullanici_adi_doner(client, test_db_path):
    _, cookies = _rizali_danisan(client, "5553330102", "5554440102", ["ad"])

    kayit = client.get("/api/dietitians/clients", cookies=cookies).json()["clients"][0]

    assert kayit["kullanici_adi"]
    assert "telefon" not in kayit
    assert "5554440102" not in str(kayit)


def test_hedef_ve_ogun_uclari_hedef_kapsami_olmadan_kapali(client, test_db_path):
    acc, cookies = _rizali_danisan(client, "5553330103", "5554440103", ["hastaliklar"])

    for yol in ("goal", "meal-status"):
        res = client.get(f"/api/dietitians/clients/{acc}/{yol}", cookies=cookies)
        assert res.status_code == 403
        # Rıza geçerli, yalnız `hedef` kapsamı yok: kapalı kalır, neden söylenir.
        assert res.json()["detail"] == messages.DANISAN_BILGI_PAYLASMADI
    res = client.post(
        f"/api/dietitians/clients/{acc}/goal/approve",
        json={"beklenen_hedef_kcal": 1500},
        cookies=cookies,
    )
    assert res.status_code == 403
