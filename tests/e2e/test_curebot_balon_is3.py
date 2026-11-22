"""Görev 84 İş 3: CureBot sohbet balonu Playwright E2E testleri (Seçenek A + 4 kurucu düzeltmesi)."""
from __future__ import annotations

import json
import os
from pathlib import Path


def _shot(page, ad: str) -> None:
    prefix = os.environ.get("IS3_SHOT_PREFIX", "").strip()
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


def _open_chat(page) -> None:
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-assistant-launcher]')")
    if page.locator("#cm-assistant-root").get_attribute("data-open") != "true":
        page.locator("[data-cm-assistant-launcher]").click()
    page.wait_for_selector('#cm-assistant-root[data-open="true"]')


def _send(page, text: str) -> None:
    page.fill("[data-cm-assistant-input]", text)
    page.locator("[data-cm-assistant-send]").click()
    page.wait_for_function("window.ChatWidget.requestInFlight === false")


def test_balon_tek_kisi_kacin_seviye_korunur_ve_notr_gri_kisit_yok(authenticated_page) -> None:
    """Kırmızı kutu kalkar; 4 seviye balonda metinle korunur; 'Kayıtlı kısıt bulunmadı' nötr gri (yeşil değil)."""
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_chat(page)

    sse = _sse_body(
        (
            "karar_karti",
            {
                "kartlar": [
                    {
                        "yemek": "Sentetik Besin A",
                        "karar": "Kaçın",
                        "gerekce": ["Sentetik kural gerekçesi A (kaçınılmalı)."],
                        "kural_kimlikleri": ["sentetik-kural-a:v1"],
                        "ilac_dipnotlari": [],
                        "kombinasyon_notlari": [],
                        "kaynak_etiketi": "Onaylı kural",
                    },
                    {
                        "yemek": "Sentetik Besin B",
                        "karar": "Emin değilim",
                        "gerekce": ["Sentetik kural gerekçesi B (doğrulanmalı)."],
                        "kural_kimlikleri": ["sentetik-kural-b:v1"],
                        "ilac_dipnotlari": [],
                        "kombinasyon_notlari": [],
                        "kaynak_etiketi": "İçerik doğrulanmalı",
                    },
                    {
                        "yemek": "Sentetik Besin C",
                        "karar": "Dikkat",
                        "gerekce": ["Sentetik kural gerekçesi C (ölçülü)."],
                        "kural_kimlikleri": ["sentetik-kural-c:v1"],
                        "ilac_dipnotlari": [],
                        "kombinasyon_notlari": [],
                        "kaynak_etiketi": "Onaylı kural",
                    },
                    {
                        "yemek": "Sentetik Besin D",
                        "karar": "Kayıtlı kısıt bulunmadı",
                        "gerekce": ["Kural tabanında bu besin için kayıtlı bir kısıt yok; bu bir onay değildir."],
                        "kural_kimlikleri": ["sentetik-kural-d:v1"],
                        "ilac_dipnotlari": [],
                        "kombinasyon_notlari": [],
                        "kaynak_etiketi": "",
                    },
                ],
                "ortak_notlar": [],
            },
        ),
        # Çelişkili LLM metni gelse dahi karar bölümündeki seviye ve gerekçe değişmemeli
        ("message", {"chunk": "İstersen **Sentetik Alternatif X** deneyebilirsin."}),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=sse),
    )

    _send(page, "Sentetik besinler uygun mu?")

    assert page.locator(".cm-karar-karti").count() == 0, "Eski kırmızı karar kartı DOM'da olmamalı"
    balon = page.locator("[data-cm-assistant-body] .cm-assistant-message.bot").last
    assert balon.locator("[data-cm-decision-cards]").count() == 1
    assert balon.locator("details").count() == 0

    for ad, seviye in (
        ("Sentetik Besin A", "Kaçın"),
        ("Sentetik Besin B", "Emin değilim"),
        ("Sentetik Besin C", "Dikkat"),
        ("Sentetik Besin D", "Kayıtlı kısıt bulunmadı"),
    ):
        madde = balon.locator(f'li[data-karar="{seviye}"]')
        assert madde.count() == 1
        assert ad in madde.inner_text()
        assert seviye in madde.locator(".cm-seviye-etiket").inner_text()

    # Düzeltme 1: "Kayıtlı kısıt bulunmadı" nötr gri olmalı, yeşil olmamalı (g - r < 12)
    kisit_yok_renk = balon.locator('.cm-seviye-etiket[data-karar="Kayıtlı kısıt bulunmadı"]').evaluate(
        """el => {
            const cs = getComputedStyle(el);
            const parse = s => (s.match(/\\d+/g) || [0,0,0]).slice(0,3).map(Number);
            return { bg: parse(cs.backgroundColor), fg: parse(cs.color) };
        }"""
    )
    bg_r, bg_g, bg_b = kisit_yok_renk["bg"]
    fg_r, fg_g, fg_b = kisit_yok_renk["fg"]
    assert (bg_g - bg_r) < 12 and (bg_g - bg_b) < 12, f"Kayıtlı kısıt bulunmadı arka planı yeşil görünüyor: {kisit_yok_renk}"
    assert (fg_g - fg_r) < 12 and (fg_g - fg_b) < 12, f"Kayıtlı kısıt bulunmadı metni yeşil görünüyor: {kisit_yok_renk}"

    # 1. ekran görüntüsü (tek kişi Kaçın, temiz konuşma)
    page.unroute("**/api/chat")
    sse_tek = _sse_body(
        (
            "karar_karti",
            {
                "kartlar": [
                    {
                        "yemek": "Yer fıstığı ezmesi",
                        "karar": "Kaçın",
                        "gerekce": ["Profildeki sentetik alerjen kısıtı nedeniyle kaçınılmalıdır."],
                        "kural_kimlikleri": ["sentetik-alerji:v1"],
                        "ilac_dipnotlari": [],
                        "kombinasyon_notlari": [],
                        "kaynak_etiketi": "Onaylı kural",
                    }
                ],
                "ortak_notlar": [],
            },
        ),
        ("message", {"chunk": "Bunun yerine profiline uygun **sade yoğurt** veya **taze meyve** gibi bir alternatif önerebilirim."}),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=sse_tek),
    )
    page.evaluate("document.querySelector('[data-cm-assistant-body]').replaceChildren()")
    _send(page, "Ara öğünde yer fıstığı ezmesi yiyebilir miyim?")
    _shot(page, "1_tek_kisi_kacin_desktop")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "1_tek_kisi_kacin_mobile")
    page.set_viewport_size({"width": 1280, "height": 800})
    assert runtime_errors == []


def test_balon_coklu_kisi_ayri_bolumler_cift_gosterim_yok(authenticated_page, e2e_base_url: str) -> None:
    """Çoklu kişide yalnız kişi bölümleri gösterilir; birleşik kartlar ayrıca çizilmez (çift gösterim yok)."""
    page, context, runtime_errors, _user = authenticated_page
    surum = context.request.get(f"{e2e_base_url}/api/consent").json()["guncel_surumler"]["aile_beyan"]
    res = context.request.post(
        f"{e2e_base_url}/api/family/add",
        data={
            "ad": "Zeynep",
            "yas": 28,
            "boy": 165,
            "kilo": 58,
            "cinsiyet": "kadın",
            "yakinlik": "kardes",
            "hastaliklar": [],
            "alerjiler": ["süt"],
            "ilaclar": [],
            "aile_beyan_surumu": surum,
        },
    )
    assert res.ok, res.text()
    zeynep_id = res.json()["uye_id"]
    page.reload()
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_chat(page)
    assert page.evaluate("window.TargetStore?.get?.()") == "kendim"

    sse = _sse_body(
        (
            "karar_karti",
            {
                "kartlar": [
                    {
                        "yemek": "Sentetik Yemek 1",
                        "karar": "Kaçın",
                        "gerekce": ["Birleşik çıkış denetimi için (ekranda tekrar basılmamalı)."],
                        "kural_kimlikleri": ["sentetik-birlesik:v1"],
                        "ilac_dipnotlari": [],
                        "kombinasyon_notlari": [],
                    }
                ],
                "ortak_notlar": [],
                "kisi_bolumleri": [
                    {
                        "hedef_etiketi": "Zeynep için",
                        "kisi_tipi": "member",
                        "ortak_notlar": [],
                        "kartlar": [
                            {
                                "yemek": "Sentetik Yemek 1",
                                "karar": "Kaçın",
                                "gerekce": ["Sentetik kural gerekçesi (üye kısıtı)."],
                                "kural_kimlikleri": ["sentetik-uye:v1"],
                                "ilac_dipnotlari": [],
                                "kombinasyon_notlari": [],
                                "kaynak_etiketi": "Onaylı kural",
                            }
                        ],
                    },
                    {
                        "hedef_etiketi": "Senin için",
                        "kisi_tipi": "self",
                        "ortak_notlar": [],
                        "kartlar": [
                            {
                                "yemek": "Sentetik Yemek 1",
                                "karar": "Kayıtlı kısıt bulunmadı",
                                "gerekce": ["Kural tabanında bu besin için kayıtlı bir kısıt yok; bu bir onay değildir."],
                                "kural_kimlikleri": ["sentetik-ana:v1"],
                                "ilac_dipnotlari": [],
                                "kombinasyon_notlari": [],
                                "kaynak_etiketi": "",
                            }
                        ],
                    },
                ],
            },
        ),
        ("message", {"chunk": "İstersen her iki kişi için ortak bir **alternatif tabak** hazırlayabilirim."}),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(
            status=200,
            headers={
                "Content-Type": "text/event-stream",
                "X-CureMenu-Resolved-Target": f"multi:kendim+{zeynep_id}",
            },
            body=sse,
        ),
    )

    page.evaluate("document.querySelector('[data-cm-assistant-body]').replaceChildren()")
    _send(page, "Zeynep ile akşam Sentetik Yemek 1 yesek olur mu?")

    # İş 3 merge öncesi (madde 2): çoklu kişide başlık etiketi o tur hedefini gösterir, TargetStore değişmez.
    assert page.locator("[data-cm-header-context]").inner_text() == "Zeynep + sen için"
    assert page.evaluate("window.TargetStore?.get?.()") == "kendim"

    balon = page.locator("[data-cm-assistant-body] .cm-assistant-message.bot").last
    bolumler = balon.locator("[data-cm-decision-section]")
    assert bolumler.count() == 2
    assert "Zeynep için:" in bolumler.nth(0).locator(".cm-kisi-baslik").inner_text()
    assert "Senin için:" in bolumler.nth(1).locator(".cm-kisi-baslik").inner_text()
    # Düzeltme 4: birleşik kart tekrar çizilmemeli → toplam madde sayısı = 2 (3 değil!)
    assert balon.locator("li[data-karar]").count() == 2
    assert "Birleşik çıkış denetimi için" not in balon.inner_text()

    _shot(page, "2_zeynep_kendim_desktop")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "2_zeynep_kendim_mobile")
    page.set_viewport_size({"width": 1280, "height": 800})
    assert runtime_errors == []


def test_balon_ilac_dipnotlari_ve_kombinasyon_notlari_gorunur(authenticated_page) -> None:
    """ilac_dipnotlari ve kombinasyon_notlari balonda tekilleştirilmiş ve açık görünür."""
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_chat(page)

    dipnot = "Sentetik ilaç kullanım notu: zamanlama ve miktar için hekiminle veya eczacınla görüş."
    komb = "Sentetik kombinasyon notu: birden fazla durum birlikte değerlendirilmelidir."
    sse = _sse_body(
        (
            "karar_karti",
            {
                "kartlar": [
                    {
                        "yemek": "Sentetik İçecek X",
                        "karar": "Kaçın",
                        "gerekce": ["Sentetik ilaç etkileşim kuralı gerekçesi."],
                        "kural_kimlikleri": ["sentetik-ilac:v1"],
                        "ilac_dipnotlari": [dipnot],
                        "kombinasyon_notlari": [komb],
                        "kaynak_etiketi": "Onaylı kural",
                    },
                    {
                        "yemek": "Sentetik Sebze Y",
                        "karar": "Dikkat",
                        "gerekce": ["Sentetik porsiyon tutarlılığı gerekçesi."],
                        "kural_kimlikleri": ["sentetik-ilac:v2"],
                        "ilac_dipnotlari": [dipnot],
                        "kombinasyon_notlari": [komb],
                        "kaynak_etiketi": "Onaylı kural",
                    },
                ],
                "ortak_notlar": [],
            },
        ),
        ("message", {"chunk": "Miktar ve kişisel durumun için hekimine ya da diyetisyenine danış."}),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=sse),
    )

    page.evaluate("document.querySelector('[data-cm-assistant-body]').replaceChildren()")
    _send(page, "Sentetik İçecek X ve Sentetik Sebze Y tüketebilir miyim?")

    balon = page.locator("[data-cm-assistant-body] .cm-assistant-message.bot").last
    assert balon.locator("[data-cm-ilac-dipnotlari]").is_visible()
    assert balon.locator("[data-cm-kombinasyon-notlari]").is_visible()
    assert balon.inner_text().count(dipnot) == 1
    assert balon.inner_text().count(komb) == 1

    _shot(page, "3_ilac_dipnotlu_desktop")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "3_ilac_dipnotlu_mobile")
    page.set_viewport_size({"width": 1280, "height": 800})
    assert runtime_errors == []


def test_balon_xss_engellenir_ve_izinli_markdown_calisir(authenticated_page) -> None:
    """LLM metni ve kart alanlarındaki HTML/script çalışmaz; yalnız kalın, madde ve satır sonu işlenir."""
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_chat(page)

    sse = _sse_body(
        (
            "karar_karti",
            {
                "kartlar": [
                    {
                        "yemek": "<img src=x onerror=\"window.__xss='kart'\">TestBesin",
                        "karar": "Dikkat",
                        "gerekce": ["<script>window.__xss='gerekce'</script>Sentetik gerekçe"],
                        "kural_kimlikleri": ["sentetik-xss:v1"],
                        "ilac_dipnotlari": ["<b>Sentetik dipnot</b>"],
                        "kombinasyon_notlari": [],
                    }
                ],
                "ortak_notlar": [],
            },
        ),
        (
            "message",
            {
                "chunk": (
                    "<script>window.__xss='script'</script>"
                    "<img src=x onerror=\"window.__xss='img'\">"
                    "[tıkla](javascript:alert(1))\n\n"
                    "**Önemli nokta:**\n"
                    "- İlk öneri\n"
                    "- İkinci öneri"
                )
            },
        ),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=sse),
    )

    _send(page, "XSS kontrol testi")

    balon = page.locator("[data-cm-assistant-body] .cm-assistant-message.bot").last
    assert page.evaluate("() => window.__xss === undefined") is True
    assert balon.locator("script, img, iframe, a").count() == 0
    assert balon.locator(".cm-balon-llm strong", has_text="Önemli nokta:").count() == 1
    assert balon.locator(".cm-balon-llm ul li").count() == 2
    assert runtime_errors == []


def test_balon_secenekler_geri_bildirim_ve_404_hedef_bulunamadi_bozulmaz(authenticated_page, e2e_base_url: str) -> None:
    """Yeni balonda secenekler + 👍/👎 geri bildirim ve 404 HEDEF_BULUNAMADI akışı bozulmaz."""
    page, context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_chat(page)

    # 1) secenekler + mesaj_id (👍/👎)
    sse = _sse_body(
        ("message", {"chunk": "Hangi kişi için bakalım?"}),
        ("secenekler", {"secenekler": [{"etiket": "Kendim için"}, {"etiket": "Tüm aile"}]}),
        ("mesaj_id", {"mesaj_id": "a" * 32}),
        ("done", {}),
    )
    page.route(
        "**/api/chat",
        lambda route: route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=sse),
    )
    _send(page, "Bir şey soracağım")
    assert page.locator("[data-cm-choices] button").count() == 2
    assert page.locator("[data-cm-geri-bildirim] button").count() >= 2

    # 2) Gerçek 404 HEDEF_BULUNAMADI (silinen gerçek aile üyesi, page.route yok!)
    page.unroute("**/api/chat")
    surum = context.request.get(f"{e2e_base_url}/api/consent").json()["guncel_surumler"]["aile_beyan"]
    ekle = context.request.post(
        f"{e2e_base_url}/api/family/add",
        data={
            "ad": "Silinecek",
            "yas": 30,
            "boy": 170,
            "kilo": 65,
            "cinsiyet": "kadın",
            "yakinlik": "kardes",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
            "aile_beyan_surumu": surum,
        },
    )
    assert ekle.ok, ekle.text()
    me = context.request.get(f"{e2e_base_url}/api/profile/me").json()
    uye_id = next(u["id"] for u in me["profil"]["aile_uyeleri"] if u["ad"] == "Silinecek")
    assert context.request.delete(f"{e2e_base_url}/api/family/{uye_id}").ok

    page.evaluate(f"window.ChatWidget.activeTarget = '{uye_id}'")
    istek_sayisi = []
    page.on("request", lambda r: istek_sayisi.append(r.url) if "/api/chat" in r.url else None)
    _send(page, "Elma yiyebilir miyim?")
    page.locator("[data-cm-assistant-body]").get_by_text("Seçili kişi bulunamadı, seçimin sıfırlandı").wait_for(timeout=5000)
    assert page.evaluate("window.TargetStore?.get?.() || window.ChatWidget.activeTarget") == "kendim"
    assert len(istek_sayisi) == 1, f"404 sonrası otomatik yeniden istek atıldı: {istek_sayisi}"
    assert runtime_errors == []


def test_mobil_sohbet_paneli_tam_ekran_fab_gizli_ve_alt_sayfa_gorunmez(authenticated_page) -> None:
    """İş 3 merge öncesi (madde 3): mobilde (<768px) sohbet paneli tam ekran, açıkken FAB gizli, alttaki sayfa görünmez."""
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 390, "height": 844})
    _open_chat(page)
    page.wait_for_timeout(150)

    olcum = page.evaluate(
        """() => {
            const panel = document.querySelector('.cm-assistant-panel');
            const fab = document.querySelector('[data-cm-assistant-launcher]');
            const r = panel.getBoundingClientRect();
            const fabCs = getComputedStyle(fab);
            const noktalar = [[10, 10], [195, 422], [195, 830], [380, 830]];
            const hepsiPanelde = noktalar.every(([x, y]) => {
                const hit = document.elementFromPoint(x, y);
                return Boolean(hit && (hit === panel || panel.contains(hit)));
            });
            return {
                top: Math.round(r.top),
                left: Math.round(r.left),
                width: Math.round(r.width),
                height: Math.round(r.height),
                fabDisplay: fabCs.display,
                hepsiPanelde,
            };
        }"""
    )
    assert olcum["top"] == 0 and olcum["left"] == 0, olcum
    assert olcum["width"] == 390 and olcum["height"] == 844, olcum
    assert olcum["fabDisplay"] == "none", olcum
    assert olcum["hepsiPanelde"] is True, olcum

    # Panel kapatılınca FAB geri görünmeli
    page.locator("[data-cm-assistant-close]").click()
    page.wait_for_timeout(120)
    assert page.locator("[data-cm-assistant-launcher]").is_visible()
    assert runtime_errors == []

