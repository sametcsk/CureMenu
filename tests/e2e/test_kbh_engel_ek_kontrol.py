"""Görev 84 İş 4 Ek Kontrol: Saf KBH profilinde öneri engellendiğinde kullanıcı ne görüyor?"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

from src import chat_guvenlik as cg
from src import llm as llm_modulu
from src import sohbet_ayristirici as sa
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from tests.sahte_ayristirici import oge, tablo_ayristirici


def _shot(page, ad: str) -> None:
    prefix = os.environ.get("IS4_KBH_SHOT_PREFIX", "").strip()
    if not prefix:
        return
    hedef = Path(".tmp/reports") / f"{prefix}_{ad}.png"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(hedef), full_page=False)


def _sse_body(*events: tuple[str, dict]) -> str:
    return "".join(
        f"event: {ad}\ndata: {json.dumps(veri, ensure_ascii=False)}\n\n"
        for ad, veri in events
    )


def _gercek_kbh_engel_sse(monkeypatch) -> tuple[str, dict]:
    """Gerçek backend `tur_baslat` + `cikisi_denetle` + `kart_olayi` çıktısını üretir."""
    taslak = "Muz yerine ara öğünde elma deneyebilirsin."
    monkeypatch.setattr(
        sa,
        "ayristir",
        tablo_ayristirici({taslak: sa.Ayristirma(niyet="oneri", besinler=[oge("elma", (), "oneriliyor")])}),
    )
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)
    ana = AileUyesi(
        id="ana-kbh-1",
        ad="KBH Test",
        yas=48,
        cinsiyet=Cinsiyet.ERKEK,
        boy=174,
        kilo=76,
        hastaliklar=["kronik böbrek hastalığı"],
    )
    profil = KullaniciProfili(telefon="5550084499", ana_kullanici=ana, aile_uyeleri=[])
    snap = resolve_profile_snapshot_from_profile("hesap-kbh-e2e", profil, "kendim")
    def _calistir():
        tg = cg.tur_baslat(snap, "Muz yerine ne yiyebilirim?", [])
        try:
            return asyncio.run(cg.cikisi_denetle(tg, taslak))
        finally:
            llm_modulu._ISTEK_SON_TARIHI.set(None)

    with ThreadPoolExecutor(max_workers=1) as havuz:
        son_metin, kartlar, _ = havuz.submit(_calistir).result()
    kart_olay = cg.kart_olayi(kartlar, snap)
    return son_metin, kart_olay


def test_saf_kbh_oneri_engeli_kullaniciya_nedenini_ve_sorulan_karti_gosterir(
    authenticated_page, monkeypatch
) -> None:
    """Saf KBH profilinde öneri engellendiğinde kullanıcı böbrek/evre/tahlil/diyetisyen
    nedenini açıkça görür; engellenen öneri (elma) görünmez; sorulan besinin (muz) kartı kalır."""
    page, _context, runtime_errors, _user = authenticated_page
    son_metin, kart_olay = _gercek_kbh_engel_sse(monkeypatch)

    sse = _sse_body(
        ("message", {"chunk": son_metin}),
        ("karar_karti", kart_olay),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=sse),
    )

    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-assistant-launcher]')")
    if page.locator("#cm-assistant-root").get_attribute("data-open") != "true":
        page.locator("[data-cm-assistant-launcher]").click()
    page.wait_for_selector('#cm-assistant-root[data-open="true"]')

    page.fill("[data-cm-assistant-input]", "Muz yerine ne yiyebilirim?")
    page.locator("[data-cm-assistant-send]").click()
    page.wait_for_function("window.ChatWidget.requestInFlight === false")
    page.wait_for_timeout(150)

    _shot(page, "desktop")

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "mobile")

    balon = page.locator("[data-cm-assistant-body] .cm-assistant-message.bot").last
    kart_bolumu = balon.locator("[data-cm-decision-cards]")
    assert kart_bolumu.count() == 1, "Sorulan besinin karar kartı görünmeli"

    kart_metni = kart_bolumu.inner_text().casefold()
    assert "muz" in kart_metni, f"Sorulan besin 'muz' kartta görünmeli: {kart_metni}"
    assert "emin değilim" in kart_metni, f"Seviye etiketi görünmeli: {kart_metni}"
    assert "elma" not in kart_metni, f"Engellenen öneri karta sızmamalı: {kart_metni}"

    llm_metni = balon.locator(".cm-balon-llm").inner_text().casefold()
    assert "elma" not in llm_metni, f"Engellenen öneri balona sızmamalı: {llm_metni}"
    assert "böbrek" in llm_metni, f"Mesaj böbrek hastalığını açıkça söylemeli: {llm_metni}"
    assert "evre" in llm_metni, f"Mesaj evre bilgisini açıkça söylemeli: {llm_metni}"
    assert "tahlil" in llm_metni, f"Mesaj tahlil bilgisini açıkça söylemeli: {llm_metni}"
    assert "diyetisyen" in llm_metni, f"Mesaj diyetisyen değerlendirmesini söylemeli: {llm_metni}"
    assert "alternatif önermemi" not in llm_metni, f"KBH profilinde alternatif öneri daveti olmamalı: {llm_metni}"
    assert runtime_errors == []
