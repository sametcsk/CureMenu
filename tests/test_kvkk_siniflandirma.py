"""KVKK Paket A2: şemadaki her tablo sınıflandırılmış; dışa aktarma ve silme bunu uygular."""
from __future__ import annotations

import json

from src.db.core import _ensure_db, get_connection
from src.db.privacy import (
    EXPORT_SIL,
    HARIC,
    KVKK_TABLO_SINIFI,
    SADECE_SIL,
    account_export_db,
    delete_account_relational_db,
)
from src.db.profiles import account_id_cozumle


def _sema_tablolari() -> set[str]:
    _ensure_db()
    with get_connection() as conn:
        return {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }


def test_her_tablo_siniflandirilmis(test_db_path):
    """Kırmızı test: kaydı olmayan yeni bir tablo burada kırılır."""
    siniflandirilmamis = _sema_tablolari() - set(KVKK_TABLO_SINIFI)
    assert not siniflandirilmamis, (
        f"src/db/privacy.py KVKK_TABLO_SINIFI'na eklenmeli: {sorted(siniflandirilmamis)}"
    )


def test_siniflandirma_kaydi_gecerli_ve_gerekceli(test_db_path):
    assert set(KVKK_TABLO_SINIFI) <= _sema_tablolari(), "kayıtta olmayan tablo var"
    for tablo, (sinif, anahtar, gerekce) in KVKK_TABLO_SINIFI.items():
        assert sinif in (EXPORT_SIL, SADECE_SIL, HARIC), tablo
        assert gerekce.strip(), f"{tablo}: gerekçe yok"
        assert (anahtar is not None) == (sinif == EXPORT_SIL), tablo


def test_account_id_tasiyan_tablo_haric_olamaz(test_db_path):
    """`account_id` taşıyan bir tablo 'hariç' sayılamaz: hesaba bağlı veridir."""
    _ensure_db()
    with get_connection() as conn:
        for tablo in _sema_tablolari():
            kolonlar = {r[1] for r in conn.execute(f'PRAGMA table_info("{tablo}")')}
            if "account_id" in kolonlar:
                assert KVKK_TABLO_SINIFI[tablo][0] != HARIC, tablo


def _tohumla(client, telefon: str) -> str:
    from src.db.artifacts import artifact_kaydet
    from src.db.billing import abonelik_kaydet_db, kota_tuket_db
    from src.db.dietitians import (
        DURUM_ONAYLI, danisan_daveti_olustur, danisan_onami_ver, diyetisyen_kaydet,
    )
    from src.db.meal_status import ogun_durumu_kaydet_db
    from src.db.macros import makro_ekle_db
    from src.db.media import media_kaydet

    r = client.post("/api/register", json={"telefon": telefon, "kullanici_adi": "Kvkk Test", "sifre": "123456"})
    assert r.status_code == 200
    acc = account_id_cozumle(telefon)
    artifact_kaydet(telefon, "self", "weekly_plan", '{"plan": "x"}')
    media_kaydet(telefon, "self", "menu_photo", b"\xff\xd8\xff\xe0sahte")
    abonelik_kaydet_db(acc, tier="plus", bitis_at="2030-01-01T00:00:00")
    kota_tuket_db(acc, "chat")
    ogun_durumu_kaydet_db(acc, "kendim", "ref1", 0, "lunch", "yedim", "2026-10-12")
    diyetisyen_kaydet(dietitian_id="dyt_kvkk1", telefon=telefon, ad_soyad="Dyt. Kvkk", dogrulama_durumu=DURUM_ONAYLI, account_id=acc)
    cid = danisan_daveti_olustur("dyt_kvkk1", acc, "self", json.dumps({"alanlar": ["ad"]}), "v1")
    danisan_onami_ver(cid, acc)
    makro_ekle_db(telefon, "self", "2026-01-01", "lunch", kalori=100.0)
    return acc


def test_export_siniflandirmadaki_tum_anahtarlari_tasir(client):
    telefon = "5558222001"
    _tohumla(client, telefon)

    export = account_export_db(telefon)

    for tablo, (sinif, anahtar, _) in KVKK_TABLO_SINIFI.items():
        if sinif == EXPORT_SIL:
            assert anahtar in export, f"{tablo} -> {anahtar} ihraçta yok"
    assert export["saved_artifacts"][0]["data"] == {"plan": "x"}
    assert export["dietitian_consents"][0]["riza_kapsami"] == {"alanlar": ["ad"]}
    assert export["dietitian_consents"][0]["riza_durumu"] == "granted"
    assert export["dietitian_profile"]["ad_soyad"] == "Dyt. Kvkk"
    assert export["daily_macros"][0]["kalori"] == 100.0
    assert export["meal_status"][0]["durum"] == "yedim"
    media = export["media_assets"][0]
    assert media["media_type"] == "menu_photo" and media["byte_size"] > 0
    assert "data" not in media


def test_silme_account_id_tasiyan_tum_tablolari_bosaltir(client):
    telefon = "5558222002"
    acc = _tohumla(client, telefon)

    sonuc = delete_account_relational_db(telefon)

    for tablo in ("saved_artifacts", "media_assets", "dietitian_clients", "dietitians", "meal_status",
                  "users_premium", "user_quotas", "profiles"):
        assert sonuc[tablo] >= 1, tablo
    _ensure_db()
    with get_connection() as conn:
        for tablo, (sinif, _, _) in KVKK_TABLO_SINIFI.items():
            kolonlar = {r[1] for r in conn.execute(f'PRAGMA table_info("{tablo}")')}
            if sinif in (EXPORT_SIL, SADECE_SIL) and "account_id" in kolonlar:
                kalan = conn.execute(f'SELECT COUNT(*) FROM "{tablo}" WHERE account_id = ?', (acc,)).fetchone()[0]
                assert kalan == 0, f"{tablo}: {kalan} satır kaldı"


def test_medya_dosyasi_yalniz_sahibine_verilir(client):
    _tohumla(client, "5558222003")
    export = client.get("/api/account/export").json()
    yol = export["media_assets"][0]["indirme_yolu"]

    ok = client.get(yol)
    assert ok.status_code == 200 and ok.content == b"\xff\xd8\xff\xe0sahte"

    client.cookies.clear()
    client.post("/api/register", json={"telefon": "5558222004", "kullanici_adi": "Baska Kisi", "sifre": "123456"})
    assert client.get(yol).status_code == 404


def test_hesap_silme_llm_usage_satirlarini_siler(client):
    """Görev 21b: takma adlı LLM kullanım satırları hesapla birlikte gider; başkasınınki kalır."""
    from src.db.telemetry import llm_usage_hesap_sil_db, llm_usage_kaydet
    from src.llm_telemetry import anonymize_account

    telefon, baska = "5558222003", "5558222004"
    base = {"ts": "2026-10-01T00:00:00", "feature": "curebot", "model": "m"}
    llm_usage_kaydet({**base, "anon_user_id": anonymize_account(telefon)})
    llm_usage_kaydet({**base, "anon_user_id": anonymize_account(telefon)})
    llm_usage_kaydet({**base, "anon_user_id": anonymize_account(baska)})

    assert llm_usage_hesap_sil_db(anonymize_account(telefon)) == 2
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM llm_usage WHERE anon_user_id = ?", (anonymize_account(telefon),)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM llm_usage WHERE anon_user_id = ?", (anonymize_account(baska),)).fetchone()[0] == 1
