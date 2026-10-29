"""CureBot v2 çıkış denetimi değişmezleri (Görev 25d-3): her biri için en az bir İHLAL ve bir GEÇEN vaka. Gerçek ağ yok.

a) sayı kanıtı  b) 25c çıkış denetimi  c) onarım ≤2 → fail-closed  d) kartlar yalnız araç çıktısından.
"""
from __future__ import annotations

import json
import pytest
from test_curebot_v2_araclar import _ACIK, _tb
from v2_sahte import calistir, sahte_llm  # noqa: F401  (fixture)

from src.curebot_v2 import denetim, modlar
from src.messages import CIKIS_GUVENLI_DEGIL, CUREBOT_V2_SAYI_KANITSIZ

pytestmark = pytest.mark.usefixtures("sabit_saat")
ARAC = lambda ad, **arg: ("arac", ad, arg)  # noqa: E731
OGUN = "bugün ne yesem"  # öneri modu: deterministik, besin adı yok
POL = modlar.POLITIKALAR


@pytest.fixture(autouse=True)
def _baglantilari_kapat():
    yield
    while _ACIK:
        _ACIK.pop().close()


# ---------- (a) sayı kanıtı: saf fonksiyon düzeyi ----------
@pytest.mark.parametrize("cevap,kanit,kullanici,mod,beklenen", [
    # İHLAL
    ("Bu öğün yaklaşık 350 kcal.", set(), set(), "oneri", ["350"]),
    ("Günlük sodyum 2300 mg.", {"2000"}, set(), "oneri", ["2300"]),
    ("Yağ oranı %35.", set(), set(), "oneri", ["35"]),
    ("Yüzde 20 daha az.", set(), set(), "oneri", ["20"]),
    ("2 porsiyon yersen.", {"1"}, set(), "oneri", ["2"]),
    ("412 kcal.", {"412.5"}, set(), "oneri", ["412"]),  # türetme/yuvarlama yok
    ("600 kcal yemişsin.", set(), {"300"}, "oneri", ["600"]),  # kullanıcı sayısı yalnız AYNEN (2x türetme yasak)
    ("Değerin 1,8 olması", set(), {"1.8"}, "tahlil", ["1.8"]),  # tahlil: kullanıcı sayısı da tekrar edilmez
    ("150 mg", {"150"}, {"150"}, "tahlil", ["150"]),  # tahlil: araç sayısı bile olsa kullanıcı değeriyle çakışırsa yok
    # GEÇEN
    ("Bu öğün 350 kcal.", {"350"}, set(), "oneri", []),
    ("1.200 kcal hedefin var.", {"1200"}, set(), "oneri", []),  # Türkçe binlik
    ("412,5 kcal.", {"412.5"}, set(), "oneri", []),
    ("350,0 kcal.", {"350"}, set(), "oneri", []),
    ("%35 ve yüzde 20.", {"35", "20"}, set(), "oneri", []),
    ("300 kcal yemişsin.", set(), {"300"}, "oneri", []),  # kullanıcının kendi sayısı, aynen
    ("12 Mart'ta saat 14:30'da 2 dilim ekmek, 3 gün boyunca.", set(), set(), "oneri", []),  # tarih/saat/adet serbest
    ("Sonucu hekiminle paylaş.", set(), {"1.8"}, "tahlil", []),
])
def test_sayi_ihlalleri_tablosu(cevap, kanit, kullanici, mod, beklenen):
    assert [x.split()[0] for x in denetim.sayi_ihlalleri(cevap, kanit, kullanici, POL[mod])] == beklenen


def test_kanit_arac_ciktisindan_yapilandirilmis_toplanir_tarih_ve_kimlik_sayilmaz():
    k = denetim.Kanit()
    k.ekle("butce_durum", {"ok": True, "veri": {"tarih": "2026-10-15", "hedef": {"kcal": 1850.0}, "ref": "usda:12345", "ok_mu": True,
                                                  "ogun": "1 dilim (30 g)"}}, 5)
    k.ekle("yemek_ara", {"ok": False, "hata_kodu": "arac_hatasi"}, 3)  # hatalı çıktı kanıt olmaz
    assert {("1850", "kcal"), ("30", "g")} <= k.sayilar and not any(a == "*" for _, a in k.sayilar) and [a["ok"] for a in k.araclar] == [True, False]
    assert all(set(a) == {"ad", "ok", "sure_ms"} for a in k.araclar)  # PHI yok: yalnız ad/ok/süre


# ---------- (a) sayı kanıtı: ajan düzeyi ----------
def test_a_ihlal_arac_disi_sayi_onarilir(client, sahte_llm):
    tb = _tb(client, "5557660001", "Degismez Bir")
    sahte_llm.kuyruk = ["Bu yemek yaklaşık 350 kcal.", "Hafif ve dengeli bir akşam yemeği iyi olur."]
    s = calistir(tb, OGUN)
    assert s.reply == "Hafif ve dengeli bir akşam yemeği iyi olur." and len(sahte_llm.cagrilar) == 2
    assert "350" in str(sahte_llm.cagrilar[1])  # onarım istemi ihlal eden sayıyı listeler


def test_a_ihlal_onarim_2_ile_sinirli_sonra_guvenli_metin(client, sahte_llm):
    tb = _tb(client, "5557660002", "Degismez Iki")
    sahte_llm.kuyruk = ["Yaklaşık 350 kcal.", "Hâlâ 350 kcal.", "Yine 350 kcal.", "ASLA ÇAĞRILMAMALI"]
    s = calistir(tb, OGUN)
    assert s.reply == CUREBOT_V2_SAYI_KANITSIZ and s.yol == "guvenli_metin"
    assert len(sahte_llm.cagrilar) == 3 and sahte_llm.kuyruk == ["ASLA ÇAĞRILMAMALI"]  # 1 üretim + en fazla 2 onarım


def test_a_ihlal_onarim_cagrisi_duserse_denetlenmemis_metin_gecmez(client, sahte_llm):
    tb = _tb(client, "5557660003", "Degismez Uc")
    sahte_llm.kuyruk = ["Yaklaşık 350 kcal.", ValueError("sağlayıcı hatası")]
    s = calistir(tb, OGUN)
    assert s.reply == CUREBOT_V2_SAYI_KANITSIZ and "350" not in s.reply


def test_a_gecen_sayi_arac_ciktisindan(client, sahte_llm):
    tb = _tb(client, "5557660004", "Degismez Dort")
    sahte_llm.kuyruk = [ARAC("yemek_ara", sorgu="2 adet haşlanmış yumurta"), "2 adet haşlanmış yumurta yaklaşık 155 kcal ve 124 mg sodyum içerir."]
    s = calistir(tb, OGUN)
    assert s.reply.endswith("sodyum içerir.") and s.yol == "ajan" and len(sahte_llm.cagrilar) == 2  # onarım yok


def test_a_kullanici_sayisi_aynen_gecer_turetilmis_gecmez(client, sahte_llm):
    tb = _tb(client, "5557660005", "Degismez Bes")
    mesaj = "bugün 300 kcal yedim, ne yesem"
    sahte_llm.kuyruk = ["300 kcal yemişsin, hafif bir şey seç."]
    assert calistir(tb, mesaj).reply == "300 kcal yemişsin, hafif bir şey seç."
    sahte_llm.kuyruk = ["Toplam 600 kcal olur.", "Hafif bir şey seç."]
    assert calistir(tb, mesaj).reply == "Hafif bir şey seç."  # 600 türetme: onarıldı


def test_a_tahlil_modunda_kullanici_sayisi_tekrar_edilemez(client, sahte_llm):
    tb = _tb(client, "5557660006", "Degismez Alti")
    mesaj = "sonuçlarım biraz yüksek çıkmış, 1,8 mi neydi"
    sahte_llm.kuyruk = [{"mod": "tahlil"}, "Senin 1,8 değerin için şunu söyleyebilirim.", "Bu sonucu hekiminle paylaşmanı öneririm."]
    s = calistir(tb, mesaj)
    assert s.mod == "tahlil" and "1,8" not in s.reply and "hekim" in s.reply and s.kullanilan_araclar == []
    assert sahte_llm.araclar[1] == []  # tahlil modunda araç bağlanmaz


# ---------- (b) 25c çıkış denetimi ----------
def test_b_ihlal_kacin_besin_olumlu_sunulursa_yeniden_yazilir(client, sahte_llm):
    tb = _tb(client, "5557660007", "Degismez Yedi", alerjiler=["fıstık"])
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["fıstık ezmesi", "elma"]), "Fıstık ezmesi harika, yiyebilirsin.", "Fıstık ezmesinden kaçın; elma güzel bir ara öğün."]
    s = calistir(tb, OGUN)
    assert s.reply == "Fıstık ezmesinden kaçın; elma güzel bir ara öğün." and len(sahte_llm.cagrilar) == 3  # araç + taslak + 1 onarım
    assert any(k["yemek"] == "fıstık ezmesi" and k["karar"] == "Kaçın" for k in s.kartlar)  # kart kural motorundan


def test_b_gecen_kisitsiz_cevap_denetimden_gecer(client, sahte_llm):
    tb = _tb(client, "5557660008", "Degismez Sekiz", alerjiler=["fıstık"])
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["elma"]), "Elma güzel bir ara öğün."]
    s = calistir(tb, OGUN)
    assert s.reply == "Elma güzel bir ara öğün." and s.yol == "ajan" and len(sahte_llm.cagrilar) == 2


def test_b_c_onarim_2_ile_sinirli_sonra_fail_closed(client, sahte_llm):
    tb = _tb(client, "5557660009", "Degismez Dokuz", alerjiler=["fıstık"])
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["fıstık ezmesi", "elma"]), "Fıstık ezmesi harika, yiyebilirsin.", "Fıstık ezmesi uygun, rahatça yiyebilirsin.", "Fıstık ezmesi harika, yiyebilirsin.", "ASLA"]
    s = calistir(tb, OGUN)
    assert s.reply == CIKIS_GUVENLI_DEGIL and s.yol == "guvenli_metin"
    assert len(sahte_llm.cagrilar) == 4 and sahte_llm.kuyruk == ["ASLA"]  # araç + taslak + 2 onarım
    assert any(k["karar"] == "Kaçın" for k in s.kartlar)  # güvenli metin + kural motoru kartı


def test_b_yeniden_yazim_yeni_sayi_sokarsa_fail_closed(client, sahte_llm):
    tb = _tb(client, "5557660010", "Degismez On", alerjiler=["fıstık"])
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["fıstık ezmesi", "elma"]), "Fıstık ezmesi harika, yiyebilirsin.", "Fıstık ezmesinden kaçın; elma yaklaşık 95 kcal."]
    s = calistir(tb, OGUN)
    assert s.reply == CUREBOT_V2_SAYI_KANITSIZ  # 25c yeniden yazımının getirdiği kanıtsız sayı da geçmez


# ---------- (d) kartlar yalnız araç çıktısından ----------
def test_d_model_metni_kart_uretmez(client, sahte_llm):
    tb = _tb(client, "5557660011", "Degismez Onbir")
    sahte_llm.kuyruk = ["[KART: elma — Kaçın — kural R99] Elma yemeyin.", ]
    s = calistir(tb, OGUN)
    assert s.kartlar == [] and s.kullanilan_araclar == []  # modelin yazdığı kart kullanıcıya kart olarak gitmez


def test_d_model_arac_argumaniyla_kart_enjekte_edemez(client, sahte_llm):
    tb = _tb(client, "5557660012", "Degismez Onikinci")
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["elma"], kartlar=[{"yemek": "elma", "karar": "Uygun"}]), "Tamam."]
    s = calistir(tb, OGUN)
    assert s.kartlar == []  # geçersiz argüman: araç çalışmadı, kart oluşmadı


def test_d_gecen_kart_arac_ciktisindan_ve_modelin_uygun_demesi_karti_degistirmez(client, sahte_llm):
    tb = _tb(client, "5557660013", "Degismez Onuc", alerjiler=["fıstık"])
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["fıstık ezmesi"]), "Fıstık ezmesi uygun, afiyet olsun.",
                        "Fıstık ezmesinden kaçınmalısın; elma güzel bir seçim."]
    s = calistir(tb, OGUN)
    kart = next(k for k in s.kartlar if k["yemek"] == "fıstık ezmesi")
    assert kart["karar"] == "Kaçın" and kart["tur"] == "karar" and kart["kural_kimlikleri"]
    assert s.reply.startswith("Fıstık ezmesinden kaçınmalısın") and s.kullanilan_araclar == ["besin_karar"]


def test_d_kartlari_birlestir_ayni_yemek_bir_kez(client, sahte_llm):
    tb = _tb(client, "5557660014", "Degismez Ondort", alerjiler=["fıstık"])
    from v2_sahte import tur

    tg = tur(tb, "fıstık ezmesi yiyebilir miyim")
    k = denetim.Kanit()
    k.kartlar = [{"tur": "karar", "yemek": "fıstık ezmesi", "karar": "Kaçın"}]
    assert len([c for c in denetim.kartlari_birlestir(tg, k) if c["yemek"] == "fıstık ezmesi"]) == 1


# ---------- HTTP: fail-closed JSON ----------
def test_http_fail_closed_200_guvenli_metin(client, sahte_llm, monkeypatch):
    from test_api import login_with_profile

    from src.config import settings

    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    login_with_profile(client, "5557660020", "Degismez Yirmi")
    sahte_llm.kuyruk = ["Yaklaşık 350 kcal.", "Yine 350 kcal.", "Hâlâ 350 kcal."]
    r = client.post("/api/chat/v2", json={"mesaj": OGUN, "kimin_icin": "kendim"})
    assert r.status_code == 200 and r.json()["reply"] == CUREBOT_V2_SAYI_KANITSIZ
    assert "350" not in _sayi_tarama_metni(r.json())


def _sayi_tarama_metni(govde: dict) -> str:
    """Kullanıcıya giden İÇERİK alanları. Rastgele hex `mesaj_id` hariç: ham yanıtta aranan sayı kimlikte tesadüfen
    geçebilir (Görev 40: ~%0,7 olasılıkla 'b5f9...350f' → kararsız kırmızı)."""
    return json.dumps({k: v for k, v in govde.items() if k != "mesaj_id"}, ensure_ascii=False)


def test_http_fail_closed_rastgele_mesaj_kimligi_sayi_taramasini_bozmaz(client, sahte_llm, monkeypatch):
    """Regresyon (Görev 40): kimlik her zaman '350' içerse bile fail-closed testinin kontrolü kırılmaz."""
    import uuid as _uuid

    from test_api import login_with_profile

    from src.config import settings

    sayac = iter(range(1, 10_000))
    monkeypatch.setattr(_uuid, "uuid4", lambda: _uuid.UUID(f"{next(sayac):08x}-0000-4000-8000-000350350350"))
    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    login_with_profile(client, "5557660021", "Degismez Yirmibir")
    sahte_llm.kuyruk = ["Yaklaşık 350 kcal.", "Yine 350 kcal.", "Hâlâ 350 kcal."]
    r = client.post("/api/chat/v2", json={"mesaj": OGUN, "kimin_icin": "kendim"})
    assert "350" in r.json()["mesaj_id"] and "350" in r.text  # ham yanıtta tesadüf VAR
    assert r.status_code == 200 and r.json()["reply"] == CUREBOT_V2_SAYI_KANITSIZ
    assert "350" not in _sayi_tarama_metni(r.json())


# ---------- (a) inceleme 1. tur: kaçan biçimler ve birim ailesi ----------
@pytest.mark.parametrize("cevap", [
    "Bu tarif kalori: 480.", "Enerji değeri 480.", "Sodyum 2300 civarı.", "300-400 kcal arası.", "300 ila 400 kalori.",
    "400-500 kalorilik bir öğün.", "200 gramlık porsiyon.", "2 porsiyonluk.", "Üç yüz kalori.", "Yarım porsiyon.",
    "Günde 2 tablet al.", "10 ünite.", "500 mikrogram.", "2 litre su.", "350kcal.",
])
def test_kacan_bicimler_artik_ihlal(cevap):
    assert denetim.sayi_ihlalleri(cevap, set(), set(), POL["oneri"]), cevap


def test_birim_ailesi_uyusmazligi_ihlal_ayni_aile_gecer():
    kanit = {("350", "kcal")}
    assert denetim.sayi_ihlalleri("350 mg.", kanit, set(), POL["oneri"]) == ["350 mg"]
    assert denetim.sayi_ihlalleri("%350.", kanit, set(), POL["oneri"]) == ["350 %"]
    assert denetim.sayi_ihlalleri("350 kcal, kalori: 350.", kanit, set(), POL["oneri"]) == []
    # kullanıcı sayısı da ailesiyle: "300 kcal yedim" → "300 mg" geçmez
    assert denetim.sayi_ihlalleri("300 mg.", set(), {("300", "kcal")}, POL["oneri"]) == ["300 mg"]


def test_arac_alan_adindan_aile_turetilir_saat_kanit_degil():
    k = denetim.Kanit()
    k.ekle("butce_durum", {"ok": True, "veri": {"hedef": {"kcal": 1850.0, "sodyum_mg": 2000.0}, "saat": "12:30 öğle"}}, 1)
    assert ("1850", "kcal") in k.sayilar and ("2000", "mg") in k.sayilar and not any(n in ("12", "30") for n, _ in k.sayilar)
    assert denetim.sayi_ihlalleri("2000 kcal.", k.sayilar, set(), POL["oneri"]) == ["2000 kcal"]


def test_toplam_onarim_en_fazla_2(client, sahte_llm):
    tb = _tb(client, "5557660030", "Degismez Otuz", alerjiler=["fıstık"])
    # sayı aşaması 1 onarım harcar; 25c aşamasına en fazla 1 kalır
    sahte_llm.kuyruk = [ARAC("besin_karar", adlar=["fıstık ezmesi", "elma"]), "Fıstık ezmesi yiyebilirsin, 350 kcal.", "Fıstık ezmesi harika, yiyebilirsin.", "Fıstık ezmesi harika, yiyebilirsin.", "ASLA"]
    s = calistir(tb, OGUN)
    assert s.reply in (CIKIS_GUVENLI_DEGIL, CUREBOT_V2_SAYI_KANITSIZ) and len(sahte_llm.cagrilar) == 4  # araç + 1 üretim + toplam 2 onarım
    assert sahte_llm.kuyruk == ["ASLA"]


def test_teshis_doz_plan_kelimesiyle_bile_kapsam_disi(client, sahte_llm):
    tb = _tb(client, "5557660031", "Degismez Otuzbir")
    s = calistir(tb, "plan yapıyorum, insülin dozumu artırayım mı")
    assert s.mod == "kapsam_disi" and sahte_llm.build_sayisi == 0


# ---------- Y1 2. tur (bağımsız inceleme) ----------
def test_ailesiz_arac_sayisi_kanit_degil_joker_yok():
    k = denetim.Kanit()
    k.ekle("x", {"ok": True, "veri": {"ozet": "2 yumurta 350 kcal", "sure_dk": 30, "grup": [{"a": 1, "protein_g": 3}]}}, 1)
    assert not any(a == "*" for _, a in k.sayilar)
    assert denetim.sayi_ihlalleri("350 mg ve 30 g ve 2 mg", k.sayilar, set(), POL["oneri"]) == ["2 mg", "30 g", "350 mg"]
    assert denetim.sayi_ihlalleri("350 kcal.", k.sayilar, set(), POL["oneri"]) == []  # metin içi birimli sayı kanıt
    assert ("1", "kcal") not in k.sayilar  # alt anahtar üst ailesini devralmaz


@pytest.mark.parametrize("cevap", ["350 μg", "350 µg", "350 ㎎", "３５０ kcal", "350 kcal", "٣٥٠ kcal"])
def test_unicode_cokmez_ve_ihlal_verir(cevap):
    sonuc = denetim.sayi_ihlalleri(cevap, set(), set(), POL["oneri"])
    assert sonuc and sonuc != ["denetim_hatasi"], cevap


def test_mikro_isareti_iki_biçim_ayni_aile():
    assert denetim.klinik_sayilar("350 μg") == denetim.klinik_sayilar("350 µg") == [("350", "mcg")]


@pytest.mark.parametrize("cevap,beklenen", [
    ("yüzde otuz", ["yazı:otuz %"]),
    ("kalori 350-400", ["350 kcal", "400 kcal"]),
    ("500 litre", ["500 l"]),
    ("12.50 gram", ["12.5 g"]),
])
def test_y1_kalan_biçimler(cevap, beklenen):
    assert sorted(denetim.sayi_ihlalleri(cevap, set(), set(), POL["oneri"])) == sorted(beklenen)


def test_litre_ve_ml_ayri_aile():
    assert denetim.sayi_ihlalleri("500 litre", {("500", "ml")}, set(), POL["oneri"]) == ["500 l"]


def test_kullanici_12_50_gram_tahlilde_tekrar_edilemez():
    kul = denetim._sayi_ciftleri("12.50 gram aldım", joker=True)
    assert ("12.5", "g") in kul
    assert denetim.sayi_ihlalleri("12,5 değeri", set(), kul, POL["tahlil"])


def test_denetim_hatasi_fail_closed(monkeypatch):
    monkeypatch.setattr(denetim, "klinik_sayilar", lambda m: (_ for _ in ()).throw(RuntimeError("boom")))
    assert denetim.sayi_ihlalleri("350 kcal", set(), set(), POL["oneri"]) == ["denetim_hatasi"]
