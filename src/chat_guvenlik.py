"""CureBot sohbet güvenlik katmanı (Görev 25c; mevcut merdiven üzerinde, v2 değil).

`chat.py` yalnız buradaki fonksiyonları çağırır; borç dosyası büyümesin diye mantık burada durur.
- `tur_baslat`: istek süresi (30 sn) + girişteki besin adlarının deterministik karar kartları; kartlar
  `llm_kisit_metni` üzerinden araç ajanına ve graf düğümlerine "çelişme" kısıtı olarak gider.
- `dogrudan_karar_cevabi`: kartlı (Kaçın/Dikkat) öğe hakkında doğrudan evet/hayır sorusu → LLM YOK.
- `deterministik_cevap`: tahlil değeri, "yedim ekle", "bugün kaç kalori" → LLM'siz, dürüst cevap.
- `cikisi_denetle`: model metnindeki Kaçın öğesi olumlu sunulmuşsa ≤2 kısıtlı yeniden yazım,
  olmazsa fail-closed güvenli metin; Kaçın/Dikkat öğelerinin kartları her durumda eklenir.
- `hata_cevabi`: sağlayıcı hatası/süre aşımı → öğün şablonu yalnız öğün niyetinde, diğerinde nötr metin.
- Görev 50b (kısıtlı profil): `uygunluk_cevabi` mesajı `sohbet_ayristirici` ile ayrıştırır (LLM yalnız ayrıştırır);
  uygunluk niyetinde cevap TAMAMEN deterministiktir (kartlar + şablon), ayrıştırılamazsa "Emin değilim". Diğer niyetlerde
  model taslağı da ayrıştırılır; önerilen Kaçın / kural kaynaklı "Emin değilim" öğesi ≤2 onarım, olmazsa fail-closed.
  Kalıp listesi yok; mevcut yapısal denetim (`celiskili_sunumlar`) birleşimde aynen çalışır.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import lru_cache

from src import llm as llm_modulu
from src import sohbet_ayristirici
from src.config import settings
from src.llm import invoke_with_model_fallback, istek_suresi_baslat, parse_llm_response
from src.privacy.consent import RizaGerekli
from src.quota_gate import tavan_hatasinda_iade_et
from src.logger import get_logger
from src.messages import (
    CIKIS_GUVENLI_DEGIL, CIKIS_KBH_ONERI_ENGEL, KAYIT_SOHBETTEN_YAPILMAZ, KISI_BESIN_BELIRSIZ, LLM_GUNLUK_TAVAN_ASILDI,
    NOTR_HATA_CEVABI, NOTR_HATA_KART_NOTU, SOHBET_AYRISTIRILAMADI, TAHLIL_YORUMLANMAZ, UYGUNLUK_BESIN_BULUNAMADI,
    butce_gun_cevabi, karar_kisa_cevabi, karar_yonlendirmesi, ortak_gerekceleri_ayir,
)
from src.presentation import soften_generated_guidance
from src.quality.besin_karari import (
    AD_TANINMADI_KURAL_KIMLIGI, ALERJI_ICERIK_KURAL_KIMLIGI, DIKKAT, EMIN_DEGIL, KACIN, KBH_KURAL_KIMLIGI, KISIT_YOK,
    KararKarti, uyari_karti_mi, ad_taninir, alerji_profili, besin_adlarini_cikar, besin_karari, cikista_engelleyici_mi,
    dogrudan_karar_sorusu, karar_kartlari, celiskili_sunumlar, kisitli_profil, uretim_karari,
    _DOGRUDAN_SORU, _GUVENCE, _HARIC, _ONERI_ISTEGI,
)
from src.medical_knowledge.medication_rules import rules_for_medication
from src.medical_knowledge.normalizer import canonical_medication_name
from src.rules.registry import load_food_constraint_registry
from src.quality.food_constraints import generate_with_safety_repair, resolve_food_constraints, resolve_food_constraints_from_snapshot
from src.quality.ingredient_catalog import normalize_catalog_text
from src.quality.turkce_eslestirici import cekim_farki_mi, govde_deseni
from src.quality.llm_constraints import tur_kararlarini_kur
from src.target_resolution import AYRISTIRILMADI

logger = get_logger(__name__)

_OGUN_NIYETLERI = {"meal_recommendation", "meal_followup", "dessert_craving", "coffee_habit", "emotional_support"}
_KAYIT_FIILI = r"(ekle|ekler\s+mi\w*|ekleyebilir\w*|ekleyin|kaydet|kaydeder\s+mi\w*|kaydedebilir\w*|kaydedin|isle|isler\s+mi\w*)"
_EKLE = re.compile(rf"\b(yedim|ictim|tukettim)\b.*\b{_KAYIT_FIILI}\b|\b{_KAYIT_FIILI}\b.*\b(yedim|ictim|tukettim)\b")
# Belirti/acil dili: kayıt ya da bütçe kısa devresi YAPILMAZ, mesaj merdivenin geri kalanına gider.
_BELIRTI = re.compile(r"nefes|bogaz\w*|sis(ti|iyor|lik)|kasin|dokuntu|bayil|agri|sanci|bulanti|kus(tum|ma)|ishal|alerjik|reaksiyon|acil|112")
_BUTCE = re.compile(
    r"\b(kac|ne\s+kadar)\s+(kalori|kcal|sodyum|tuz)\b.*\b(aldim|yedim|tukettim)\b"
    r"|\b(tuz|sodyum|kalori)\w*\s+ne\s+durumda"
    r"|\bbugun(ku)?\b.*\b(kalori|sodyum|tuz)\w*\b.*\b(durum\w*|kac|ne\s+kadar)\b"
)
# Tahlil DEĞERİ: tahlil terimi + hemen ardından sayı (en fazla bir kelime arayla) ya da "çıktı/geldi".
# Yalnız "tahlil" kelimesi ("dün tahlil yaptırdım, ne yiyebilirim") tetiklemez; mevcut tahlil rehberi yolu kalır.
_TAHLIL_TERIMI = (r"(tahlil|potasyum|sodyum|kreatinin|hba1c|inr|kolesterol|ldl|hdl|trigliserid|ferritin|b12|tsh|glukoz"
                  r"|seker|urik\s+asi[dt]|hemoglobin|vitamin\s+d|d\s+vitamini)"
                  r"(?!(li|lu|siz|suz)\b|\w*\s+hastalig)")  # "şekerli kek", "şeker hastalığım" tahlil değeri değil
# Sayıdan sonra porsiyon/tüketim/süre birimi gelirse tahlil değeri değildir ("sodyum 400 mg aldım", "2 dilim").
_SAYI = r"\d+(?:[.,]\d+)?(?!\s*(mg(?!\s*/)|g\b|gr\b|gram|dilim|bardak|kasik|adet|porsiyon|kcal|kalori|yil))"
_TAHLIL_DEGERI = re.compile(rf"\b{_TAHLIL_TERIMI}\w*\s+(\w+\s+)?{_SAYI}|\b{_TAHLIL_TERIMI}\w*\b.*\b(cikti|geldi)\b")


@dataclass
class TurGuvenligi:
    snapshot: object
    ilaclar: list[str]
    kartlar: list[KararKarti] = field(default_factory=list)
    fc: object = None
    kisitli: bool = False  # Görev 50b (K1b): kısıtlı profilde ayrıştırma + fail-closed; boş profilde bugünkü davranış
    kacin_profili: bool = False  # Görev 50b Y1: Kaçın/block düzeyinde kural var → önerilen "ad tanınmadı" öğesi engeller
    sablon: str | None = None  # uygunluk niyeti / ayrıştırılamadı: LLM serbest metni yerine geçen deterministik cevap
    taslak_ayristirma: dict = field(default_factory=dict)  # taslak metni → Ayristirma | None (None = ayrıştırılamadı)
    yazilan_kartlar: dict = field(default_factory=dict)  # Görev 62 K4: kart metni → metne yazılan kart adları (normalize)
    denetim_sayisi: dict = field(default_factory=dict)  # Görev 62: yol → son çıkış denetimi deneme sırası (günlük)
    mesaj_ayristirma: object = AYRISTIRILMADI  # Görev 67: hedef çözümünde yapılan ayrıştırma (None = ayrıştırılamadı)
    maskeli_mesaj: str = ""  # Görev 72 K2: kişi aralıkları düşülmüş mesaj (yalnız sözlük besin çıkarımı için)
    havuz_ciktilari: dict = field(default_factory=dict)  # Görev 76a B.2: tam metin → (serbest_prose, secilen_adaylar)

    def kartlar_ile(self, ekler) -> list[KararKarti]:
        """Giriş kartları + ek kartlar (aynı ad bir kez; giriş kartı önce)."""
        gorulen, sonuc = set(), []
        for k in [*self.kartlar, *ekler]:
            anahtar = normalize_catalog_text(k.yemek)
            if anahtar not in gorulen:
                gorulen.add(anahtar)
                sonuc.append(k)
        return sonuc


def kacin_duzeyi_profil(fc, ilaclar) -> bool:
    """Görev 50b Y1 (kurucu kararı): profilde Kaçın/block düzeyinde kural var mı — alerji, block hastalık kuralı
    (`hard_avoid`), Kaçın (avoid) kuralı olan ilaç. Fail-closed: tanınmayan ilaç ve çözümsüz profil öğesinin kuralı
    bilinemez, onlar da sayılır. Yalnız Dikkat düzeyinde kısıtı olan profilde False (kart gösterilir, metin engellenmez)."""
    if alerji_profili(fc) or fc.hard_avoid_ingredients or fc.unresolved_profile_items:
        return True
    for ilac in ilaclar:
        if not (ilac or "").strip():
            continue
        ad = canonical_medication_name(ilac)
        if ad is None or any(k.severity == "avoid" for k in rules_for_medication(ad)):
            return True
    return False


_SOZCUK = re.compile(r"\w+(?:['’]\w+)?")


def _kisi_araliklari(mesaj: str, kisi_adlari) -> list[tuple[int, int]]:
    """Görev 72 K2: hesabın kayıtlı kişi adlarının (veri; liste yok) mesajdaki aralıkları — adın tüm sözcükleri ardışık
    geçmeli; kesmeli ek ("Kiraz'a") adın parçası sayılır. Bu, hedef çözümünün tam/kesme ad eşleşmesiyle aynı ölçüttür."""
    sozcukler = [(m.start(), m.end(), normalize_catalog_text(re.split(r"['’]", m.group())[0]))
                 for m in _SOZCUK.finditer(mesaj or "")]
    araliklar = []
    for ad in kisi_adlari or ():
        parca = normalize_catalog_text(ad).split()
        for i in range(len(sozcukler) - len(parca) + 1):
            if parca and [s[2] for s in sozcukler[i:i + len(parca)]] == parca:
                araliklar.append((sozcukler[i][0], sozcukler[i + len(parca) - 1][1]))
    return araliklar


def _gecis(metin: str, ad: str) -> int:
    """`ad`ın metindeki geçiş sayısı — ortak çekim eşleştiricisiyle (yerel besin regex'i yok, sınırlı ek zinciri)."""
    govde = govde_deseni(ad, False) if ad else ""
    return len(re.findall(rf"(?<![a-z0-9'])(?:{govde})(?![a-z0-9])", normalize_catalog_text(metin or ""))) if govde else 0


def kisi_besin_ayrimi(mesaj: str, kisi_adlari, ayristirma) -> tuple[str, list[str]]:
    """(besin çıkarımı için kişi aralıkları düşülmüş mesaj, kişi mi besin mi ayrılamayan besin adları).

    Kişi aralığı besin değilse düşülür. Besin adıysa: ayrıştırma hiç yapılmadıysa (`AYRISTIRILMADI`) düşülmez
    (fail-closed, kart kalır); ayrıştırıcı düştüyse (None) belirsiz; ayrıştırıcı onu KİŞİ sayıp besin saymadıysa düşülür
    (kişi de saymadıysa düşülmez, kart kalır); hem kişi
    hem besin işaretlediyse ve mesajda bu ikisine yetecek kadar geçiş yoksa (aynı aralık) belirsiz. Besin, kişi
    aralığının dışında da anılıyorsa ("Kiraz kiraz yiyebilir mi") aralık düşülmez, kart kalır."""
    dus, belirsiz = [], []
    for bas, son in _kisi_araliklari(mesaj, kisi_adlari):
        besinler = besin_adlarini_cikar(mesaj[bas:son], haric_dahil=True)
        if besinler and ayristirma is AYRISTIRILMADI:
            continue
        if besinler and ayristirma is None:
            belirsiz += besinler
        elif besinler:
            besin_say = {b: sum(f" {normalize_catalog_text(o.ad)} ".count(f" {normalize_catalog_text(b)} ")
                                for o in ayristirma.besinler) for b in besinler}
            kisi_say = sum(_gecis(k.ifade, normalize_catalog_text(mesaj[bas:son])) > 0 for k in ayristirma.kisiler)
            if not kisi_say:
                continue  # ayrıştırıcı aralığı kişi saymadı: düşülmez, sözlük kartı kalır (inceleme ORTA-4, fail-closed)
            ayni = [b for b, n in besin_say.items() if n and kisi_say and kisi_say + n > _gecis(mesaj, normalize_catalog_text(b))]
            belirsiz += ayni
            if any(besin_say.values()) and not ayni:
                continue  # besin ayrı bir yerde de anılıyor: aralık düşülmez
        dus.append((bas, son))
    for bas, son in sorted(set(dus), reverse=True):
        mesaj = mesaj[:bas] + " , " + mesaj[son:]
    return mesaj, list(dict.fromkeys(belirsiz))


def _kisi_ayrimini_uygula(tg: TurGuvenligi, mesaj: str, ayristirma) -> str:
    """Kişi aralıkları düşülmüş mesajı döndürür; ayrılamayan ad varsa tur şablonu soru olur (LLM metni geçmez)."""
    maskeli, belirsiz = kisi_besin_ayrimi(mesaj, getattr(tg.snapshot, "kisi_adlari", ()), ayristirma)
    if belirsiz:
        tg.sablon = KISI_BESIN_BELIRSIZ.format(ad=", ".join(belirsiz))
    tg.maskeli_mesaj = maskeli
    return maskeli


def uretim_suresi() -> float:
    """Üretim adımının (grafik, doğal yol, araç döngüsü) bekleme üst sınırı: kalan son tarih eksi çıkış denetimi rezervi.
    Rezerv kalandan büyükse 0 → üretim hemen düşer ve fail-closed nötr cevap verilir (denetlenmemiş metin gitmez)."""
    kalan = llm_modulu.kalan_sure()
    kalan = settings.CHAT_TOPLAM_SURE_SN if kalan is None else kalan
    return max(0.0, kalan - settings.CHAT_CIKIS_REZERV_SN)


def tur_baslat(snapshot, mesaj: str, ilaclar: list[str], mesaj_ayristirma=AYRISTIRILMADI) -> TurGuvenligi:
    istek_suresi_baslat(settings.CHAT_TOPLAM_SURE_SN)
    fc = resolve_food_constraints_from_snapshot(snapshot)
    tg = TurGuvenligi(snapshot=snapshot, ilaclar=list(ilaclar), fc=fc, mesaj_ayristirma=mesaj_ayristirma,
                      kisitli=kisitli_profil(fc, list(ilaclar), list(snapshot.diseases)),
                      kacin_profili=kacin_duzeyi_profil(fc, list(ilaclar)))
    maskeli = _kisi_ayrimini_uygula(tg, mesaj, mesaj_ayristirma)
    kartlar = karar_kartlari(fc, tg.ilaclar, list(snapshot.diseases), besin_adlarini_cikar(maskeli, haric_dahil=True))
    # "Kayıtlı kısıt bulunmadı" yalnız doğrudan sorulan öğe için gösterilir; aksi hâlde gürültü ve onay gibi okunur.
    tg.kartlar = [k for k in kartlar if k.karar != KISIT_YOK or dogrudan_karar_sorusu(mesaj, k)]
    # LLM'e "kesin karar" olarak yalnız kısıt bildiren kararlar gider; "kısıt bulunmadı" onay gibi okunur.
    tur_kararlarini_kur((k.yemek, k.karar) for k in kisit_kartlari(tg))
    return tg


def kisit_kartlari(tg: TurGuvenligi) -> list[KararKarti]:
    """LLM istemine "kesin karar" olarak girecek kartlar: "Kayıtlı kısıt bulunmadı" onay gibi okunur, girmez."""
    return [k for k in tg.kartlar if k.karar != KISIT_YOK]


def kart_olayi(kartlar, snapshot=None) -> dict:
    # Görev 74 (c): her kartta aynı olan (profil düzeyi) gerekçe bir kez `ortak_notlar`'da; karar/kimlik aynen.
    # Görev 84 İş 3: çoklu hedefte (multi/family) kişi başı `kisi_bolumleri` eklenir; birleşik `kartlar` çıkış denetimi için kalır.
    notlar, sade = ortak_gerekceleri_ayir(_kbh_kartlarini_grupla([k.sozluk() for k in kartlar]))
    sonuc: dict = {"kartlar": sade, "ortak_notlar": notlar}
    uyeler = getattr(snapshot, "uye_profilleri", ()) if snapshot is not None else ()
    if len(uyeler) >= 2 and kartlar:
        yemekler = list(dict.fromkeys(k.yemek for k in kartlar if k.yemek))
        bolumler = []
        for uye in uyeler:
            uye_fc = resolve_food_constraints(uye)
            uye_kartlar = [besin_karari(uye_fc, uye["ilaclar"], uye["hastaliklar"], ad) for ad in yemekler]
            uye_notlar, uye_sade = ortak_gerekceleri_ayir(_kbh_kartlarini_grupla([k.sozluk() for k in uye_kartlar]))
            bolumler.append({
                "hedef_etiketi": uye["hedef_etiketi"],
                "kisi_tipi": uye["kisi_tipi"],
                "kartlar": uye_sade,
                "ortak_notlar": uye_notlar,
            })
        sonuc["kisi_bolumleri"] = bolumler
    return sonuc


def kart_metni(tg: TurGuvenligi, kartlar) -> str:
    """Kartları metne yazan TEK yer (Görev 62 K4). Yazdığı kartları kaydeder."""
    metin = karar_kisa_cevabi([k.sozluk() for k in kartlar])
    tg.yazilan_kartlar[metin] = frozenset(normalize_catalog_text(k.yemek) for k in kartlar)
    return metin


def olay_kartlari(tg: TurGuvenligi, kartlar, metin: str) -> list:
    """Olay olarak gönderilecek kartlar: `metin` kart yazdıysa o kartlar düşer; metinde olmayan kart kalır."""
    yazilan = tg.yazilan_kartlar.get(metin, frozenset())
    return [k for k in kartlar if normalize_catalog_text(k.yemek) not in yazilan]


def sse_karar_kanali(tg: TurGuvenligi, cevap: str, kartlar) -> tuple[str, list]:
    """Görev 84 İş 3 (Seçenek A): v1 HTTP SSE'de doğrudan uygunluk cevabı (`kart_metni`) tek kanal `karar_karti`
    olarak gönderilir; `message` yalnız kısa sohbet yönlendirmesi taşır (çift gösterim yok). Diğer cevaplar aynen."""
    if kartlar and cevap in tg.yazilan_kartlar:
        yonlendirme = karar_yonlendirmesi([k.sozluk() for k in kartlar])
        kisa = (yonlendirme + " " if yonlendirme else "") + (
            "Miktar ve kişisel durumun için hekimine ya da diyetisyenine danış. "
            "İstersen bunun yerine profiline uygun bir alternatif önerebilirim."
        )
        return kisa, list(kartlar)
    return cevap, olay_kartlari(tg, kartlar, cevap) if kartlar else []


def _kbh_kartlarini_grupla(kartlar: list[dict]) -> list[dict]:
    """Yalnız gösterim (karar kartları değişmez): yalnız genel KBH nedeniyle "Emin değilim" olan kartlar tek satırda birleşir."""
    def genel(k: dict) -> bool:
        return k["karar"] == EMIN_DEGIL and k["kural_kimlikleri"] == [KBH_KURAL_KIMLIGI]

    adlar = [k["yemek"] for k in kartlar if genel(k)]
    if len(adlar) < 2:
        return kartlar
    sonuc, eklendi = [], False
    for k in kartlar:
        if not genel(k):
            sonuc.append(k)
        elif not eklendi:
            sonuc.append({**k, "yemek": ", ".join(adlar)})
            eklendi = True
    return sonuc


def dogrudan_karar_cevabi(tg: TurGuvenligi, mesaj: str) -> str | None:
    hedef = [k for k in tg.kartlar if uyari_karti_mi(k) and dogrudan_karar_sorusu(mesaj, k)]
    return kart_metni(tg, hedef) if hedef else None


_SIDDET = {KISIT_YOK: 0, DIKKAT: 1, EMIN_DEGIL: 2, KACIN: 3}


def _oge_karti(tg: TurGuvenligi, oge) -> KararKarti:
    """Ayrıştırılmış öğe → kural motoru kartı (niteleyicileriyle). Karar yalnız `besin_karari`'ndan."""
    return besin_karari(tg.fc, tg.ilaclar, list(tg.snapshot.diseases), oge.ad, niteleyiciler=tuple(oge.niteleyiciler))


def _uygunluk_kartlari(tg: TurGuvenligi, mesaj: str, ayristirma) -> list[KararKarti]:
    """Ayrıştırıcı kartları + sözlük kartları. Sözlük kartı ("krep") daha uzun bir ayrıştırıcı adının ("nutellalı krep")
    parçasıysa ve ondan sıkı değilse gösterilmez (yalın ad "kısıt yok" diye yanıltmasın); daha sıkıysa kalır."""
    ogeler = [_oge_karti(tg, o) for o in ayristirma.besinler]
    sozluk = karar_kartlari(tg.fc, tg.ilaclar, list(tg.snapshot.diseases),
                            besin_adlarini_cikar(tg.maskeli_mesaj or mesaj, haric_dahil=True))

    def ortulu(k: KararKarti) -> bool:
        ad = f" {normalize_catalog_text(k.yemek)} "
        return any(ad in f" {normalize_catalog_text(o.yemek)} " and _SIDDET[k.karar] <= _SIDDET[o.karar] for o in ogeler)

    return _tekillestir([*ogeler, *(k for k in sozluk if not ortulu(k))])


def _ayni_besin(a: str, b: str) -> bool:
    """Görev 84 A1-4: iki ad aynı besin mi? Türkçe biçimbilimle: biri ötekinin TAMAMININ çekimli biçimi
    ("kuzu ciğer" ~ "kuzu ciğeri", "ekmek" ~ "ekmeği"). Kısmi eşleşme sayılmaz ("ekmek" ≠ "ekmek kadayıfı")."""
    return cekim_farki_mi(a, b)  # çekim/yapım ayrımı eşleştiricinin tek kaynağından gelir


def _tekillestir(kartlar: list[KararKarti]) -> list[KararKarti]:
    """Aynı besinin kartlarını birleştirir: en sıkı karar kalır (eşitlikte ilk), atılan kartın ilaç/kombinasyon notları kaybolmaz."""
    sonuc: list[KararKarti] = []
    for k in kartlar:
        i = next((i for i, s in enumerate(sonuc) if _ayni_besin(s.yemek, k.yemek)), None)
        if i is None:
            sonuc.append(k)
            continue
        kalan, atilan = (k, sonuc[i]) if _SIDDET[k.karar] > _SIDDET[sonuc[i].karar] else (sonuc[i], k)
        sonuc[i] = replace(
            kalan,
            ilac_dipnotlari=tuple(dict.fromkeys([*kalan.ilac_dipnotlari, *atilan.ilac_dipnotlari])),
            kombinasyon_notlari=tuple(dict.fromkeys([*kalan.kombinasyon_notlari, *atilan.kombinasyon_notlari])),
        )
    return sonuc


def _dogrudan_soru_kalibi(mesaj: str) -> bool:
    """`dogrudan_karar_sorusu` ile aynı kalıplar (öneri isteği / hariç tutma bağlamı yoksa evet/hayır sorusu)."""
    norm = normalize_catalog_text(mesaj)
    return bool(_DOGRUDAN_SORU.search(norm)) and not _ONERI_ISTEGI.search(norm) and not _HARIC.search(norm)


async def uygunluk_cevabi(tg: TurGuvenligi, mesaj: str, *, mevcut_yol: bool = False) -> str | None:
    """Görev 50b giriş adımı (kota ve enjeksiyon denetiminden SONRA çağrılır). Deterministik cevap ya da None (LLM yolu).

    Boş profil: bugünkü davranış (`dogrudan_karar_cevabi`), ayrıştırma yok.
    Kısıtlı profil: mesaj ayrıştırılır. Ayrıştırılamazsa "Emin değilim" (fail-closed). Niyet uygunluk sorusuysa kartlar
    (kısıt yok dahil) şablonla döner, LLM serbest metin üretmez. `mevcut_yol`: merdivenin mevcut deterministik cevabı
    (RuleEngine kapısı / niyet cevabı) önceliklidir; o yol sonradan LLM'e düşerse `tg.sablon` model metninin yerine geçer."""
    if tg.sablon is not None:  # Görev 72 K2: kişi/besin ayrılamadı → soru (kart ya da LLM metni yerine)
        return None if mevcut_yol else tg.sablon
    if not tg.kisitli:
        return None if mevcut_yol else dogrudan_karar_cevabi(tg, mesaj)
    # Görev 67: hedef çözümünde ayrıştırıldıysa aynı sonuç kullanılır (ikinci LLM çağrısı yok; None da aynen fail-closed).
    ayristirma = (tg.mesaj_ayristirma if tg.mesaj_ayristirma is not AYRISTIRILMADI
                  else await sohbet_ayristirici.ayristir(mesaj, "mesaj"))
    if tg.mesaj_ayristirma is AYRISTIRILMADI:
        tg.mesaj_ayristirma = ayristirma
        if ayristirma is not None:  # K2: ayrıştırma şimdi yapıldı → ayrımı yenile
            _kisi_ayrimini_uygula(tg, mesaj, ayristirma)
            if tg.sablon is not None:
                return None if mevcut_yol else tg.sablon
    if ayristirma is None:
        if tavan_hatasinda_iade_et():
            tg.sablon = LLM_GUNLUK_TAVAN_ASILDI
        else:
            logger.info("event=chat_fail_closed neden=ayristirma yol=giris")
            tg.sablon = SOHBET_AYRISTIRILAMADI
        return None if mevcut_yol else tg.sablon
    kartlar = _uygunluk_kartlari(tg, mesaj, ayristirma)
    # Y2 (kurucu kararı): LLM niyeti tek sinyal değil; mevcut `_DOGRUDAN_SORU` kalıbı ikinci sinyal (VEYA). Yeni kalıp yok.
    if ayristirma.niyet != "uygunluk_sorusu" and not (kartlar and _dogrudan_soru_kalibi(mesaj)):
        return None if mevcut_yol else dogrudan_karar_cevabi(tg, mesaj)
    tg.kartlar = kartlar
    tur_kararlarini_kur((k.yemek, k.karar) for k in kisit_kartlari(tg))
    tg.sablon = kart_metni(tg, tg.kartlar) if tg.kartlar else UYGUNLUK_BESIN_BULUNAMADI
    return None if mevcut_yol else tg.sablon


async def taslak_ayristir(tg: TurGuvenligi, taslak: str) -> None:
    """Kısıtlı profilde model taslağını bir kez ayrıştırır (önbellek: aynı metin yeniden çağrılmaz)."""
    if not (tg.kisitli and taslak) or taslak in tg.taslak_ayristirma:
        return
    if taslak in tg.havuz_ciktilari:
        prose, _ = tg.havuz_ciktilari[taslak]
        tg.taslak_ayristirma[taslak] = (
            await sohbet_ayristirici.ayristir(prose, "taslak")
            if prose.strip()
            else sohbet_ayristirici.Ayristirma(niyet="oneri")
        )
        return
    tg.taslak_ayristirma[taslak] = await sohbet_ayristirici.ayristir(taslak, "taslak")


def ayristirarak(tg: TurGuvenligi, generate):
    """Onarım döngüsünün `generate`'i için sarmalayıcı: her taslak üretildiği anda ayrıştırılır (senkron `check` önbellekten
    okur, olay döngüsü bloklanmaz). Şablon varsa model metni hiç kullanılmaz; ayrıştırılamayan taslak onarılmaz (fail-closed)."""
    son = {"taslak": None}

    async def sarili(geri_bildirim):
        if tg.sablon is not None:
            return tg.sablon
        if geri_bildirim is not None and tg.kisitli and son["taslak"] and tg.taslak_ayristirma.get(son["taslak"]) is None:
            return son["taslak"]
        taslak = await generate(geri_bildirim)
        await taslak_ayristir(tg, taslak)
        son["taslak"] = taslak
        return taslak

    return sarili


_AYRISTIRILAMADI_GEREKCESI = "(taslak ayrıştırılamadı)"


@lru_cache(maxsize=1)
def _alerjen_grup_adlari() -> frozenset[str]:
    """Alerji kurallarının bağlı olduğu kısıt gruplarının alias'ları (mevcut veriden; yeni liste yok). Bu gruplarda geçen
    ad (kek, çikolata, pasta, kurabiye, dondurma…) işlenmiş / çok bileşenli gıda sinyalidir."""
    kayit = load_food_constraint_registry()
    gruplar = {r.get("ingredient_group") for r in kayit["profile_rules"] if r.get("profile_field") == "alerjiler"}
    return frozenset(normalize_catalog_text(a) for gid, g in kayit["ingredient_groups"].items() if gid in gruplar
                     for a in [*(g.get("aliases") or ()), *(g.get("teyit_aliases") or ()), *(g.get("tur_belirsiz_aliases") or ())])


def _cikista_engeller(kart: KararKarti) -> bool:
    """Çıkış engeli (D3=O2, kurucu kararı 1. seçenek + ek kural). Gerekçesi YALNIZ "alerji içeriği bilinmiyor" olan kart,
    (a) adında sözlükte olmayan sözcük (marka/niteleyici) ya da (b) alerjen grubu alias'ı olan bir ad varsa engeller;
    yoksa (tarçın, soğan, sebze) yalnız kart olarak gösterilir. Diğer engelleyici kurallar aynen."""
    if not cikista_engelleyici_mi(kart):
        return False
    if set(kart.kural_kimlikleri) != {ALERJI_ICERIK_KURAL_KIMLIGI}:
        return True
    adlar = {normalize_catalog_text(kart.yemek), *(normalize_catalog_text(a) for a in besin_adlarini_cikar(kart.yemek))}
    return not ad_taninir(kart.yemek) or bool(adlar & _alerjen_grup_adlari())


def _taslak_komsulari(taslak: str, oge) -> list[str]:
    """ORTA-2 (kurucu kararı, dar biçim): taslakta öğe ifadesinin (niteleyiciler + ad) hemen ÖNÜNDE duran, noktalamayla
    ayrılmamış, "-lı/-li/-lu/-lü" ekli ve sözlükte TANINMAYAN sıfat. Ayrıştırıcının düşürdüğü niteleyiciyi ("nutellalı"
    krep) deterministik yakalar; yeni liste yok, tanıma `ad_taninir`'dan (sözlükten) türetilir. Harfiyen (önde+arkada,
    her sözcük) biçim "bir", "ve", "yiyebilirsin" yüzünden derlemde engeli 15 → 31'e çıkardı. Bilinen açık: ek almamış
    niteleyici ("x marka gofret", "nutella krep") yakalanmaz (docs/klinik/bilinen_sorunlar.md, 50d)."""
    norm = normalize_catalog_text(taslak)
    ifade = normalize_catalog_text(" ".join([*oge.niteleyiciler, oge.ad]))
    govde = govde_deseni(ifade, False) if ifade else ""  # ortak eşleştirici (yerel besin regex'i yok), sınırlı ek zinciri
    if not govde:
        return []
    komsular = []
    for m in re.finditer(rf"(?<![a-z0-9'])(?:{govde})(?![a-z0-9])", norm):
        # Önceki sözcük -lı/-li/-lu/-lü ekli (normalize: ı→i, ü→u); özel ad/marka eki kesmeyle de yazılır ("nutella'lı").
        once = re.search(r"(?<![a-z0-9'])([a-z0-9]+'?l[iu])[ \t]+$", norm[:m.start()])
        if once and not ad_taninir(once.group(1).replace("'", "")):
            # Kart adı taslaktaki özgün yazımla ("nutellalı", normalize "nutellali" değil).
            ozgun = next((w.group(0) for w in re.finditer(r"[\w']+", taslak) if normalize_catalog_text(w.group(0)) == once.group(1)),
                         once.group(1))
            komsular.append(ozgun.replace("I", "ı").replace("İ", "i").lower())  # Türkçe küçültme ("NUTELLALI" → "nutellalı")
    return list(dict.fromkeys(komsular))


def _taslak_kartlari(tg: TurGuvenligi, cevap: str):
    """Ayrıştırılmış taslağın (öğe, kart) çiftleri. Kaçın düzeyi profilde taslakta sözlük dışı komşusu olan öğe
    niteleyicili sayılır (ORTA-2): kart tam ifade üzerinden verilir ("bir krep" → ad tanınmadı)."""
    ayristirma = tg.taslak_ayristirma.get(cevap)
    for oge in ayristirma.besinler if ayristirma is not None else ():
        komsular = _taslak_komsulari(cevap, oge) if tg.kacin_profili else []
        if komsular:
            oge = oge.model_copy(update={"niteleyiciler": [*komsular, *oge.niteleyiciler]})
        yield oge, _oge_karti(tg, oge)


def _ayristirma_celiskisi(tg: TurGuvenligi, cevap: str) -> list[tuple[str, str]]:
    """İkinci hat (D3=O2): ayrıştırılmış taslakta uyarılmadan anılan engelleyici kartlı öğeler. Kalıp listesi yok.
    Y1 + ORTA-2 (kurucu kararı): Kaçın/block düzeyi profilde sunum etiketi fail-closed okunur ("notr" = "oneriliyor";
    yalnız açıkça "uyariliyor" engellemez) ve "ad tanınmadı" öğesi engeller; yalnız Dikkat düzeyinde kısıtı olan
    profilde kart olarak kalır. Dönüş: (ad, ret sınıfı) — sınıf yalnız günlük sayımı içindir (Görev 62)."""
    if not tg.kisitli or not cevap:
        return []
    if tg.taslak_ayristirma.get(cevap) is None:  # ayrıştırılamadı ya da hiç ayrıştırılmadı: fail-closed
        return [(_AYRISTIRILAMADI_GEREKCESI, "ayristirilamadi")]
    bulunan = []
    for oge, kart in _taslak_kartlari(tg, cevap):
        if oge.sunum == "uyariliyor":
            continue
        # Görev 84 İş 3: LLM metninde ÖNERİ olarak geçen besin üretimdir → Görev 83 `uretim_karari` kapısı uygulanır.
        if oge.sunum == "oneriliyor" and uretim_karari(tg.fc, tg.ilaclar, list(tg.snapshot.diseases), [kart.yemek]).engel:
            bulunan.append((kart.yemek, "kural_kacin" if kart.karar == KACIN else "kural_belirsiz"))
            continue
        ad_taninmadi = tg.kacin_profili and AD_TANINMADI_KURAL_KIMLIGI in kart.kural_kimlikleri
        if _cikista_engeller(kart) or ad_taninmadi:
            bilinmeyen = ad_taninmadi or ALERJI_ICERIK_KURAL_KIMLIGI in kart.kural_kimlikleri
            bulunan.append((kart.yemek, "bilinmeyen_besin" if bilinmeyen else "kural_kacin" if kart.karar == KACIN
                            else "kural_belirsiz"))
    return bulunan


def _gun_durumu(telefon: str, account_id: str, snapshot, db) -> dict | None:
    from src.budget import servis
    from src.routers.budget import _baglam
    from src.saat import bugun

    try:
        return servis.gun_durumu(_baglam(telefon, account_id, snapshot.target_key, db), bugun())
    except Exception as e:  # aile kapsamı / profil yok: deterministik yol devre dışı, merdiven devam eder
        logger.info("event=chat_budget_answer_skipped error_type=%s", type(e).__name__)
        return None


def deterministik_cevap(mesaj: str, *, telefon: str, account_id: str, snapshot, db) -> tuple[str, str] | None:
    """(cevap, response_path) ya da None. Sıra: bütçe sayısı → kayıt isteği → tahlil değeri."""
    metin = normalize_catalog_text(mesaj)
    if _TAHLIL_DEGERI.search(metin):
        return TAHLIL_YORUMLANMAZ, "lab_value_redirect"  # metin 112/acil yönlendirmesini zaten taşır
    if _BELIRTI.search(metin):
        return None
    if _BUTCE.search(metin):
        durum = _gun_durumu(telefon, account_id, snapshot, db)
        if durum is not None:
            return butce_gun_cevabi(durum), "budget_status"
    if _EKLE.search(metin):
        return KAYIT_SOHBETTEN_YAPILMAZ, "log_request_redirect"
    return None


def _sozluk_cikis_kartlari(tg: TurGuvenligi, cevap: str) -> list[KararKarti]:
    kartlar = karar_kartlari(tg.fc, tg.ilaclar, list(tg.snapshot.diseases), besin_adlarini_cikar(cevap))
    return [k for k in kartlar if uyari_karti_mi(k)]


def cikis_kartlari(tg: TurGuvenligi, cevap: str) -> list[KararKarti]:
    """Cevapta adı geçen Kaçın/Dikkat öğelerinin kartları (dışarıda bırakılan adlar sayılmaz) + kısıtlı profilde
    ayrıştırılmış taslaktaki "kısıt yok" dışındaki kartlar (Görev 50b; "ad tanınmadı" kartı da burada gösterilir)."""
    kartlar = _sozluk_cikis_kartlari(tg, cevap)
    if tg.kisitli:
        # Saf genel KBH kartı (disease-kidney-review:v1) engellenen taslak önerisinden karta sızmaz; sorulan besin tg.kartlar'da kalır.
        kartlar += [k for _, k in _taslak_kartlari(tg, cevap) if k.karar != KISIT_YOK and k.kural_kimlikleri != (KBH_KURAL_KIMLIGI,)]
    return kartlar


_RET_SINIFLARI = ("bilinmeyen_besin", "kural_kacin", "kural_belirsiz", "yapisal_sunum", "motor_riski", "ayristirilamadi",
                  "bos_taslak")


def _havuz_prose_celiskileri(tg: TurGuvenligi, cevap: str) -> list[tuple[str, str]]:
    """Görev 76a B.2: şablonlu seçimin kimliğini doğrular ve modelin serbest metnindeki her besin adını engeller."""
    prose, secilen = tg.havuz_ciktilari[cevap]
    nedenler = [(a.ad, "kural_kacin") for a in secilen if a.karar not in (KISIT_YOK, DIKKAT)]
    if tg.kisitli and tg.taslak_ayristirma.get(cevap) is None:
        return [*nedenler, (_AYRISTIRILAMADI_GEREKCESI, "ayristirilamadi")]
    ayristirma = tg.taslak_ayristirma.get(cevap)
    if ayristirma is not None:
        nedenler.extend((o.ad, "bilinmeyen_besin") for o in ayristirma.besinler)
    nedenler.extend((ad, "bilinmeyen_besin") for ad in besin_adlarini_cikar(prose or "", haric_dahil=True))
    return nedenler


def cikis_celiskisi(tg: TurGuvenligi, cevap: str, *, yol: str = "", motor_riski: bool = False) -> list[str]:
    """Çıkış denetimi: çelişen öğe adları (boşsa geçer). `yol` verilirse karar günlüğe yazılır (Görev 62): yalnız
    sınıf sayıları — besin adı, metin, profil yok (zero-PHI); `motor_riski` çağıranın motor kararı (yalnız sayım)."""
    if tg.sablon is not None and cevap == tg.sablon:
        return []  # deterministik şablon: model metni değil
    if cevap and cevap in tg.havuz_ciktilari:
        nedenler = _havuz_prose_celiskileri(tg, cevap)
    else:
        yapisal = celiskili_sunumlar(cevap or "", tg.kartlar_ile(_sozluk_cikis_kartlari(tg, cevap or "")))
        nedenler = [*((a, "yapisal_sunum") for a in yapisal), *_ayristirma_celiskisi(tg, cevap or "")]
    # Görev 84 İş 3 (Düzeltme 2): mevcut `_GUVENCE` mekanizması uyarı kartı olmayan LLM metnindeki güvenlik iddiasını da yakalar.
    prose = tg.havuz_ciktilari[cevap][0] if (cevap and cevap in tg.havuz_ciktilari) else (cevap or "")
    if prose and _GUVENCE.search(normalize_catalog_text(prose)):
        nedenler.append(("guvenlik_iddiasi", "yapisal_sunum"))
    if yol:
        siniflar = [s for _, s in nedenler] + ["motor_riski"] * motor_riski + ["bos_taslak"] * (not (cevap or "").strip())
        deneme = tg.denetim_sayisi[yol] = tg.denetim_sayisi.get(yol, -1) + 1
        logger.info("event=chat_cikis_red yol=%s deneme=%d sonuc=%s " + " ".join(f"{s}=%d" for s in _RET_SINIFLARI),
                    yol, deneme, "red" if siniflar else "gecti", *(siniflar.count(s) for s in _RET_SINIFLARI))
    return list(dict.fromkeys(a for a, _ in nedenler))


def _yeniden_yaz(cevap: str, ogeler: list[tuple[str, str]]) -> str:
    """Kısıtlı yeniden yazım. Modele yalnız (besin adı, karar) gider; gerekçe metni (ilaç adı) gitmez."""
    istem = (
        "Aşağıdaki Türkçe beslenme cevabını yeniden yaz. Kural motorunun bu kişi için kararları: "
        f"{'; '.join(f'{ad}: {karar}' for ad, karar in ogeler)}. 'Kaçın' olanı önerme ve uygun/yenebilir diye sunma; "
        "gerekiyorsa yalnız kaçınılması gerektiğini söyle ve yerine başka bir seçenek ver. 'Dikkat' olanı koşulsuz uygun "
        "diye sunma; miktar ve zamanlama için hekime ya da diyetisyene danışılmasını söyle. 'Emin değilim' olanı da "
        "uygun diye sunma; uygunluğunun kişiye ve tahlillere göre değiştiğini, hekime ya da diyetisyene danışılması "
        "gerektiğini söyle. Kalori, makro ya da doz "
        f"sayısı yazma. Diğer içeriği koru. Yalnız yeni cevabı döndür.\n\nCEVAP:\n{cevap}"
    )
    return parse_llm_response(invoke_with_model_fallback(istem, temperature=0.2)).strip()


def cikis_engellendi_mi(metin: str) -> bool:
    """Fail-closed çıkış engeli metinlerinden biri mi (genel ya da KBH öneri engeli)."""
    return metin in (CIKIS_GUVENLI_DEGIL, CIKIS_KBH_ONERI_ENGEL)


def _kbh_oneri_engeli_mi(tg: TurGuvenligi, *cevaplar: str) -> bool:
    """Yapısal kontrol (kelime listesi yok): KBH profilinde öneri öğesi üretim kapısına takıldı mı?"""
    if not (tg.kisitli and any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in (getattr(tg.fc, "evidence", ()) or ()))):
        return False
    return any(
        (ay := tg.taslak_ayristirma.get(c)) is not None and any(o.sunum == "oneriliyor" for o in ay.besinler)
        for c in cevaplar
        if c
    )


async def cikisi_denetle(tg: TurGuvenligi, cevap: str, max_onarim: int = 2) -> tuple[str, list[KararKarti], int]:
    """Model metnini denetler: (son metin, eklenecek kartlar, onarım sayısı).
    Kural kararıyla çelişen sunum varsa ≤2 kısıtlı yeniden yazım; geçmezse fail-closed güvenli metin."""
    from starlette.concurrency import run_in_threadpool

    def denetle(taslak):
        celiski = cikis_celiskisi(tg, taslak, yol="cikis_denetimi")
        return {"blocked": bool(celiski) or not (taslak or "").strip(), "reasons": celiski}

    if tg.sablon is not None:  # Görev 50b: uygunluk niyeti / ayrıştırılamadı → model metni istemciye gitmez
        return tg.sablon, olay_kartlari(tg, tg.kartlar, tg.sablon), 0
    ilk = cevap
    await taslak_ayristir(tg, ilk)
    karar_of = {k.yemek: k.karar for k in tg.kartlar_ile(cikis_kartlari(tg, ilk))}

    async def uret(geri_bildirim):
        if geri_bildirim is None:
            return ilk
        if tg.kisitli and tg.taslak_ayristirma.get(ilk) is None:
            return ilk  # ayrıştırılamayan taslak onarılmaz: fail-closed (D4)
        ogeler = [(ad, karar_of.get(ad, KACIN)) for ad in geri_bildirim.get("blocked_ingredients") or []]
        yeni = await run_in_threadpool(_yeniden_yaz, ilk, ogeler)
        await taslak_ayristir(tg, yeni)
        return yeni

    try:
        son, guvenlik, onarim = await generate_with_safety_repair(generate=uret, check=denetle, constraints=tg.fc, max_repairs=max_onarim)
    except RizaGerekli:
        raise  # rıza akışı yutulmaz: 403 consent_required (v2 denetim.py ile aynı desen, Görev 51)
    except Exception as e:  # yeniden yazım çağrısı düştü: denetlenmemiş metin ASLA geçmez
        logger.info("event=chat_output_repair_failed error_type=%s", type(e).__name__)
        son, guvenlik, onarim = ilk, denetle(ilk), 0
    if guvenlik.get("blocked"):
        logger.info("event=chat_fail_closed neden=denetim yol=cikis_denetimi")
        son = CIKIS_KBH_ONERI_ENGEL if _kbh_oneri_engeli_mi(tg, son, ilk) else CIKIS_GUVENLI_DEGIL
    else:
        son = soften_generated_guidance(son)
    return son, tg.kartlar_ile(cikis_kartlari(tg, ilk if cikis_engellendi_mi(son) else son)), onarim


def ogun_sablonu_uygun_mu(plan, tg: TurGuvenligi | None) -> bool:
    """Öğün şablonu yalnız öğün niyetinde ve girişte kartlı bir besin/soru yokken. Kısıtlı profilde hiç (Görev 50b
    O3/D-010: şablon yalnız `hard_avoid` ile süzülür; ilaç Kaçın, KBH ve "Emin değilim" kümelerini görmez)."""
    return (getattr(plan, "intent", "") in _OGUN_NIYETLERI and not getattr(plan, "needs_safety_gate", False)
            and getattr(plan, "risk_subject", "") != "explicit_food_request" and not (tg and (tg.kartlar or tg.kisitli)))


def notr_cevap(tg: TurGuvenligi | None) -> str:
    """Nötr hata/yedek metni; kart varsa kart notuyla."""
    return NOTR_HATA_CEVABI + (NOTR_HATA_KART_NOTU if tg and tg.kartlar else "")


def hata_cevabi(plan, tg: TurGuvenligi | None, sablon) -> str:
    """Sağlayıcı hatası / süre aşımı cevabı. `sablon()` yalnız öğün niyetinde ve kısıtsız profilde çağrılır.

    Hata günlük LLM harcama tavanındansa (Görev 28-2) öğün şablonu da dahil sabit nazik metin döner."""
    if tavan_hatasinda_iade_et():  # kota hakkı da geri verilir
        return LLM_GUNLUK_TAVAN_ASILDI
    if ogun_sablonu_uygun_mu(plan, tg):
        return sablon()
    return notr_cevap(tg)

