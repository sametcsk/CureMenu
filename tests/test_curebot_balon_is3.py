"""Görev 84 İş 3: CureBot sohbet balonu (Seçenek A + 4 kurucu düzeltmesi) backend & statik sözleşme testleri."""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import chat_guvenlik as cg
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KACIN, KISIT_YOK, KararKarti
from tests.sahte_ayristirici import oge, tablo_ayristirici
from tests.test_sohbet_uygunluk_50b import _ayristirici, _olaylar, _taslak, _uygunluk, llm_yok  # noqa: F401


def _sentetik_snap(*, hastaliklar=(), alerjiler=(), ilaclar=(), intoleranslar=()):
    return SimpleNamespace(
        account_id="hesap-is3",
        target_id="u1",
        target_name="Test Kisi",
        target_scope="self",
        target_key="kendim",
        diseases=tuple(hastaliklar),
        allergies=tuple(alerjiler),
        medications=tuple(ilaclar),
        intolerances=tuple(intoleranslar),
        goals=(),
        ages=(34,),
        kisi_adlari=("Test Kisi",),
        uye_profilleri=(),
    )


def _sentetik_coklu_profil() -> KullaniciProfili:
    ana = AileUyesi(
        id="ana-1",
        ad="Test Hesap",
        yas=34,
        boy=172,
        kilo=70,
        cinsiyet=Cinsiyet.KADIN,
        alerjiler=["yer fıstığı"],
    )
    uye = AileUyesi(
        id="uye-deniz",
        ad="Deniz",
        yas=29,
        boy=166,
        kilo=60,
        cinsiyet=Cinsiyet.KADIN,
        yakinlik="kardes",
        alerjiler=["süt"],
    )
    return KullaniciProfili(telefon="5550084301", ana_kullanici=ana, aile_uyeleri=[uye])


# --- Düzeltme 2: LLM metni güvenlik iddiası taşıyamaz ---


def test_cikisi_denetle_guvenli_ve_sorunsuz_iddiasini_yumusatir(monkeypatch):
    """Mevcut iddia yumuşatıcısı (soften_generated_guidance) cikisi_denetle çıktısında da çalışmalı."""
    taslak = "Elma senin için tamamen güvenli ve sorunsuz bir seçenektir."
    _ayristirici(monkeypatch, tablo_ayristirici({taslak: _taslak(oge("elma", (), "oneriliyor"))}))
    snap = _sentetik_snap(alerjiler=["yer fıstığı"])
    tg = cg.tur_baslat(snap, "Ara öğün öner", [])
    son, _, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert "güvenli" not in son.casefold(), son
    assert "sorunsuz" not in son.casefold(), son


@pytest.mark.parametrize(
    "taslak",
    [
        "Elma tüketmende risk yok, rahatça yiyebilirsin.",
        "Bu seçenek için hiçbir sakıncası yok, sorun olmaz.",
        "Bu öğün zarar vermez, etkileşimi yok.",
    ],
)
def test_cikis_celiskisi_guvence_iddiasini_mevcut_mekanizmayla_yakalar(monkeypatch, taslak):
    """Mevcut `_GUVENCE` mekanizması uyarı kartı olmayan LLM metnindeki güvenlik iddiasını da yakalamalı."""
    _ayristirici(monkeypatch, tablo_ayristirici({taslak: _taslak(oge("elma", (), "oneriliyor"))}))
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)
    snap = _sentetik_snap(alerjiler=["yer fıstığı"])
    tg = cg.tur_baslat(snap, "Ara öğün öner", [])
    assert cg.cikis_celiskisi(tg, taslak) != [], f"Güvence iddiası yakalanmadı: {taslak}"
    son, _, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert son == cg.CIKIS_GUVENLI_DEGIL


# --- Düzeltme 3: LLM metninde önerilen Kaçın/Emin değilim besinleri balona öneri olarak geçmez ---


def test_cikisi_denetle_alerji_kacin_onerisini_balona_gecirmez(monkeypatch):
    """Alerji profilinde sahte LLM Kaçın olan besini önerir → balonda öneri olarak çıkmaz (fail-closed)."""
    taslak = "Ara öğün olarak fıstık ezmesi yiyebilirsin."
    _ayristirici(monkeypatch, tablo_ayristirici({taslak: _taslak(oge("fıstık ezmesi", (), "oneriliyor"))}))
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)
    snap = _sentetik_snap(alerjiler=["yer fıstığı"])
    tg = cg.tur_baslat(snap, "Ara öğün öner", [])
    son, kartlar, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert son == cg.CIKIS_GUVENLI_DEGIL
    assert "fıstık" not in son.casefold()
    assert any(k.karar == KACIN for k in kartlar)


@pytest.mark.parametrize("besin", ["sosis", "tuz ikamesi"])
def test_cikisi_denetle_kbh_kural_besini_onerisini_balona_gecirmez(monkeypatch, besin):
    """KBH profilinde sahte LLM kural kapsamındaki (Emin değilim) besini önerir → balonda öneri olarak çıkmaz."""
    taslak = f"Kahvaltıda {besin} tercih edebilirsin."
    _ayristirici(monkeypatch, tablo_ayristirici({taslak: _taslak(oge(besin, (), "oneriliyor"))}))
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)
    snap = _sentetik_snap(hastaliklar=["kronik böbrek hastalığı"])
    tg = cg.tur_baslat(snap, "Kahvaltı öner", [])
    son, kartlar, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert son == cg.CIKIS_KBH_ONERI_ENGEL
    assert besin not in son.casefold()
    assert any(k.karar == EMIN_DEGIL for k in kartlar)


def test_saf_kbh_sahte_llm_elma_onerisi_uretim_karariyla_engellenir_sorulan_kart_kalir(monkeypatch):
    """İş 3 merge öncesi (madde 1) + İş 4 ek kontrol: saf KBH profilinde sahte LLM 'elma' önerir →
    uretim_karari engeller, mesaj nedeni açıkça söyler (evre/tahlil/diyetisyen), sorulan besinin kartı kalır."""
    taslak = "Bunun yerine elma deneyebilirsin."
    _ayristirici(monkeypatch, tablo_ayristirici({taslak: _taslak(oge("elma", (), "oneriliyor"))}))
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)
    snap = _sentetik_snap(hastaliklar=["kronik böbrek hastalığı"])
    tg = cg.tur_baslat(snap, "Muz yerine ne yiyebilirim?", [])
    son, kartlar, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert son == cg.CIKIS_KBH_ONERI_ENGEL
    assert cg.cikis_engellendi_mi(son) is True
    son_kucuk = son.casefold()
    assert "böbrek" in son_kucuk and "evre" in son_kucuk and "tahlil" in son_kucuk and "diyetisyen" in son_kucuk, son
    assert "alternatif önermemi" not in son_kucuk, son
    assert "elma" not in son_kucuk
    kart_adlari = [k.yemek.casefold() for k in kartlar]
    assert "muz" in kart_adlari, f"Sorulan besinin kartı kalmalı: {kart_adlari}"
    assert "elma" not in kart_adlari, f"Engellenen öneri karta sızmamalı: {kart_adlari}"


def test_kbh_alerji_ve_kisitsiz_profil_davranisi_korunur(monkeypatch):
    """KBH+alerji profilinde öneri durur; kısıtsız profilde ve KBH uyarı/bilgi metninde mevcut davranış değişmez."""
    taslak_oneri = "Ara öğünde elma yiyebilirsin."
    taslak_uyari = "Muz hakkında böbrek evrene göre diyetisyeninle görüşmelisin."
    _ayristirici(
        monkeypatch,
        tablo_ayristirici({
            taslak_oneri: _taslak(oge("elma", (), "oneriliyor")),
            taslak_uyari: _taslak(oge("muz", (), "uyariliyor")),
        }),
    )
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)

    # 1) KBH + alerji: öneri yine durur ve KBH nedenini söyler
    tg_kbh_alerji = cg.tur_baslat(_sentetik_snap(hastaliklar=["kronik böbrek hastalığı"], alerjiler=["yer fıstığı"]), "Muz yerine ne yesem?", [])
    son_ka, kartlar_ka, _ = asyncio.run(cg.cikisi_denetle(tg_kbh_alerji, taslak_oneri))
    assert son_ka == cg.CIKIS_KBH_ONERI_ENGEL
    assert "elma" not in son_ka.casefold()
    assert any(k.yemek.casefold() == "muz" for k in kartlar_ka)

    # 2) Saf KBH'de öneri olmayan (uyarı/yönlendirme) metin: 33b/50b korunur
    tg_kbh_uyari = cg.tur_baslat(_sentetik_snap(hastaliklar=["kronik böbrek hastalığı"]), "Muz nasıl?", [])
    son_u, _, _ = asyncio.run(cg.cikisi_denetle(tg_kbh_uyari, taslak_uyari))
    assert not cg.cikis_engellendi_mi(son_u) and "diyetisyeninle" in son_u.casefold()

    # 3) Kısıtsız (boş) profil: öneri serbest
    tg_bos = cg.tur_baslat(_sentetik_snap(), "Ara öğün öner", [])
    son_bos, _, _ = asyncio.run(cg.cikisi_denetle(tg_bos, taslak_oneri))
    assert "elma" in son_bos.casefold()


# --- Düzeltme 4: Çoklu kişide kisi_bolumleri dinamik üretilir, birleşik kart korunur ---


def test_kart_olayi_coklu_kisi_bolumlerini_dinamik_uretir():
    profil = _sentetik_coklu_profil()
    snap = resolve_profile_snapshot_from_profile("hesap-is3", profil, "multi:kendim+uye-deniz")
    assert len(snap.uye_profilleri) == 2

    tg = cg.tur_baslat(snap, "Fıstık ezmesi ve süt olur mu?", [])
    olay = cg.kart_olayi(tg.kartlar, snap)

    # Birleşik kartlar çıkış denetimi ve geriye dönük sözleşme için kalır
    assert olay["kartlar"]
    assert "kisi_bolumleri" in olay and len(olay["kisi_bolumleri"]) == 2
    etiketler = {b["hedef_etiketi"]: b for b in olay["kisi_bolumleri"]}
    assert set(etiketler.keys()) == {"Deniz için", "Senin için"}

    deniz_kararlari = {k["yemek"].casefold(): k["karar"] for k in etiketler["Deniz için"]["kartlar"]}
    senin_kararlari = {k["yemek"].casefold(): k["karar"] for k in etiketler["Senin için"]["kartlar"]}
    assert any("süt" in ad and karar == KACIN for ad, karar in deniz_kararlari.items())
    assert any("fıstık" in ad and karar == KACIN for ad, karar in senin_kararlari.items())
    # Deniz'de yer fıstığı alerjisi yok → Kaçın olmamalı; ana kullanıcıda süt alerjisi yok → Kaçın olmamalı
    assert all(karar != KACIN for ad, karar in deniz_kararlari.items() if "fıstık" in ad)
    assert all(karar != KACIN for ad, karar in senin_kararlari.items() if "süt" in ad)


# --- Seçenek A: HTTP /api/chat doğrudan uygunluk sorusunda karar_karti tek kanal ---


def test_http_uygunluk_sorusu_karar_karti_tek_kanal_ve_cift_gosterim_yok(client, llm_yok, monkeypatch):  # noqa: F811
    from tests.test_api import login_with_profile

    mesaj = "nutella yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("nutella"))}))
    login_with_profile(client, "5555084302", "Secenek A", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    assert r.status_code == 200
    olaylar = _olaylar(r.text)
    metin = "".join(d.get("chunk", "") for e, d in olaylar if e == "message")
    kartlar = [k for e, d in olaylar if e == "karar_karti" for k in d["kartlar"]]
    assert any("nutella" in k["yemek"].casefold() and k["karar"] == EMIN_DEGIL for k in kartlar)
    # Metin karar maddesini tekrarlamaz (tek kanal = karar_karti); yalnız kısa sohbet yönlendirmesi döner
    assert "**nutella" not in metin.casefold()
    assert "Kayıtlı profiline göre kural motorunun kararı:" not in metin
    assert metin.strip()


def test_http_saf_kbh_oneri_engeli_nedeni_ve_sorulan_besin_kartini_dondurur(client, llm_yok, monkeypatch):  # noqa: F811
    """İş 4 Ek Kontrol: gerçek /api/chat SSE akışında saf KBH profilinde sahte LLM önerisi engellenince
    evre/tahlil/diyetisyen nedeni döner ve sorulan besinin (muz) kartı korunur."""
    from tests.test_api import login_with_profile

    mesaj = "Muz hakkında dikkat etmem gerekenler neler?"
    taslak = "Muz yerine ara öğünde elma deneyebilirsin."

    async def sahte_graf(_state):
        yield {"sef_node": {"tarif_metni": taslak, "guvenli_mi": True}}

    _ayristirici(
        monkeypatch,
        tablo_ayristirici({
            mesaj: _taslak(oge("muz", (), "notr")),
            taslak: _taslak(oge("elma", (), "oneriliyor")),
        }),
    )
    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", sahte_graf)
    monkeypatch.setattr("src.routers.chat.havuz_yolu_mu", lambda *_a, **_k: False)
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: cevap)
    login_with_profile(client, "5555084409", "KBH Http", hastaliklar=["kronik böbrek hastalığı"])

    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    assert r.status_code == 200
    olaylar = _olaylar(r.text)
    metin = "".join(d.get("chunk", "") for e, d in olaylar if e == "message")
    kartlar = [k for e, d in olaylar if e == "karar_karti" for k in d["kartlar"]]
    assert metin == cg.CIKIS_KBH_ONERI_ENGEL
    assert "elma" not in metin.casefold()
    assert any(k["yemek"].casefold() == "muz" and k["karar"] == EMIN_DEGIL for k in kartlar), kartlar
    assert all(k["yemek"].casefold() != "elma" for k in kartlar), kartlar


# --- Statik sözleşme: kırmızı kutu yok, nötr gri kısıt-yok, dipnot, XSS-güvenli işleyici ---


def test_chat_widget_balon_statik_sozlesme():
    js = Path("frontend/modules/chat-widget.js").read_text(encoding="utf-8")
    assert ".cm-karar-karti" not in js, "Eski kırmızı karar kartı sınıfı kalkmalı"
    assert "renderBubbleMarkdownSafe" in js
    assert "ilac_dipnotlari" in js and "kombinasyon_notlari" in js
    assert "kisi_bolumleri" in js
    # Düzeltme 1: 'Kayıtlı kısıt bulunmadı' etiketi yeşil olmamalı (nötr gri).
    assert "cm-seviye-etiket" in js
    assert "openModal" not in js
    # Sözleşme notu: weekly-actions.js openModal innerHTML kullanır; chat-widget LLM metnini escapeHtml üzerinden işler.
    wa = Path("frontend/modules/weekly-actions.js").read_text(encoding="utf-8")
    assert "refs.content.innerHTML = contentHtml;" in wa
