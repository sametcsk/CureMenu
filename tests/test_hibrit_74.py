"""Görev 74 Aşama 1: hibrit karar katmanı (`src/hibrit`, `HIBRIT_KATMAN`).

T1 — ayar KAPALI = bugün: Aşama 0 sonrası dondurulmuş referans (`tests/fixtures/hibrit_kapali_referans.json`,
`scripts/hibrit_kapali_referans.py` ile üretilir) ayar kapalıyken birebir aynı kalır. Referans elle düzenlenmez.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

REFERANS = Path(__file__).parent / "fixtures" / "hibrit_kapali_referans.json"


def _referans() -> dict:
    return json.loads(REFERANS.read_text(encoding="utf-8"))


def test_ayar_varsayilan_acik_ve_paket_tek_anahtardan_okur(monkeypatch) -> None:
    from src import hibrit
    from src.config import Settings, settings

    assert Settings.model_fields["HIBRIT_KATMAN"].default is True  # kurucu kararı 15 Kas 2026
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    assert hibrit.acik() is False
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    assert hibrit.acik() is True


# ── Adım 2: tablolar (T8 önbellek tutarlılığı, T9 sıfır-PHI sayaç, T13 migration paritesi) ──

_KISISEL_KOLON_IZLERI = ("account", "hesap", "profil", "telefon", "email", "mesaj", "kullanici", "ilac")


def _kolonlar(tablo: str) -> list[str]:
    from src.db.core import _ensure_db, get_connection

    _ensure_db()
    with get_connection() as conn:
        return [r[1] for r in conn.execute(f"PRAGMA table_info({tablo})").fetchall()]


@pytest.mark.parametrize("tablo", ["bilgi_onbellegi", "bosluk_sayaci"])
def test_t8_t9_tablolarda_kisisel_kolon_yok(tablo) -> None:
    kolonlar = _kolonlar(tablo)
    assert kolonlar, f"{tablo} _ensure_db ile yaratılmalı (alembic 0022 paritesi: test_migration_parity)"
    assert not [k for k in kolonlar if any(iz in k.casefold() for iz in _KISISEL_KOLON_IZLERI)]


def test_t8_ayni_anahtar_ayni_icerik_ilk_yazan_kazanir_surum_ayri() -> None:
    from src.hibrit import depo

    ilk = depo.onbellek_yaz("tipik_icerik", "borek", "i1|k1", {"malzemeler": [{"ad": "yufka", "rol": "temel"}]},
                            "canli_aday", "model-a")
    ikinci = depo.onbellek_yaz("tipik_icerik", "borek", "i1|k1", {"malzemeler": [{"ad": "baska", "rol": "temel"}]},
                               "canli_aday", "model-b")
    assert ikinci == ilk  # aynı ad herkese aynı içerik: sonraki yazım öncekini ezmez
    assert depo.onbellek_oku("tipik_icerik", "borek", "i1|k1")["icerik"]["malzemeler"][0]["ad"] == "yufka"
    assert depo.onbellek_oku("tipik_icerik", "borek", "i2|k1") is None  # istem/katalog sürümü değişince yeniden üretilir
    with pytest.raises(ValueError):
        depo.onbellek_yaz("tipik_icerik", "x", "s", {}, "onayli", "m")  # bilinmeyen durum


def test_t9_bosluk_sayaci_ilac_yalniz_skaler_besin_adi_sayilir() -> None:
    import sqlite3

    from src.db.core import get_connection
    from src.hibrit import depo

    depo.bosluk_besin("icerik", "Mercimekli Börek", ay="2026-11")
    depo.bosluk_besin("icerik", "mercimekli börek", ay="2026-11")
    depo.bosluk_kuralsiz_ilac(ay="2026-11")
    depo.bosluk_kuralsiz_ilac(ay="2026-11")
    with get_connection() as conn:
        satirlar = conn.execute("SELECT tur, anahtar, sayi FROM bosluk_sayaci WHERE ay = '2026-11' ORDER BY tur").fetchall()
        assert [tuple(s) for s in satirlar] == [("icerik", depo.besin_anahtari("Mercimekli Börek"), 2), ("kuralsiz_ilac", "-", 2)]
        with pytest.raises(sqlite3.IntegrityError):  # DUR-2 DB düzeyinde: ilaç satırına ad yazılamaz
            conn.execute("INSERT INTO bosluk_sayaci (ay, tur, anahtar, sayi) VALUES ('2026-11', 'kuralsiz_ilac', 'amlodipin', 1)")


def test_t9_bosluk_sayaci_best_effort_hata_urun_istegini_bozmaz(monkeypatch) -> None:
    from src.hibrit import depo

    def patla(*a, **k):
        raise RuntimeError("db yok")

    monkeypatch.setattr(depo, "get_connection", patla)
    depo.bosluk_besin("icerik", "börek")  # istisna fırlatmaz
    depo.bosluk_kuralsiz_ilac()


# ── Adım 3: ilaç kimlik kataloğu (RxNorm IN/MIN), kimliği belli kuralsız ilaç, taslak ilaç (T4, T10) ──

TANINMAYAN = "Tansiyon ilacı"
ANAHTARSIZ_KURALLAR = ("warfarin-vitamin-k-consistency:v2", "levothyroxine-absorption-timing:v2",
                       "ciprofloxacin-dairy-alone-timing:v2")
BESINLER = ("elma", "süt", "ıspanak", "greyfurt", "mercimek çorbası", "yoğurt")


@pytest.fixture
def hibrit_acik(monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)


@pytest.fixture
def hibrit_kapali(monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)


def _kart(ilaclar, ad, *, alerjiler=()):
    from src.quality.besin_karari import besin_karari
    from src.quality.food_constraints import resolve_food_constraints

    fc = resolve_food_constraints({"ilaclar": list(ilaclar), "alerjiler": list(alerjiler)})
    return fc, besin_karari(fc, list(ilaclar), [], ad)


def test_t4_tuzak_kilitleri_kimlik_yalniz_hibrit_modulunden() -> None:
    from src.hibrit.kimlik import kimligi_belli
    from src.medical_knowledge.medication_rules import taslak_ilac_mi
    from src.medical_knowledge.normalizer import canonical_medication_name

    assert canonical_medication_name("amlodipine") is None  # kural kataloğu değişmedi
    assert taslak_ilac_mi("amlodipine") is False
    assert kimligi_belli("amlodipine") and kimligi_belli("Amlodipine")
    assert kimligi_belli("amlodipine / benazepril")  # iki etken de kuralsız
    assert not kimligi_belli(TANINMAYAN)
    assert not kimligi_belli("warfarin")  # kurallı ilaç bugünkü yolda
    # Kurallı ilacın tuzu/türevi/kombinasyonu kuralsız sayılmaz (kural atlanmaz; tanınmayan kalır, fail-closed).
    for ad in ("lithium carbonate", "ramiprilat", "amlodipine / valsartan", "levothyroxine / liothyronine"):
        assert not kimligi_belli(ad), ad


def test_katalog_kaynagi_kayitli_ve_kurallı_16_ilac_katalogda() -> None:
    from src.hibrit.kimlik import KATALOG_YOLU
    from src.rules.registry import load_medications_unified

    veri = json.loads(KATALOG_YOLU.read_text(encoding="utf-8"))
    kaynak = veri["kaynak"]
    assert kaynak["url"].startswith("https://rxnav.nlm.nih.gov/") and kaynak["surum"] and len(kaynak["ham_sha256"]) == 64
    adlar = {ad for _, ad, _ in veri["kimlikler"]}
    assert {m["id"] for m in load_medications_unified()["medications"]} <= adlar
    assert {tur for _, _, tur in veri["kimlikler"]} == {"IN", "MIN"}


def test_t4_kuralsiz_ilac_hibrit_kapali_bugunku_gibi_taninmayan(hibrit_kapali) -> None:
    from src.quality.besin_karari import EMIN_DEGIL

    fc, kart = _kart(["amlodipine"], "elma")
    assert fc.unresolved_medication_items == ("amlodipine",) and fc.kuralsiz_ilaclar == ()
    assert kart.karar == EMIN_DEGIL and kart.kural_kimlikleri == ("medication:unknown",)


@pytest.mark.parametrize("besin", BESINLER)
def test_t4_kuralsiz_ilac_hibrit_acik_genel_bilgi_kart_kural_yok_degil(besin, hibrit_acik) -> None:
    from src.messages import KAYNAK_GENEL_BILGI, KURALSIZ_ILAC_NOTU

    fc, kart = _kart(["amlodipine"], besin)
    assert fc.unresolved_medication_items == () and fc.unresolved_profile_items == ()
    assert fc.kuralsiz_ilaclar == ("amlodipine",)
    assert "rules:no_match" not in kart.kural_kimlikleri and "medication:unknown" not in kart.kural_kimlikleri
    assert "medication:kuralsiz" in kart.kural_kimlikleri and KURALSIZ_ILAC_NOTU in kart.gerekce
    assert "amlodipine" not in " ".join(kart.gerekce)  # not adsız (LLM sürümüne ad taşımaz)
    assert KAYNAK_GENEL_BILGI in kart.sozluk()["kaynak_etiketi"]
    # Kurucu kararı (16 Kas 2026): "Kayıtlı kısıt bulunmadı" okunamaz; Emin değilim da yok (çıkmaz yok), seviye en az Dikkat.
    from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KISIT_YOK

    assert kart.karar in (DIKKAT, EMIN_DEGIL) and kart.karar != KISIT_YOK
    assert kart.gerekce[0].startswith("İlaç kaydın var, bu yemek için")


def test_t4_amlodipin_greyfurt_yanlis_guvence_vermez(hibrit_acik) -> None:
    """Kuralı olmayan ilaç + besin: kart yeşile düşmez; seviye Dikkat, gerekçe ilk cümlesi 'kural yok' der."""
    from src.messages import KURALSIZ_ILAC_NOTU
    from src.quality.besin_karari import DIKKAT

    for besin in ("greyfurt", "elma", "ıspanak"):
        _, kart = _kart(["amlodipine"], besin)
        assert kart.karar == DIKKAT, besin
        assert kart.gerekce == (KURALSIZ_ILAC_NOTU,), besin
        assert kart.kural_kimlikleri == ("medication:kuralsiz",), besin


@pytest.mark.parametrize("besin", BESINLER)
def test_t4_kuralsiz_ilac_eklemek_kurallı_ilacin_kartini_gevsetmez(besin, hibrit_acik) -> None:
    """Kuralsız ilaç eklemek sıkılaştırabilir (en az Dikkat) ama kurallı ilacın kartını asla gevşetmez."""
    from src.quality.besin_karari import DIKKAT, KISIT_YOK

    sira = {KISIT_YOK: 0, DIKKAT: 1, "Emin değilim": 2, "Kaçın": 3}
    _, yalniz = _kart(["warfarin"], besin)
    _, birlikte = _kart(["amlodipine", "warfarin"], besin)
    assert sira[birlikte.karar] >= max(sira[yalniz.karar], sira[DIKKAT]) or birlikte.karar == "Kaçın"
    assert set(yalniz.kural_kimlikleri) - {"rules:no_match"} <= set(birlikte.kural_kimlikleri)


def test_t4_taninmayan_ilac_hibrit_acikken_de_degismez(hibrit_acik) -> None:
    from src.quality.besin_karari import EMIN_DEGIL

    fc, kart = _kart([TANINMAYAN, "amlodipine"], "elma")
    assert fc.unresolved_medication_items == (TANINMAYAN,)
    assert kart.karar == EMIN_DEGIL and "medication:unknown" in kart.kural_kimlikleri


def test_t4_kacin_kartina_genel_bilgi_notu_eklenmez(hibrit_acik) -> None:
    from src.quality.besin_karari import KACIN

    _, kart = _kart(["amlodipine"], "fıstık ezmesi", alerjiler=["fıstık"])
    assert kart.karar == KACIN and "medication:kuralsiz" not in kart.kural_kimlikleri


def test_anahtarsiz_uc_ilac_kurali_taslak_onay_kaydi_uydurulmadi() -> None:
    from src.medical_knowledge.medication_rules import kural_taslak_mi
    from src.medical_knowledge.provenance import get_rule_provenance

    for kimlik in ANAHTARSIZ_KURALLAR:
        assert kural_taslak_mi(kimlik), kimlik
        assert not get_rule_provenance(kimlik).get("onaylayan"), kimlik  # kayda onay yazılmadı


def test_taslak_ilac_eslesmeyen_besin_kapali_emin_degil_acik_genel_bilgi(monkeypatch) -> None:
    from src.config import settings
    from src.messages import TASLAK_ILAC_GENEL_NOTU
    from src.quality.besin_karari import EMIN_DEGIL

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    _, kapali = _kart(["ciprofloxacin"], "elma")
    assert kapali.karar == EMIN_DEGIL and "medication:taslak_kapsam_disi" in kapali.kural_kimlikleri  # sıkılaşma
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    _, acik = _kart(["ciprofloxacin"], "elma")
    assert acik.karar not in (EMIN_DEGIL, "Kayıtlı kısıt bulunmadı")  # çıkmaz yok, yanlış güvence de yok (Dikkat)
    assert "medication:taslak_genel" in acik.kural_kimlikleri and TASLAK_ILAC_GENEL_NOTU in acik.gerekce
    assert not {"medication:taslak_kapsam_disi", "rules:no_match"} & set(acik.kural_kimlikleri)


def test_taslak_ilac_eslesen_kural_her_iki_modda_ayni(monkeypatch) -> None:
    from src.config import settings

    kartlar = []
    for deger in (False, True):
        monkeypatch.setattr(settings, "HIBRIT_KATMAN", deger)
        kartlar.append(_kart(["ciprofloxacin"], "süt")[1])
    assert kartlar[0].karar == kartlar[1].karar
    assert all("ciprofloxacin-dairy-alone-timing:v2" in k.kural_kimlikleri for k in kartlar)


def test_taslak_ilac_ile_taninmayan_ilac_gevsemez(hibrit_acik) -> None:
    from src.quality.besin_karari import EMIN_DEGIL

    _, kart = _kart(["ciprofloxacin", TANINMAYAN], "elma")
    assert kart.karar == EMIN_DEGIL and "medication:unknown" in kart.kural_kimlikleri


def test_yakin_yazim_yalniz_oneri_teyitsiz_kimlik_yok(hibrit_acik) -> None:
    from src.hibrit.kimlik import kimligi_belli, oneriler

    assert not kimligi_belli("Amlodipin")  # Türkçe yazım kendiliğinden eşlenmez
    assert "amlodipine" in oneriler("Amlodipin")
    assert oneriler("amlodipine") == [] and oneriler(TANINMAYAN) == []


# T10: teyit yalnız o profile yazılır; teyitsiz/önerilmemiş eşleme kaydedilmez; başka hesap etkilenmez.

def _giris(client, telefon, ilaclar):
    from tests.test_api import login_with_profile

    login_with_profile(client, telefon, "Hibrit Test", ilaclar=ilaclar)
    me = client.get("/api/profile/me").json()
    return me, me["profil"]["ana_kullanici"]["id"]


def test_t10_oneri_profil_ekraninda_teyit_yalniz_o_profile(client, hibrit_acik) -> None:
    from src.database import profil_getir_db

    me, ana_id = _giris(client, "5557474301", ["Amlodipin", "metformin"])
    assert me["taninmayan_ilaclar"][ana_id] == ["Amlodipin"]
    assert "amlodipine" in me["ilac_onerileri"][ana_id]["Amlodipin"]
    _, baska_id = _giris(client, "5557474302", ["Amlodipin"])
    res = client.post("/api/profile/ilac-teyit", json={"uye_id": baska_id, "girilen_ad": "Amlodipin",
                                                       "etken_madde": "amlodipine"})
    assert res.status_code == 200 and res.json()["taninmayan_ilaclar"] == []
    assert profil_getir_db("5557474302").ana_kullanici.ilaclar == ["amlodipine"]
    assert profil_getir_db("5557474301").ana_kullanici.ilaclar == ["Amlodipin", "metformin"]  # başka hesap aynı
    # Başka hesabın üyesi bu oturumdan teyit edilemez.
    res = client.post("/api/profile/ilac-teyit", json={"uye_id": ana_id, "girilen_ad": "Amlodipin",
                                                       "etken_madde": "amlodipine"})
    assert res.status_code == 404
    assert profil_getir_db("5557474301").ana_kullanici.ilaclar == ["Amlodipin", "metformin"]


@pytest.mark.parametrize("girilen, etken", [("Amlodipin", "warfarin"), ("Amlodipin", "amlodipin"),
                                            ("Yok İlaç", "amlodipine")])
def test_t10_teyitsiz_ya_da_onerilmemis_esleme_kaydedilmez(girilen, etken, client, hibrit_acik) -> None:
    from src.database import profil_getir_db
    from src.messages import ILAC_TEYIT_GECERSIZ

    _, ana_id = _giris(client, "5557474303", ["Amlodipin"])
    res = client.post("/api/profile/ilac-teyit", json={"uye_id": ana_id, "girilen_ad": girilen, "etken_madde": etken})
    assert res.status_code == 422 and ILAC_TEYIT_GECERSIZ in res.text
    assert profil_getir_db("5557474303").ana_kullanici.ilaclar == ["Amlodipin"]


def test_t10_on_yuz_teyit_dugmesi_kacisli_oznitelikte_kullanici_verisi_yok() -> None:
    kaynak = Path("frontend/modules/profile-family-manager.js").read_text(encoding="utf-8")
    govde = kaynak.split("function ilacTeyitDugmeleri(memberId) {", 1)[1].split("\n}", 1)[0]
    assert "escapeHtml(girilen)" in govde and "escapeHtml(etken)" in govde
    assert 'data-ilac-teyit="${teyitAdaylari.length - 1}"' in govde  # öznitelikte yalnız sıra numarası
    assert "data.ilac_onerileri" in kaynak and "/api/profile/ilac-teyit" in kaynak


def test_t10_hibrit_kapali_oneri_yok_teyit_kapali(client, hibrit_kapali) -> None:
    me, ana_id = _giris(client, "5557474304", ["Amlodipin"])
    assert me["ilac_onerileri"] == {}
    res = client.post("/api/profile/ilac-teyit", json={"uye_id": ana_id, "girilen_ad": "Amlodipin",
                                                       "etken_madde": "amlodipine"})
    assert res.status_code == 409


@pytest.mark.parametrize("vaka", _referans()["vakalar"], ids=lambda v: v["profil_adi"])
def test_t1_ayar_kapali_kartlar_referansla_birebir(vaka, monkeypatch) -> None:
    from src.config import settings
    from src.quality.besin_karari import karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    profil = vaka["profil"]
    kartlar = karar_kartlari(resolve_food_constraints(profil), profil.get("ilaclar", []),
                             profil.get("hastaliklar", []), _referans()["besinler"])
    assert [k.sozluk() for k in kartlar] == vaka["kartlar"]
