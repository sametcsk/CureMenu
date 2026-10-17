"""Anonim /api/analytics/event (Görev 28-2/4): kayıt sayfasından gelen oturumsuz olay hiçbir durumda 500 vermez."""
import threading
import uuid

import pytest

from src.config import settings


def _govde(**ek):
    return {"event_name": "screen_viewed", "session_id": str(uuid.uuid4()), "anonymous_user_id": str(uuid.uuid4()),
            "app_version": "web-v1", "research_cohort": "", **ek}


@pytest.fixture(params=[False, True], ids=["analytics_kapali", "analytics_acik"])
def analytics(request, monkeypatch):
    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_ENABLED", request.param)
    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_HASH_KEY", "k" * 32)
    return request.param


def test_anonim_olay_202(client, analytics):
    r = client.post("/api/analytics/event", json=_govde())
    assert r.status_code == 202 and r.json()["recorded"] is analytics


def test_bozuk_cerezli_anonim_olay_500_vermez(client, analytics):
    client.cookies.set("access_token", "bozuk.token.degeri")
    assert client.post("/api/analytics/event", json=_govde()).status_code == 202


def test_taze_veritabaninda_es_zamanli_ilk_olaylar(client, analytics):
    kodlar = []
    t = [threading.Thread(target=lambda: kodlar.append(client.post("/api/analytics/event", json=_govde()).status_code)) for _ in range(8)]
    [x.start() for x in t]
    [x.join() for x in t]
    assert kodlar == [202] * 8
