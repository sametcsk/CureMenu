"""Günün bütçe durumu: hedef, tüketilen, kalan. Saf fonksiyonlar (DB/HTTP yok); girdiyi çağıran toplar.

Kural: bilinmeyen değer 0 sayılmaz. Toplam yalnız bilinen kalemlerin toplamıdır; kaç kalemin bilinmediği ayrıca
döner (`*_bilinmeyen_kalem`) ve bu sayı > 0 iken toplam bir ALT SINIRDIR.
"""
from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any, Callable

from src.db.meal_status import kopya_degerleri, makro_plan_ogunu_mu
from src.rules.daily_limits import katla

_HAFTA_GUNLERI = ("pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar")
LLM_TAHMINI = "llm_estimate"

TarifCozucu = Callable[[str], "dict[str, Any] | None"]


def gun_indeksi(plan: dict[str, Any], tarih: date) -> int | None:
    """Plandaki gün sırası: önce gün adı eşleşmesi, yoksa haftanın günü sırası; plana sığmıyorsa None."""
    gunler = plan.get("days") or []
    ad = _HAFTA_GUNLERI[tarih.weekday()]
    for i, gun in enumerate(gunler):
        # Kelime sınırı: alt dize eşleşmesi "pazar"ı "pazartesi" içinde bulur ve Pazar'ı Pazartesi planına götürürdü.
        if isinstance(gun, dict) and re.search(rf"\b{ad}\b", katla(gun.get("day"))):
            return i
    return tarih.weekday() if tarih.weekday() < len(gunler) else None


def dongu_tarihi(plan: dict[str, Any], gun: int, bugun: date) -> date | None:
    """Plan gününün AKTİF DÖNGÜDEKİ tarihi: son 7 günde (bugün dahil) bu güne düşen TEK tarih; yoksa None.

    Yeni işaretin tarihi budur (istemci tarih göndermez); 7 günlük adlı planda her gün tam bir kez düşer."""
    adaylar = [t for t in (bugun - timedelta(days=i) for i in range(7)) if gun_indeksi(plan, t) == gun]
    return adaylar[0] if len(adaylar) == 1 else None


def dongu_durumlari(plan: dict[str, Any], durumlar: list[dict[str, Any]], bugun: date) -> list[dict[str, Any]]:
    """Plan ekranı / uyum: her plan gününün yalnız AKTİF DÖNGÜ tarihindeki işareti (tarihsiz eski kayıt hariç)."""
    tarihler = {g: dongu_tarihi(plan, g, bugun) for g in {d["gun"] for d in durumlar}}
    return [d for d in durumlar if d.get("tarih") and tarihler[d["gun"]] is not None
            and d["tarih"] == tarihler[d["gun"]].isoformat()]


def kopyali_ogunler(
    canli: list[dict[str, Any]],
    satirlar: list[dict[str, Any]],
    plan_ref: str | None,
    gun: int | None,
) -> list[dict[str, Any]]:
    """O tarihin öğünleri: işaret + "yedim" kopyası, plandaki canlı değerin YERİNE geçer.

    `canli`: güncel planın o güne düşen yuvaları (`ogun_degerleri`, durum=None). `satirlar`: o TARİHİN
    işaretleri (her plandan). Aynı öğün için birden çok satır varsa güncel plana ait olan, yoksa en yenisi.
    Kopyası olmayan "yedim" (göçle tarihi türetilmiş eski kayıt): aynı plandaysa canlı değer, değilse
    değerler BİLİNMİYOR (0 değil). Güncel planda karşılığı olmayan işaret (plan değişti) kopyasıyla eklenir."""
    tekil: dict[str, dict[str, Any]] = {}
    for s in sorted(satirlar, key=lambda s: (s["plan_ref"] == plan_ref, s.get("updated_at") or "", s.get("id") or 0)):
        tekil[s["ogun"]] = s
    sonuc = []
    for o in canli:
        satir = tekil.pop(o["ogun"], None)
        if satir is None:
            sonuc.append(o)
            continue
        ayni_plan = satir["plan_ref"] == plan_ref and satir["gun"] == gun
        sonuc.append({**o, **_isaret_degeri(satir, o if ayni_plan else None)})
    for satir in tekil.values():
        sonuc.append({"gun": satir["gun"], "ogun": satir["ogun"], **_isaret_degeri(satir, None)})
    return sonuc


_BILINMIYOR = {"ad": "", "porsiyon_orani": None, "recipe_id": None, "kalori": None, "sodyum_mg": None,
               "potasyum_mg": None, "fosfor_mg": None, "sodyum_alt_sinir_mg": None, "yaklasik": False,
               "dogrulanmis_tarif": False, "besin_kaynagi": None}


def _isaret_degeri(satir: dict[str, Any], canli: dict[str, Any] | None) -> dict[str, Any]:
    if satir["durum"] != "yedim":
        deger = {**_BILINMIYOR, **(canli or {}), "ad": (canli or {}).get("ad") or satir.get("ogun_adi") or ""}
    else:
        deger = kopya_degerleri(satir) or ({k: canli[k] for k in _BILINMIYOR if k in canli} if canli else dict(_BILINMIYOR))
        if not deger.get("ad"):
            deger["ad"] = (canli or {}).get("ad") or satir.get("ogun_adi") or ""
    return {**deger, "durum": satir["durum"]}


def yaklasik_mi(tarif: dict[str, Any] | None) -> bool:
    """Tarif yaklaşık sayıyor mu: USDA kısmi hesap ya da doğrulanmamış (llm_estimate) içerik kaynağı."""
    return bool(tarif) and bool(
        tarif.get("yaklasik")
        or tarif.get("besin_kaynagi") == LLM_TAHMINI  # gerçek kayıtta llm_estimate bu alandadır
        or tarif.get("icerik_kaynagi") == LLM_TAHMINI
    )


def _olcekle(deger: float | None, oran: float) -> float | None:
    return None if deger is None else round(float(deger) * oran, 1)


def ogun_degerleri(
    yuvalar: list[dict[str, Any]],
    gun: int,
    durumlar: dict[tuple[int, str], str],
    porsiyonlar: dict[tuple[int, str], float],
    tarif_cozucu: TarifCozucu,
) -> list[dict[str, Any]]:
    """O günün öğünleri: besin = doğrulanmış tarif değeri × porsiyon oranı. Tarif yoksa değerler None (bilinmiyor)."""
    sonuc = []
    for yuva in yuvalar:
        if yuva["gun"] != gun:
            continue
        anahtar = (gun, yuva["ogun"])
        oran = float(porsiyonlar.get(anahtar, 1.0))
        tarif = tarif_cozucu(yuva["ad"])
        sonuc.append({
            "gun": gun,
            "ogun": yuva["ogun"],
            "ad": yuva["ad"],
            "durum": durumlar.get(anahtar),
            "porsiyon_orani": oran,
            "recipe_id": tarif.get("recipe_id") if tarif else None,
            "kalori": _olcekle(tarif.get("kalori"), oran) if tarif else None,
            "sodyum_mg": _olcekle(tarif.get("sodyum_mg"), oran) if tarif else None,
            "sodyum_alt_sinir_mg": _olcekle(tarif.get("sodyum_alt_sinir_mg"), oran) if tarif else None,
            "potasyum_mg": _olcekle(tarif.get("potasyum_mg"), oran) if tarif else None,
            "fosfor_mg": _olcekle(tarif.get("fosfor_mg"), oran) if tarif else None,
            "yaklasik": yaklasik_mi(tarif),
            "dogrulanmis_tarif": tarif is not None,
            "besin_kaynagi": tarif.get("besin_kaynagi") if tarif else None,
        })
    return sonuc


DILIMLER: tuple[str, ...] = ("sabah", "ogle", "aksam", "ara")
_PLAN_DILIM = {"breakfast": "sabah", "lunch": "ogle", "dinner": "aksam"}
_MAKRO_DILIM = {"kahvalti": "sabah", "ogle": "ogle", "aksam": "aksam", "ara_ogun": "ara"}
_ALISKANLIK_DILIM = {"sabah": "sabah", "ogle": "ogle", "aksam": "aksam", "gece": "aksam"}  # gece akşam dilimine sayılır


def plan_dilimi(ogun: str) -> str:
    """Plan yuvası -> öğün dilimi; bilinmeyen yuva adı 'bilinmiyor' (tahmin edilmez)."""
    return "ara" if ogun.startswith("snack_") else _PLAN_DILIM.get(ogun, "bilinmiyor")


class _Toplam:
    def __init__(self) -> None:
        self.kalori = 0.0
        self.sodyum_mg = 0.0
        self.kalori_bilinmeyen = 0
        self.sodyum_bilinmeyen = 0
        self.sodyum_alt_ek = 0.0  # sodyumu bilinmeyen kalemlerin BİLİNEN kısmı (alt sınıra eklenir, toplama değil)
        # Öğün dilimi başına BİLİNEN kalori/sodyum (Görev 23c "akşamları" sinyali; yalnız sayı).
        self.dilim = {d: {"kalori": 0.0, "sodyum_mg": 0.0} for d in (*DILIMLER, "bilinmiyor")}
        # Potasyum/fosfor (Görev 23a-2): bilinen toplam + bilinmeyen kalem sayısı; yaklaşık bayrağı bilinen değerlerden.
        self.mineral = {"potasyum_mg": [0.0, 0, 0, False], "fosfor_mg": [0.0, 0, 0, False]}  # [toplam, bilinen, bilinmeyen, yaklaşık]
        self.yaklasik = False
        self.kalemler: list[dict[str, Any]] = []

    def mineral_ekle(self, alan: str, deger: float | None, yaklasik: bool = False) -> None:
        """None = bilinmiyor (0 DEĞİL): toplama girmez, bilinmeyen kalem sayılır."""
        kayit = self.mineral[alan]
        if deger is None:
            kayit[2] += 1
        else:
            kayit[0] += float(deger)
            kayit[1] += 1
            kayit[3] = kayit[3] or yaklasik

    def ekle(self, kaynak: str, ad: str, kalori: float | None, sodyum_mg: float | None, yaklasik: bool = False,
             potasyum_mg: float | None = None, fosfor_mg: float | None = None,
             sodyum_alt_sinir_mg: float | None = None, dilim: str = "bilinmiyor") -> None:
        self.mineral_ekle("potasyum_mg", potasyum_mg, yaklasik)
        self.mineral_ekle("fosfor_mg", fosfor_mg, yaklasik)
        dilim = dilim if dilim in self.dilim else "bilinmiyor"
        if kalori is None:
            self.kalori_bilinmeyen += 1
        else:
            self.kalori += float(kalori)
            self.dilim[dilim]["kalori"] += float(kalori)
        if sodyum_mg is not None:
            self.dilim[dilim]["sodyum_mg"] += float(sodyum_mg)
        alt = None
        if sodyum_mg is None:
            self.sodyum_bilinmeyen += 1
            if sodyum_alt_sinir_mg is not None:
                alt = float(sodyum_alt_sinir_mg)
                self.sodyum_alt_ek += alt
        else:
            self.sodyum_mg += float(sodyum_mg)
        self.yaklasik = self.yaklasik or yaklasik
        self.kalemler.append({"kaynak": kaynak, "ad": ad, "kalori": kalori, "sodyum_mg": sodyum_mg, "yaklasik": yaklasik,
                              "sodyum_alt_sinir_mg": alt})


def sodyum_asim_durumu(t: "_Toplam", ust: float | None) -> dict[str, Any]:
    """Sodyum üst sınırına göre KESİN / YOK / BİLİNMİYOR. Sayısaldır; metin üretmez.

    Bilinmeyen kalem yoksa toplam kesindir. Varsa `alt_sinir_mg` = bilinen toplam + bilinmeyen kalemlerin bilinen
    kısmı ("en az X mg"): alt sınır üst sınırı aşıyorsa aşım KESİNDİR; aşmıyorsa aşım BİLİNMİYOR (0/yok değil)."""
    bilinmiyor = t.sodyum_bilinmeyen > 0
    alt = round(t.sodyum_mg + t.sodyum_alt_ek, 1)
    if ust is None:
        karar = None
    elif alt > ust:
        karar = "kesin"
    else:
        karar = "bilinmiyor" if bilinmiyor else "yok"
    return {"durum": karar, "alt_sinir_mg": alt if bilinmiyor else None, "ust_sinir_mg": ust,
            "bilinmeyen_kalem": t.sodyum_bilinmeyen}


def _mineral_ozeti(t: "_Toplam", alan: str) -> dict[str, Any]:
    """Hiç bilinen değer yoksa {"durum": "bilinmiyor"} (0 DEĞİL). Bilinmeyen kalem varsa toplam ALT SINIRDIR."""
    toplam, bilinen, bilinmeyen, yaklasik = t.mineral[alan]
    if bilinen == 0:
        return {"durum": "bilinmiyor", "tuketilen_mg": None}
    return {"durum": "kismen" if bilinmeyen else "bilinen", "tuketilen_mg": round(toplam, 1),
            "bilinmeyen_kalem": bilinmeyen, "alt_sinir": bool(bilinmeyen), "yaklasik": yaklasik}


def gunluk_durum(
    tarih: str,
    hedef: dict[str, Any],
    ogunler: list[dict[str, Any]],
    makro_ozeti: dict[str, Any] | None,
    kalemler: list[dict[str, Any]],
    aliskanliklar: list[dict[str, Any]],
) -> dict[str, Any]:
    """Tüketilen = onaylı (yedim/farklı) plan öğünleri + takip kartı kayıtları + eklenen kalemler + yerleşen alışkanlıklar."""
    t = _Toplam()
    for o in ogunler:
        if o["durum"] == "yedim":
            t.ekle("plan", o["ad"], o["kalori"], o["sodyum_mg"], o["yaklasik"],
                   potasyum_mg=o.get("potasyum_mg"), fosfor_mg=o.get("fosfor_mg"), sodyum_alt_sinir_mg=o.get("sodyum_alt_sinir_mg"),
                   dilim=plan_dilimi(o["ogun"]))
        elif o["durum"] == "farkli":
            t.ekle("plan_farkli", o["ad"], None, None, dilim=plan_dilimi(o["ogun"]))  # ne yendiği bilinmiyor
    yedim_ogunler = [o for o in ogunler if o["durum"] == "yedim"]
    cakisan: list[dict[str, Any]] = []
    makro_satirlari = []
    for satir in (makro_ozeti or {}).get("ogunler") or []:
        # Eski çakışma (ek bayrağı yok + plan aynı öğünde "yedim"): plan değeri sayılır, takip kaydı
        # silinmeden "çakışma" olarak raporlanır. Yeni kayıtlarda bu durum sunucu kuralıyla oluşamaz.
        # Kalorisi bilinmeyen satır çakışma sayılmaz (bilinmeyen olarak sayılmaya devam eder).
        eslesen = [o for o in yedim_ogunler if makro_plan_ogunu_mu(satir["ogun"], o["ogun"])]
        if not satir.get("ek") and eslesen and satir.get("kalori") is not None:
            cakisan.append({"ogun": satir["ogun"], "aciklama": satir.get("aciklama"), "kalori": satir.get("kalori")})
            # Muhafazakâr: plandan fazla girilen kalori düşülmez (tüketilen asla eskisinden az çıkmaz).
            fazla = max(0.0, float(satir["kalori"]) - float(eslesen[0]["kalori"] or 0))
            t.kalori += fazla
            t.dilim[_MAKRO_DILIM.get(satir["ogun"], "bilinmiyor")]["kalori"] += fazla
        else:
            makro_satirlari.append(satir)
    if makro_ozeti and makro_ozeti.get("kayit_sayisi") and "ogunler" not in makro_ozeti:
        # Satırsız (yalnız toplam veren) özet: çakışma ayıklanamaz, eski toplama yolu.
        t.kalori += float(makro_ozeti.get("toplam_kalori") or 0)
        t.dilim["bilinmiyor"]["kalori"] += float(makro_ozeti.get("toplam_kalori") or 0)
        t.kalori_bilinmeyen += int((makro_ozeti.get("hesaplanamayan_alanlar") or {}).get("kalori") or 0)
        t.sodyum_bilinmeyen += int(makro_ozeti["kayit_sayisi"])
        for alan in t.mineral:  # takip kartında potasyum/fosfor alanı yok: bilinmiyor
            t.mineral[alan][2] += int(makro_ozeti["kayit_sayisi"])
        t.kalemler.append({"kaynak": "takip_karti", "ad": f"{makro_ozeti['kayit_sayisi']} kayıt",
                           "kalori": makro_ozeti.get("toplam_kalori"), "sodyum_mg": None, "yaklasik": False})
    elif makro_satirlari:
        t.kalori += sum(float(s["kalori"]) for s in makro_satirlari if s.get("kalori") is not None)
        for s in makro_satirlari:
            if s.get("kalori") is not None:
                t.dilim[_MAKRO_DILIM.get(s["ogun"], "bilinmiyor")]["kalori"] += float(s["kalori"])
        t.kalori_bilinmeyen += sum(1 for s in makro_satirlari if s.get("kalori") is None)
        t.sodyum_bilinmeyen += len(makro_satirlari)  # takip kartında sodyum alanı yok
        for alan in t.mineral:
            t.mineral[alan][2] += len(makro_satirlari)
        t.kalemler.append({"kaynak": "takip_karti", "ad": f"{len(makro_satirlari)} kayıt",
                           "kalori": sum(float(s["kalori"]) for s in makro_satirlari if s.get("kalori") is not None),
                           "sodyum_mg": None, "yaklasik": False})
    for k in kalemler:
        t.ekle(k["kaynak"], k["ad"], k["kalori"], k["sodyum_mg"], bool(k.get("yaklasik")),
               potasyum_mg=k.get("potasyum_mg"), fosfor_mg=k.get("fosfor_mg"), dilim="ara")  # bütçe kalemi = atıştırmalık
    for a in aliskanliklar:
        t.ekle("aliskanlik", a["ad"], a["kalori"], a["sodyum_mg"], dilim=_ALISKANLIK_DILIM.get(a.get("saat_dilimi"), "bilinmiyor"))

    kalan_ogunler = [o for o in ogunler if o["durum"] is None]
    planli_kalori = sum(o["kalori"] for o in kalan_ogunler if o["kalori"] is not None)
    planli_sodyum = sum(o["sodyum_mg"] for o in kalan_ogunler if o["sodyum_mg"] is not None)
    kcal = hedef["kcal"]
    sodyum_ust = hedef["sodyum_mg_ust"]["deger"]
    return {
        "tarih": tarih,
        "hedef": hedef,
        "tuketilen": {
            "kalori": round(t.kalori, 1),
            "sodyum_mg": round(t.sodyum_mg, 1),
            "kalori_bilinmeyen_kalem": t.kalori_bilinmeyen,
            "sodyum_bilinmeyen_kalem": t.sodyum_bilinmeyen,
            "sodyum_alt_sinir_mg": sodyum_asim_durumu(t, sodyum_ust)["alt_sinir_mg"],  # None = bilinmeyen kalem yok (toplam kesin)
            "alt_sinir": bool(t.kalori_bilinmeyen or t.sodyum_bilinmeyen),  # bilinmeyen varken toplam ALT SINIRDIR
            "yaklasik": t.yaklasik,
            "kalemler": t.kalemler,
        },
        "kalan": {
            "kalori": None if kcal is None else round(kcal - t.kalori, 1),
            "sodyum_mg": None if sodyum_ust is None else round(sodyum_ust - t.sodyum_mg, 1),
        },
        "planlanan_kalan": {
            "ogunler": kalan_ogunler,
            "kalori": round(planli_kalori, 1),
            "sodyum_mg": round(planli_sodyum, 1),
            "yaklasik": any(o["yaklasik"] for o in kalan_ogunler if o["kalori"] is not None),
            "kalori_bilinmeyen_ogun": sum(1 for o in kalan_ogunler if o["kalori"] is None),
            "sodyum_bilinmeyen_ogun": sum(1 for o in kalan_ogunler if o["sodyum_mg"] is None),
        },
        # Aşım YALNIZ bilgidir: ertesi günün hedefi/porsiyonu bununla değişmez.
        "asim": {
            "kalori": None if kcal is None else round(max(0.0, t.kalori - kcal), 1),
            "sodyum_mg": None if sodyum_ust is None else round(max(0.0, t.sodyum_mg - sodyum_ust), 1),
        },
        "sodyum_asimi": sodyum_asim_durumu(t, sodyum_ust),
        "dilimler": {d: {k: round(v, 1) for k, v in deger.items()} for d, deger in t.dilim.items()},  # bilinen değerler
        "cakisan_takip_kayitlari": cakisan,
        "potasyum": _mineral_ozeti(t, "potasyum_mg"),
        "fosfor": _mineral_ozeti(t, "fosfor_mg"),
        "eklenmis_seker": {"durum": "bilinmiyor", "tuketilen_g": None},
    }
