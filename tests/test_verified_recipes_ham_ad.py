"""Tarif filtresi ham malzeme metnini de kontrol eder (Madde 0.2 / A2).

Depodaki her malzeme iki ada sahip: `ham_ad` (tarifte yazan özgün metin) ve `ad`
(kataloğa eşlemek için sadeleştirilmiş biçim). Filtre yalnız `ad`'ı okuduğu sürece
sadeleştirme bir kısıtı gizleyebiliyordu: "bal veya elma konsantresi" → "elma".

Kontrol artık `ham_ad ∪ ad` üzerinden yapılır, gösterim `ham_ad` ile — yani
`src/quality/nutrition.py` içindeki "sessiz malzeme değiştirme yasağı" ile aynı
doktrin. Gösterim listesi `curebot_tools.tarif_oner` çıktısını da besler.
"""

import json
import sqlite3

import pytest

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.verified_recipes import suz_tarifleri


def _tarif_ekle(db_path, recipe_id, ad, malzemeler, kategori="kahvaltı"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, onaylayan_uzman, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (recipe_id, ad, kategori, json.dumps(malzemeler, ensure_ascii=False), "dyt-test", "2026-09-16T00:00:00Z"),
    )
    conn.commit()
    conn.close()


def _snapshot(*, hastaliklar=(), alerjiler=()):
    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
                      hastaliklar=list(hastaliklar), alerjiler=list(alerjiler))
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


@pytest.fixture()
def hazir_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


def test_ham_ad_gluten_tasiyorsa_tarif_elenir(hazir_db):
    """Sadeleştirilmiş `ad` güvenli görünse bile `ham_ad`'daki buğday tarifi eler."""
    _tarif_ekle(hazir_db, "r-lavas", "Lavaş dürüm",
                [{"ham_ad": "tam buğday lavaş", "ad": "lavaş"}, {"ham_ad": "domates", "ad": "domates"}])

    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot(hastaliklar=["çölyak"]))}

    assert "Lavaş dürüm" not in adlar


def test_hem_ham_ad_hem_ad_glutenliyse_tarif_elenir(hazir_db):
    """Kurucu senaryosu: ham_ad "tam buğday ekmeği", ad "normal ekmek"."""
    _tarif_ekle(hazir_db, "r-ekmek", "Tost",
                [{"ham_ad": "tam buğday ekmeği", "ad": "normal ekmek"}])

    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot(hastaliklar=["çölyak"]))}

    assert "Tost" not in adlar


def test_profil_alerjisi_ham_ad_metninde_geciyorsa_tarif_elenir(hazir_db):
    """"bal" registry'de grup değildir; profil alerjisi ham metinde aranarak yakalanır."""
    _tarif_ekle(hazir_db, "r-bal", "Fit cheesecake",
                [{"ham_ad": "bal veya elma konsantresi", "ad": "elma"}])

    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot(alerjiler=["bal"]))}

    assert "Fit cheesecake" not in adlar


def test_karisik_alerji_degerinde_cozulemeyen_parca_tarifi_eler(hazir_db):
    """Kilit (T1-c): tarif yolu "susam, fındık"ta susamı ham iğneyle zaten yakalıyordu."""
    _tarif_ekle(hazir_db, "r-susam", "Susamlı kraker",
                [{"ham_ad": "susam", "ad": "susam"}, {"ham_ad": "un", "ad": "un"}])
    _tarif_ekle(hazir_db, "r-findik", "Fındıklı kek", [{"ham_ad": "fındık", "ad": "fındık"}])

    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot(alerjiler=["susam, fındık"]))}

    assert "Susamlı kraker" not in adlar
    assert "Fındıklı kek" not in adlar


def test_glutensiz_etiketli_ham_ad_yanlislikla_elenmez(hazir_db):
    """Olumsuzlama eki korunur: "glutensiz yulaf unu" çölyakta elenmemeli."""
    _tarif_ekle(hazir_db, "r-glutensiz", "Tahinli kurabiye",
                [{"ham_ad": "glutensiz yulaf unu", "ad": "glutensiz yulaf"}, {"ham_ad": "tahin", "ad": "tahin"}])

    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot(hastaliklar=["çölyak"]))}

    assert "Tahinli kurabiye" in adlar


def test_gosterilen_malzeme_listesi_ham_adi_kullanir(hazir_db):
    """Kullanıcıya tarifte yazan özgün metin gösterilir; ham_ad yoksa `ad`'a düşer."""
    _tarif_ekle(hazir_db, "r-gosterim", "Yulaf topları",
                [{"ham_ad": "süzme yoğurt", "ad": "yoğurt"}, {"ad": "muz"}, "ceviz"])

    tarif = next(t for t in suz_tarifleri(_snapshot()) if t["ad"] == "Yulaf topları")

    assert tarif["malzemeler"] == ["süzme yoğurt", "muz", "ceviz"]
