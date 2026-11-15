from src.database import profil_getir_db, retention_summary_db


def _register(client, telefon: str, password: str = "123456"):
    response = client.post(
        "/api/register",
        json={"telefon": telefon, "kullanici_adi": "Gizlilik Test", "sifre": password},
    )
    assert response.status_code == 200
    return response


def test_account_export_is_scoped_and_excludes_password_material(client):
    _register(client, "5558111001")

    response = client.get("/api/account/export")

    assert response.status_code == 200
    payload = response.json()
    assert payload["profile"]["telefon"] == "5558111001"
    # Faz 2'de ihraç şekli büyüdü (user_goals / subscription / quotas), sürüm de onunla
    # birlikte arttı: bir KVKK ihracını okuyan taraf şeklin değiştiğini bilmelidir.
    assert payload["schema_version"] == "5"  # 5: consent_history (Görev 21c)
    assert "sifre_hash" not in response.text
    assert "123456" not in response.text


def test_account_export_covers_phase2_tables(client):
    """KVKK ihracı Faz 2 tablolarını kapsamazsa eksik kalır -- bu opsiyonel değil."""
    _register(client, "5558111005")

    payload = client.get("/api/account/export").json()

    for anahtar in ("user_goals", "subscription", "quotas"):
        assert anahtar in payload, f"ihraçta {anahtar} yok"


def test_account_export_omits_payment_provider_refs(client):
    """Ödeme sağlayıcısının opak referansı kullanıcının kendi verisi değildir."""
    from src.db.billing import abonelik_kaydet_db
    from src.db.profiles import account_id_cozumle

    _register(client, "5558111006")
    account_id = account_id_cozumle("5558111006")
    abonelik_kaydet_db(
        account_id,
        tier="plus",
        abonelik_durumu="active",
        bitis_at="2030-01-01T00:00:00",
        iyzico_customer_ref="cus_gizli_123",
        iyzico_subscription_ref="sub_gizli_456",
    )

    response = client.get("/api/account/export")

    assert response.json()["subscription"]["tier"] == "plus"
    assert "cus_gizli_123" not in response.text
    assert "sub_gizli_456" not in response.text


def test_account_delete_requires_password_and_preserves_account_on_memory_failure(client, monkeypatch):
    _register(client, "5558111002")

    wrong_password = client.request(
        "DELETE",
        "/api/account",
        json={"sifre": "wrong-password", "confirmation": "DELETE"},
    )
    assert wrong_password.status_code == 403 and wrong_password.json()["code"] == "sifre_hatali"  # Görev 72 K7a

    def fail_memory_delete(*_args, **_kwargs):
        raise RuntimeError("synthetic chroma failure")

    monkeypatch.setattr("src.routers.privacy.delete_account_memory", fail_memory_delete)
    failed_delete = client.request(
        "DELETE",
        "/api/account",
        json={"sifre": "123456", "confirmation": "DELETE"},
    )

    assert failed_delete.status_code == 503
    assert client.post(
        "/api/login", json={"telefon": "5558111002", "sifre": "123456"}
    ).status_code == 200


def test_account_delete_removes_relational_data_and_clears_session(client, monkeypatch, test_db_path):
    _register(client, "5558111003")
    captured = {}

    def fake_memory_delete(account_id, namespaces):
        captured["account_id"] = account_id
        captured["namespaces"] = namespaces
        return 2

    monkeypatch.setattr("src.routers.privacy.delete_account_memory", fake_memory_delete)
    response = client.request(
        "DELETE",
        "/api/account",
        json={"sifre": "123456", "confirmation": "DELETE"},
    )

    assert response.status_code == 200
    assert response.json()["deleted"]["profiles"] == 1
    assert captured["account_id"] == "5558111003"
    assert client.get("/api/account/export").status_code == 401
    assert client.post(
        "/api/login", json={"telefon": "5558111003", "sifre": "123456"}
    ).status_code == 401

    import sqlite3

    with sqlite3.connect(test_db_path) as connection:
        assert profil_getir_db("5558111003", conn=connection) is None


def test_account_delete_removes_analytics_even_when_analytics_disabled(client, monkeypatch, test_db_path):
    """Silme hakkı analitik bayrağına bağlı değildir: kapalıyken de olaylar silinir."""
    import sqlite3

    from src.analytics import analytics_enabled, pseudonymous_account_id
    from src.config import settings
    from src.db.analytics import analytics_event_kaydet_db

    _register(client, "5558111007")
    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_HASH_KEY", "test-analytics-secret")
    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_ENABLED", False)
    assert analytics_enabled() is False

    anon = pseudonymous_account_id("5558111007")
    diger = pseudonymous_account_id("5558111999")
    with sqlite3.connect(test_db_path) as connection:
        for kimlik in (anon, diger):
            analytics_event_kaydet_db(
                {
                    "anonymous_user_id": kimlik, "session_id": "s1", "event_name": "screen_view",
                    "event_time": "2026-10-01T10:00:00",
                },
                conn=connection,
            )
    monkeypatch.setattr("src.routers.privacy.delete_account_memory", lambda *_a, **_k: 0)

    response = client.request(
        "DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"}
    )

    assert response.status_code == 200
    assert response.json()["deleted"]["analytics_events"] == 1
    with sqlite3.connect(test_db_path) as connection:
        kalan = [r[0] for r in connection.execute("SELECT anonymous_user_id FROM analytics_events")]
    assert anon not in kalan
    assert diger in kalan


def test_retention_cleanup_removes_expired_logs_but_preserves_profile(client, test_db_path):
    _register(client, "5558111004")

    import sqlite3

    from src.db.profiles import account_id_cozumle

    with sqlite3.connect(test_db_path) as connection:
        connection.execute(
            """
            INSERT INTO interaction_logs (account_id, kullanici_adi, sayfa, istek, cevap, tarih)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                account_id_cozumle("5558111004"),
                "Test",
                "Eski",
                "istek",
                "cevap",
                "2020-01-01T00:00:00+00:00",
            ),
        )
        connection.commit()
        dry_run = retention_summary_db("2021-01-01T00:00:00+00:00", conn=connection)
        assert dry_run["interactions"] == 1
        assert profil_getir_db("5558111004", conn=connection) is not None

        applied = retention_summary_db(
            "2021-01-01T00:00:00+00:00", apply=True, conn=connection
        )
        assert applied["interactions"] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM interaction_logs WHERE sayfa = 'Eski'"
        ).fetchone()[0] == 0
        assert profil_getir_db("5558111004", conn=connection) is not None


def test_account_deletion_removes_phase2_rows(client):
    """Yarım silinmiş bir hesap KVKK açısından silinmemiş sayılır."""
    from src.db.billing import abonelik_kaydet_db, kota_tuket_db
    from src.db.goals import hedef_getir_db, hedef_kaydet_db
    from src.db.privacy import delete_account_relational_db
    from src.db.profiles import account_id_cozumle
    from src.db.meal_status import ogun_durumlari_getir_db, ogun_durumu_kaydet_db
    from src.quality.metabolic import hesapla_metabolik_hedef
    from src.routers.profile import _kalori_sinirlari

    _register(client, "5558111007")
    account_id = account_id_cozumle("5558111007")

    hedef_kaydet_db(
        account_id,
        "self",
        hesapla_metabolik_hedef(
            {
                "cinsiyet": "erkek",
                "yas": 30,
                "boy": 180,
                "kilo": 80,
                "hedef": "Sağlıklı Yaşam",
                "aktivite_duzeyi": "orta",
            },
            _kalori_sinirlari(),
        ),
    )
    abonelik_kaydet_db(account_id, tier="plus", bitis_at="2030-01-01T00:00:00")
    assert kota_tuket_db(account_id, "chat") is True
    ogun_durumu_kaydet_db(account_id, "kendim", "ref1", 0, "lunch", "yedim", "2026-10-12")

    sonuc = delete_account_relational_db("5558111007")

    assert sonuc["meal_status"] == 1
    assert ogun_durumlari_getir_db(account_id, "kendim", "ref1") == []
    assert sonuc["user_goals"] == 1
    assert sonuc["users_premium"] == 1
    assert sonuc["user_quotas"] == 1
    assert hedef_getir_db(account_id, "self") is None


def test_hesap_silinince_kayitli_ciktilar_ve_medya_da_silinir(client):
    """KVKK silme, kullanıcının yüklediği görüntüleri de kapsamak zorundadır.

    `media_assets.data` bir `BLOB NOT NULL`: menü fotoğrafı ve lab raporu
    görüntüsü, yani doğrudan PHI. Silme listesinde olmadığı için bu satırlar
    hesap silindikten sonra veritabanında kalıyordu -- artık var olmayan bir
    telefona bağlı, hiçbir ürün yolundan erişilemeyen, ama diskte duran veri.
    `saved_artifacts` de aynı durumda (kullanıcının planı/raporu).

    Yarım silinmiş bir hesap KVKK açısından silinmemiş sayılır.
    """
    from src.db.artifacts import artifact_getir, artifact_kaydet
    from src.db.media import media_getir, media_kaydet
    from src.db.privacy import delete_account_relational_db

    telefon = "5558111008"
    _register(client, telefon)

    artifact_kaydet(telefon, "self", "weekly_plan", '{"plan": "test"}')
    media_kaydet(telefon, "self", "menu_photo", b"\xff\xd8\xff\xe0sahte-jpeg")

    sonuc = delete_account_relational_db(telefon)

    assert sonuc["saved_artifacts"] == 1
    assert sonuc["media_assets"] == 1
    assert artifact_getir(telefon, "self", "weekly_plan") is None
    assert media_getir(telefon, "self", "menu_photo") is None


def _kayit_eposta(client, email: str, password: str = "123456"):
    response = client.post(
        "/api/register",
        json={"email": email, "kullanici_adi": "Eposta Gizlilik", "sifre": password},
    )
    assert response.status_code == 200, response.text
    return response


def test_eposta_sadece_hesap_kendi_verisini_ihrac_edebilir(client):
    """KVKK erişim hakkı telefonu olan hesaplara özel değildir.

    `account_export_db` profili `WHERE telefon = ?` ile arıyordu. Telefonu olmayan
    bir hesapta `get_current_user` e-posta taşır, o sorgu hiçbir zaman eşleşmez ve
    uç nokta gerçekten var olan bir hesap için 404 döner -- yani veri sahibi kendi
    verisine erişemez.
    """
    _kayit_eposta(client, "ihrac@ornek.com")

    response = client.get("/api/account/export")

    assert response.status_code == 200, response.text
    assert "sifre_hash" not in response.text


def test_eposta_sadece_hesap_silindiginde_profil_satiri_da_gider(
    client, monkeypatch, test_db_path
):
    """Silme işleminin en kritik satırı profilin kendisidir: `profil_data` PHI taşır.

    `DELETE FROM profiles WHERE telefon = ?` telefonsuz hesapta sıfır satır siler.
    Diğer yedi tablo `account_id` ile temizlendiği için istek başarılı görünür,
    ama hastalık/alerji/ilaç verisini taşıyan satır diskte kalır. Yarım silinmiş
    bir hesap KVKK açısından silinmemiştir.
    """
    import sqlite3

    _kayit_eposta(client, "silinecek@ornek.com")
    monkeypatch.setattr(
        "src.routers.privacy.delete_account_memory", lambda account_id, namespaces: 0
    )

    response = client.request(
        "DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["deleted"]["profiles"] == 1
    with sqlite3.connect(test_db_path) as connection:
        kalan = connection.execute(
            "SELECT COUNT(*) FROM profiles WHERE LOWER(email) = ?",
            ("silinecek@ornek.com",),
        ).fetchone()[0]
    assert kalan == 0, "hesap silindi ama profil satiri diskte kaldi"


def test_delete_account_relational_db_handles_unresolvable_account(test_db_path):
    """Olmayan veya çözülemeyen hesap silindiğinde UnboundLocalError vermez, sıfır döner."""
    from src.db.privacy import delete_account_relational_db

    result = delete_account_relational_db("05550009999")
    assert isinstance(result, dict)
    assert result["profiles"] == 0
    assert result["decision_events"] == 0
    assert result["user_goals"] == 0
    assert result["users_premium"] == 0
    assert result["user_quotas"] == 0
    assert result["saved_artifacts"] == 0
    assert result["media_assets"] == 0

