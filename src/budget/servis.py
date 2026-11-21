"""Bütçe motorunun orkestrasyonu: DB okuma/yazma + saf hesap. LLM YOK.

Güvenlik kural motoru, planlama yardımcılarını (`tarif_cozucu`, `aday_getir`, `denetle`) enjekte eden çağıranın
sorumluluğundadır; bu modül hiçbir öneriyi bu denetimlerden geçmeden üretmez (aday listesi/alışkanlık
denetimden geçmiş gelir). Kalan davranışlar: onaysız plan değişmez, öneri bir kez ve aynı gün uygulanır.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import sqlite3
from typing import Any, Callable

from src import saat
from src.budget import aliskanlik as alsk
from src.budget.durum import TarifCozucu, gun_indeksi, gunluk_durum, kopyali_ogunler, ogun_degerleri
from src.budget.haftalik import haftalik_ozet
from src.budget.hedef import gunluk_hedef
from src.budget.oneri import AdayGetirici, atistirmalik_etkisi
from src.db.budget import (
    kalem_ekle_db, kalemler_getir_db,
    oneri_getir_db, oneri_isaretini_geri_al_db, oneri_kaydet_db, oneri_uygulandi_isaretle_db,
    override_getir_db, porsiyon_yaz_db, porsiyonlar_getir_db,
)
from src.db.macros import makro_ozeti_db
from src.privacy.redaction import redact_text
from src.db.meal_status import kopya_degerleri, plan_ogun_yuvalari, tarihli_durumlar_getir_db
from src.quality.metabolic import KaloriSinirlari


class ButceHatasi(Exception):
    """`kod`: bulunamadi | uygulanmis | suresi_doldu | plan_degisti | onay_gerekli | aliskanlik_guvenlik."""

    def __init__(self, kod: str, ayrinti: dict[str, Any] | None = None) -> None:
        super().__init__(kod)
        self.kod = kod
        self.ayrinti = ayrinti or {}


@dataclass
class Baglam:
    kimlik: str  # telefon/e-posta: makro_ozeti_db bu anahtarla çalışır
    account_id: str
    target_key: str  # plan / öğün durumu / bütçe tabloları anahtarı (snapshot.target_key: "kendim" veya üye id)
    makro_key: str  # daily_macros anahtarı ("self" veya üye id)
    uye: dict[str, Any]
    kalori_sinirlari: KaloriSinirlari
    plan: dict[str, Any] | None
    plan_ref: str | None
    tarif_cozucu: TarifCozucu
    aday_getir: AdayGetirici
    denetle: alsk.Denetle  # SIKI: engel veya herhangi bir kural bulgusu (alışkanlık, önerilen yemek)
    kalem_denetle: alsk.Denetle  # kullanıcının bildirdiği kalem: yalnız kesin engel
    plan_degistirici: Callable[[int, str, list[dict[str, Any]]], Any] | None
    db: sqlite3.Connection
    simdi: Callable[[], datetime] = saat.simdi


def gun_durumu(
    b: Baglam,
    tarih: date,
    *,
    hedef: dict[str, Any] | None = None,
    planlanan_gerekli: bool = True,
    satirlar: list[dict[str, Any]] | None = None,
    yuvalar: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if hedef is None:
        hedef = gunluk_hedef(b.uye, b.kalori_sinirlari, override_getir_db(b.account_id, b.target_key, conn=b.db))
    iso = tarih.isoformat()
    if satirlar is None:
        satirlar = tarihli_durumlar_getir_db(b.account_id, b.target_key, iso, conn=b.db)
    ogunler: list[dict[str, Any]] = []
    gun = gun_indeksi(b.plan, tarih) if b.plan else None
    if gun is not None and b.plan_ref:
        tum_yuvalar = yuvalar if yuvalar is not None else plan_ogun_yuvalari(b.plan)
        if planlanan_gerekli:
            porsiyonlar = porsiyonlar_getir_db(b.account_id, b.target_key, b.plan_ref, iso, conn=b.db)
            ogunler = ogun_degerleri(tum_yuvalar, gun, {}, porsiyonlar, b.tarif_cozucu)
        else:
            # haftalik_ozet planlanan_kalan kullanmaz; yalnız kopyası eksik eski "yedim" satırları canlı tarif gerektirir.
            eksik_ogunler = {
                s["ogun"]
                for s in satirlar
                if s.get("durum") == "yedim" and s.get("plan_ref") == b.plan_ref and kopya_degerleri(s) is None
            }
            if eksik_ogunler:
                porsiyonlar = porsiyonlar_getir_db(b.account_id, b.target_key, b.plan_ref, iso, conn=b.db)
                secili = [y for y in tum_yuvalar if y["gun"] == gun and y["ogun"] in eksik_ogunler]
                ogunler = ogun_degerleri(secili, gun, {}, porsiyonlar, b.tarif_cozucu)
    # İşaretler TARİHLE okunur (her plandan): "yedim" kopyası plandaki canlı değerin yerine geçer, böylece
    # plan değişse/yeniden üretilse de geçmiş gün değişmez. Tarihsiz eski kayıtlar buraya hiç girmez.
    ogunler = kopyali_ogunler(ogunler, satirlar, b.plan_ref, gun)
    # Görev 29: eski `budget_habits` kayıtları hesaba GİRMEZ (kullanıcı artık göremez/silemez); tablo yalnız dışa aktarma/silme için durur.
    yerlesen: list[dict[str, Any]] = []
    reddedilen: list[dict[str, Any]] = []
    durum = gunluk_durum(
        iso, hedef, ogunler, makro_ozeti_db(b.kimlik, b.makro_key, iso, conn=b.db),
        kalemler_getir_db(b.account_id, b.target_key, iso, conn=b.db), yerlesen,
    )
    durum["reddedilen_aliskanliklar"] = reddedilen
    durum["plan_var"] = gun is not None
    return durum


def atistirmalik_onizle(b: Baglam, tarih: date, kalem: dict[str, Any]) -> dict[str, Any]:
    """Kalem kabul edilirse oluşacak durum + öneri. Öneri sunucuda saklanır; plan DEĞİŞMEZ."""
    kalem = {**kalem, "ad": redact_text(kalem["ad"])}  # denetlenen ad = saklanan ad
    guvenlik = b.kalem_denetle(kalem["ad"])
    if guvenlik.get("blocked"):
        return {"oneri_id": None, "tur": "bilgi", "neden": "kalem_guvenlik_kurali", "degisiklikler": [],
                "kalem_guvenlik": guvenlik, "telafi_onerilmez": True}
    durum = gun_durumu(b, tarih)
    sonuc = atistirmalik_etkisi(durum, kalem, b.aday_getir)
    son = datetime.combine(tarih, datetime.max.time()).replace(microsecond=0).isoformat()
    oneri_id = oneri_kaydet_db(
        b.account_id, b.target_key, tarih.isoformat(), b.plan_ref, sonuc["tur"],
        {"kalem": kalem, "degisiklikler": sonuc["degisiklikler"], "neden": sonuc["neden"]}, son, conn=b.db,
    )
    return {"oneri_id": oneri_id, "kalem_guvenlik": guvenlik, "durum_oncesi": {
        "tuketilen": durum["tuketilen"], "kalan": durum["kalan"], "planlanan_kalan": durum["planlanan_kalan"]}, **sonuc}


def oneriyi_uygula(b: Baglam, oneri_id: str) -> dict[str, Any]:
    """YALNIZ kullanıcı çağırınca. Süresi dolmuş, başka hesaba ait, plan değişmiş veya uygulanmış öneri reddedilir."""
    kayit = oneri_getir_db(b.account_id, oneri_id, conn=b.db)
    if kayit is None or kayit["target_key"] != b.target_key:
        raise ButceHatasi("bulunamadi")
    if kayit["durum"] == "uygulandi":
        raise ButceHatasi("uygulanmis")
    if b.simdi() > datetime.fromisoformat(kayit["son_gecerlilik_at"]):
        raise ButceHatasi("suresi_doldu")
    degisiklikler = kayit["payload"]["degisiklikler"]
    if degisiklikler and kayit["plan_ref"] != b.plan_ref:
        raise ButceHatasi("plan_degisti")
    kalem = kayit["payload"]["kalem"]
    # Önizleme ile onay arasında profil değişmiş olabilir: kalem YAZILMADAN önce güncel profille yeniden denetlenir.
    if b.kalem_denetle(kalem["ad"]).get("blocked"):
        raise ButceHatasi("kalem_guvenlik")
    if kayit["tur"] == "porsiyon_kucult":
        girilmis = {(d["gun"], d["ogun"]) for d in tarihli_durumlar_getir_db(b.account_id, b.target_key, kayit["tarih"], conn=b.db)
                    if d["plan_ref"] == b.plan_ref}  # gun_durumu ile AYNI tarih süzgeci
        if any((d["gun"], d["ogun"]) in girilmis for d in degisiklikler):
            raise ButceHatasi("ogun_durumu_degisti")  # hedef öğün bu arada işaretlendi (yenmiş/yenmemiş)
    if not oneri_uygulandi_isaretle_db(b.account_id, oneri_id, conn=b.db):
        raise ButceHatasi("uygulanmis")  # eşzamanlı ikinci çağrı
    try:
        for d in degisiklikler:
            if kayit["tur"] == "porsiyon_kucult":
                porsiyon_yaz_db(b.account_id, b.target_key, b.plan_ref, d["gun"], d["ogun"], d["yeni_oran"], kayit["tarih"], conn=b.db)
            elif kayit["tur"] == "yemek_degistir" and b.plan_degistirici is not None:
                b.plan_degistirici(d["gun"], d["ogun"], [{"eski": d["eski_ad"], "yeni": d["yeni_ad"], "ingredients": d["yeni_malzemeler"]}])
        kalem_ekle_db(b.account_id, b.target_key, kayit["tarih"], kalem["ad"], kalem.get("kalori"), kalem.get("sodyum_mg"),
                      bool(kalem.get("yaklasik")), "atistirmalik", conn=b.db, potasyum_mg=kalem.get("potasyum_mg"),
                      fosfor_mg=kalem.get("fosfor_mg"), besin_kaynagi=kalem.get("besin_kaynagi"))
    except Exception:
        oneri_isaretini_geri_al_db(b.account_id, oneri_id, conn=b.db)
        raise
    return {"uygulandi": True, "tur": kayit["tur"], "degisiklikler": degisiklikler}


def hafta(b: Baglam, bugun: date, *, gun_sayisi: int = 7) -> dict[str, Any]:
    hedef = gunluk_hedef(b.uye, b.kalori_sinirlari, override_getir_db(b.account_id, b.target_key, conn=b.db))
    tarihler = [bugun - timedelta(days=i) for i in range(gun_sayisi - 1, -1, -1)]
    yuvalar = plan_ogun_yuvalari(b.plan) if b.plan else []
    satir_haritasi = {t: tarihli_durumlar_getir_db(b.account_id, b.target_key, t.isoformat(), conn=b.db) for t in tarihler}
    if b.plan and b.plan_ref and hasattr(b.tarif_cozucu, "on_yukle"):
        yuva_haritasi = {(y["gun"], y["ogun"]): y["ad"] for y in yuvalar}
        eksik_adlar: list[str] = []
        for t in tarihler:
            gun = gun_indeksi(b.plan, t)
            if gun is None:
                continue
            for s in satir_haritasi[t]:
                if s.get("durum") == "yedim" and s.get("plan_ref") == b.plan_ref and kopya_degerleri(s) is None:
                    ad = yuva_haritasi.get((gun, s["ogun"]))
                    if ad:
                        eksik_adlar.append(ad)
        if eksik_adlar:
            b.tarif_cozucu.on_yukle(eksik_adlar)
    return haftalik_ozet([
        gun_durumu(b, t, hedef=hedef, planlanan_gerekli=False, satirlar=satir_haritasi[t], yuvalar=yuvalar)
        for t in tarihler
    ])
