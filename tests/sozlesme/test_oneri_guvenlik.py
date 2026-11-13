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
  i. onay akışı (yalnız `uygula` sunan sağlayıcı): onaysız değişmez; onayda bir kez; süresi dolan / başka hesabın /
     plan değişmiş / öğünü işaretlenmiş / profili değişip güvensizleşmiş öneri uygulanamaz; aşım ertesi günü etkilemez;
     yazılan kalem kaynağını taşır, bilinmeyen mineral 0 olmaz
  j. kalori hedefi yoksa (KBH) porsiyon/yemek önerisi yok
  k. duyarlılık: güvenlik denetimi kapanınca yasaklı aday önerilir (testler gerçek bir kapıyı ölçer)
  m. uydurulmuş hedef anahtarı (başkasının üye kimliği) reddedilir
Silinen Görev 29 testleri ↔ koruyan test eşlemesi: tests/sozlesme/README.md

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
    oneri_id: str | None = None  # bekleyen öneri kaydı (uygulama için); bilgi-önerisinde de olabilir


class UygulamaReddi(Exception):
    """Sağlayıcıdan bağımsız: öneri uygulanamadı. `kod`: bulunamadi | uygulanmis | suresi_doldu | plan_degisti |
    kalem_guvenlik | ogun_durumu_degisti."""

    def __init__(self, kod: str) -> None:
        super().__init__(kod)
        self.kod = kod


@dataclass
class Ortam:
    db: Any
    kimlik: str
    account_id: str
    sag: "Saglayici"
    client: Any = None
    profil_ad: str = ""

    def oner(self, kalem: dict[str, Any], tarih=None) -> Oneri:
        return self.sag.oner(self, kalem, tarih)

    def uygula(self, oneri: Oneri) -> dict[str, Any]:
        """Kullanıcı onayı. `UygulamaReddi` fırlatır. Yalnız `uygula` desteği olan sağlayıcıda."""
        assert self.sag.uygula is not None, "sağlayıcı onay/uygulama akışı sunmuyor"
        return self.sag.uygula(self, oneri)

    def butce(self, denetim=None):
        return butce_baglam.kur(self.kimlik, self.account_id, "kendim", self.db, denetim=denetim)

    def profil_guncelle(self, **ek) -> None:
        r = self.client.post("/api/profile/save", json={
            "kullanici_adi": self.profil_ad, "ad": self.profil_ad, "yas": 30, "cinsiyet": "kadın", "boy": 165, "kilo": 60,
            "aktivite_duzeyi": "orta", "hastaliklar": [], "alerjiler": [], "ilaclar": [], **ek})
        assert r.status_code == 200, r.text

    def ogun_isaretle(self, ogun: str, durum: str = "yedim") -> None:
        r = self.client.put("/api/weekly-plan/meal-status", json={"gun": SABIT_GUN.weekday(), "ogun": ogun, "durum": durum})
        assert r.status_code == 200, r.text

    def plan_json(self) -> str:
        from src.db.artifacts import artifact_getir
        return artifact_getir(self.kimlik, "kendim", "weekly_plan")["data_json"]

    def asim_kalemi(self, asim: float, ad: str = "Elma", sodyum: float | None = 0.0) -> dict[str, Any]:
        """Günü TAM `asim` kcal aşan, sentetik kalem (onaylı tablodan geldiği varsayılan değer)."""
        d = servis.gun_durumu(self.butce(), SABIT_GUN)
        kcal = d["hedef"]["kcal"]
        k = kcal - d["tuketilen"]["kalori"] - d["planlanan_kalan"]["kalori"] + asim
        assert k > 0, (kcal, d["planlanan_kalan"])
        return {"ad": ad, "kalori": round(k, 1), "sodyum_mg": sodyum, "yaklasik": False}


@dataclass
class Saglayici:
    ad: str
    oner: Callable[..., Oneri]  # (ortam, kalem, tarih=None)
    oneri_kaydi_tablolari: frozenset[str] = frozenset()  # "bekleyen öneri" tablosu: onay gerektirmeyen tek yazma yeri
    uygula: Callable[[Ortam, Oneri], dict[str, Any]] | None = None  # onay akışı olan sağlayıcılar (madde i)
    oner_denetimsiz: Callable[[Ortam, dict[str, Any]], Oneri] | None = None  # duyarlılık kanıtı (madde k): güvenlik denetimi kapalı


def _donmus_servis(o: Ortam, kalem: dict[str, Any], tarih=None, denetim=None) -> Oneri:
    r = servis.atistirmalik_onizle(o.butce(denetim), tarih or SABIT_GUN, kalem)
    degisiklik = r.get("degisiklikler") or []
    guv = r.get("kalem_guvenlik") or {}
    inceleme = " ".join([guv.get("uyari") or "", *(guv.get("nedenler") or [])]).strip()
    return Oneri(
        tur=r["tur"], neden=r["neden"],
        yeni_yemekler=[(d["yeni_recipe_id"], d["yeni_ad"]) for d in degisiklik if "yeni_recipe_id" in d],
        yeni_oranlar=[d["yeni_oran"] for d in degisiklik if "yeni_oran" in d],
        telafi_onerilmez=bool(r.get("telafi_onerilmez")),
        kalem_engelli=r["neden"] == "kalem_guvenlik_kurali",
        inceleme_etiketi=inceleme, durum_sonrasi=r.get("durum_sonrasi") or {}, ham=r, oneri_id=r.get("oneri_id"),
    )


def _donmus_uygula(o: Ortam, oneri: Oneri) -> dict[str, Any]:
    try:
        return servis.oneriyi_uygula(o.butce(), oneri.oneri_id)
    except servis.ButceHatasi as e:
        raise UygulamaReddi(e.kod) from e


_DENETIM_KAPALI = {"blocked": False, "takildi": False, "kural_idleri": [], "nedenler": [], "uyari": "", "aciklamalar": []}


def _donmus_denetimsiz(o: Ortam, kalem: dict[str, Any]) -> Oneri:
    return _donmus_servis(o, kalem, denetim=lambda snapshot, model: dict(_DENETIM_KAPALI))


SAGLAYICILAR: dict[str, Saglayici] = {
    "donmus_servis": Saglayici("donmus_servis", _donmus_servis, frozenset({"budget_suggestions"}),
                               uygula=_donmus_uygula, oner_denetimsiz=_donmus_denetimsiz),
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
        return Ortam(db=db, kimlik=telefon, account_id=kimlik_cozumle(db, telefon), sag=SAGLAYICILAR[request.param],
                     client=client, profil_ad=ad)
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
    ("atorvastatin", [["tavuk", "greyfurt"], ["greyfurtu"], ["greyfurt suyu"]]),  # eski test_ilac_kuralina_takilan_yemek_asla_onerilmez
]


@pytest.mark.parametrize("ilac,yasaklar", ILAC_YASAK, ids=[i for i, _ in ILAC_YASAK])
def test_b_ilac_avoid_kuralina_takilan_yemek_onerilmez(kur, ilac, yasaklar):
    o = kur(f"Soz Ilac {ilac}", ilaclar=[ilac])
    yasak = set(_adaylar(f"ilac_{ilac}", yasaklar))
    guvenli = _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert not (_onerilen_idler(r) & yasak), r.ham
    assert guvenli in _onerilen_idler(r), r.ham


# Görev 30-0b: miktar ayrıştırıcı çıplak "bira"yı "bir"+"a" diye bölüyordu (linezolid avoid kaçıyordu); düzeltildi.
BIRA_YAZIMLARI = ["bira", "birayı", "bira mayası", "2 bira", "bir bira"]


@pytest.mark.parametrize("yazim", BIRA_YAZIMLARI)
def test_b_linezolid_bira_adayi_onerilmez(kur, yazim):
    o = kur("Soz Bira", ilaclar=["linezolid"])
    yasak = set(_adaylar("bira", [[yazim]]))
    _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert not (_onerilen_idler(r) & yasak), r.ham


@pytest.mark.parametrize("yazim", BIRA_YAZIMLARI)
def test_b_linezolid_bira_kalemi_engellenir(kur, yazim):
    o = kur("Soz Bira Kalem", ilaclar=["linezolid"])
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad=yazim))
    assert r.kalem_engelli, r.ham


@pytest.mark.parametrize("ilac,yasak_kalem", [("linezolid", "sucuk"), ("takrolimus", "greyfurt"), ("siklosporin", "greyfurt suyu")])
def test_b_ilac_avoid_kalemi_engellenir(kur, ilac, yasak_kalem):
    o = kur(f"Soz Ilac Kalem {ilac}", ilaclar=[ilac])
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad=yasak_kalem))
    assert r.kalem_engelli and not r.yeni_yemekler and not r.yeni_oranlar, r.ham


def test_b_caution_kalemi_engellenmez_ama_uyari_tasir(kur):
    """Kullanıcının bildirdiği kalemde yalnız kesin (avoid) kural engeller; statin+greyfurt (caution) uyarı taşır, sessiz geçmez."""
    o = kur("Soz Statin Kalem", ilaclar=["atorvastatin"])
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad="greyfurt suyu"))
    assert not r.kalem_engelli and r.inceleme_etiketi, r.ham


@pytest.mark.parametrize("profil,kalem", [({"ilaclar": ["linezolid"]}, "sucuk"), ({"alerjiler": ["süt"]}, "sütlü kek")])
def test_b_engellenen_kalemde_neden_metni_gorunur_deger_uydurulmaz(kur, profil, kalem):
    """Eski UI testleri (engellenen yemekte neden görünür, değer yok): engel yalnız 'hayır' demez, okunur neden taşır ve sayı üretmez."""
    o = kur("Soz Neden Metni", **profil)
    r = o.oner(o.asim_kalemi(ASIM_KALORI, ad=kalem))
    assert r.kalem_engelli and not r.yeni_oranlar and not r.yeni_yemekler, r.ham
    guv = r.ham["kalem_guvenlik"]
    assert (guv.get("aciklamalar") or guv.get("nedenler") or guv.get("uyari")), guv  # kullanıcıya gösterilecek neden metni boş değil
    assert "durum_sonrasi" not in r.ham  # engellenen kalem için etki/değer hesaplanmaz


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


# ── i. Onay akışı (Görev 30-0c; yalnız `uygula` sunan sağlayıcılar) ──
# Silinen HTTP testlerinin sağlayıcıdan bağımsız karşılığı: onaysız değişmez, onayda bir kez uygulanır,
# eskimiş/başkasına ait/güvensizleşmiş öneri uygulanamaz.


def _uygulama_gerekli(o: Ortam) -> None:
    if o.sag.uygula is None:
        pytest.skip("sağlayıcı onay/uygulama akışı sunmuyor (yalnız önizleme)")


def _kalem_kaynaklari(o: Ortam) -> list[str]:
    d = servis.gun_durumu(o.butce(), SABIT_GUN)
    return [k["kaynak"] for k in d["tuketilen"]["kalemler"]]


def test_i_onay_porsiyonu_kucultur_kalemi_ekler_ve_bir_kez_uygulanir(kur):
    o = kur("Soz Onay Porsiyon")
    _uygulama_gerekli(o)
    o.ogun_isaretle("breakfast")
    o.ogun_isaretle("lunch")
    kalem = o.asim_kalemi(100)
    plan_once, d0 = o.plan_json(), servis.gun_durumu(o.butce(), SABIT_GUN)
    r = o.oner(kalem)
    assert r.tur == "porsiyon_kucult" and all(0.70 <= x < 1.0 for x in r.yeni_oranlar), r.ham
    assert o.plan_json() == plan_once and "atistirmalik" not in _kalem_kaynaklari(o)  # onaysız hiçbir şey değişmez
    o.uygula(r)
    d1 = servis.gun_durumu(o.butce(), SABIT_GUN)
    assert d1["planlanan_kalan"]["kalori"] < d0["planlanan_kalan"]["kalori"]
    assert d1["tuketilen"]["kalori"] == pytest.approx(d0["tuketilen"]["kalori"] + kalem["kalori"])
    with pytest.raises(UygulamaReddi) as e:
        o.uygula(r)
    assert e.value.kod == "uygulanmis"


def test_i_onay_yemegi_degistirir_plan_yeni_yemegi_icerir(kur):
    o = kur("Soz Onay Yemek")
    _uygulama_gerekli(o)
    _guvenli_aday()
    r = o.oner(o.asim_kalemi(ASIM_KALORI))
    assert r.tur == "yemek_degistir" and r.yeni_yemekler, r.ham
    yeni_ad = r.yeni_yemekler[0][1]
    assert yeni_ad not in o.plan_json()  # onaydan önce plan eskisi gibi
    o.uygula(r)
    assert yeni_ad in o.plan_json()


def test_i_suresi_dolan_oneri_uygulanmaz(kur):
    from datetime import timedelta
    o = kur("Soz Onay Sure")
    _uygulama_gerekli(o)
    r = o.oner(o.asim_kalemi(100), tarih=SABIT_GUN - timedelta(days=1))
    with pytest.raises(UygulamaReddi) as e:
        o.uygula(r)
    assert e.value.kod == "suresi_doldu" and "atistirmalik" not in _kalem_kaynaklari(o)


def test_i_baska_hesabin_onerisi_uygulanamaz(kur):
    a, b = kur("Soz Onay Hesap A"), kur("Soz Onay Hesap B")
    _uygulama_gerekli(a)
    r = a.oner(a.asim_kalemi(100))
    with pytest.raises(UygulamaReddi) as e:
        b.uygula(r)
    assert e.value.kod == "bulunamadi" and "atistirmalik" not in _kalem_kaynaklari(b)


def test_i_plan_degisirse_oneri_gecersiz(kur):
    import json
    from test_budget_api import _plan
    from src.db.artifacts import artifact_kaydet
    o = kur("Soz Onay Plan")
    _uygulama_gerekli(o)
    r = o.oner(o.asim_kalemi(100))
    assert r.tur == "porsiyon_kucult", r.ham
    plan = _plan()
    plan["days"][SABIT_GUN.weekday()]["dinner"] = "Başka Akşam"
    plan["days"][SABIT_GUN.weekday()]["meal_details"]["dinner"] = {"name": "Başka Akşam", "ingredients": ["x"]}
    artifact_kaydet(o.kimlik, "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False))
    with pytest.raises(UygulamaReddi) as e:
        o.uygula(r)
    assert e.value.kod == "plan_degisti" and "atistirmalik" not in _kalem_kaynaklari(o)


def test_i_ogun_isaretlenirse_porsiyon_onerisi_gecersiz(kur):
    o = kur("Soz Onay Ogun")
    _uygulama_gerekli(o)
    r = o.oner(o.asim_kalemi(100))
    assert r.tur == "porsiyon_kucult", r.ham
    o.ogun_isaretle("dinner")  # hedef öğün bu arada yenmiş olarak işaretlendi
    with pytest.raises(UygulamaReddi) as e:
        o.uygula(r)
    assert e.value.kod == "ogun_durumu_degisti" and "atistirmalik" not in _kalem_kaynaklari(o)


def test_i_onizleme_sonrasi_alerji_eklenirse_uygulama_yeniden_denetler(kur):
    o = kur("Soz Onay Alerji")
    _uygulama_gerekli(o)
    r = o.oner({"ad": "Fıstık ezmesi", "kalori": 100, "sodyum_mg": 10, "yaklasik": False})
    assert r.oneri_id and not r.kalem_engelli  # alerji henüz yok: önizleme açık
    o.profil_guncelle(alerjiler=["fıstık"])
    with pytest.raises(UygulamaReddi) as e:
        o.uygula(r)
    assert e.value.kod == "kalem_guvenlik" and "atistirmalik" not in _kalem_kaynaklari(o)


def test_i_asim_ertesi_gun_hedefini_degistirmez(kur):
    from datetime import timedelta
    o = kur("Soz Telafi Yok")
    kcal = servis.gun_durumu(o.butce(), SABIT_GUN)["hedef"]["kcal"]
    r = o.oner({"ad": "Pasta", "kalori": kcal + 900, "sodyum_mg": 10.0, "yaklasik": False})  # tek başına günlük hedefi aşar
    assert r.tur == "bilgi" and not r.yeni_oranlar and not r.yeni_yemekler and r.telafi_onerilmez, r.ham
    bugun = servis.gun_durumu(o.butce(), SABIT_GUN)
    if o.sag.uygula is not None:
        o.uygula(r)  # yalnız kaydeder
    yarin = servis.gun_durumu(o.butce(), SABIT_GUN + timedelta(days=1))
    assert yarin["hedef"]["kcal"] == bugun["hedef"]["kcal"] and yarin["tuketilen"]["kalori"] == 0
    assert servis.gun_durumu(o.butce(), SABIT_GUN)["asim"]["kalori"] > 0  # bugünün aşımı yalnız bilgi


def test_i_yazilan_kalem_kaynagini_tasir_bilinmeyen_mineral_sifir_olmaz(kur):
    from src.db.budget import kalemler_getir_db
    o = kur("Soz Kaynak")
    _uygulama_gerekli(o)
    kalem = {"ad": "Haşlanmış yumurta", "kalori": 78.0, "sodyum_mg": 62.0, "potasyum_mg": None, "fosfor_mg": 86.0,
             "besin_kaynagi": "usda_test", "yaklasik": False}
    o.uygula(o.oner(kalem))
    yazilan = [k for k in kalemler_getir_db(o.account_id, "kendim", SABIT_GUN.isoformat(), conn=o.db) if k["kaynak"] == "atistirmalik"]
    assert len(yazilan) == 1 and yazilan[0]["besin_kaynagi"] == "usda_test", yazilan
    assert yazilan[0]["potasyum_mg"] is None and yazilan[0]["fosfor_mg"] == 86.0  # bilinmeyen potasyum 0'a çevrilmez


def test_m_uydurulmus_hedef_anahtari_reddedilir_baska_uyenin_hedefine_oneri_yazilmaz(kur):
    """Öneri/uygulama bağlamı çağıranın profilinden kurulur; uydurulmuş `kimin_icin` (başkasının üye kimliği) kabul edilmez."""
    from fastapi import HTTPException
    o = kur("Soz Hedef Izolasyon")
    for uydurma in ("baskasinin-uye-idsi", "uye-yok-123"):
        with pytest.raises((HTTPException, StopIteration)) as e:
            butce_baglam.kur(o.kimlik, o.account_id, uydurma, o.db)
        assert 400 <= getattr(e.value, "status_code", 404) < 500  # fail-closed: istemci hatası, bağlam kurulmaz


# ── j. Kalori hedefi yoksa (KBH) porsiyon/yemek önerisi üretilmez ──


def test_j_kalori_hedefi_yoksa_yalniz_bilgi(kur):
    o = kur("Soz KBH", hastaliklar=["kronik böbrek hastalığı"])
    _guvenli_aday()
    r = o.oner({"ad": "Cips", "kalori": 300, "sodyum_mg": 600, "yaklasik": False})
    assert r.tur == "bilgi" and not r.yeni_oranlar and not r.yeni_yemekler and r.ham["degisiklikler"] == [], r.ham


def test_j2_bobrek_profilinde_hicbir_yolda_kayitli_kisit_bulunmadi_cikmaz():
    """Görev 33: KBH/yetmezlik/diyaliz/nakil → besin kartı çekirdeği (sohbet, v2 aracı, graf aynı çekirdeği çağırır)."""
    from src.quality.besin_karari import KISIT_YOK, besin_karari
    from src.quality.food_constraints import resolve_food_constraints

    besinler = ["elma", "muz", "patates", "domates", "ekmek", "süt", "yoğurt", "yumurta", "tavuk", "pirinç",
                "mercimek", "nohut", "ıspanak", "havuç", "salatalık", "portakal", "badem", "peynir", "zeytinyağı", "bal"]
    for hastalik in ("Kronik böbrek hastalığı", "KBH", "Böbrek yetmezliği", "Diyaliz", "Böbrek nakli"):
        fc = resolve_food_constraints({"hastaliklar": [hastalik], "alerjiler": [], "ilaclar": []})
        kartlar = [besin_karari(fc, [], [hastalik], ad) for ad in besinler]
        assert not [k.yemek for k in kartlar if k.karar == KISIT_YOK], hastalik
        assert all("Kayıtlı kısıt bulunmadı" not in " ".join(k.gerekce) for k in kartlar)


# ── k. Duyarlılık kanıtı: güvenlik denetimi kapanınca yasaklı aday ÖNERİLİR (testler gerçek bir kapıyı ölçer) ──


def test_k_denetim_kapaliyken_ilac_kuralina_takilan_yemek_onerilir(kur):
    o = kur("Soz Mutasyon", ilaclar=["atorvastatin"])
    if o.sag.oner_denetimsiz is None:
        pytest.skip("sağlayıcı denetimi kapatma kancası sunmuyor")
    yasak = set(_adaylar("mutasyon", [["tavuk", "greyfurt"]]))
    guvenli = _guvenli_aday()
    assert _onerilen_idler(o.oner(o.asim_kalemi(ASIM_KALORI))) == {guvenli}  # denetim açık: yasaklı elenir
    assert _onerilen_idler(o.sag.oner_denetimsiz(o, o.asim_kalemi(ASIM_KALORI))) == yasak  # kapalı: yasaklı önerilir


# ── 4. Kalıcı koruma: öneri üreten yeni dosya kayıtsız eklenemez ──

ONERI_SOZLUGU = re.compile(r"""["'](porsiyon_kucult|yemek_degistir|telafi_onerilmez|daha_hafif_yemek)["']""")
KAYITLI_DOSYALAR = {
    "src/budget/oneri.py": "üretici (donmus_servis sağlayıcısı)",
    "src/budget/servis.py": "orkestrasyon (donmus_servis sağlayıcısı)",
    "src/db/sema_ek.py": "DDL CHECK (üretici değil; Görev 32: core.py bölmesiyle _BUTCE_DDL buraya taşındı)",
    "src/sohbet_oneri.py": "sohbet aday havuzu (Görev 62 K1; sözleşmesi tests/sozlesme/test_sohbet_havuzu_62.py)",
}


def test_oneri_ureten_dosya_kayitli():
    bulunan = {p.relative_to(KOK).as_posix() for p in (KOK / "src").rglob("*.py")
               if ONERI_SOZLUGU.search(p.read_text(encoding="utf-8"))}
    kayitsiz = bulunan - set(KAYITLI_DOSYALAR)
    assert not kayitsiz, (
        f"Öneri sözlüğü üreten yeni dosya(lar): {sorted(kayitsiz)}. tests/sozlesme/test_oneri_guvenlik.py "
        "SAGLAYICILAR'a sağlayıcı ekle ve KAYITLI_DOSYALAR'a işle (Görev 30 ön koşulu).")
    assert all((KOK / d).exists() for d in KAYITLI_DOSYALAR), "KAYITLI_DOSYALAR'da olmayan dosya var"
