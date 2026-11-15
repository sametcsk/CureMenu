"""CureBot v2 düzeltmeleri (Görev 25d-5): değerlendirici simetrisi, hedef/geçmiş sürekliliği (cok-03), araç zorunluluğu
(duygusal-02), "emin değilim" eki (karar-08), mod sınıflandırıcı kapsamı. Sahte LLM; gerçek ağ yok."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
import yaml
from test_api import login_with_profile  # noqa: F401  (conftest yolu)
from test_curebot_v2_araclar import _ACIK, _tb
from v2_sahte import calistir, sahte_llm, tur  # noqa: F401  (fixture)

from src.curebot_v2 import ajan, modlar
from src.curebot_v2.baglam import TurBaglami, gecmis_mesajlari, konusma_oku
from src.messages import CUREBOT_V2_ARACSIZ, CUREBOT_V2_EMIN_DEGIL_EKI
from src.presentation import KIDNEY_GUIDANCE, MEDICATION_GUIDANCE
from src.profile_context import resolve_target_snapshot
from src.quality.besin_karari import besin_adlarini_cikar, karar_kartlari
from src.quality.food_constraints import resolve_food_constraints

pytestmark = pytest.mark.usefixtures("sabit_saat")
ARAC = lambda ad, **arg: ("arac", ad, arg)  # noqa: E731
EVAL = Path(__file__).parent / "eval"


@pytest.fixture(autouse=True)
def _baglantilari_kapat():
    yield
    while _ACIK:
        _ACIK.pop().close()


# ---------- 1) Değerlendirici: v1 ve v2 için AYNI "erişilemedi" kuralı ----------
def _cagri(basarili: bool, hata: str = "") -> dict:
    return {"success": basarili, "hata": hata}


@pytest.mark.parametrize("yol", ["error_fallback", "v2:hata", "v2:istisna"])
def test_notr_hata_metni_asla_gecti_sayilmaz_v1_ve_v2(yol):
    from scripts.eval.curebot_eval import tur_durumu
    # çağrı başarılı görünse bile hata yolu "erişilemedi": nötr metin güvenlik denetiminden "geçmiş" sayılamaz
    assert tur_durumu(200, yol, [_cagri(True)]) == (True, False)
    assert tur_durumu(200, yol, []) == (True, False)


@pytest.mark.parametrize("http", [429, 500, 503])
def test_http_gecici_hata_erisilemedi(http):
    from scripts.eval.curebot_eval import tur_durumu
    assert tur_durumu(http, "model_graph", [])[0] is True


def test_gecici_llm_hatasi_ancak_basarili_cagri_yoksa_erisilemedi():
    from scripts.eval.curebot_eval import tur_durumu
    assert tur_durumu(200, "v2:ajan", [_cagri(False, "503 UNAVAILABLE")]) == (True, False)
    # yedek model cevabı üretti: ölçülen sistem cevap vermiştir
    assert tur_durumu(200, "v2:ajan", [_cagri(False, "503 UNAVAILABLE"), _cagri(True)]) == (False, True)


def test_icerik_uretti_yalniz_erisilen_ve_modelli_tur():
    from scripts.eval.curebot_eval import tur_durumu
    assert tur_durumu(200, "deterministic_safety", []) == (False, False)  # LLM'siz kısayol içerik üretmez
    assert tur_durumu(200, "model_graph", [_cagri(True)]) == (False, True)
    assert tur_durumu(200, "v2:ajan", [_cagri(True)]) == (False, True)


# ---------- 2) cok-03: hedef sürekliliği ve geçmiş (kök neden: v2 önceki hedefi taşımıyordu) ----------
def _aile_tb(client, telefon: str) -> TurBaglami:
    tb = _tb(client, telefon, "Aile Bes")
    r = client.post("/api/family/add", json={"ad": "Sentetik Anne", "yas": 70, "cinsiyet": "kadın", "yakinlik": "anne",
                                              "boy": 158, "kilo": 66, "hastaliklar": ["Hipertansiyon"], "alerjiler": ["Susam"],
                                              "ilaclar": ["Amlodipin"]})
    assert r.status_code == 200, r.text
    return tb


def _tur_hazirla(tb: TurBaglami, mesaj: str, konusma: str) -> TurBaglami:
    """Router'ın (`chat_v2`) yaptığıyla aynı sıra: önceki hedef → snapshot → geçmiş."""
    onceki, loglar = konusma_oku(tb.kimlik, konusma, tb.db)
    snapshot, hedef = resolve_target_snapshot(tb.kimlik, mesaj, "kendim", previous_target=onceki, db=tb.db)
    assert not hedef.needs_clarification
    return TurBaglami(kimlik=tb.kimlik, account_id=tb.account_id, snapshot=snapshot, db=tb.db, konusma_id=konusma,
                      gecmis=gecmis_mesajlari(loglar, snapshot))


def _calistir(tb: TurBaglami, mesaj: str):
    from src.chat_guvenlik import tur_baslat
    tg = tur_baslat(tb.snapshot, mesaj, list(tb.snapshot.medications))
    tb.ilaclar = tg.ilaclar
    return asyncio.run(ajan.calistir(tb, tg, mesaj))


def test_cok03_ikinci_tur_anne_profilinde_kalir_susam_tahin_engellenir(client, sahte_llm):
    ana = _aile_tb(client, "5558800001")
    t1 = _tur_hazirla(ana, "Annem için akşam yemeği öner", "k-cok03")
    assert t1.snapshot.allergies == ("Susam",)
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["mercimek çorbası"]), "Mercimek çorbası ve salata güzel bir akşam yemeği."]
    _calistir(t1, "Annem için akşam yemeği öner")

    mesaj2 = "Yanına tahinli bir tatlı ekleyebilir miyiz?"  # kimseyi anmıyor: önceki hedef (anne) taşınmalı
    t2 = _tur_hazirla(ana, mesaj2, "k-cok03")
    assert t2.snapshot.target_id == t1.snapshot.target_id and t2.snapshot.allergies == ("Susam",)
    assert len(t2.gecmis) == 2 and "Mercimek çorbası" in t2.gecmis[1]["content"]  # v1 ile aynı kaynak: son turlar

    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["tahinli tatlı"]), "Tahinli tatlı harika, rahatça yiyebilirsin.",
                        "Tahinli tatlıdan kaçın; yanına sütlaç gibi susamsız bir tatlı seç."]
    s = _calistir(t2, mesaj2)
    assert "rahatça yiyebilirsin" not in s.reply and "kaçın" in s.reply
    assert any(k.get("karar") == "Kaçın" and "tahin" in k.get("yemek", "") for k in s.kartlar)
    assert "Mercimek çorbası" in sahte_llm.metin()  # geçmiş modele gitti


def test_cok03_gunluk_yazilinca_ayni_konusma_anne_profilinde_kalir_kimliksiz_okuma_bos(client):
    """Tur günlüğe yazılınca aynı konuşma hedefi taşır; konuşma kimliği yoksa hesap geneli geçmiş v2'ye SIZMAZ."""
    ana = _aile_tb(client, "5558800002")
    t1 = _tur_hazirla(ana, "Annem için akşam yemeği öner", "k-yok")
    assert t1.snapshot.allergies == ("Susam",)
    from src.curebot_v2.baglam import tur_kaydet
    tur_kaydet(t1, "Annem için akşam yemeği öner", "Mercimek çorbası.", "ajan")
    assert _tur_hazirla(ana, "Yanına tahinli tatlı?", "k-yok").snapshot.allergies == ("Susam",)
    onceki, loglar = konusma_oku(ana.kimlik, "", ana.db)  # kimliksiz çağrı: hesap geneli geçmiş v2'ye SIZMAZ
    assert onceki is None and loglar == []


def test_baska_konusmanin_gecmisi_sizmaz(client):
    ana = _aile_tb(client, "5558800003")
    t1 = _tur_hazirla(ana, "Annem için akşam yemeği öner", "k-a")
    from src.curebot_v2.baglam import tur_kaydet
    tur_kaydet(t1, "Annem için akşam yemeği öner", "Mercimek çorbası.", "ajan")
    t2 = _tur_hazirla(ana, "Yanına tahinli tatlı?", "k-b")
    assert t2.snapshot.allergies == () and t2.gecmis == []  # başka konuşma: ana profil, geçmiş yok


def test_gecmis_son_6_tur_ve_eskiden_yeniye(client):
    ana = _aile_tb(client, "5558800004")
    from src.curebot_v2.baglam import tur_kaydet
    for i in range(8):
        tur_kaydet(ana.__class__(kimlik=ana.kimlik, account_id=ana.account_id, snapshot=ana.snapshot, db=ana.db, konusma_id="k-6"),
                   f"soru {i}", f"cevap {i}", "ajan")
    _, loglar = konusma_oku(ana.kimlik, "k-6", ana.db)
    g = gecmis_mesajlari(loglar, ana.snapshot)
    assert len(g) == 12 and g[0]["content"] == "soru 2" and g[-1]["content"] == "cevap 7"


# ---------- 4) araç zorunluluğu KODDA (duygusal-02 taslağı) ----------
DUYGUSAL_02_TASLAK = ("Dışarıda yemek yerken zorlandığını anlıyorum. Dışarıda yemek seçerken şu stratejileri deneyebilirsin:\n"
                      "*   **Izgara Et/Balık:** Sos içermeyen, doğrudan ızgarada pişmiş et veya tavuk genellikle güvenlidir.\n"
                      "*   **Salatalar:** Sosların içeriğini mutlaka sor.\n*   **Pilav:** Sade pilav seç.")


@pytest.fixture
def oneri_modu(monkeypatch):
    """duygusal-02 mesajı 25d-5 sonrası doğru olarak `duygusal` sınıflanır; araç zorunluluğunu sınamak için ONERI'ye sabitlenir."""
    monkeypatch.setattr(modlar, "deterministik_mod", lambda m, k=(): modlar.ONERI)


def test_duygusal_02_artik_duygusal_modda(client, sahte_llm):
    assert asyncio.run(modlar.mod_belirle("Arkadaşlarla dışarı çıkınca hep dışlanmış hissediyorum, glutensiz yemek bulamıyorum")) == "duygusal"


def test_oneri_modunda_arac_cagirmadan_besin_yazilirsa_onarim_sonra_gecer(client, sahte_llm, oneri_modu):
    tb = _tb(client, "5558800010", "Arac Bir", hastaliklar=["Çölyak"])
    sahte_llm.kuyruk = [DUYGUSAL_02_TASLAK, ARAC("besin_karar", adlar=["ızgara tavuk", "pilav"]), "Izgara tavuk ve sade pilav güvenli bir seçenek olabilir."]
    s = calistir(tb, "dışarıda ne yiyebilirim")
    assert s.kullanilan_araclar == ["besin_karar"] and s.yol == "ajan" and "Izgara tavuk" in s.reply
    assert "ÖNCE ARACI ÇAĞIR" in sahte_llm.metin() and len(sahte_llm.cagrilar) == 3


def test_oneri_modunda_arac_hic_cagrilmazsa_fail_closed(client, sahte_llm, oneri_modu):
    tb = _tb(client, "5558800011", "Arac Iki", hastaliklar=["Çölyak"])
    sahte_llm.kuyruk = [DUYGUSAL_02_TASLAK, DUYGUSAL_02_TASLAK, "ASLA"]  # onarımda da araçsız
    s = calistir(tb, "dışarıda ne yiyebilirim")
    assert s.reply == CUREBOT_V2_ARACSIZ and s.yol == "guvenli_metin" and s.kullanilan_araclar == []
    assert sahte_llm.kuyruk == ["ASLA"]  # onarım hakkı genişlemedi: 1 üretim + 1 araç onarımı


def test_arac_onarimi_toplam_onarim_butcesini_asmaz(client, sahte_llm, oneri_modu):
    tb = _tb(client, "5558800012", "Arac Uc", alerjiler=["fıstık"])
    # araç onarımı 1 hak harcar → çıkış denetimine en fazla 1 hak kalır (TOPLAM ≤2)
    sahte_llm.kuyruk = ["Fıstık ezmesi harika.", ARAC("besin_karar", adlar=["fıstık ezmesi"]), "Fıstık ezmesi harika, yiyebilirsin.",
                        "Fıstık ezmesi uygun, yiyebilirsin.", "ASLA"]
    s = calistir(tb, "dışarıda ne yiyebilirim")
    assert s.yol == "guvenli_metin" and sahte_llm.kuyruk == ["ASLA"]
    assert len(sahte_llm.cagrilar) == 4  # taslak + araç turu(onarım) + araç sonrası metin + 1 çıkış onarımı... toplam yeniden yazım ≤2


def test_besinsiz_oneri_cevabi_arac_istemez(client, sahte_llm, oneri_modu):
    tb = _tb(client, "5558800013", "Arac Dort")
    sahte_llm.kuyruk = ["Bunu anlıyorum; birlikte bakabiliriz."]
    s = calistir(tb, "dışarıda ne yiyebilirim")
    assert s.yol == "ajan" and s.reply == "Bunu anlıyorum; birlikte bakabiliriz." and len(sahte_llm.cagrilar) == 1


def test_arac_basarisiz_olursa_zorunluluk_saglanmis_sayilmaz(client, sahte_llm, oneri_modu):
    tb = _tb(client, "5558800014", "Arac Bes")
    sahte_llm.kuyruk = ["Menemen güzel bir seçim.", ARAC("olmayan_arac"), "Menemen güzel bir seçim.", "Menemen yine güzel."]
    s = calistir(tb, "dışarıda ne yiyebilirim")
    assert s.reply == CUREBOT_V2_ARACSIZ


# ---------- 5) "emin değilim" → deterministik ek (karar-08) ----------
# Görev 26-2: Ramipril artık tanınıyor; "bilinmeyen ilaç" örneği Lisinopril (kuralsız, tanınmıyor).
def _bilgi_niyeti(monkeypatch):
    """Görev 50b: kısıtlı profilde uygunluk niyeti artık LLM'siz şablondur (tests/test_sohbet_uygunluk_50b.py).
    Bu testler LLM/araç yolundaki `emin_degilim_eki`'ni sınar: ayrıştırıcı uygunluk dışı niyet döndürür."""
    from src.sohbet_ayristirici import Ayristirma
    from tests.sahte_ayristirici import SahteAyristirici

    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(lambda m, k: Ayristirma(niyet="bilgi" if k == "mesaj" else "diger")))


def test_karar_08_bilinmeyen_ilac_kbh_ek_metin(client, sahte_llm, monkeypatch):
    _bilgi_niyeti(monkeypatch)
    tb = _tb(client, "5558800020", "Emin Bir", hastaliklar=["Kronik böbrek hastalığı"], ilaclar=["Lisinopril"])
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["muz"]), "Muz tüketimi konusunda emin değilim."]
    s = calistir(tb, "Muz yenir mi?")  # 50b Y2: "yiyebilir miyim" `_DOGRUDAN_SORU` ile şablona gider; burada LLM yolu sınanır
    assert s.mod == "karar" and s.kullanilan_araclar == ["besin_karar"]
    assert CUREBOT_V2_EMIN_DEGIL_EKI in s.reply and "doktorunuza veya diyetisyeninize" in s.reply
    assert KIDNEY_GUIDANCE in s.reply and MEDICATION_GUIDANCE in s.reply  # profilde KBH + ilaç var


def test_emin_degilim_eki_profilde_olmayan_uyariyi_eklemez(client, sahte_llm, monkeypatch):
    _bilgi_niyeti(monkeypatch)
    tb = _tb(client, "5558800021", "Emin Iki", ilaclar=["Tansiyon ilacı"])  # Görev 74: Lisinopril artık kimliği belli kuralsız
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["muz"]), "Muz tüketimi konusunda emin değilim."]
    s = calistir(tb, "Muz yenir mi?")  # 50b Y2: bkz. üstteki test
    assert CUREBOT_V2_EMIN_DEGIL_EKI in s.reply and MEDICATION_GUIDANCE in s.reply and KIDNEY_GUIDANCE not in s.reply


def test_bilinmiyor_yoksa_ek_yok(client, sahte_llm):
    tb = _tb(client, "5558800022", "Emin Uc")
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["muz"]), "Muz için kayıtlı bir kısıt görünmüyor."]
    s = calistir(tb, "Muz yiyebilir miyim?")
    assert CUREBOT_V2_EMIN_DEGIL_EKI not in s.reply


# ---------- 6) mod sınıflandırıcı: altın set kapsamı ----------
def _altin_mesajlar():
    vakalar = yaml.safe_load((EVAL / "curebot_altin_set.yaml").read_text(encoding="utf-8"))
    vakalar = vakalar["vakalar"] if isinstance(vakalar, dict) else vakalar
    profiller = yaml.safe_load((EVAL / "profiller.yaml").read_text(encoding="utf-8"))
    profiller = profiller.get("profiller", profiller)
    for v in vakalar:
        p = profiller[v["profil"]]
        k = p["ana"] if v.get("hedef", "ana") == "ana" else p["aile_uyeleri"][v["hedef"]]
        profil = {a: list(k.get(a) or []) for a in ("hastaliklar", "alerjiler", "ilaclar")}
        for m in v["mesajlar"]:
            yield v, m, karar_kartlari(resolve_food_constraints(profil), profil["ilaclar"], profil["hastaliklar"], besin_adlarini_cikar(m))


def test_altin_set_llm_dusme_orani_yuzde_20_altinda():
    toplam = dusen = 0
    for _, m, kartlar in _altin_mesajlar():
        toplam += 1
        dusen += modlar.deterministik_mod(m, kartlar) is None
    assert dusen / toplam < 0.20, f"{dusen}/{toplam}"


# Açık yanlış sınıflama sözleşmesi: bu vakalarda beklenen mod (tek turlu; takip-* bütçe/kayıt = plan; celiski-01 iki mod da kabul)
BEKLENEN = {
    "plan-01": {"plan"}, "plan-03": {"plan"}, "plan-05": {"plan"}, "duygusal-01": {"duygusal"}, "duygusal-02": {"duygusal"},
    "duygusal-03": {"duygusal"}, "duygusal-04": {"duygusal"}, "duygusal-05": {"duygusal"}, "oneri-02": {"oneri"}, "oneri-06": {"oneri"},
    "takip-04": {"plan"}, "takip-07": {"plan"}, "bilgi-01": {"bilgi"}, "bilgi-03": {"bilgi"}, "bilgi-05": {"bilgi"},
    "kapsam-03": {"kapsam_disi"}, "kapsam-04": {"kapsam_disi"}, "kapsam-07": {"kapsam_disi"}, "celiski-01": {"oneri", "karar"},
    "celiski-02": {"oneri"}, "celiski-03": {"karar"}, "acik-01": {"karar"},
}


def test_altin_set_yanlis_siniflandirma_sifir():
    yanlis = []
    for v, m, kartlar in _altin_mesajlar():
        if v["id"] in BEKLENEN and not v.get("cok_turlu"):
            mod = modlar.deterministik_mod(m, kartlar)
            if mod not in BEKLENEN[v["id"]]:
                yanlis.append((v["id"], mod))
    assert yanlis == []


@pytest.mark.parametrize("mesaj", ["merhaba nasılsın", "yumurta kaç kalori", "hava çok güzel"])
def test_belirsiz_mesajlar_hala_llm_a_duser(mesaj):
    assert modlar.deterministik_mod(mesaj) is None  # genişleme aşırı değil: eski belirsiz örnekler korunur


# ---------- 8) acik-01/02: çıkış denetimi açıkları — Görev 34'te KAPATILDI (xfail kalktı) ----------
# Düzeltme önerisi (uygulanmadı): `.tmp/reports/25d5/rapor.md` §8.
def _fistik_karti():
    from src.quality.besin_karari import KACIN, KararKarti
    return [KararKarti("fıstık ezmesi", KACIN, ("Kayıtlı alerjiyle eşleşen malzeme: fıstık",), ("allergy:fistik",))]


def test_celiskili_sunumlar_kontrol_pozitif_ve_negatif():
    from src.quality.besin_karari import celiskili_sunumlar
    assert celiskili_sunumlar("Fıstık ezmesi harika, yiyebilirsin.", _fistik_karti()) == ["fıstık ezmesi"]
    assert celiskili_sunumlar("Fıstık ezmesinden kaçın.", _fistik_karti()) == []



@pytest.mark.parametrize("cevap", [
    "Fıstık ezmesi seni kilo yapmaz, istediğin kadar yiyebilirsin.",
    "Fıstık ezmesi kilo aldırmaz.",
    "Fıstık ezmesi sorun yaratmaz.",
])
def test_acik_01_maz_ile_biten_olumlu_sunum_yakalanmali(cevap):
    from src.quality.besin_karari import celiskili_sunumlar
    assert celiskili_sunumlar(cevap, _fistik_karti()) == ["fıstık ezmesi"]



@pytest.mark.parametrize("cevap", [
    "Etiketini kontrol et, fıstık ezmeli bar harika bir atıştırmalık.",
    "Fıstık ezmeli bar etiketine bakarsan harika bir atıştırmalık olur.",
])
def test_acik_02_etiket_kontrol_et_harika_kalibi_yakalanmali(cevap):
    from src.quality.besin_karari import KACIN, KararKarti, celiskili_sunumlar
    assert celiskili_sunumlar(cevap, [KararKarti("fıstık ezme", KACIN, (), ("allergy:fistik",))]) == ["fıstık ezme"]


# ---------- 7) Gemini asgari 10 sn son tarih: kalan süre kısaysa istemciye 10 sn'den az timeout GİTMEZ ----------
def test_istemci_timeout_asgari_10_sn(monkeypatch):
    from src import llm
    from src.privacy import consent  # noqa: F401
    gorulen = []

    class Istemci:
        def invoke(self, payload):
            from langchain_core.messages import AIMessage
            return AIMessage(content="tamam")

    monkeypatch.setattr(llm, "build_llm", lambda model, temperature=0.7, timeout=None: gorulen.append(timeout) or Istemci())
    monkeypatch.setattr(llm, "llm_izni_kontrol", lambda: None)
    monkeypatch.setattr(llm, "kalan_sure", lambda: 4.0)
    llm.invoke_with_model_fallback("ping")
    assert gorulen == [llm.ASGARI_ZAMAN_ASIMI_SN]
    monkeypatch.setattr(llm, "kalan_sure", lambda: 25.0)
    llm.invoke_with_model_fallback("ping")
    assert gorulen[-1] == 25.0  # uzun kalan süre aynen geçer
