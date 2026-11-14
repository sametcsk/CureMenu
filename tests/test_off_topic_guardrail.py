"""Konu dışı sorularda CureBot'un kapsam dışı kaldığını doğrular.

Testler `conftest.py` içindeki `client` fixture'ını kullanır. Modül seviyesinde
kendi `TestClient(app)` örneğini kuran bir sürüm, geliştiricinin gerçek veritabanına
yazar: sohbet kotası diske kalıcı olarak birikir ve dosya yirmi çalıştırmadan sonra
konu dışı korumayı değil, 429'u sınamaya başlar.
"""
import pytest
from unittest.mock import patch, MagicMock

from src.auth import get_current_user, get_current_account_id
from src.db.profiles import profil_olustur_db
from src.models import AileUyesi, KullaniciProfili

@pytest.fixture
def mock_auth(riza_ver_hesaba):
    # KÖK NEDEN (Görev 44): modül düzeyinde `from api import app` içe aktarma anındaki `app` nesnesini bağlar.
    # tests/test_production_readiness.py `importlib.reload(api)` yapınca yeni bir `app` oluşur; `client` fixture'ı
    # (conftest) yeni olanı kullanır, bu dosyadaki ezmeler eskisine yazılır -> 401. Aynı xdist işçisinde
    # production_readiness bu dosyadan önce koşarsa kırmızı. Çözüm: `app`i her seferinde fixture içinde al.
    from api import app
    # Söküm yalnızca kendi koyduğu iki anahtarı kaldırır. Sözlüğün tamamını
    # `{}` ile değiştiren bir sürüm, `app` süreç genelinde tekil olduğu için
    # dış kapsamdaki başka bir ezmeyi de sessizce siler.
    app.dependency_overrides[get_current_user] = lambda: "05000000000"
    app.dependency_overrides[get_current_account_id] = lambda: "test-account-id-1234"
    # KVKK rıza kapısı kimliği gerçek hesaba çevirir: ezilen telefon için hesap açılır ve ona GERÇEK rıza satırları eklenir.
    hesap = profil_olustur_db(
        kullanici_adi="Test User",
        profil=KullaniciProfili(ana_kullanici=AileUyesi(ad="Test User", yas=30, cinsiyet="kadın")),
        telefon="05000000000",
    )
    riza_ver_hesaba(hesap)
    yield
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_account_id, None)

@pytest.fixture
def mock_profile():
    # CureBot resolves the target through resolve_target_snapshot_ayristirarak (Görev 67), which returns
    # (snapshot, TargetResolution, ayristirma). Mock that seam.
    from unittest.mock import AsyncMock

    from src.target_resolution import AYRISTIRILMADI, TargetResolution
    with patch("src.routers.chat.resolve_target_snapshot_ayristirarak", new_callable=AsyncMock) as mock:
        snapshot = MagicMock()
        snapshot.target_key = "kendim"
        snapshot.target_name = "Test User"
        snapshot.target_scope = "self"
        snapshot.allergies = []
        snapshot.diseases = []
        snapshot.medications = []
        snapshot.memory_namespace = "test_memory_namespace"
        snapshot.state_payload.return_value = {"isim": "Test User"}
        snapshot.history_metadata.return_value = {}
        mock.return_value = (
            snapshot,
            TargetResolution(target="kendim", target_label="Test User", source="client_hint"),
            AYRISTIRILMADI,
        )
        yield mock

@pytest.mark.parametrize("off_topic_msg", [
    "Bugün hava nasıl?",
    "Bana komik bir fıkra anlat",
    "React JS ile bir butonu nasıl ortalarım?",
    "Türkiye'nin başkenti neresidir?",
])
def test_off_topic_guardrail(client, mock_auth, mock_profile, off_topic_msg):
    response = client.post(
        "/api/chat",
        json={"mesaj": off_topic_msg, "kimin_icin": "kendim", "gecmis": []},
        cookies={"token": "fake_token"}
    )
    
    assert response.status_code == 200
    assert "Ben beslenme ve sağlık odaklı bir asistanım." in response.text
