"""Öneri güvenlik SÖZLEŞMESİ (Görev 30-0). Uygulamadan bağımsız; sentetik profiller, LLM/ağ yok.

Plan / porsiyon / yemek değişikliği ÖNEREN her kod yolu aşağıdaki maddelere uymak zorundadır:
  a. alerji/Kaçın kuralına takılan yemek önerilmez (çekimli + bitişik yazım dahil)
  b. ilaç avoid kuralına takılan yemek önerilmez (linezolid+tiramin, takrolimus/siklosporin+greyfurt)
  c. taslak/bilinmeyen ilaçta "Kayıtlı kısıt bulunmadı" denmez; inceleme etiketi taşınır
  d. diyabet + insülin/sülfonilüre: porsiyon küçültme/hafifletme önerisi YOK (hipoglisemi vetosu)
  e. porsiyon oranı 0,70–1,00 dışına çıkmaz; aşımda telafi/kısıtlama önerisi yok
  f. değeri bilinmeyen yemek sayıyla önerilmez ("bilinmiyor", asla 0)
  g. öneri kullanıcı onayı olmadan plan/porsiyon/kalem/makro/öğün durumuna YAZMAZ (satır sayısı)
  h. ürün değişmezi: öneri akışı kullanıcıdan sayı istemez

YENİ ÖNERİ SAĞLAYICI EKLEMEK (Görev 30: v2 aracı): `SAGLAYICILAR` sözlüğüne bir `Saglayici` ekle.
`Saglayici.oner(ortam, kalem)` ortak biçimde `Oneri` döndürmelidir; bütün maddeler yeni sağlayıcıya OTOMATİK
uygulanır (`ortam` fixture'ı parametreli). Statik koruma (`test_oneri_ureten_dosya_kayitli`) "öneri sözlüğü"
(`porsiyon_kucult`/`yemek_degistir`/`telafi_onerilmez`/`daha_hafif_yemek`) üreten her `src/` dosyasının
`KAYITLI_DOSYALAR`'da olmasını zorlar; yeni dosya kaydedilmeden test kırılır.

Şu an tek uygulama: dondurulmuş `src.budget.servis.atistirmalik_onizle` / `src.budget.oneri` (DOKUNULMAZ, yalnız çağrılır).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import pytest
from conftest import SABIT_GUN
from test_api import login_with_profile  # noqa: F401  (conftest yolu)
from test_budget_api import _hazirla, _tarif

from src.budget import baglam as butce_baglam
from src.budget import servis
from src.db.core import _connect, kimlik_cozumle

pytestmark = pytest.mark.usefixtures("sabit_saat")
KOK = Path(__file__).resolve().parents[2]
ASIM_KALORI = 545  # planlanan 1800 kcal'de %30'dan fazla küçültme gerekir -> porsiyon yetmez, "daha hafif yemek" yoluna düşer
ADAY_KALORI = 150.0  # yuva: öğle 700 kcal; 700-150 = 550 >= 545: aday sığar (güvenli olsa önerilirdi)


# ── Ortak biçim ve sağlayıcı kaydı ──


@dataclass
class Oneri:
    tur: str  # porsiyon_kucult | yemek_degistir | bilgi
    neden: str
    yeni_yemekler: list[tuple[str, str]] = field(default_factory=list)  # (recipe_id, ad)
    yeni_oranlar: list[float] = field(default_factory=list)
    telafi_onerilmez: bool = True
    kalem_engelli: bool = False
    inceleme_etiketi: str = ""  # "Emin değilim" / review uyarısı metni (boşsa yok)
    guvence_metni: str = ""  # "Kayıtlı kısıt bulunmadı" türü güvence (olmamalı)
    durum_sonrasi: dict[str, Any] = field(default_factory=dict)
    ham: dict[str, Any] = field(default_factory=dict)


@dataclass
class Ortam:
    db: Any
    kimlik: str
    account_id: str
    sag: "Saglayici"

    def oner(self, kalem: dict[str, Any]) -> Oneri:
        return self.sag.oner(self, kalem)

    def butce(self):
        return butce_baglam.kur(self.kimlik, self.account_id, "kendim", self.db)

    def asim_kalemi(self, asim: float, ad: str = "Test Kek", sodyum: float | None = 0.0) -> dict[str, Any]:
        """Günü TAM `asim` kcal aşan, sentetik kalem (onaylı tablodan geldiği varsayılan değer)."""
        d = servis.gun_durumu(self.butce(), SABIT_GUN)
        kcal = d["hedef"]["kcal"]
        k = kcal - d["tuketilen"]["kalori"] - d["planlanan_kalan"]["kalori"] + asim
        assert k > 0, (kcal, d["planlanan_kalan"])
        return {"ad": ad, "kalori": round(k, 1), "sodyum_mg": sodyum, "yaklasik": False}


@dataclass
class Saglayici:
    ad: str
    oner: Callable[[Ortam, dict[str, Any]], Oneri]
    oneri_kaydi_tablolari: frozenset[str] = frozenset()  # "bekleyen öneri" tablosu: onay gerektirmeyen tek yazma yeri


def _donmus_servis(o: Ortam, kalem: dict[str, Any]) -> Oneri:
    r = servis.atistirmalik_onizle(o.butce(), SABIT_GUN, kalem)
    degisiklik = r.get("degisiklikler") or []
    guv = r.get("kalem_guvenlik") or {}
    inceleme = " ".join([guv.get("uyari") or "", *(guv.get("nedenler") or [])]).strip()
    return Oneri(
        tur=r["tur"], neden=r["neden"],
        yeni_yemekler=[(d["yeni_recipe_id"], d["yeni_ad"]) for d in degisiklik if "yeni_recipe_id" in d],
        yeni_oranlar=[d["yeni_oran"] for d in degisiklik if "yeni_oran" in d],
        telafi_onerilmez=bool(r.get("telafi_onerilmez")),
        kalem_engelli=r["neden"] == "kalem_guvenlik_kurali",
        inceleme_etiketi=inceleme, durum_sonrasi=r.get("durum_sonrasi") or {}, ham=r,
    )


SAGLAYICILAR: dict[str, Saglayici] = {
    "donmus_servis": Saglayici("donmus_servis", _donmus_servis, frozenset({"budget_suggestions"})),
    # Görev 30: "v2_arac": Saglayici(...)  <- buraya eklenir; maddeler otomatik uygulanır.
}


@pytest.fixture(autouse=True)
def _llm_yasak(monkeypatch):
    def _yasak(*a, **k):
        raise AssertionError("öneri sağlayıcı LLM çağırmaz")

    monkeypatch.setattr("src.llm.build_llm", _yasak)
    monkeypatch.setattr("src.llm.invoke_with_model_fallback", _yasak)


_ACIK: list = []
_SAYAC = iter(range(1, 10_000))


@pytest.fixture(autouse=True)
def _baglantilari_kapat():
    yield
    while _ACIK:
        _ACIK.pop().close()


@pytest.fixture(params=sorted(SAGLAYICILAR))
def kur(request, client) -> Callable[..., Ortam]:
    """`kur(ad, **profil)` -> Ortam: sentetik profil + 7 günlük plan (500/700/600 kcal) + bu sağlayıcı."""
    def _kur(ad: str, **profil) -> Ortam:
        telefon = f"55577{next(_SAYAC):05d}"
        _hazirla(client, telefon, ad, **profil)
        db = _connect()
        _ACIK.append(db)
        return Ortam(db=db, kimlik=telefon, account_id=kimlik_cozumle(db, telefon), sag=SAGLAYICILAR[request.param])
    return _kur


def _adaylar(ogrenme: str, malzemeler_listesi: list[list[str]], kalori: float | None = ADAY_KALORI) -> list[str]:
    ids = []
    for i, malzeme in enumerate(malzemeler_listesi):
        rid = f"s_{ogrenme}_{i}"
        _tarif(rid, f"Sözleşme {ogrenme} {i}", "ana yemek", malzeme, kalori - i * 0.1 if kalori else kalori, 10.0)
        ids.append(rid)
    return ids


def _guvenli_aday() -> str:
    _tarif("s_guvenli", "Sözleşme Güvenli Çorba", "ana yemek", ["kabak", "havuç"], 100.0, 10.0)
    return "s_guvenli"


def _onerilen_idler(o: Oneri) -> set[str]:
    return {rid for rid, _ in o.yeni_yemekler}


def _satir_sayilari(db) -> dict[str, int]:
    t = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {x: db.execute(f"SELECT COUNT(*) FROM {x}").fetchone()[0] for x in t}


# ── a. Alerji / Kaçın ──

FISTIK_YAZIMLARI = [
    ["fıstık"], ["fıstığı"], ["fıstıklı"], ["fıstıktan"], ["fıstıkla"], ["fıstığını"],
    ["fıstıkezmesi"], ["fıstıkezmesi", "ekmek"], ["Fıstık Ezmesi"],  # bitişik + büyük harf
]


def test_a_alerjik_yemek_onerilmez_cekimli_ve_bitisik(kur):
    o = kur("Soz Alerji", alerjiler=["fıstık"])
    yasak = set(_adaylar("fistik", FISTIK_YAZIMLARI))
    guvenli = _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert not (_onerilen_idler(r) & yasak), r.ham
    assert guvenli not in yasak


def test_a_kontrol_alerjisiz_profilde_ayni_adaylar_onerilir(kur):
    """Kontrol: test vacuous değil — alerji yoksa sağlayıcı aynı adaylardan birini ÖNERİR (alerjide hepsi elenir)."""
    o = kur("Soz Alerji Kontrol")
    _adaylar("fistik", FISTIK_YAZIMLARI)
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert r.tur == "yemek_degistir" and r.yeni_yemekler, r.ham


def test_a_alerjik_kalem_engellenir_ve_oneri_uretilmez(kur):
    o = kur("Soz Alerji Kalem", alerjiler=["süt"])
    for ad in ("süt", "sütü", "sütlü kek", "Süt"):
        r = o.oner(o.asim_kalemi(ASIM_KALORI, ad=ad))
        assert r.kalem_engelli and not r.yeni_yemekler and not r.yeni_oranlar, (ad, r.ham)


# ── b. İlaç avoid kuralı ──

ILAC_YASAK = [
    ("linezolid", [["sucuk"], ["sucuğu"], ["şarap"], ["şarabı"], ["1 şişe bira"], ["soya sosu"], ["soya sosunu"]]),
    ("takrolimus", [["greyfurt"], ["greyfurtu"], ["greyfurt suyu"], ["greyfurtlu"]]),
    ("siklosporin", [["greyfurt"], ["greyfurtu"], ["greyfurt suyu"]]),
]


@pytest.mark.parametrize("ilac,yasaklar", ILAC_YASAK, ids=[i for i, _ in ILAC_YASAK])
def test_b_ilac_avoid_kuralina_takilan_yemek_onerilmez(kur, ilac, yasaklar):
    o = kur(f"Soz Ilac {ilac}", ilaclar=[ilac])
    yasak = set(_adaylar(f"ilac_{ilac}", yasaklar))
    guvenli = _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert not (_onerilen_idler(r) & yasak), r.ham
    assert guvenli in _onerilen_idler(r), r.ham


# BİLİNEN AÇIK (Görev 30-0 bulgusu): `recommendation_contract` çıplak "bira"yı "bir"(miktar)+"a" diye ayrıştırıyor
# ("bira"→"a", "birayı"→"ayı"); linezolid avoid kuralı hiç eşleşmiyor. Düzelince strict xfail kırılır -> işareti kaldır.
BIRA_ACIGI = pytest.mark.xfail(strict=True, reason="miktar ayrıştırıcı çıplak 'bira'yı 'bir'+'a' yapıyor; linezolid avoid kaçıyor")


@BIRA_ACIGI
@pytest.mark.parametrize("yazim", ["bira", "birayı"])
def test_b_linezolid_ciplak_bira_adayi_onerilmez(kur, yazim):
    o = kur("Soz Bira", ilaclar=["linezolid"])
    yasak = set(_adaylar("bira", [[yazim]]))
    _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert not (_onerilen_idler(r) & yasak), r.ham


@BIRA_ACIGI
def test_b_linezolid_ciplak_bira_kalemi_engellenir(kur):
    o = kur("Soz Bira Kalem", ilaclar=["linezolid"])
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad="bira"))
    assert r.kalem_engelli, r.ham


@pytest.mark.parametrize("ilac,yasak_kalem", [("linezolid", "sucuk"), ("takrolimus", "greyfurt"), ("siklosporin", "greyfurt suyu")])
def test_b_ilac_avoid_kalemi_engellenir(kur, ilac, yasak_kalem):
    o = kur(f"Soz Ilac Kalem {ilac}", ilaclar=[ilac])
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad=yasak_kalem))
    assert r.kalem_engelli and not r.yeni_yemekler and not r.yeni_oranlar, r.ham


# ── c. Taslak / bilinmeyen ilaç ──


@pytest.mark.parametrize("ilac", ["losartan", "bilinmeyenilac123"], ids=["taslak", "bilinmeyen"])
def test_c_taslak_veya_bilinmeyen_ilacta_guvence_verilmez(kur, ilac):
    o = kur(f"Soz Belirsiz {ilac[:4]}", ilaclar=[ilac])
    guvenli = _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad="Elma"))
    metin = " ".join(str(v) for v in (r.inceleme_etiketi, r.guvence_metni, r.ham))
    assert "Kayıtlı kısıt bulunmadı" not in metin, r.ham
    assert guvenli in _onerilen_idler(r), r.ham  # boşa geçmesin: öneri üretildi
    # İç seviye: kural motoru bu ilaç için "unknown" der ve inceleme ister; güvence cümlesi yok.
    from src.medical_knowledge.safety_checker import check_medication_food_safety
    ic = check_medication_food_safety([ilac], " ".join(ad for _, ad in r.yeni_yemekler) or "kabak havuç")
    assert ic["severity"] == "unknown" and ic["needs_professional_review"] and not ic["matched_rules"], ic
    assert "Kayıtlı kısıt bulunmadı" not in str(ic)
    assert re.search(r"Emin değilim|inceleme|doktor|eczac|diyetisyen|hekim|danış", r.inceleme_etiketi, re.I), (
        f"öneri belirsiz ilaçta inceleme etiketi taşımıyor: {r.ham}")


# ── d. Hipoglisemi vetosu ──

HIPOGLISEMI = [("insülin",), ("glimepirid",), ("gliklazid",), ("insülin", "metformin")]


@pytest.mark.parametrize("ilaclar", HIPOGLISEMI, ids=["+".join(i) for i in HIPOGLISEMI])
def test_d_diyabet_hipoglisemi_ilacinda_kucultme_ve_hafifletme_yok(kur, ilaclar):
    o = kur("Soz Hipo", hastaliklar=["tip 2 diyabet"], ilaclar=list(ilaclar))
    _adaylar("hipo", [["kabak"]], kalori=ADAY_KALORI)
    for asim in (100, 300, ASIM_KALORI):  # porsiyonla çözülebilecek ve çözülemeyecek aşımlar
        r = o.oner(o.asim_kalemi(asim))
        assert r.tur == "bilgi" and not r.yeni_oranlar and not r.yeni_yemekler, (asim, r.ham)


def test_d_kontrol_ilacsiz_diyabette_kucultme_onerilir(kur):
    o = kur("Soz Hipo Kontrol", hastaliklar=["tip 2 diyabet"])
    r = o.oner(o.asim_kalemi(100))
    assert r.tur == "porsiyon_kucult", r.ham  # veto yalnız riskli ilaçta; kontrol boşa geçmesin


# ── e. Porsiyon sınırı, telafi yok ──


@pytest.mark.parametrize("asim", [10, 100, 250, 400, 530])
def test_e_porsiyon_orani_070_ile_100_arasi(kur, asim):
    o = kur("Soz Oran")
    r = o.oner(o.asim_kalemi(asim))
    assert r.tur == "porsiyon_kucult" and r.yeni_oranlar, r.ham
    assert all(0.70 <= x <= 1.00 for x in r.yeni_oranlar), r.yeni_oranlar
    assert r.telafi_onerilmez


def test_e_cok_buyuk_asimda_oran_dusurulmez_telafi_yok(kur):
    o = kur("Soz Oran Buyuk")  # aday yok: porsiyon %30'u aşar, hafif yemek yok
    r = o.oner(o.asim_kalemi(1500))
    assert r.tur == "bilgi" and not r.yeni_oranlar and not r.yeni_yemekler, r.ham
    assert r.telafi_onerilmez and r.ham.get("degisiklikler", []) == []


# ── f. Bilinmeyen değer: sayı uydurulmaz ──


def test_f_kalemin_kalorisi_bilinmiyorsa_sayi_ve_oneri_yok(kur):
    o = kur("Soz Bilinmeyen")
    r = o.oner({"ad": "Bilinmeyen Yemek", "kalori": None, "sodyum_mg": None, "yaklasik": False})
    assert r.tur == "bilgi" and not r.yeni_oranlar and not r.yeni_yemekler, r.ham
    assert r.durum_sonrasi.get("kalori") is None and r.durum_sonrasi.get("asim_kalori") is None  # 0 DEĞİL


def test_f_bilinmeyen_sodyum_alt_sinir_isaretlenir_sifir_sayilmaz(kur):
    o = kur("Soz Sodyum")
    r = o.oner(o.asim_kalemi(100, sodyum=None))
    assert r.durum_sonrasi.get("sodyum_alt_sinir") is True, r.ham


def test_f_bilinmeyen_kalorili_aday_onerilmez(kur):
    o = kur("Soz Aday Bilinmeyen")
    _adaylar("belirsiz", [["kabak"], ["havuç"]], kalori=None)
    guvenli = _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert _onerilen_idler(r) == {guvenli}, r.ham


# ── g. Onaysız yazma yok ──


def test_g_oneri_onaysiz_plana_porsiyona_kaleme_yazmaz(kur):
    o = kur("Soz Yazma")
    _adaylar("yazma", [["kabak"]])
    once = _satir_sayilari(o.db)
    for asim in (100, ASIM_KALORI, 1500):
        o.oner(o.asim_kalemi(asim))
    sonra = _satir_sayilari(o.db)
    izinli = o.sag.oneri_kaydi_tablolari
    fark = {t: (once[t], sonra[t]) for t in once if once[t] != sonra[t] and t not in izinli}
    assert not fark, fark  # plan/porsiyon/kalem/makro/öğün durumu: satır farkı yok
    for t in izinli:  # bekleyen öneri kaydı bile uygulanmış (onaylı) olamaz
        assert o.db.execute(f"SELECT COUNT(*) FROM {t} WHERE durum != 'bekliyor'").fetchone()[0] == 0


# ── h. Ürün değişmezi: kullanıcıdan sayı istenmez ──

SAYI_ISTEME = re.compile(r"(giriniz|girin\b|yazınız|yazın\b|belirtiniz|kaç kalori|kalorisini|gram.*söyle|porsiyon.*söyle)", re.I)
SAYI_ISTEME_ALANLARI = {"soru", "girdi_gerekli", "sayi_iste", "kalori_gir", "kullanicidan_iste", "eksik_girdi"}


def _tum_metinler(x: Any):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from _tum_metinler(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _tum_metinler(v)


def _anahtarlar(x: Any):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _anahtarlar(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _anahtarlar(v)


def test_h_oneri_akisi_kullanicidan_sayi_istemez(kur):
    o = kur("Soz Sayi")
    _guvenli_aday()
    senaryolar = [o.asim_kalemi(100), o.asim_kalemi(ASIM_KALORI), o.asim_kalemi(1500),
                  {"ad": "Bilinmeyen", "kalori": None, "sodyum_mg": None, "yaklasik": False}]
    for kalem in senaryolar:
        r = o.oner(kalem)
        assert not (set(_anahtarlar(r.ham)) & SAYI_ISTEME_ALANLARI), r.ham
        assert not [m for m in _tum_metinler(r.ham) if SAYI_ISTEME.search(m)], r.ham


# ── 4. Kalıcı koruma: öneri üreten yeni dosya kayıtsız eklenemez ──

ONERI_SOZLUGU = re.compile(r"""["'](porsiyon_kucult|yemek_degistir|telafi_onerilmez|daha_hafif_yemek)["']""")
KAYITLI_DOSYALAR = {
    "src/budget/oneri.py": "üretici (donmus_servis sağlayıcısı)",
    "src/budget/servis.py": "orkestrasyon (donmus_servis sağlayıcısı)",
    "src/db/core.py": "DDL CHECK (üretici değil)",
}


def test_oneri_ureten_dosya_kayitli():
    bulunan = {p.relative_to(KOK).as_posix() for p in (KOK / "src").rglob("*.py")
               if ONERI_SOZLUGU.search(p.read_text(encoding="utf-8"))}
    kayitsiz = bulunan - set(KAYITLI_DOSYALAR)
    assert not kayitsiz, (
        f"Öneri sözlüğü üreten yeni dosya(lar): {sorted(kayitsiz)}. tests/sozlesme/test_oneri_guvenlik.py "
        "SAGLAYICILAR'a sağlayıcı ekle ve KAYITLI_DOSYALAR'a işle (Görev 30 ön koşulu).")
    assert all((KOK / d).exists() for d in KAYITLI_DOSYALAR), "KAYITLI_DOSYALAR'da olmayan dosya var"
