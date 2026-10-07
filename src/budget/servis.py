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

from src.budget import aliskanlik as alsk
from src.budget.durum import TarifCozucu, gun_indeksi, gunluk_durum, ogun_degerleri
from src.budget.haftalik import haftalik_ozet
from src.budget.hedef import gunluk_hedef
from src.budget.oneri import AdayGetirici, atistirmalik_etkisi
from src.db.budget import (
    aliskanlik_ekle_db, aliskanlik_sil_db, aliskanliklar_getir_db, kalem_ekle_db, kalemler_getir_db,
    oneri_getir_db, oneri_isaretini_geri_al_db, oneri_kaydet_db, oneri_uygulandi_isaretle_db,
    override_getir_db, porsiyon_yaz_db, porsiyonlar_getir_db,
)
from src.db.macros import makro_ozeti_db
from src.privacy.redaction import redact_text
from src.db.meal_status import ogun_durumlari_getir_db, plan_ogun_yuvalari, yedim_bu_tarih_icin_mi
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
    simdi: Callable[[], datetime] = datetime.now


def gun_durumu(b: Baglam, tarih: date) -> dict[str, Any]:
    hedef = gunluk_hedef(b.uye, b.kalori_sinirlari, override_getir_db(b.account_id, b.target_key, conn=b.db))
    iso = tarih.isoformat()
    ogunler: list[dict[str, Any]] = []
    gun = gun_indeksi(b.plan, tarih) if b.plan else None
    if gun is not None and b.plan_ref:
        # Öğün durumu tarihsizdir (plan_ref + gün indeksi): yalnız İSTENEN TARİH için işaretlenmiş olanlar sayılır;
        # geçen haftanın aynı gün indeksindeki "yedim"i bugünün tüketimine girmez (409 kontrolüyle aynı eşleme).
        durumlar = {(d["gun"], d["ogun"]): d["durum"]
                    for d in ogun_durumlari_getir_db(b.account_id, b.target_key, b.plan_ref, conn=b.db)
                    if yedim_bu_tarih_icin_mi(d["updated_at"], tarih)}
        porsiyonlar = porsiyonlar_getir_db(b.account_id, b.target_key, b.plan_ref, conn=b.db)
        ogunler = ogun_degerleri(plan_ogun_yuvalari(b.plan), gun, durumlar, porsiyonlar, b.tarif_cozucu)
    yerlesen, reddedilen = alsk.yerlestir(aliskanliklar_getir_db(b.account_id, b.target_key, conn=b.db), tarih, b.denetle)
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
        oneri_tarihi = date.fromisoformat(kayit["tarih"])  # gun_durumu ile AYNI tarih süzgeci
        girilmis = {(d["gun"], d["ogun"]) for d in ogun_durumlari_getir_db(b.account_id, b.target_key, b.plan_ref, conn=b.db)
                    if yedim_bu_tarih_icin_mi(d["updated_at"], oneri_tarihi)}
        if any((d["gun"], d["ogun"]) in girilmis for d in degisiklikler):
            raise ButceHatasi("ogun_durumu_degisti")  # hedef öğün bu arada işaretlendi (yenmiş/yenmemiş)
    if not oneri_uygulandi_isaretle_db(b.account_id, oneri_id, conn=b.db):
        raise ButceHatasi("uygulanmis")  # eşzamanlı ikinci çağrı
    try:
        for d in degisiklikler:
            if kayit["tur"] == "porsiyon_kucult":
                porsiyon_yaz_db(b.account_id, b.target_key, b.plan_ref, d["gun"], d["ogun"], d["yeni_oran"], conn=b.db)
            elif kayit["tur"] == "yemek_degistir" and b.plan_degistirici is not None:
                b.plan_degistirici(d["gun"], d["ogun"], [{"eski": d["eski_ad"], "yeni": d["yeni_ad"], "ingredients": d["yeni_malzemeler"]}])
        kalem_ekle_db(b.account_id, b.target_key, kayit["tarih"], kalem["ad"], kalem.get("kalori"), kalem.get("sodyum_mg"),
                      bool(kalem.get("yaklasik")), "atistirmalik", conn=b.db, potasyum_mg=kalem.get("potasyum_mg"),
                      fosfor_mg=kalem.get("fosfor_mg"), besin_kaynagi=kalem.get("besin_kaynagi"))
    except Exception:
        oneri_isaretini_geri_al_db(b.account_id, oneri_id, conn=b.db)
        raise
    return {"uygulandi": True, "tur": kayit["tur"], "degisiklikler": degisiklikler}


def hafta(b: Baglam, bugun: date) -> dict[str, Any]:
    return haftalik_ozet([gun_durumu(b, bugun - timedelta(days=i)) for i in range(6, -1, -1)])


def aliskanlik_kaydet(b: Baglam, ad: str, kalori: float | None, sodyum_mg: float | None, saat_dilimi: str, siklik: str, onay: bool) -> dict[str, Any]:
    if not onay:
        raise ButceHatasi("onay_gerekli")
    karar = b.denetle(ad)
    if karar.get("blocked"):
        raise ButceHatasi("aliskanlik_guvenlik", {"kural_idleri": karar.get("kural_idleri") or [], "nedenler": karar.get("nedenler") or [],
                                              "aciklamalar": karar.get("aciklamalar") or []})
    return {"habit_id": aliskanlik_ekle_db(b.account_id, b.target_key, ad, kalori, sodyum_mg, saat_dilimi, siklik, conn=b.db),
            "uyari": karar.get("uyari") or None}


def aliskanliklari_getir(b: Baglam) -> list[dict[str, Any]]:
    return aliskanliklar_getir_db(b.account_id, b.target_key, conn=b.db)


def aliskanlik_sil(b: Baglam, habit_id: str) -> None:
    if not aliskanlik_sil_db(b.account_id, habit_id, conn=b.db):
        raise ButceHatasi("bulunamadi")
