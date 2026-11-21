from datetime import date, datetime
import json
import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import JSONResponse
import sqlite3

from src.db.budget import butce_uye_verisini_sil_db
from src.db.consent import riza_ekle_db
from src.privacy.consent import saglik_rizasi_sart
from src.privacy.legal import guncel_surum, surum_gecerli_mi
from src.saat import bugun as saat_bugun
from src.models import (
    AileUyesi, AileUyesiEkleRequest, AlternativeMealsPayload, HedefOzeti, IlacTeyitRequest, KullaniciProfili,
    OgunDegistirRequest, OgunDurumuRequest, ProfilKaydetRequest,
)
from src import hibrit
from src.database import artifact_getir, artifact_kaydet, get_db, profil_getir_db, profil_kaydet_db
from src.routers.tools import _check_tool_output_safety, _safety_block_detail
from src.db.meal_status import (
    alternatif_getir,
    alternatif_sil,
    ogun_durumlarini_tasi_db,
    plan_ogun_degistir,
    besin_kopyasi,
    ogun_durumlari_getir_db,
    makro_plan_ogunu_mu,
    ogun_durumu_kaydet_db,
    plan_ogun_yuvalari,
    plan_ref,
    uyum_ozeti,
)
from src.profile_context import HedefBulunamadi, resolve_profile_snapshot
from src.verified_recipes import guvenli_dogrulanmis_tarif, guvenli_tarif_cozucu
from src.db.goals import hedef_getir_db, hedef_kaydet_db
from src.budget.durum import dongu_durumlari, dongu_tarihi, ogun_degerleri
from src.db.budget import porsiyonlar_getir_db
from src.db.macros import makro_ek_yap_db, makro_ogun_kayitlari_db, makro_sil_db
from src.db.profiles import profil_getir_by_account_db
from src.auth import get_current_account_id, get_current_user
from src.messages import (
    AILE_BEYANI_GEREKLI,
    AILE_UYESI_BULUNAMADI,
    RIZA_SURUMU_ESKI,
    ALTERNATIF_GECERSIZ,
    ALTERNATIF_PLANA_UYMUYOR,
    DOGRULANMIS_TARIF_YOK,
    KAYITLI_PLAN_YOK,
    OGUN_BULUNAMADI,
    ELLE_GIRIS_KALDIRILDI,
    ILAC_TEYIT_GECERSIZ,
    ILAC_TEYIT_KAPALI,
    OGUN_KAYDI_BULUNAMADI,
    OGUN_ZATEN_KAYITLI,
    ONCE_PROFIL_OLUSTUR,
    PROFIL_BULUNAMADI,
    TIBBI_FERAGAT_KISA,
    hedef_engel_metni,
)
from src.profile_context import profile_fingerprint_map
from src.quality.metabolic import AKTIVITE_CARPANLARI, KaloriSinirlari, MetabolikHedef, hesapla_metabolik_hedef
from src.config import settings
from src.rules.registry import load_intolerance_options
from src.quality.food_constraints import resolve_food_constraints
from src.db.dietitians import danisan_rizalari

router = APIRouter()


def _kalori_sinirlari() -> KaloriSinirlari:
    return KaloriSinirlari(
        alt_sinir_kadin_kcal=settings.KALORI_ALT_SINIR_KADIN_KCAL,
        alt_sinir_erkek_kcal=settings.KALORI_ALT_SINIR_ERKEK_KCAL,
        haftalik_degisim_siniri_kg=settings.HAFTALIK_KILO_DEGISIM_SINIRI_KG,
        fazla_kcal={
            "kilo_al": {
                "hafif": settings.KILO_AL_FAZLASI_HAFIF_KCAL,
                "normal": settings.KILO_AL_FAZLASI_NORMAL_KCAL,
                "hizli": settings.KILO_AL_FAZLASI_HIZLI_KCAL,
            },
            "kas_kazan": {
                "hafif": settings.KAS_KAZAN_FAZLASI_HAFIF_KCAL,
                "normal": settings.KAS_KAZAN_FAZLASI_NORMAL_KCAL,
                "hizli": settings.KAS_KAZAN_FAZLASI_HIZLI_KCAL,
            },
        },
    )


def _diyetisyene_bagli(account_id: str, target_key: str, db: sqlite3.Connection) -> bool:
    """v1'de diyetisyen yalnız ana kullanıcıya (self) bağlanabilir."""
    if target_key not in ("self", "kendim"):
        return False
    simdi = datetime.now().isoformat()
    return any(
        r["riza_durumu"] == "granted"
        and r["riza_geri_alindi_at"] is None
        and (r["riza_bitis_at"] is None or r["riza_bitis_at"] > simdi)
        and r["target_key"] in ("self", "kendim")
        for r in danisan_rizalari(account_id, conn=db)
    )

# Formun yönetip yönetmediği belirsiz olabilen alanlar: istemci gönderirse yazılır,
# göndermezse kayıtlı değer korunur. Varsayılanları modelde None olduğu için
# "gönderilmedi" ile "şu değer yazıldı" birbirinden ayırt edilebiliyor.
_KORUNAN_BIYOMETRI_ALANLARI = (
    "boy", "kilo", "aktivite_duzeyi", "aktivite_surumu", "kalori_hedefi", "kalori_hizi",
    "takviyeler", "intoleranslar", "su_tuketimi", "ogun_duzeni", "yemek_hazirlama",
)
# Bu sürümden itibaren her form altı kademeli ölçeği gönderir; sürümü istemci değil
# sunucu damgalar, yoksa eski bir istemci "orta"yı yanlış çarpanla kaydettirirdi.
_GUNCEL_AKTIVITE_SURUMU = 2


def _biyometriyi_birlestir(hedef_veri: dict, istek, mevcut: AileUyesi | None) -> None:
    """'Gelirse kullan, gelmezse koru' kuralını biyometri alanlarına uygular.

    Değeri hiç bulunmayan alan sözlüğe **hiç konmaz**; böylece `AileUyesi` kendi
    varsayılanını uygular ve None bir alana zorla yazılmaya çalışılmaz.
    """
    for alan in _KORUNAN_BIYOMETRI_ALANLARI:
        gelen = getattr(istek, alan, None)
        if alan == "aktivite_surumu":
            gelen = _GUNCEL_AKTIVITE_SURUMU if getattr(istek, "aktivite_duzeyi", None) is not None else None
        if gelen is not None:
            hedef_veri[alan] = gelen
        elif mevcut is not None and getattr(mevcut, alan, None) is not None:
            hedef_veri[alan] = getattr(mevcut, alan)

@router.get("/api/profile/me", dependencies=[Depends(saglik_rizasi_sart)])
async def get_profile(telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Profil bilgisini JWT içindeki kullanıcıya göre getir."""
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    
    data = profil.model_dump()
    return {
        "success": True,
        "profil": data,
        "profile_fingerprints": profile_fingerprint_map(profil),
        # Görev 72 K3: profil ekranındaki kalıcı "ilaç tanınmadı" uyarısının verisi (kişi kimliği → ilaç kayıtları).
        "taninmayan_ilaclar": {u.id: _taninmayan_ilaclar(u) for u in profil.tum_uyeler() if _taninmayan_ilaclar(u)},
        # Görev 74 (T10): tanınmayan kayıt için RxNorm etken madde önerisi; kayıt yalnız kullanıcı teyidiyle değişir.
        "ilac_onerileri": {u.id: o for u in profil.tum_uyeler() if (o := _ilac_onerileri(u))},
    }


def _taninmayan_ilaclar(uye) -> list[str]:
    """Katalogda tanınmayan ilaç kayıtları — tek kaynak `resolve_food_constraints` (kayıt reddedilmez)."""
    return list(resolve_food_constraints({"ilaclar": list(uye.ilaclar or [])}).unresolved_medication_items)


def _ilac_onerileri(uye) -> dict[str, list[str]]:
    if not hibrit.acik():
        return {}
    from src.hibrit.kimlik import oneriler

    return {ad: o for ad in _taninmayan_ilaclar(uye) if (o := oneriler(ad))}


@router.post("/api/profile/ilac-teyit", dependencies=[Depends(saglik_rizasi_sart)])
async def ilac_teyit(req: IlacTeyitRequest, arka_plan: BackgroundTasks, telefon: str = Depends(get_current_user),
                     db: sqlite3.Connection = Depends(get_db)):
    """Görev 74 (T10, İlke 7): kullanıcı "evet" derse YALNIZ o üyenin kaydı önerilen etken maddeyle değişir. Teyitsiz ya da
    önerilmemiş eşleme kaydedilmez; global sözlük yok, başka hesabı etkilemez."""
    if not hibrit.acik():
        raise HTTPException(status_code=409, detail=ILAC_TEYIT_KAPALI)
    profil = profil_getir_db(telefon, conn=db)
    uye = next((u for u in profil.tum_uyeler() if u.id == req.uye_id), None) if profil else None
    if uye is None:
        raise HTTPException(status_code=404, detail=AILE_UYESI_BULUNAMADI)
    if req.etken_madde not in _ilac_onerileri(uye).get(req.girilen_ad, []):
        raise HTTPException(status_code=422, detail=ILAC_TEYIT_GECERSIZ)
    uye.ilaclar = [req.etken_madde if ad == req.girilen_ad else ad for ad in uye.ilaclar]
    profil_kaydet_db(telefon, "", profil, conn=db)
    # Görev 74 A1 madde 2: kuralsız ilacın taslak besin listesi teyit anında arka planda üretilir (modele yalnız etken madde adı).
    arka_plan.add_task(_ilac_besin_uret, req.etken_madde, telefon)
    return {"success": True, "taninmayan_ilaclar": _taninmayan_ilaclar(uye)}


def _ilac_besin_uret(etken: str, kimlik: str) -> None:
    """Arka plan: rıza bağlamı AÇIKÇA kurulur (ContextVar'a güvenilmez). Hesap çözülemezse ya da rıza yoksa model çağrılmaz
    (`llm_izni_kontrol` RizaGerekli → `uret_ve_yaz` yutar, önbellek boş kalır, istek yolu Dikkat verir)."""
    from src.db.profiles import account_id_cozumle
    from src.hibrit.ilac_besin import uret_ve_yaz
    from src.hibrit.kimlik import kimligi_belli
    from src.privacy.consent import llm_hesabini_ayarla

    hesap = account_id_cozumle(kimlik)
    if not hesap or not kimligi_belli(etken):  # kurallı ilaç ya da tanınmayan: taslak üretilmez
        return
    llm_hesabini_ayarla(hesap)
    try:
        uret_ve_yaz(etken)
    finally:
        llm_hesabini_ayarla(None)  # bağlam sızmaz (aynı iş parçacığındaki sonraki çağrı başka hesabın rızasıyla koşmasın)


@router.get("/api/profile/intolerance-options")
async def get_intolerance_options(_: str = Depends(get_current_user)):
    """İntolerans seçim listesi (tek kaynak: src/rules/intolerance_options.json)."""
    return {"success": True, "secenekler": [
        {"id": o["id"], "etiket": o["etiket"], "aciklama": o["aciklama"]}
        for o in load_intolerance_options().values()
    ]}


@router.post("/api/profile/save", dependencies=[Depends(saglik_rizasi_sart)])
async def save_profile(req: ProfilKaydetRequest, telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Ana kullanıcı profilini kaydet."""
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        profil = KullaniciProfili()
    
    main_profile_data = dict(
        ad=req.ad,
        yas=req.yas,
        cinsiyet=req.cinsiyet,
        hastaliklar=req.hastaliklar,
        alerjiler=req.alerjiler,
        tibbi_gecmis=req.tibbi_gecmis,
        ilaclar=req.ilaclar,
        hedef=req.hedef,
        notlar=req.notlar,
    )
    existing_main = profil.ana_kullanici
    if existing_main is not None:
        main_profile_data["id"] = existing_main.id
        # Profil güncelleme formu bu alanları yönetmiyor; kayıtlı değerleri
        # koru ki güncelleme sırasında sessizce sıfırlanmasınlar.
        main_profile_data["tibbi_gecmis"] = existing_main.tibbi_gecmis
    _biyometriyi_birlestir(main_profile_data, req, existing_main)
    ana_kullanici = AileUyesi(**main_profile_data)
    profil.ana_kullanici = ana_kullanici
    profil_kaydet_db(telefon, req.kullanici_adi, profil, conn=db)
    
    return {"success": True, "message": "Profil kaydedildi", "taninmayan_ilaclar": _taninmayan_ilaclar(ana_kullanici)}

def _hedef_ozeti(uye: AileUyesi) -> tuple[dict, MetabolikHedef]:
    """Bir üyenin metabolik hedefini hesaplar ve istemciye dönecek sözlüğü üretir.

    Klinik sözleşme: `hesaplanabilir` False ise **hiçbir sayı alanı doldurulmaz**.
    İstemci "hesaplanamadı" ile "sıfır kalori" arasında karar vermek zorunda kalmaz;
    yerine `src/messages.py` üzerinden üretilmiş Türkçe yönlendirme metnini görür.
    """
    # `mode="json"`: Enum alanları (`cinsiyet`, `aktivite_duzeyi`) motora düz string
    # olarak gitmeli. Enum nesnesi geçseydi `str(Enum)` "AktiviteDuzeyi.ORTA" üretir
    # ve çarpan tablosunda eşleşmeyip her profil sessizce "onaylanmadı" olurdu.
    hedef = hesapla_metabolik_hedef(uye.model_dump(mode="json"), _kalori_sinirlari())
    ozet = HedefOzeti(
        hesaplanabilir=hedef.hesaplanabilir,
        engel_nedenleri=list(hedef.engel_nedenleri),
        formul_versiyonu=hedef.formul_versiyonu,
    )
    if hedef.hesaplanabilir:
        ozet.bmr_kcal = hedef.bmr_kcal
        ozet.tdee_kcal = hedef.tdee_kcal
        ozet.hedef_kcal = hedef.hedef_kcal
        ozet.protein_g = hedef.protein_g
        ozet.karbonhidrat_g = hedef.karbonhidrat_g
        ozet.yag_g = hedef.yag_g
        ozet.aktivite_duzeyi = hedef.aktivite_duzeyi
        ozet.hedef_kodu = hedef.hedef_kodu
        ozet.makro_profili = hedef.makro_profili
        ozet.hiz_kodu = hedef.hiz_kodu
        ozet.hedef_farki_kcal = hedef.hedef_farki_kcal
        ozet.alt_sinir_uygulandi = hedef.alt_sinir_uygulandi
        ozet.hiz_siniri_uygulandi = hedef.hiz_siniri_uygulandi
        ozet.aktivite_kontrol_notu = hedef.aktivite_kontrol_notu
        ozet.hesap_zinciri = [
            {"adim": "bazal_enerji", "kcal": hedef.bmr_kcal},
            {"adim": "hareket", "carpan": AKTIVITE_CARPANLARI[hedef.aktivite_duzeyi], "kcal": hedef.tdee_kcal},
            {"adim": "hedef_farki", "kcal": hedef.hedef_farki_kcal},
            {"adim": "gunluk_hedef", "kcal": hedef.hedef_kcal},
        ]

    veri = ozet.model_dump()
    veri["ad"] = uye.ad
    # Engel varsa kullanıcı bir sayı değil, bir yönlendirme görür.
    veri["mesaj"] = None if hedef.hesaplanabilir else hedef_engel_metni(hedef.engel_nedenleri)
    return veri, hedef


@router.get("/api/profile/goals", dependencies=[Depends(saglik_rizasi_sart)])
async def get_goals(
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Hesaptaki her profil için determinist metabolik hedefi döner.

    Hedef **okumada** hesaplanır (LLM yok, mikro-saniyelik determinist iş) ve sonuç
    `user_goals`'a yazılır. Bu sıralamanın nedeni "bayat hedef" sınıfını tamamen yok
    etmek: ekranda görülen sayı her zaman o anki biyometriden türetilmiştir, saklanan
    satır ise hangi sayıyı ne zaman ve hangi formül sürümüyle gösterdiğimizin
    denetim izidir.

    Yalnızca hesabın kendi sahibine döner ve ücretli tier bu kapıyı gevşetemez:
    engel klinik bir karardır, ticari bir sınır değil.
    """
    profil = profil_getir_by_account_db(account_id, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)

    hedefler = []
    for sira, uye in enumerate(profil.tum_uyeler()):
        # `src/db/profiles.py:_biyometri_parmak_izleri` ile aynı anahtarlama:
        # ana kullanıcı "self", diğerleri kendi id'si. İkisi ayrışırsa
        # geçersizleştirme yanlış satırı hedefler.
        target_key = "self" if sira == 0 and profil.ana_kullanici else uye.id
        veri, hedef = _hedef_ozeti(uye)
        veri["target_key"] = target_key
        veri["onay_durumu"] = hedef_kaydet_db(
            account_id, target_key, hedef, conn=db,
            diyetisyene_bagli=_diyetisyene_bagli(account_id, target_key, db),
        )
        # Daha önce onaylanmış bir sayı vardı ama hedef değişti: onay kendiliğinden düşmüştür.
        kayit = hedef_getir_db(account_id, target_key, conn=db) if veri["onay_durumu"] == "oneri" else None
        veri["onay_dustu"] = bool(kayit and kayit["onaylanan_hedef_kcal"] is not None)
        hedefler.append(veri)

    return {
        "success": True,
        "hedefler": hedefler,
        "tibbi_feragat": TIBBI_FERAGAT_KISA,
    }


@router.post("/api/family/add", dependencies=[Depends(saglik_rizasi_sart)])
async def add_family_member(req: AileUyesiEkleRequest, telefon: str = Depends(get_current_user), account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    """Aile üyesi ekle. Güncel aile beyanı (aile-beyan-vN) zorunlu; her üye için ayrı rıza satırı yazılır."""
    if not req.aile_beyan_surumu:
        raise HTTPException(status_code=422, detail=AILE_BEYANI_GEREKLI)
    if not surum_gecerli_mi("aile_beyan", req.aile_beyan_surumu):
        return JSONResponse(status_code=409, content={"code": "consent_version_mismatch", "detail": RIZA_SURUMU_ESKI,
                                                      "guncel_surum": guncel_surum("aile-beyan")})
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=ONCE_PROFIL_OLUSTUR)

    uye_verisi = dict(
        ad=req.ad,
        yas=req.yas,
        cinsiyet=req.cinsiyet,
        yakinlik=req.yakinlik,
        hastaliklar=req.hastaliklar,
        alerjiler=req.alerjiler,
        tibbi_gecmis=req.tibbi_gecmis,
        ilaclar=req.ilaclar,
        hedef=req.hedef,
        notlar=req.notlar,
    )
    # Yeni üyede korunacak kayıtlı değer yok; gelmeyen alan modelin varsayılanına düşer.
    _biyometriyi_birlestir(uye_verisi, req, None)
    uye = AileUyesi(**uye_verisi)
    profil.aile_uyeleri.append(uye)
    profil_kaydet_db(telefon, "", profil, conn=db)
    riza_ekle_db(account_id, "aile_beyan", req.aile_beyan_surumu, True, "profil", uye.id, conn=db)

    return {"success": True, "message": f"{req.ad} aileye eklendi", "uye_id": uye.id,
            "taninmayan_ilaclar": _taninmayan_ilaclar(uye)}

@router.put("/api/family/{uye_id}", dependencies=[Depends(saglik_rizasi_sart)])
async def update_family_member(uye_id: str, req: AileUyesiEkleRequest, telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Mevcut aile üyesinin düzenlenebilir alanlarını (yakinlik dahil) güncelle.

    Üyenin kimliği (id) korunur; diğer üyeler ve ana profil değişmez.
    """
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    mevcut = _sahip_olunan_uye(profil, uye_id)

    guncel_veri = dict(
        id=mevcut.id,
        ad=req.ad,
        yas=req.yas,
        cinsiyet=req.cinsiyet,
        yakinlik=req.yakinlik,
        hastaliklar=req.hastaliklar,
        alerjiler=req.alerjiler,
        tibbi_gecmis=req.tibbi_gecmis,
        ilaclar=req.ilaclar,
        hedef=req.hedef,
        notlar=req.notlar,
    )
    _biyometriyi_birlestir(guncel_veri, req, mevcut)
    guncel = AileUyesi(**guncel_veri)
    profil.aile_uyeleri = [guncel if u.id == uye_id else u for u in profil.aile_uyeleri]
    profil_kaydet_db(telefon, "", profil, conn=db)

    return {"success": True, "message": f"{req.ad} güncellendi", "uye_id": mevcut.id,
            "taninmayan_ilaclar": _taninmayan_ilaclar(guncel)}


@router.delete("/api/family/{uye_id}", dependencies=[Depends(saglik_rizasi_sart)])
async def delete_family_member(uye_id: str, telefon: str = Depends(get_current_user), account_id: str = Depends(get_current_account_id), db: sqlite3.Connection = Depends(get_db)):
    """Aile üyesini sil; üyenin aile beyanı geri alınmış (granted=0) olarak kaydedilir.

    Bu profilde olmayan üye (başkasının ya da hiç olmayan) 404 alır ve profil yazılmaz.
    """
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    uye = _sahip_olunan_uye(profil, uye_id)

    profil.aile_uyeleri = [u for u in profil.aile_uyeleri if u is not uye]
    profil_kaydet_db(telefon, "", profil, conn=db)
    butce_uye_verisini_sil_db(account_id, uye_id, conn=db)
    riza_ekle_db(account_id, "aile_beyan", guncel_surum("aile-beyan"), False, "profil", uye_id, conn=db)

    return {"success": True, "message": "Üye silindi"}


def _sahip_olunan_uye(profil, uye_id: str):
    """Üye bu profile ait değilse 404 (PUT ve DELETE aynı kontrolü kullanır)."""
    uye = profil.aile_uyesi(uye_id)
    if uye is None:
        raise HTTPException(status_code=404, detail=AILE_UYESI_BULUNAMADI)
    return uye


def _hedef_anahtari_dogrula(profil, target_key: str) -> None:
    """`target_key` çağıranın kendi profilinden gelmeli.

    Günlük makro satırı `telefon + target_key` ile anahtarlanır. Anahtar
    doğrulanmazsa istemci uydurduğu bir dizgeyle kendi hesabı altında sahipsiz bir
    günlük açar ve ekrandaki toplamlar hiçbir profile ait olmayan satırlarla karışır.
    """
    gecerli = {"self"} | {uye.id for uye in profil.aile_uyeleri}
    if target_key not in gecerli:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)


@router.get("/api/macros/summary", dependencies=[Depends(saglik_rizasi_sart)])
async def get_macro_summary():
    """Kaldırıldı (Görev 29): arayüz bu uçu kullanmıyordu; bütçe kartı `makro_ozeti_db`'yi doğrudan okur."""
    raise HTTPException(status_code=410, detail=ELLE_GIRIS_KALDIRILDI)


@router.delete("/api/macros/entry/{kayit_id}", dependencies=[Depends(saglik_rizasi_sart)])
async def delete_macro_entry(
    kayit_id: int,
    target_key: str = "self",
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    """Yalnız çağıranın kendi takip kaydını siler (başkasınınki 404); silinen kayıt bütçeden de düşer."""
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    _hedef_anahtari_dogrula(profil, target_key)
    if not makro_sil_db(telefon, target_key, kayit_id, conn=db):
        raise HTTPException(status_code=404, detail=OGUN_KAYDI_BULUNAMADI)
    return {"success": True}


@router.post("/api/macros/entry", dependencies=[Depends(saglik_rizasi_sart)])
async def add_macro_entry():
    """Ürün değişmezi (Görev 29): kullanıcı besin değeri girmez; uç kaldırıldı."""
    raise HTTPException(status_code=410, detail=ELLE_GIRIS_KALDIRILDI)


# ── Haftalık plan öğün durumu ve tarif detayı ──
# Öğün yuvaları sunucuda kayıtlı plandan okunur; istemcinin gönderdiği plan metnine
# güvenilmez. Kalori/porsiyon yalnız doğrulanmış tariften gelir, plandan asla.


# Plan malzemesi LLM metnidir; içindeki miktar ("150 g", "1 su bardağı") bir porsiyon
# sayısıdır ve gösterilmez. Sayı çıkarılmaz, yalnızca silinir.
_MIKTAR_DESENI = re.compile(
    r"[\d½¼¾]+(?:[.,/]\d+)?\s*(?:-\s*[\d]+\s*)?"
    r"(?:gr|gram|g|kg|ml|lt|l|adet|dilim|kase|porsiyon|avuç|tutam|"
    r"su bardağı|çay bardağı|yemek kaşığı|tatlı kaşığı|çay kaşığı|kaşık|bardak)?\.?(?=\s|$|,|\))",
    re.IGNORECASE,
)


def _miktarsiz(malzeme: str) -> str:
    temiz = re.sub(r"\(\s*\)", "", re.sub(r"\d", "", _MIKTAR_DESENI.sub("", malzeme)))
    return " ".join(temiz.split())


def _kayitli_plan(telefon: str, kimin_icin: str, db: sqlite3.Connection):
    try:
        snapshot = resolve_profile_snapshot(telefon, kimin_icin, db=db)
    except HedefBulunamadi:
        raise
    except HTTPException:
        raise HTTPException(status_code=404, detail=ONCE_PROFIL_OLUSTUR)
    kayit = artifact_getir(telefon, snapshot.target_key, "weekly_plan", conn=db)
    try:
        plan = json.loads(kayit["data_json"])["plan"] if kayit else None
    except (TypeError, ValueError, KeyError):
        plan = None
    if not isinstance(plan, dict):
        raise HTTPException(status_code=404, detail=KAYITLI_PLAN_YOK)
    return snapshot, plan


def _plan_durum_ozeti(account_id: str, target_key: str, plan: dict, db) -> dict:
    ref = plan_ref(plan)
    yuvalar = plan_ogun_yuvalari(plan)
    # Plan ekranı AKTİF DÖNGÜYÜ gösterir: her gün için son 7 gündeki tarihinin işareti (geçmiş haftalar satırda kalır).
    durumlar = dongu_durumlari(plan, ogun_durumlari_getir_db(account_id, target_key, ref, conn=db), saat_bugun())
    durum_haritasi = {(d["gun"], d["ogun"]): d["durum"] for d in durumlar}
    return {
        "plan_ref": ref,
        "ogunler": [
            {"gun": y["gun"], "ogun": y["ogun"], "ad": y["ad"], "durum": durum_haritasi.get((y["gun"], y["ogun"]))}
            for y in yuvalar
        ],
        "ozet": uyum_ozeti(durumlar, len(yuvalar)),
    }


def _makro_anahtari(snapshot) -> str:
    """Takip kartı kendi profilini "self" anahtarıyla saklar; plan ise ana kullanıcının kimliğiyle."""
    return "self" if snapshot.target_scope == "self" else snapshot.target_key


def _besin_kopyasi(account_id: str, snapshot, plan: dict, gun: int, ogun: str, tarih: str, db: sqlite3.Connection) -> dict:
    """"Yedim" anındaki besin değerleri: bütçe ekranıyla AYNI çözücü + porsiyon. Tarif yoksa değerler bilinmiyor (0 değil)."""
    porsiyonlar = porsiyonlar_getir_db(account_id, snapshot.target_key, plan_ref(plan), tarih, conn=db)
    degerler = ogun_degerleri(plan_ogun_yuvalari(plan), gun, {}, porsiyonlar, guvenli_tarif_cozucu(snapshot, conn=db))
    return besin_kopyasi(next(o for o in degerler if o["ogun"] == ogun))


def _makro_kaydi_cakismasi_engelle(telefon: str, snapshot, tarih: str, ogun: str, ek: bool,
                                   db: sqlite3.Connection) -> tuple[str, list[int]] | None:
    """Plana "yedim" yazılırken aynı kişi + öğün + işaretin TARİHİ için EK olmayan takip kartı kaydı varsa 409.
    `ek=True` ise o kayıtlar EK olarak işaretlenir (ikisi de sayılır) ve yazma devam eder."""
    anahtar = _makro_anahtari(snapshot)
    kayitlar = [k for k in makro_ogun_kayitlari_db(telefon, anahtar, [tarih], conn=db)
                if not k["ek"] and makro_plan_ogunu_mu(k["ogun"], ogun)]
    if not kayitlar:
        return None
    if ek:
        return anahtar, [k["id"] for k in kayitlar]
    raise HTTPException(status_code=409, detail={"code": "ogun_zaten_kayitli", "message": OGUN_ZATEN_KAYITLI,
                                                  "kayit_idleri": [k["id"] for k in kayitlar]})


@router.get("/api/weekly-plan/meal-status", dependencies=[Depends(saglik_rizasi_sart)])
async def plan_ogun_durumlari(
    kimin_icin: str = "kendim",
    telefon: str = Depends(get_current_user),
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    snapshot, plan = _kayitli_plan(telefon, kimin_icin, db)
    return {"success": True, **_plan_durum_ozeti(account_id, snapshot.target_key, plan, db)}


@router.put("/api/weekly-plan/meal-status", dependencies=[Depends(saglik_rizasi_sart)])
async def plan_ogun_durumu_kaydet(
    req: OgunDurumuRequest,
    telefon: str = Depends(get_current_user),
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    snapshot, plan = _kayitli_plan(telefon, req.kimin_icin, db)
    tarih = dongu_tarihi(plan, req.gun, saat_bugun())
    if tarih is None or not any(y["gun"] == req.gun and y["ogun"] == req.ogun for y in plan_ogun_yuvalari(plan)):
        raise HTTPException(status_code=422, detail=OGUN_BULUNAMADI)
    kopya = None
    if req.durum == "yedim":
        ek_isaret = _makro_kaydi_cakismasi_engelle(telefon, snapshot, tarih.isoformat(), req.ogun, req.ek, db)
        kopya = _besin_kopyasi(account_id, snapshot, plan, req.gun, req.ogun, tarih.isoformat(), db)
    else:
        ek_isaret = None
    ogun_durumu_kaydet_db(account_id, snapshot.target_key, plan_ref(plan), req.gun, req.ogun, req.durum,
                          tarih.isoformat(), kopya, conn=db)
    if ek_isaret:  # "yedim" yazıldıktan SONRA: yazım başarısızsa kayıtlar ek=1 olarak yarım kalmaz
        makro_ek_yap_db(telefon, ek_isaret[0], ek_isaret[1], conn=db)
    return {"success": True, **_plan_durum_ozeti(account_id, snapshot.target_key, plan, db)}


def plan_ogun_degisimini_uygula(
    telefon: str,
    account_id: str,
    kimin_icin: str,
    gun: int,
    ogun: str,
    degisimler: list[dict],
    db: sqlite3.Connection,
) -> dict:
    """Kayıtlı plana öğün değişimi yazan TEK yol (HTTP ve CureBot aynı fonksiyondan geçer).

    Sıra: güncel profille güvenlik denetimi (geçmezse 422, plan değişmez) -> plana yazma ->
    işaret taşıma (değişen slot "girilmedi" olur, diğerleri yeni parmak izine taşınır).
    `degisimler` içeriği LLM'den ya da sunucunun sakladığı alternatiften gelir, tarayıcıdan değil."""
    snapshot, plan = _kayitli_plan(telefon, kimin_icin, db)
    yuva = next((y for y in plan_ogun_yuvalari(plan) if y["gun"] == gun and y["ogun"] == ogun), None)
    if yuva is None:
        raise HTTPException(status_code=422, detail=OGUN_BULUNAMADI)
    if not any(d["eski"] == yuva["ad"] for d in degisimler):
        raise HTTPException(status_code=422, detail=ALTERNATIF_PLANA_UYMUYOR)

    safety = _check_tool_output_safety(snapshot, AlternativeMealsPayload.model_validate({"degisen_ogunler": degisimler}))
    if safety["blocked"]:
        raise HTTPException(status_code=422, detail=_safety_block_detail(safety["reasons"], safety.get("evidence_findings")))

    eski_ref = plan_ref(plan)
    # Değişim yalnız AKTİF DÖNGÜNÜN o tarihini etkiler; geçmiş tarihli işaretler kopyalarıyla kalır.
    aktif = (dongu_tarihi(plan, gun, saat_bugun()) or date.min).isoformat()
    degisen = plan_ogun_degistir(plan, gun, degisimler)
    kayit = artifact_getir(telefon, snapshot.target_key, "weekly_plan", conn=db)
    veri = json.loads(kayit["data_json"])
    veri["plan"] = plan
    artifact_kaydet(telefon, snapshot.target_key, "weekly_plan", json.dumps(veri, ensure_ascii=False),
                    ref_id=kayit["ref_id"], conn=db)
    ogun_durumlarini_tasi_db(account_id, snapshot.target_key, eski_ref, plan_ref(plan),
                             [(gun, o, aktif) for o in degisen], conn=db)
    return {
        "plan": plan,
        "degisen": [{"gun": gun, "ogun": o} for o in degisen],
        "uyari": safety["warning"] or None,
    }


@router.post("/api/weekly-plan/meal-swap", dependencies=[Depends(saglik_rizasi_sart)])
def plan_ogun_degistir_uc(
    req: OgunDegistirRequest,
    telefon: str = Depends(get_current_user),
    account_id: str = Depends(get_current_account_id),
    db: sqlite3.Connection = Depends(get_db),
):
    """Sunucunun daha önce üretip denetlediği alternatifi kayıtlı plana yazar.

    İstemci yalnız `alternatif_id` gönderir. Alternatif yine de güncel profille yeniden
    denetlenir (süre içinde profil değişmiş olabilir); geçmezse 422 ve plan değişmez."""
    snapshot, _plan = _kayitli_plan(telefon, req.kimin_icin, db)
    degisimler = alternatif_getir(telefon, snapshot.target_key, req.alternatif_id, conn=db)
    if degisimler is None:
        raise HTTPException(status_code=410, detail=ALTERNATIF_GECERSIZ)
    sonuc = plan_ogun_degisimini_uygula(telefon, account_id, req.kimin_icin, req.gun, req.ogun, degisimler, db)
    alternatif_sil(telefon, snapshot.target_key, conn=db)
    return {"success": True, **sonuc, **_plan_durum_ozeti(account_id, snapshot.target_key, sonuc["plan"], db)}


@router.get("/api/weekly-plan/meal-detail", dependencies=[Depends(saglik_rizasi_sart)])
async def plan_ogun_detayi(
    gun: int,
    ogun: str,
    kimin_icin: str = "kendim",
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    """Plandaki öğünün detayı. Doğrulanmış tarif, yalnız bu profilin kısıtlarından
    geçen tarifler arasında tam ad eşleşmesiyle aranır; yoksa hiçbir sayı dönmez."""
    snapshot, plan = _kayitli_plan(telefon, kimin_icin, db)
    yuva = next((y for y in plan_ogun_yuvalari(plan) if y["gun"] == gun and y["ogun"] == ogun), None)
    if yuva is None:
        raise HTTPException(status_code=404, detail=OGUN_BULUNAMADI)
    tarif, safety = guvenli_dogrulanmis_tarif(snapshot, yuva["ad"], conn=db)
    mesaj = None if tarif else DOGRULANMIS_TARIF_YOK
    uyari = None
    if safety is not None and safety["blocked"]:
        # İlaç-besin/kısıt engeli: doğrulanmış tarif gösterilmez, nedeni mesaja eklenir.
        tarif = None
        mesaj = f"{DOGRULANMIS_TARIF_YOK} {_safety_block_detail(safety['reasons'], safety.get('evidence_findings'))}"
    elif safety is not None and safety["warning"]:
        uyari = safety["warning"]
    return {
        "success": True,
        "gun": gun,
        "ogun": ogun,
        "ad": yuva["ad"],
        "plan_malzemeleri": [m for m in (_miktarsiz(x) for x in yuva["malzemeler"]) if m],
        "dogrulanmis_tarif": None if tarif is None else {
            "recipe_id": tarif["recipe_id"],
            "ad": tarif["ad"],
            "malzemeler": tarif["malzemeler"],
            "porsiyon": tarif["porsiyon"],
            "hazirlanis": tarif["hazirlanis"],
            "kalori": tarif["kalori"],
            "protein_g": tarif["protein_g"],
            "karbonhidrat_g": tarif["karbonhidrat_g"],
            "yag_g": tarif["yag_g"],
            "yaklasik": bool(tarif.get("yaklasik")),
            "uyarilar": tarif["uyarilar"],
        },
        "mesaj": mesaj,
        "uyari": uyari,
    }
