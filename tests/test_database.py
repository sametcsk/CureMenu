from src.models import KullaniciProfili, AileUyesi, Cinsiyet
from src.database import (
    klinik_karar_getir,
    klinik_karar_kaydet,
    klinik_kararlari_getir,
    klinik_kpi_getir,
    profil_getir_db,
    profil_kaydet_db,
)


def test_profil_kayit_ve_getir(test_db_path):
    profil = KullaniciProfili()
    profil.ana_kullanici = AileUyesi(ad="Ayşe", yas=35, cinsiyet=Cinsiyet.KADIN, hastaliklar=["diyabet"])

    profil_kaydet_db("5551234567", "Ayşe K.", profil)
    yuklenen = profil_getir_db("5551234567")

    assert yuklenen is not None
    assert yuklenen.ana_kullanici.ad == "Ayşe"
    assert "diyabet" in yuklenen.ana_kullanici.hastaliklar


def test_bos_kullanici_adi_mevcut_adi_silmez(test_db_path):
    profil = KullaniciProfili()
    profil.ana_kullanici = AileUyesi(ad="Mehmet", yas=40, cinsiyet=Cinsiyet.ERKEK)

    profil_kaydet_db("5559998877", "Mehmet Y.", profil)
    profil_kaydet_db("5559998877", "", profil)

    import sqlite3

    row = sqlite3.connect(test_db_path).execute(
        "SELECT kullanici_adi FROM profiles WHERE telefon = ?", ("5559998877",)
    ).fetchone()

    assert row[0] == "Mehmet Y."


def _profil_yaz(telefon: str, ad: str = "Test") -> None:
    """0007 sonrası kimlik taşıyan tablolara yazmanın ön koşulu: bir profil.

    `daily_macros`, `saved_artifacts`, `media_assets` ve `dietitian_clients`
    `account_id NOT NULL` ile anahtarlı. Profili olmayan bir telefon için yazıcılar
    sessizce kimliksiz satır bırakmak yerine `ValueError` atar, çünkü o satır
    hiçbir okuma yolundan geri gelmez.
    """
    profil = KullaniciProfili()
    profil.ana_kullanici = AileUyesi(ad=ad, yas=30, cinsiyet=Cinsiyet.KADIN)
    profil_kaydet_db(telefon, ad, profil)


def test_klinik_karar_event_zinciri_kaydedilir(test_db_path):
    _profil_yaz("5551230000", "Klinik Test")
    record = {
        "decision_id": "dec_test_1",
        "telefon": "5551230000",
        "kimin_icin": "kendim",
        "request": "Mercimek corbasi uygun mu?",
        "final_answer": "Uygun gorunuyor.",
        "final_action": "TARIF_GETIR",
        "risk_score": 0.15,
        "confidence_score": 0.82,
        "confidence": {"final_score": 0.82, "action": "APPROVE"},
        "component_versions": {"model": "test-model"},
        "citations": [{"source_id": "guideline.pdf"}],
        "events": [
            {"event_type": "ConversationStarted", "component": "api.chat", "status": "ok", "metadata": {}, "created_at": "2026-07-03T00:00:00Z"},
            {"event_type": "RiskClassified", "component": "auditor", "status": "ok", "metadata": {"risk_score": 0.15}, "created_at": "2026-07-03T00:00:01Z"},
        ],
        "created_at": "2026-07-03T00:00:00Z",
        "completed_at": "2026-07-03T00:00:02Z",
    }

    klinik_karar_kaydet(record)
    loaded = klinik_karar_getir("dec_test_1")
    listed = klinik_kararlari_getir("5551230000")

    assert loaded is not None
    assert loaded["decision_id"] == "dec_test_1"
    assert loaded["confidence_data"]["action"] == "APPROVE"
    assert loaded["component_versions"]["model"] == "test-model"
    assert loaded["citations"][0]["source_id"] == "guideline.pdf"
    assert [event["event_type"] for event in loaded["events"]] == [
        "ConversationStarted",
        "RiskClassified",
    ]
    assert listed[0]["decision_id"] == "dec_test_1"

    kpis = klinik_kpi_getir("5551230000")
    assert kpis["total_decisions"] == 1
    assert kpis["average_confidence"] == 0.82
    assert kpis["evidence_coverage_rate"] == 100.0


# --- B2B consent and macro tables -------------------------------------------

def _diyetisyen_ve_onam(telefon="5557770001", target_key="kendim"):
    from src.database import danisan_onami_kaydet, diyetisyen_kaydet

    # Diyetisyenin kendi tüketici profili olmak zorunda değil (`dietitians.account_id`
    # nullable); onamı veren danışanın ise vardır -- onam bir hesaba bağlanır.
    _profil_yaz(telefon, "Danışan")
    diyetisyen_kaydet("dyt-1", "5551110000", "Dyt. Test")
    danisan_onami_kaydet("onam-1", "dyt-1", telefon, target_key, '{"plan": true}', "v1")
    return telefon, target_key


def test_onam_tek_hedef_icindir_multi_anahtar_reddedilir(test_db_path):
    """One signature must never silently cover someone who did not give it."""
    import pytest

    from src.database import danisan_onami_kaydet, diyetisyen_kaydet

    _profil_yaz("5557770001", "Danışan")
    diyetisyen_kaydet("dyt-1", "5551110000", "Dyt. Test")

    # Profil kasten yazıldı: aksi hâlde bu test kimlik eksikliğinden gelen başka bir
    # `ValueError` ile yeşil kalır ve iddia ettiği şeyi hiç sınamaz.
    with pytest.raises(ValueError):
        danisan_onami_kaydet("onam-x", "dyt-1", "5557770001", "multi:a+b", "{}", "v1")


def test_onam_geri_alinca_satir_silinmez_damgalanir(test_db_path):
    """A consent record is an audit trail; revoking it stamps the row, never removes it."""
    import sqlite3

    from src.database import danisan_onami_geri_al, diyetisyen_danisanlari

    telefon, target_key = _diyetisyen_ve_onam()
    assert len(diyetisyen_danisanlari("dyt-1")) == 1

    assert danisan_onami_geri_al("dyt-1", telefon, target_key) == 1

    assert diyetisyen_danisanlari("dyt-1") == []
    row = sqlite3.connect(test_db_path).execute(
        "SELECT riza_durumu, riza_geri_alindi_at FROM dietitian_clients WHERE consent_id = ?",
        ("onam-1",),
    ).fetchone()
    assert row[0] == "revoked"
    assert row[1]


def test_hesap_silme_makro_ve_onam_kayitlarini_da_temizler(test_db_path):
    from src.database import delete_account_relational_db, makro_ekle_db

    telefon, target_key = _diyetisyen_ve_onam()
    makro_ekle_db(telefon, target_key, "2026-09-16", "kahvaltı", kalori=300)
    makro_ekle_db(telefon, target_key, "2026-09-16", "öğle", kalori=500)

    silinen = delete_account_relational_db(telefon)

    assert silinen["daily_macros"] == 2
    assert silinen["dietitian_clients"] == 1


def test_hesap_silme_katalog_verisine_dokunmaz(test_db_path):
    """Recipes, expert rules and dietitian accounts are catalog data, not this person's data."""
    import sqlite3

    from src.database import delete_account_relational_db

    telefon, _ = _diyetisyen_ve_onam()
    delete_account_relational_db(telefon)

    conn = sqlite3.connect(test_db_path)
    assert conn.execute("SELECT COUNT(*) FROM dietitians").fetchone()[0] == 1
    conn.close()


def test_makro_ozeti_gunun_toplamini_ve_ogunlerini_dondurur(test_db_path):
    from src.database import makro_ekle_db, makro_ozeti_db

    _profil_yaz("5557770002", "Makro Test")
    makro_ekle_db("5557770002", "kendim", "2026-09-16", "kahvaltı",
                  kalori=300, protein_g=12, karbonhidrat_g=40, yag_g=8)
    makro_ekle_db("5557770002", "kendim", "2026-09-16", "öğle",
                  kalori=500, protein_g=30, karbonhidrat_g=50, yag_g=15)
    makro_ekle_db("5557770002", "kendim", "2026-09-17", "kahvaltı", kalori=999)

    ozet = makro_ozeti_db("5557770002", "kendim", "2026-09-16")

    assert ozet["kayit_sayisi"] == 2
    assert ozet["toplam_kalori"] == 800
    assert ozet["toplam_protein_g"] == 42
    assert [o["ogun"] for o in ozet["ogunler"]] == ["kahvaltı", "öğle"]
    assert ozet["hesaplanamayan_sayisi"] == 0
    assert ozet["hesaplanamadi_notu"] == ""


def test_makro_ozeti_hesaplanamayan_kaydi_sessizce_sifir_saymaz(test_db_path):
    """kurucu kararı 27.09 B6: kalori=None bir satır toplamda 0 gibi görünse de,
    bunun eksik olduğu ayrı bir sayaç ve Türkçe notla açıkça söylenmeli."""
    from src.database import makro_ekle_db, makro_ozeti_db

    _profil_yaz("5557770003", "Eksik Makro Test")
    makro_ekle_db("5557770003", "kendim", "2026-09-16", "kahvaltı", kalori=300)
    makro_ekle_db("5557770003", "kendim", "2026-09-16", "öğle", kaynak="hesaplanamadi")

    ozet = makro_ozeti_db("5557770003", "kendim", "2026-09-16")

    assert ozet["kayit_sayisi"] == 2
    assert ozet["toplam_kalori"] == 300  # COALESCE(SUM) hâlâ var -- geriye dönük uyumlu
    assert ozet["hesaplanamayan_sayisi"] == 1
    assert "1 öğünün kalorisi hesaplanamadı" in ozet["hesaplanamadi_notu"]


def test_makro_ozeti_sadece_kaloriden_ibaret_kayit_eksik_makrolari_soyler(test_db_path):
    """Bağımsız inceleme MEDIUM-5: kalori biliniyor diye protein/karbonhidrat/yağ
    da hesaplanmış sayılmamalı -- her alan ayrı ayrı eksik olarak sayılıp söylenmeli."""
    from src.database import makro_ekle_db, makro_ozeti_db

    _profil_yaz("5557770004", "Yalniz Kalori Test")
    makro_ekle_db("5557770004", "kendim", "2026-09-16", "kahvaltı", kalori=300, kaynak="kullanici")

    ozet = makro_ozeti_db("5557770004", "kendim", "2026-09-16")

    assert ozet["toplam_kalori"] == 300
    assert ozet["hesaplanamayan_sayisi"] == 0  # kalori alanı biliniyor
    assert ozet["hesaplanamayan_alanlar"]["protein_g"] == 1
    assert ozet["hesaplanamayan_alanlar"]["karbonhidrat_g"] == 1
    assert ozet["hesaplanamayan_alanlar"]["yag_g"] == 1
    assert "proteini hesaplanamadı" in ozet["hesaplanamadi_notu"]
    assert "karbonhidratı hesaplanamadı" in ozet["hesaplanamadi_notu"]
    assert "yağı hesaplanamadı" in ozet["hesaplanamadi_notu"]
    assert "kalorisi hesaplanamadı" not in ozet["hesaplanamadi_notu"]

