"""Chat SSE Akışı Klinik İddia Yumuşatma (Softening) Testleri (Madde 4).

Doğrulanan Alanlar:
1. curebot_stream tool akışında üretilen kaynaksız klinik sınırların (ör. '2000 mg sodyum')
   soften_unsourced_clinical_limits ile 'sodyum/tuz alımını sınırlı tutmak' şeklinde yumuşatılması.
2. curebot_stream aracılığıyla dönen farklı varyasyonların (ör. '1500 mg tuz', '3000 mg sodyum')
   güvenli niteliksel rehberliğe dönüştürülmesi.
3. LangGraph event_generator akışında üretilen nihai yanıtın da aynı yumuşatmadan geçtiğinin doğrulanması.
"""

from unittest.mock import AsyncMock, patch
import pytest

from tests.test_api import login_with_profile


def test_curebot_tool_stream_softens_unsourced_clinical_limits(client, monkeypatch):
    """CureBot araç akışında modelin ürettiği kaynaksız sayısal klinik sınırlar yumuşatılmalıdır."""
    login_with_profile(
        client,
        "5554445801",
        "Tool Stream Test User",
        hastaliklar=["Hipertansiyon"],
    )

    async def mock_araclari_calistir(_mesaj, _ctx, _profil):
        return "Tansiyonunuz için günlük 2000 mg sodyum sınırına dikkat etmelisiniz.", ["ogun_degistir"]

    monkeypatch.setattr("src.routers.chat.curebot_araclari_calistir", mock_araclari_calistir)

    response = client.post(
        "/api/chat",
        json={"mesaj": "öğle yemeğimi değiştir", "kimin_icin": "kendim"},
    )

    assert response.status_code == 200
    assert "2000 mg sodyum" not in response.text
    assert "sodyum/tuz alımını sınırlı tutmak" in response.text


def test_curebot_tool_stream_softens_sodium_variants(client, monkeypatch):
    """CureBot araç akışında '1500 mg tuz' gibi varyasyonlar da niteliksel rehberliğe çevrilmelidir."""
    login_with_profile(
        client,
        "5554445802",
        "Tool Stream Variant User",
        hastaliklar=["Kalp Hastalığı"],
    )

    async def mock_araclari_calistir(_mesaj, _ctx, _profil):
        return "Günlük 1500 mg tuz tüketimini aşmayınız.", ["makro_ekle"]

    monkeypatch.setattr("src.routers.chat.curebot_araclari_calistir", mock_araclari_calistir)

    response = client.post(
        "/api/chat",
        json={"mesaj": "akşam yediğim yemeği kaydet", "kimin_icin": "kendim"},
    )

    assert response.status_code == 200
    assert "1500 mg tuz" not in response.text
    assert "sodyum/tuz alımını sınırlı tutmak" in response.text


def test_langgraph_event_generator_softens_unsourced_clinical_limits(client, monkeypatch):
    """LangGraph akışında üretilen model yanıtının da yumuşatıldığını doğrulama."""
    login_with_profile(
        client,
        "5554445803",
        "Graph Stream Test User",
        hastaliklar=["Diyabet"],
    )

    async def mock_astream(_initial_state):
        yield {"sef_node": {"tarif_metni": "Öğününüzde 2500 mg sodyum geçmemesine özen gösterin."}}

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", mock_astream)

    # curebot_eylem_istegi tetiklemeyen ve off_topic olmayan serbest bir mesaj
    response = client.post(
        "/api/chat",
        json={"mesaj": "Akşam için sebze ağırlıklı sağlıklı bir menü hazırlar mısın?", "kimin_icin": "kendim"},
    )

    assert response.status_code == 200
    assert "2500 mg sodyum" not in response.text
    assert "sodyum/tuz alımını sınırlı tutmak" in response.text
