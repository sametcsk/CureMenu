"""Faz B — diyetisyen diploma yükleme ve doğrulama durumu makinesi.

Bu dosyanın tek bir tezi var: **yetkiyi yalnızca bir insan verebilir.** Diploma
yükleme yolu bir belgeyi kayda geçirir ve diyetisyeni `pending_review`'a koyar;
`verified` yazabilen hiçbir HTTP yolu yoktur ve olmamalıdır. Testlerin yarısı
kabul yolunu, yarısı bu sınırın delinemediğini ölçüyor.
"""
import base64
import hashlib
import sqlite3

import cv2
import numpy as np
import pytest

from src.db.dietitians import diyetisyen_getir, diyetisyen_kaydet


TELEFON = "5557220001"
DIETITIAN_ID = "diy-test-0001"


def _kayit(client, telefon: str = TELEFON, password: str = "123456"):
    """Diyetisyenin tüketici hesabı: oturumu bu hesap taşır."""
    response = client.post(
        "/api/register",
        json={"telefon": telefon, "kullanici_adi": "Diyetisyen Test", "sifre": password},
    )
    assert response.status_code == 200, response.text
    return response


def _diyetisyen(telefon: str = TELEFON, durum: str = "pending", dietitian_id: str = DIETITIAN_ID):
    diyetisyen_kaydet(dietitian_id, telefon, "Test Diyetisyen", dogrulama_durumu=durum)
    return dietitian_id


def _gorsel_baytlari(uzanti: str, boyut: int = 8) -> bytes:
    """Küçük, gerçekten çözülebilir bir görüntü üretir (sihirli baytlar dahil)."""
    image = np.zeros((boyut, boyut, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(uzanti, image)
    assert ok
    return encoded.tobytes()


def _veri_urisi(mime: str, data: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def _yukle(client, veri_uri: str, **ekstra):
    return client.post(
        "/api/dietitians/diploma-upload", json={"diploma_base64": veri_uri, **ekstra}
    )


def _durum_ve_hash(test_db_path: str, dietitian_id: str = DIETITIAN_ID) -> tuple[str, str]:
    with sqlite3.connect(test_db_path) as connection:
        row = connection.execute(
            "SELECT dogrulama_durumu, diploma_hash FROM dietitians WHERE dietitian_id = ?",
            (dietitian_id,),
        ).fetchone()
    assert row is not None, "diyetisyen satiri yok"
    return row[0], row[1]


# --------------------------------------------------------------------------
# Kabul yolu
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "uzanti,mime", [(".jpg", "image/jpeg"), (".png", "image/png"), (".webp", "image/webp")]
)
def test_gecerli_diploma_kabul_edilir_ve_durum_pending_review_olur(
    client, test_db_path, uzanti, mime
):
    """JPEG/PNG/WebP kabul edilir; yükleme yetki vermez, yalnızca sıraya koyar."""
    _kayit(client)
    _diyetisyen()
    data = _gorsel_baytlari(uzanti)

    response = _yukle(client, _veri_urisi(mime, data))

    assert response.status_code == 200, response.text
    assert response.json()["dogrulama_durumu"] == "pending_review"
    durum, _ = _durum_ve_hash(test_db_path)
    assert durum == "pending_review"


def test_diploma_sha256_ozeti_dietitians_satirina_yazilir(client, test_db_path):
    """Özet, incelemeyi yapan insanın elindeki dosyanın aynısı olduğunun kanıtıdır."""
    _kayit(client)
    _diyetisyen()
    data = _gorsel_baytlari(".png")

    response = _yukle(client, _veri_urisi("image/png", data))

    assert response.status_code == 200, response.text
    _, saklanan_hash = _durum_ve_hash(test_db_path)
    assert saklanan_hash == hashlib.sha256(data).hexdigest()


def test_diploma_blobu_diyetisyene_ozel_hedef_anahtariyla_saklanir(client, test_db_path):
    """`dietitian:<id>` hedefi, diplomayı kullanıcının menü/lab görüntülerinden ayırır.

    Aynı hesabın `self` hedefindeki medyasıyla çakışsaydı, bir menü fotoğrafı
    yüklemek diplomayı sessizce ezebilirdi (`media_assets` UNIQUE anahtarı
    `(account_id, target_key, media_type)`).
    """
    _kayit(client)
    _diyetisyen()
    data = _gorsel_baytlari(".jpg")

    assert _yukle(client, _veri_urisi("image/jpeg", data)).status_code == 200

    with sqlite3.connect(test_db_path) as connection:
        row = connection.execute(
            "SELECT media_type, byte_size FROM media_assets WHERE target_key = ?",
            (f"dietitian:{DIETITIAN_ID}",),
        ).fetchone()
    assert row is not None, "diploma BLOB'u yazilmamis"
    assert row[0] == "diploma"
    assert row[1] == len(data)


# --------------------------------------------------------------------------
# Reddedilen yükler — sıkı `scanner` yolu
# --------------------------------------------------------------------------


def test_sahte_mime_basligi_reddedilir(client, test_db_path):
    """Beyan edilen tür ile sihirli baytlar uyuşmuyorsa yük reddedilir.

    Zayıf yol (`routers/media.py::_decode`) `content_type`'ı istemcinin sözüne
    bakarak kabul ediyor. Diploma **sıkı** yolu kullanır: PNG olduğunu söyleyen
    bir JPEG buradan geçemez.
    """
    _kayit(client)
    _diyetisyen()
    jpeg = _gorsel_baytlari(".jpg")

    response = _yukle(client, _veri_urisi("image/png", jpeg))

    assert response.status_code == 422, response.text
    assert _durum_ve_hash(test_db_path) == ("pending", None)


def test_gorsel_olmayan_yuk_reddedilir(client, test_db_path):
    """Görüntü olarak çözülemeyen bayt dizisi diploma değildir."""
    _kayit(client)
    _diyetisyen()
    sahte = base64.b64encode(b"bu bir metin, goruntu degil").decode("ascii")

    response = _yukle(client, f"data:image/jpeg;base64,{sahte}")

    assert response.status_code == 422, response.text
    assert _durum_ve_hash(test_db_path) == ("pending", None)


def test_iki_mb_ustu_diploma_reddedilir(client, test_db_path):
    """Diploma sınırı (`MAX_DIPLOMA_BYTES`) `scanner`'ın 5 MB'ından daha dardır.

    Görüntü tamamen geçerlidir: reddin tek sebebi ürünün kendi sınırıdır.
    Sınır DB'yi büyütmeye karşı bilinçli bir korumadır (plan §2: ~200 MB tavan).
    """
    from src.routers.dietitians import MAX_DIPLOMA_BYTES

    _kayit(client)
    _diyetisyen()
    gurultu = np.random.randint(0, 256, (1000, 1000, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", gurultu)
    assert ok
    data = encoded.tobytes()
    # Testin kendi öncülü: yük gerçekten ürün sınırının üstünde ama `scanner`'ın
    # sınırının altında olmalı, yoksa bu test yanlış şeyi ölçer.
    assert MAX_DIPLOMA_BYTES < len(data) < 5 * 1024 * 1024

    response = _yukle(client, _veri_urisi("image/png", data))

    assert response.status_code == 422, response.text
    assert _durum_ve_hash(test_db_path) == ("pending", None)


# --------------------------------------------------------------------------
# Yetki sınırı — `verified` yazan HTTP yolu yok
# --------------------------------------------------------------------------


def test_istek_govdesindeki_durum_alani_yok_sayilir(client, test_db_path):
    """Gövdeye `verified` koymak hiçbir şeyi değiştirmez.

    Router her zaman sabit `"pending_review"` literalini geçirir; durumu istek
    gövdesinden okuyan bir yol yoktur. Bu test o iddianın davranışsal kanıtıdır.
    """
    _kayit(client)
    _diyetisyen()

    response = _yukle(
        client,
        _veri_urisi("image/png", _gorsel_baytlari(".png")),
        dogrulama_durumu="verified",
        durum="verified",
        verified=True,
    )

    assert response.status_code in (200, 422), response.text
    durum, _ = _durum_ve_hash(test_db_path)
    assert durum == "pending_review", "istek govdesi dogrulama durumunu degistirdi"


def test_router_kaynaginda_verified_literali_gecmez():
    """Yapısal kanıt: yetki veren literal bu dosyada hiç bulunmaz.

    Davranışsal test yalnızca bildiğim alan adlarını dener. Bu test ise router'ın
    `verified` değerini **hiçbir biçimde** yazamayacağını kaynağın kendisinden
    okur; ileride eklenen bir uç nokta bu sınırı sessizce delemez.

    Faz C'nin "doğrulanmamış diyetisyen danışan göremez" kontrolü de bu yüzden
    veri katmanında kalmak zorunda (`src/db/dietitians.py`): `verified`'ın ne
    anlama geldiği tek bir modülde tanımlıdır. Bu test kırmızıya dönerse doğru
    tepki testi gevşetmek değil, karşılaştırmayı veri katmanına taşımaktır.
    """
    from pathlib import Path

    import src.routers.dietitians as router_modulu

    kaynak = Path(router_modulu.__file__).read_text(encoding="utf-8")
    assert "verified" not in kaynak, "router 'verified' yazabiliyor olabilir"


def test_dogrulanmis_diyetisyen_yeniden_yukleyince_yetkisini_kaybeder(client, test_db_path):
    """Onaylanmış belgenin onaylanmamış biriyle sessizce takası engellenir.

    Aksi halde `verified` bir diyetisyen, incelemeden geçmiş diplomayı başka bir
    görüntüyle değiştirip yetkisini koruyabilirdi. Yeni belge = yeni inceleme.
    """
    _kayit(client)
    _diyetisyen(durum="verified")

    response = _yukle(client, _veri_urisi("image/png", _gorsel_baytlari(".png")))

    assert response.status_code == 200, response.text
    durum, _ = _durum_ve_hash(test_db_path)
    assert durum == "pending_review"


def test_diyetisyen_olmayan_hesap_diploma_yukleyemez(client):
    """Oturum tek başına yeterli değil: `dietitians` satırı olmayan hesap 403 alır."""
    _kayit(client)

    response = _yukle(client, _veri_urisi("image/png", _gorsel_baytlari(".png")))

    assert response.status_code == 403, response.text


def test_oturumsuz_istek_401_alir(client):
    response = _yukle(client, _veri_urisi("image/png", _gorsel_baytlari(".png")))

    assert response.status_code == 401, response.text


# --------------------------------------------------------------------------
# Durum makinesi — veri katmanı sözleşmesi
# --------------------------------------------------------------------------


def test_pending_durumundan_dogrudan_verified_a_gecilemez(client):
    """Hiç belge yüklememiş bir diyetisyen onaylanamaz.

    İnsan onayı bir belgeye bakmak demektir; `pending → verified` geçişine izin
    vermek, bakılacak belgesi olmayan birini onaylamaya izin vermek olurdu.
    """
    from src.db.dietitians import diyetisyen_dogrulama_guncelle

    _kayit(client)
    _diyetisyen()

    with pytest.raises(ValueError):
        diyetisyen_dogrulama_guncelle(DIETITIAN_ID, "verified")

    assert diyetisyen_getir(DIETITIAN_ID)["dogrulama_durumu"] == "pending"


def test_allowlist_disindaki_durum_reddedilir(client):
    """Durum kolonu serbest metin değildir; tanınmayan değer yazılmaz."""
    from src.db.dietitians import diyetisyen_dogrulama_guncelle

    _kayit(client)
    _diyetisyen()

    with pytest.raises(ValueError):
        diyetisyen_dogrulama_guncelle(DIETITIAN_ID, "süper-onayli")


def test_insan_onayi_pending_review_uzerinden_verified_yazabilir(client, test_db_path):
    """`scripts/dietitian_verify.py`'nin dayandığı tek meşru geçiş."""
    from src.db.dietitians import diyetisyen_dogrulama_guncelle

    _kayit(client)
    _diyetisyen()
    assert _yukle(client, _veri_urisi("image/png", _gorsel_baytlari(".png"))).status_code == 200

    diyetisyen_dogrulama_guncelle(DIETITIAN_ID, "verified")

    durum, _ = _durum_ve_hash(test_db_path)
    assert durum == "verified"


def test_insan_onayi_pending_review_uzerinden_rejected_yazabilir(client, test_db_path):
    from src.db.dietitians import diyetisyen_dogrulama_guncelle

    _kayit(client)
    _diyetisyen()
    assert _yukle(client, _veri_urisi("image/png", _gorsel_baytlari(".png"))).status_code == 200

    diyetisyen_dogrulama_guncelle(DIETITIAN_ID, "rejected")

    durum, _ = _durum_ve_hash(test_db_path)
    assert durum == "rejected"


def test_reddedilen_diyetisyen_yeniden_yukleyebilir(client, test_db_path):
    """Ret kalıcı bir kapı değildir; düzgün belgeyle yeniden sıraya girilebilir."""
    _kayit(client)
    _diyetisyen(durum="rejected")

    response = _yukle(client, _veri_urisi("image/png", _gorsel_baytlari(".png")))

    assert response.status_code == 200, response.text
    durum, _ = _durum_ve_hash(test_db_path)
    assert durum == "pending_review"


def test_diyetisyen_account_id_ile_bulunur(client):
    """Rol DB'den okunur (JWT `role` claim'inden değil) — askıya alma anında etkili."""
    from src.db.dietitians import diyetisyen_by_account_id
    from src.db.profiles import account_id_cozumle

    _kayit(client)
    _diyetisyen()
    account_id = account_id_cozumle(TELEFON)

    bulunan = diyetisyen_by_account_id(account_id)

    assert bulunan is not None
    assert bulunan["dietitian_id"] == DIETITIAN_ID
    assert diyetisyen_by_account_id("boyle-bir-hesap-yok") is None
