import json
import sqlite3

from src.database import etkilesim_logla, klinik_karar_getir, klinik_karar_kaydet
from src.privacy.redaction import redact_data, redact_text


def test_redaction_utility_identifier_maskeler():
    text = (
        "Mail ali@example.com, telefon 0555 123 45 67, "
        "TC 12345678901, IBAN TR330006100519786457841326"
    )

    redacted = redact_text(text)

    assert "ali@example.com" not in redacted
    assert "0555 123 45 67" not in redacted
    assert "12345678901" not in redacted
    assert "TR330006100519786457841326" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_ID]" in redacted
    assert "[REDACTED_IBAN]" in redacted


def test_redaction_utility_uzun_metin_truncate_eder():
    redacted = redact_text("a" * 50, max_length=12)

    assert redacted == "a" * 12 + "...[TRUNCATED]"


def test_redaction_utility_url_ve_bearer_secret_maskeler():
    text = (
        "https://menu.example/path?table=4&access_token=raw-url-token "
        "Authorization: Bearer raw-header-token"
    )

    redacted = redact_text(text)

    assert "raw-url-token" not in redacted
    assert "raw-header-token" not in redacted
    assert redacted.count("[REDACTED_SECRET]") == 2


def test_nested_metadata_redaction_secret_ve_identifier_maskeler():
    metadata = {
        "contact": {"email": "hasta@example.com", "phones": ["+90 555 111 22 33"]},
        "Authorization": "Bearer secret-token",
        "notes": ["TC 12345678901"],
    }

    redacted = redact_data(metadata)

    assert redacted["contact"]["email"] == "[REDACTED_EMAIL]"
    assert redacted["contact"]["phones"][0] == "[REDACTED_PHONE]"
    assert redacted["Authorization"] == "[REDACTED_SECRET]"
    assert redacted["notes"][0] == "TC [REDACTED_ID]"


def test_profile_fingerprint_sha256_is_preserved_without_weakening_other_redaction():
    fingerprint = "a" * 10 + "12345678901" + "b" * 43

    redacted = redact_data(
        {
            "profile_fingerprint": fingerprint,
            "notes": f"TC {fingerprint}",
        }
    )

    assert redacted["profile_fingerprint"] == fingerprint
    assert "12345678901" not in redacted["notes"]
    assert "[REDACTED_ID]" in redacted["notes"]


def test_interaction_log_persistence_identifier_redacted(test_db_path):
    # 0007 sonrasi `interaction_logs` `account_id` ile anahtarli; satiri geri
    # okuyabilmek icin cagiranin profili olmali.
    from src.database import profil_kaydet_db
    from src.db.profiles import account_id_cozumle
    from src.models import AileUyesi, KullaniciProfili

    profil_kaydet_db(
        "5557778899",
        "Gizlilik",
        KullaniciProfili(ana_kullanici=AileUyesi(ad="Gizlilik", yas=30, cinsiyet="kadın")),
    )

    metadata = json.dumps(
        {
            "nested": {"email": "log@example.com"},
            "api_key": "should-not-persist",
        },
        ensure_ascii=False,
    )

    etkilesim_logla(
        "5557778899",
        "Hasta 0555 111 22 33",
        "CureBot",
        "Bana log@example.com üzerinden ulaş, TC 12345678901",
        "IBAN TR330006100519786457841326 kaydı var",
        metadata,
    )

    row = sqlite3.connect(test_db_path).execute(
        "SELECT kullanici_adi, istek, cevap, metadata FROM interaction_logs WHERE account_id = ?",
        (account_id_cozumle("5557778899"),),
    ).fetchone()

    persisted = " ".join(value or "" for value in row)
    assert "0555 111 22 33" not in persisted
    assert "log@example.com" not in persisted
    assert "12345678901" not in persisted
    assert "TR330006100519786457841326" not in persisted
    assert "should-not-persist" not in persisted
    assert "[REDACTED_PHONE]" in persisted
    assert "[REDACTED_EMAIL]" in persisted
    assert "[REDACTED_ID]" in persisted
    assert "[REDACTED_IBAN]" in persisted
    assert "[REDACTED_SECRET]" in persisted


def test_clinical_decision_event_metadata_identifier_redacted(test_db_path):
    record = {
        "decision_id": "dec_privacy_1",
        "telefon": "5551230000",
        "kimin_icin": "kendim",
        "request": "TC 12345678901 ve e-posta hasta@example.com",
        "final_answer": "Telefon 0555 123 45 67 ile takip edilmesin.",
        "final_action": "SOHBET",
        "risk_score": 0.2,
        "confidence_score": 0.7,
        "confidence": {"debug": "mail hasta@example.com"},
        "component_versions": {"model": "test"},
        "citations": [{"url": "mailto:hasta@example.com"}],
        "events": [
            {
                "event_type": "PrivacyProbe",
                "component": "test",
                "status": "ok",
                "metadata": {
                    "contact": "0555 999 88 77",
                    "nested": {"iban": "TR330006100519786457841326"},
                    "authorization": "Bearer raw-token",
                },
                "created_at": "2026-07-06T00:00:00Z",
            }
        ],
        "created_at": "2026-07-06T00:00:00Z",
        "completed_at": "2026-07-06T00:00:01Z",
    }

    klinik_karar_kaydet(record)
    loaded = klinik_karar_getir("dec_privacy_1")

    serialized = json.dumps(loaded, ensure_ascii=False)
    assert "12345678901" not in serialized
    assert "hasta@example.com" not in serialized
    assert "0555 123 45 67" not in serialized
    assert "0555 999 88 77" not in serialized
    assert "TR330006100519786457841326" not in serialized
    assert "raw-token" not in serialized
    assert "[REDACTED_ID]" in serialized
    assert "[REDACTED_EMAIL]" in serialized
    assert "[REDACTED_PHONE]" in serialized
    # Görev 48: olay metadata'sı artık maskelenmekle kalmaz, izin listesinde olmayan alan hiç yazılmaz.
    olay = loaded["events"][0]["metadata"]
    assert set(olay) == {"dropped_field_count"} and olay["dropped_field_count"] == 3


def test_media_uid_rastgele_hex_icindeki_11_rakam_maskelenmez():
    """Görev 26-5c: uuid4().hex içinde 11 ardışık rakam TC kimlik desenine takılıp media_uid'i bozuyordu (~%2,5)."""
    import json
    import uuid

    from src.privacy.redaction import redact_json_string

    for uid in ("63c4ffd43394464791e4dfa106713b85", "06d57871286046fb9ca8fed4f3e91bf7", "885e5b8c7538417e94200962188a1168"):
        cikti = json.loads(redact_json_string(json.dumps({"media_uid": uid, "media_type": "menu"})))
        assert cikti["media_uid"] == uid
    for _ in range(3000):
        uid = uuid.uuid4().hex
        assert json.loads(redact_json_string(json.dumps({"media_uid": uid})))["media_uid"] == uid


def test_media_uid_hex_olmayan_deger_hala_maskelenir():
    import json

    from src.privacy.redaction import redact_json_string

    cikti = json.loads(redact_json_string(json.dumps({"media_uid": "12345678901", "baska": "12345678901"})))
    assert cikti["media_uid"] != "12345678901" and cikti["baska"] != "12345678901"
