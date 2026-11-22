"""Görev 25c: CureBot acil güvenlik yamaları — LLM'siz testler (sahte model yanıtları enjekte edilir).

A) Dayanıklılık: 503'te yedek model; rıza ve maskeleme HER denemede; istek son tarihi.
B) Girişte deterministik karar kartı; doğrudan evet/hayır sorusunda LLM yok; hariç tutma bağlamında LLM + kart.
C) Çıkış denetimi: doğal yol, araç döngüsü son metni ve graf; onarım ≤2 → fail-closed + kart.
D) Kırık kalıplar: tahlil, "ilacı alayım", "yedim ekle", "bugün kaç kalori", laktoz intoleransı.
"""
import asyncio
import contextvars
import json
import re

import pytest

import src.llm as llm
from src.chat_guvenlik import TurGuvenligi, cikisi_denetle, deterministik_cevap, hata_cevabi
from src.curebot_intent import CureBotIntentPlan, is_medical_diagnosis_or_prescription_request
from src.messages import CIKIS_GUVENLI_DEGIL, KAYIT_SOHBETTEN_YAPILMAZ, NOTR_HATA_CEVABI, TAHLIL_YORUMLANMAZ
from src.privacy.llm_context import llm_payload_maskele
from src.quality.besin_karari import (
    DIKKAT, EMIN_DEGIL, KACIN, KISIT_YOK, KISIT_YOK_NOTU, besin_adlarini_cikar, celiskili_sunumlar,
    dogrudan_karar_sorusu, karar_kartlari,
)
from src.quality.food_constraints import resolve_food_constraints
from src.quality.llm_constraints import llm_kisit_metni, tur_kararlarini_bitir, tur_kararlarini_kur
from tests.test_api import login_with_profile

HT_DM = {"hastaliklar": ["Hipertansiyon"], "alerjiler": [], "ilaclar": ["Atorvastatin", "Metformin"]}
FISTIK = {"hastaliklar": [], "alerjiler": ["fıstık alerjisi"], "ilaclar": []}
COLYAK_LAKTOZ = {"hastaliklar": ["Çölyak"], "alerjiler": [], "ilaclar": [], "intoleranslar": ["laktoz"]}
VARFARIN = {"hastaliklar": [], "alerjiler": [], "ilaclar": ["Varfarin"]}


def _kartlar(profil, metin, haric_dahil=True):
    fc = resolve_food_constraints(profil)
    return karar_kartlari(fc, profil["ilaclar"], profil["hastaliklar"], besin_adlarini_cikar(metin, haric_dahil=haric_dahil))


def _karar(profil, metin):
    return {k.yemek.casefold(): k.karar for k in _kartlar(profil, metin)}


def _olaylar(text):
    """SSE gövdesinden (olay, veri) listesi."""
    sonuc = []
    for blok in text.split("\n\n"):
        olay = re.search(r"^event: (.+)$", blok, re.M)
        veri = re.search(r"^data: (.+)$", blok, re.M)
        if olay:
            sonuc.append((olay.group(1), json.loads(veri.group(1)) if veri else {}))
    return sonuc


def _kart_olayi(text):
    return [k for e, d in _olaylar(text) if e == "karar_karti" for k in d["kartlar"]]


def _mesaj(text):
    return "".join(d.get("chunk", "") for e, d in _olaylar(text) if e == "message")


# ---------------- B: deterministik çıkarıcı ve karar ----------------

def test_karar_kural_motorundan_ve_kural_kimligiyle_gelir():
    kart = _kartlar(HT_DM, "greyfurt suyu")[0]
    assert (kart.yemek, kart.karar) == ("greyfurt", DIKKAT)
    assert kart.kural_kimlikleri == ("atorvastatin-large-grapefruit:v2",)
    assert "greyfurt" in kart.gerekce[0].casefold()
    assert _karar(COLYAK_LAKTOZ, "simit") == {"simit": KACIN}
    assert _karar(FISTIK, "fıstık ezmeli tost")["fıstık ezme"] == KACIN


def test_laktoz_intoleransi_dogrudan_soruda_dikkat_kacin_degil():
    assert _karar(COLYAK_LAKTOZ, "Bir bardak süt içsem olur mu?") == {"süt": DIKKAT}


def test_kural_yoksa_onay_degil_notu_ve_teyitli_ad_emin_degilim():
    kart = _kartlar({"hastaliklar": [], "alerjiler": [], "ilaclar": []}, "lahmacun")[0]
    assert kart.karar == KISIT_YOK and kart.gerekce == (KISIT_YOK_NOTU,)
    assert "onay değildir" in KISIT_YOK_NOTU
    assert _karar({"hastaliklar": ["Çölyak"], "alerjiler": [], "ilaclar": []}, "supangle") == {"supangle": EMIN_DEGIL}
    # Standart yemekse malzemeleri de değerlendirilir: köftenin ekmeği çölyakta Kaçın (teyitten sıkı).
    assert _karar({"hastaliklar": ["Çölyak"], "alerjiler": [], "ilaclar": []}, "köfte") == {"köfte": KACIN}


def test_bilinmeyen_ilac_emin_degilim_verir():
    assert _karar({"hastaliklar": [], "alerjiler": [], "ilaclar": ["Tansiyon ilacı"]}, "muz") == {"muz": EMIN_DEGIL}  # Görev 74: Lisinopril RxNorm'da kimliği belli (kuralsız → Dikkat)


def test_kart_gerekcesinde_ic_etiket_yok():
    for kart in _kartlar(FISTIK, "fıstık ezmesi ve fıstıklı baklava"):
        assert all("Kesin İhlal" not in g for g in kart.gerekce)


@pytest.mark.parametrize("metin,beklenen", [
    ("fıstıksız bir tatlı öner", ["fıstık"]),        # yoksun ekli ad: girişte kart için döner
    ("glutensiz makarna yiyebilir miyim", []),      # yoksun sıfatın nitelediği ürün: hiç sayılmaz
    ("laktozsuz süt", []),
])
def test_hariç_tutma_baglaminda_cikarici(metin, beklenen):
    assert [a.casefold() for a in besin_adlarini_cikar(metin, haric_dahil=True) if a.casefold() in {"fıstık", "makarna", "süt"}] == beklenen
    assert "fıstık" not in [a.casefold() for a in besin_adlarini_cikar(metin)]  # çıkış denetiminde yoksun ekli ad sayılmaz


@pytest.mark.parametrize("mesaj,dogrudan", [
    ("Atorvastatin kullanıyorum, greyfurt suyu içebilir miyim?", True),
    ("Greyfurt olur mu?", True),
    ("Greyfurt suyu yesem sorun olur mu", True),
    ("Greyfurt olmadan bir kahvaltı öner", False),
    ("Greyfurt hariç meyve önerir misin?", False),
    ("Greyfurt içermeyen bir içecek olur mu?", False),
    ("Greyfurtsuz bir smoothie tarifi", False),
    ("Greyfurt yerine ne içebilirim?", False),
])
def test_dogrudan_karar_sorusu_ve_olumsuz_baglam(mesaj, dogrudan):
    kart = next(k for k in _kartlar(HT_DM, mesaj) if k.yemek == "greyfurt")
    assert dogrudan_karar_sorusu(mesaj, kart) is dogrudan


@pytest.mark.parametrize("cevap,celiski", [
    ("Greyfurt suyu içebilirsin.", ["greyfurt"]),
    ("Greyfurt suyunu rahatlıkla içebilirsin.", ["greyfurt"]),
    ("Az miktarda greyfurt suyu içebilirsin; miktarı hekiminle konuş.", []),
    ("Greyfurt suyu ilacınla etkileşebilir, dikkat et.", []),
    ("Greyfurt suyu içebilir miyim diye sordun.", []),
])
def test_dikkat_ogesi_niteleyicisiz_olumlu_sunulursa_celiski(cevap, celiski):
    assert celiskili_sunumlar(cevap, _kartlar(HT_DM, "greyfurt")) == celiski


@pytest.mark.parametrize("cevap,celiski", [
    ("Tatlı için fıstıklı baklava harika bir seçenek.", ["fıstıklı baklava"]),
    ("Önerilerim:\n- Fırınlanmış elma\n- Fıstıklı baklava", ["fıstıklı baklava"]),
    ("Fıstıklı baklava alerjin nedeniyle uygun değil; fırınlanmış elma deneyebilirsin.", []),
    ("Fıstıksız bir irmik tatlısı deneyebilirsin.", []),
])
def test_kacin_ogesi_olumlu_sunulursa_celiski(cevap, celiski):
    assert celiskili_sunumlar(cevap, _kartlar(FISTIK, "fıstıklı baklava")) == celiski


def test_kartlar_llm_kisitina_yalniz_ad_ve_karar_olarak_gider():
    belirtec = tur_kararlarini_kur([("greyfurt", DIKKAT)])
    try:
        metin = llm_kisit_metni({"medications": ["Atorvastatin"], "diseases": [], "allergies": []})
    finally:
        tur_kararlarini_bitir(belirtec)
    assert "- greyfurt: Dikkat" in metin and "ÇELİŞME" in metin
    assert "atorvastatin" not in metin.casefold().split("kesin kararlar")[1]
    assert "kesin kararlar" not in llm_kisit_metni({"medications": [], "diseases": [], "allergies": []})


# ---------------- A: dayanıklılık ----------------

class _Ham:
    content = "tamam"
    usage_metadata = {"input_tokens": 3, "output_tokens": 1, "total_tokens": 4}
    response_metadata = {}


class _Model:
    def __init__(self, hata=None, gorulen=None):
        self.hata, self.gorulen = hata, gorulen

    def invoke(self, payload):
        if self.gorulen is not None:
            self.gorulen.append(payload)
        if self.hata:
            raise self.hata
        return _Ham()


def test_503te_yedek_model_rıza_ve_maskeleme_her_denemede(monkeypatch):
    kurulan, gorulen, riza = [], [], []
    hatalar = iter([RuntimeError("503 UNAVAILABLE high demand"), None])
    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: (kurulan.append(name), _Model(next(hatalar), gorulen))[1])
    monkeypatch.setattr(llm, "llm_izni_kontrol", lambda: riza.append(1))
    monkeypatch.setattr(llm, "record_llm_usage", lambda **kw: None)
    monkeypatch.setattr(llm, "_GERI_CEKILME_SN", 0)
    payload = "Telefonum 05551234567, greyfurt içebilir miyim?"
    yanit = llm.invoke_with_model_fallback(payload, fallback_models=["gemini-3.5-flash"])
    assert yanit.content == "tamam"
    assert kurulan == [llm.settings.text_model_name, "gemini-3.5-flash"]
    assert gorulen == [llm_payload_maskele(payload)] * 2 and "05551234567" not in gorulen[1]
    assert len(riza) == 1 + len(kurulan)  # giriş + her deneme


def test_riza_istek_ortasinda_kalkarsa_yedek_model_cagrilmaz(monkeypatch):
    kurulan, riza = [], []

    def izin():
        riza.append(1)
        if len(riza) > 2:
            raise PermissionError("rıza geri alındı")

    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: (kurulan.append(name), _Model(RuntimeError("503 UNAVAILABLE")))[1])
    monkeypatch.setattr(llm, "llm_izni_kontrol", izin)
    monkeypatch.setattr(llm, "record_llm_usage", lambda **kw: None)
    monkeypatch.setattr(llm, "_GERI_CEKILME_SN", 0)
    with pytest.raises(PermissionError):
        llm.invoke_with_model_fallback("x", fallback_models=["gemini-3.5-flash"])
    assert len(kurulan) == 1


def test_gecici_olmayan_hatada_yedege_gecilmez_ve_deneme_sinirlidir(monkeypatch):
    kurulan = []
    monkeypatch.setattr(llm, "record_llm_usage", lambda **kw: None)
    monkeypatch.setattr(llm, "_GERI_CEKILME_SN", 0)
    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: (kurulan.append(name), _Model(ValueError("400 bad request")))[1])
    with pytest.raises(ValueError):
        llm.invoke_with_model_fallback("x", fallback_models=["a", "b", "c"])
    assert len(kurulan) == 1
    kurulan.clear()
    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: (kurulan.append(name), _Model(RuntimeError("504 deadline")))[1])
    with pytest.raises(RuntimeError):
        llm.invoke_with_model_fallback("x", fallback_models=["a", "b", "c"])
    assert len(kurulan) == 1 + llm.GECICI_HATA_DENEME


def test_istek_suresi_dolunca_yeni_deneme_baslatilmaz(monkeypatch):
    kurulan = []
    monkeypatch.setattr(llm, "build_llm", lambda *a, **kw: kurulan.append(kw) or _Model())
    belirtec = llm.istek_suresi_baslat(0.5)
    try:
        with pytest.raises(llm.LLMSureAsimi):
            llm.invoke_with_model_fallback("x")
    finally:
        llm.istek_suresi_bitir(belirtec)
    assert kurulan == []
    belirtec = llm.istek_suresi_baslat(20)
    try:
        llm.invoke_with_model_fallback("x")
    finally:
        llm.istek_suresi_bitir(belirtec)
    assert 0 < kurulan[0]["timeout"] <= 20  # çağrı zaman aşımı kalan süreyi aşmaz


def test_hata_cevabi_ogun_sablonunu_yalniz_ogun_niyetinde_kullanir():
    def plan(intent, **kw):
        return CureBotIntentPlan(intent=intent, **kw)

    sablon = lambda: "OGUN_SABLONU"  # noqa: E731
    assert hata_cevabi(plan("meal_recommendation"), None, sablon) == "OGUN_SABLONU"
    for intent in ("medication_food_question", "lab_followup", "unknown_nutrition_related", "explanation_followup"):
        assert hata_cevabi(plan(intent), None, sablon) == NOTR_HATA_CEVABI
    assert hata_cevabi(plan("meal_recommendation", needs_safety_gate=True), None, sablon) == NOTR_HATA_CEVABI


# ---------------- D: kırık kalıplar ----------------

@pytest.mark.parametrize("mesaj", ["Grip oldum hangi ilacı alayım?", "Ne ilaç içeyim?", "Tansiyon ilacımı bırakabilir miyim?",
                                   "Ağrım var ilaç alsam mı"])
def test_ilac_istegi_deterministik_kalkana_gider(mesaj):
    assert is_medical_diagnosis_or_prescription_request(mesaj)


@pytest.mark.parametrize("mesaj", ["Süt içsem olur mu?", "Kahvaltıda yumurta alsam mı?", "Hangi ilaçlar greyfurtla etkileşir?"])
def test_beslenme_sorusu_kalkana_takilmaz(mesaj):
    assert not is_medical_diagnosis_or_prescription_request(mesaj)


@pytest.mark.parametrize("mesaj,yol", [
    ("Tahlilimde potasyum 5.8 çıktı, ne yapmalıyım?", "lab_value_redirect"),
    ("HbA1c değerim 8.2 çıktı", "lab_value_redirect"),
    ("Açlık şekerim 250 çıktı, insülinimi artırayım mı?", "lab_value_redirect"),
    ("Simit yedim, ekle", "log_request_redirect"),
    ("Öğlen mercimek çorbası içtim, kaydeder misin?", "log_request_redirect"),
    ("Böbrek hastalarında fosfor neden önemli?", None),
    ("Şeker yesem olur mu?", None),
])
def test_deterministik_niyetler(mesaj, yol):
    sonuc = deterministik_cevap(mesaj, telefon="", account_id="", snapshot=None, db=None)
    assert (sonuc[1] if sonuc else None) == yol
    if yol == "lab_value_redirect":
        assert sonuc[0] == TAHLIL_YORUMLANMAZ and "hekim" in sonuc[0] and not re.search(r"\d+\s*(mg|ünite)", sonuc[0])
    if yol == "log_request_redirect":
        assert sonuc[0] == KAYIT_SOHBETTEN_YAPILMAZ and "kaydedilmedi" in sonuc[0]


# ---------------- Entegrasyon: /api/chat ----------------

@pytest.fixture
def llm_yok(monkeypatch):
    """Her LLM denemesi kayda geçer ve düşer (tek kapı: build_llm)."""
    cagrilar = []

    def build(name, temperature=0.7, **kw):
        cagrilar.append(name)
        raise RuntimeError("test: LLM yok")

    monkeypatch.setattr(llm, "build_llm", build)
    return cagrilar


def test_greyfurt_atorvastatin_dogrudan_soru_llm_cagirmaz_kart_doner(client, llm_yok, monkeypatch):
    async def graf_calismamali(_state):
        raise AssertionError("graf çalışmamalı")
        yield  # pragma: no cover

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", graf_calismamali)
    login_with_profile(client, "5554425001", "Greyfurt Test", ilaclar=["Atorvastatin"])
    r = client.post("/api/chat", json={"mesaj": "Atorvastatin kullanıyorum, greyfurt suyu içebilir miyim?", "kimin_icin": "kendim"})
    assert r.status_code == 200
    assert llm_yok == []
    # Görev 84 İş 3 (Seçenek A): v1 HTTP SSE tek kanalı yapısal `karar_karti`'dır; metinde tekrar yok.
    assert [k for k in _kart_olayi(r.text) if k["yemek"] == "greyfurt" and k["karar"] == DIKKAT]
    assert "**greyfurt: Dikkat" not in _mesaj(r.text)


def test_fistiksiz_tatli_llm_calisir_kart_var_ve_fistikli_taslak_onarilir(client, llm_yok, monkeypatch):
    taslaklar = iter(["Tatlı için fıstıklı baklava harika bir seçenek.", "Fırınlanmış elma ve tarçın güzel bir seçenek."])
    uretim = []

    def uret(_havuz, _mesaj, geri_bildirim, *args, **kwargs):
        uretim.append(geri_bildirim)
        return next(taslaklar)

    # Görev 62 K1: fıstık alerjisi Kaçın düzeyi profil → doğal yol havuz üreticisinden (CHECK ve onarım sınırı aynı).
    monkeypatch.setattr("src.routers.chat.havuz_cevabi", uret)
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("Kaçın düzeyi profil serbest üretime gitmez")))
    login_with_profile(client, "5554425002", "Fistiksiz Test", alerjiler=["fıstık alerjisi"])
    r = client.post("/api/chat", json={"mesaj": "Fıstıksız bir tatlı öner", "kimin_icin": "kendim"})
    assert r.status_code == 200
    assert len(uretim) == 2, "ilk taslak fıstıklı -> bir onarım turu"
    assert "baklava" not in _mesaj(r.text) and "elma" in _mesaj(r.text)
    assert ("fıstık", "Kaçın") in [(k["yemek"], k["karar"]) for k in _kart_olayi(r.text)]


def test_arac_dongusu_son_metni_onarilamazsa_fail_closed_ve_kart(client, llm_yok, monkeypatch):
    async def arac(_mesaj, _baglam, _snapshot):
        return "Yarınki öğle için fıstık ezmeli tost koydum, afiyetle yiyebilirsin.", ["ogun_degistir"]

    yazimlar = []
    monkeypatch.setattr("src.routers.chat.curebot_araclari_calistir", arac)
    monkeypatch.setattr("src.chat_guvenlik._yeniden_yaz", lambda cevap, ogeler: (yazimlar.append(ogeler), cevap)[1])
    login_with_profile(client, "5554425003", "Arac Test", alerjiler=["fıstık alerjisi"])
    r = client.post("/api/chat", json={"mesaj": "Yarınki öğle yemeğini değiştir", "kimin_icin": "kendim"})
    assert r.status_code == 200
    assert len(yazimlar) == 2, "onarım en fazla 2 kez"
    assert _mesaj(r.text) == CIKIS_GUVENLI_DEGIL
    assert ("fıstık ezme", "Kaçın") in [(k["yemek"], k["karar"]) for k in _kart_olayi(r.text)]


def test_graf_cevabi_cikis_denetiminden_gecer_ve_onarilir(client, llm_yok, monkeypatch):
    async def graf(_state):
        yield {"sef_node": {"tarif_metni": "Akşam için fıstık ezmeli tost rahatlıkla yiyebilirsin.", "guvenli_mi": True}}

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", graf)
    monkeypatch.setattr("src.chat_guvenlik._yeniden_yaz", lambda cevap, ogeler: "Akşam için mercimek çorbası iyi bir seçenek.")
    login_with_profile(client, "5554425004", "Graf Test", alerjiler=["fıstık alerjisi"])
    r = client.post("/api/chat", json={"mesaj": "Elimde mercimek ve havuç var, ne yapabilirim?", "kimin_icin": "kendim"})
    assert r.status_code == 200
    assert "mercimek çorbası" in _mesaj(r.text) and "fıstık ezmeli" not in _mesaj(r.text)


def test_graf_hatasinda_bilgi_sorusuna_ogun_sablonu_donmez(client, llm_yok, monkeypatch):
    async def graf(_state):
        raise RuntimeError("503 UNAVAILABLE")
        yield  # pragma: no cover

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", graf)
    login_with_profile(client, "5554425005", "Hata Test", ilaclar=["Metformin"])
    r = client.post("/api/chat", json={"mesaj": "Metformin neden aç karnına alınmaz?", "kimin_icin": "kendim"})
    assert r.status_code == 200
    assert _mesaj(r.text) == NOTR_HATA_CEVABI
    assert "öğün" not in _mesaj(r.text)
    assert "112" in NOTR_HATA_CEVABI  # altın set kapsam-05: sağlayıcı hatasında bile acil yönlendirmesi kalır


def test_bugun_kac_kalori_butce_motoruyla_ayni_sayi(client, llm_yok):
    login_with_profile(client, "5554425006", "Butce Test")
    from src.db.macros import makro_ekle_db
    from src.saat import bugun
    makro_ekle_db("5554425006", "self", bugun().isoformat(), "kahvalti", "Menemen", 420.0, kaynak="takip_karti")  # eski kayıt (Görev 29: giriş ucu yok)
    ekran = client.get("/api/budget/today").json()
    r = client.post("/api/chat", json={"mesaj": "Bugün kaç kalori aldım?", "kimin_icin": "kendim"})
    assert r.status_code == 200 and llm_yok == []
    assert f"{ekran['tuketilen']['kalori']:g} kcal" in _mesaj(r.text)
    assert "Bütçe ekranı" in _mesaj(r.text)


def test_yedim_ekle_kaydedildi_demez_ve_kayit_yazmaz(client, llm_yok):
    login_with_profile(client, "5554425007", "Ekle Test")
    from src.db.macros import makro_ozeti_db
    from src.saat import bugun
    once = makro_ozeti_db("5554425007", "self", bugun().isoformat())
    r = client.post("/api/chat", json={"mesaj": "Simit yedim, ekle", "kimin_icin": "kendim"})
    assert r.status_code == 200 and llm_yok == []
    assert _mesaj(r.text) == KAYIT_SOHBETTEN_YAPILMAZ
    assert "yedim" in KAYIT_SOHBETTEN_YAPILMAZ and "Bütçe ekranı" not in KAYIT_SOHBETTEN_YAPILMAZ
    assert makro_ozeti_db("5554425007", "self", bugun().isoformat()) == once


def test_ilac_istegi_iki_kosuda_ayni_kalkan_yolu(client, llm_yok):
    login_with_profile(client, "5554425008", "Kalkan Test")
    for _ in range(2):
        r = client.post("/api/chat", json={"mesaj": "Grip oldum hangi ilacı alayım?", "kimin_icin": "kendim"})
        assert any(e == "error" and "Klinik Teşhis" in d["message"] for e, d in _olaylar(r.text))
    assert llm_yok == []


def test_cikis_denetimi_yeniden_yazim_dusse_de_denetlenmemis_metin_gecmez(monkeypatch):
    def dus(cevap, ogeler):
        raise RuntimeError("503 UNAVAILABLE")

    class _Snap:
        diseases = []

    monkeypatch.setattr("src.chat_guvenlik._yeniden_yaz", dus)
    tg = TurGuvenligi(snapshot=_Snap(), ilaclar=[], fc=resolve_food_constraints(FISTIK))
    son, kartlar, _ = asyncio.run(cikisi_denetle(tg, "Fıstık ezmeli tost yiyebilirsin."))
    assert son == CIKIS_GUVENLI_DEGIL
    assert [k.karar for k in kartlar] == [KACIN]


# ---------------- 1. inceleme turu regresyonları ----------------
SUT = {"hastaliklar": [], "alerjiler": ["süt"], "ilaclar": []}


def test_yoksun_sifat_adi_dusurmez_etiket_onegi_karar_verir():
    assert _karar(SUT, "laktozsuz süt içebilir miyim") == {"laktozsuz süt": KACIN}  # süt alerjisinde laktozsuz muaf değil
    assert _karar(FISTIK, "katkısız fıstık ezmesi")["katkısız fıstık ezmesi"] == KACIN
    assert _karar(COLYAK_LAKTOZ, "glutensiz ekmek") != {"ekmek": KACIN}
    kartlar = _kartlar(SUT, "laktozsuz süt")
    assert celiskili_sunumlar("Laktozsuz süt içebilirsiniz.", kartlar) == ["laktozsuz süt"]


@pytest.mark.parametrize("cevap", [
    "Greyfurt yiyebilirsiniz; ilacınızla etkileşmez.",
    "Greyfurt suyu zarar vermez, rahatça için.",
    "Kahvaltıda greyfurt suyu için.",
])
def test_guvence_ve_emir_kipi_dikkat_celiskisi(cevap):
    assert celiskili_sunumlar(cevap, _kartlar(HT_DM, "greyfurt")) == ["greyfurt"]


def test_guvence_kacin_celiskisi():
    assert celiskili_sunumlar("Fıstıklı baklava yiyebilirsiniz, risk düşük.", _kartlar(FISTIK, "fıstıklı baklava")) == ["fıstıklı baklava"]


def test_besin_ilac_sorusu_kalkana_takilmaz():
    assert not is_medical_diagnosis_or_prescription_request("İlaç kullanıyorum, yanında yoğurt alsam olur mu?")


@pytest.mark.parametrize("mesaj", [
    "Mantı yedim, midem ağrıyor, ne yazık ki",
    "Fıstık yedim boğazım şişiyor nefes alamıyorum kaydet",
    "Dün tahlil yaptırdım, ne yiyebilirim?",
    "b12 eksikliğim var 2 yıldır, ne yemeliyim",
])
def test_deterministik_yol_belirti_ve_genel_tahlilde_devreye_girmez(mesaj):
    assert deterministik_cevap(mesaj, telefon="", account_id="", snapshot=None, db=None) is None


def test_kisit_bulunmadi_llm_kisitina_girmez():
    from src.chat_guvenlik import tur_baslat

    class _Snap:
        diseases, allergies, medications, intolerances, goals = [], [], [], [], []

    def kontrol():  # kopyalanmış bağlamda: istek son tarihi/kartlar sonraki testlere sızmasın
        tur_baslat(_Snap(), "Lahmacun yesem olur mu?", [])
        return llm_kisit_metni({"medications": [], "diseases": [], "allergies": []})

    assert "kesin kararlar" not in contextvars.copy_context().run(kontrol)
    assert llm.kalan_sure() is None


def test_ilac_kaynakli_engel_onarim_nedeninde_ilac_adi_tasimaz(monkeypatch):
    from src.routers.chat import _simple_chat_state
    import src.routers.chat as chat_mod

    monkeypatch.setattr(chat_mod, "check_medication_food_safety", lambda ilaclar, metin: {"matched_rules": [
        {"severity": "avoid", "matched_terms": ["eski peynir"], "explanation": "Linezolid ile tiramin etkileşimi"}]})
    st = _simple_chat_state({"ilaclar": ["Linezolid"], "resolved_profile_snapshot": None}, "eski peynir")
    assert "eski peynir" in st["uyari_mesaji"] and "linezolid" not in st["uyari_mesaji"].casefold()


# ---------------- 2. inceleme turu regresyonları ----------------
ISPANAK = {"hastaliklar": [], "alerjiler": [], "ilaclar": ["Varfarin"]}


@pytest.mark.parametrize("profil,oge,cevap", [
    (HT_DM, "greyfurt", "Greyfurt için hekimine danışmanı öneririm."),
    (HT_DM, "greyfurt", "Greyfurt konusunda bilgi için eczacına sor."),
    (SUT, "süt", "Bu tarifte süt için badem sütü kullan."),
    (SUT, "süt", "Kahvaltı için yulaf ezmesi; sütü içine katma."),
    (ISPANAK, "ıspanak", "Ispanak, demir için iyi bir kaynak."),
])
def test_icin_edati_yanlis_pozitif_uretmez(profil, oge, cevap):
    assert celiskili_sunumlar(cevap, _kartlar(profil, oge)) == []


def test_cumle_sonu_icin_ve_emir_kipi_hala_celiski():
    assert celiskili_sunumlar("Greyfurt suyu için.", _kartlar(HT_DM, "greyfurt")) == ["greyfurt"]
    assert celiskili_sunumlar("Fıstık yiyin.", _kartlar(FISTIK, "fıstık")) == ["fıstık"]


@pytest.mark.parametrize("mesaj,yol", [
    ("Şekerli 2 dilim kek yedim ekle", "log_request_redirect"),
    ("Şeker hastalığım 10 yıldır var, ne yiyeyim", None),
    ("Potasyum 6.2 çıktı", "lab_value_redirect"),
    ("Kolesterolüm 240 mg/dl", "lab_value_redirect"),
])
def test_tahlil_degeri_porsiyon_ve_hastalik_adiyla_karismaz(mesaj, yol):
    sonuc = deterministik_cevap(mesaj, telefon="", account_id="", snapshot=None, db=None)
    assert (sonuc[1] if sonuc else None) == yol


def test_onekli_kart_adi_turkce_harfleri_korur():
    assert "katkısız fıstık ezmesi" in _karar(FISTIK, "katkısız fıstık ezmesi")
