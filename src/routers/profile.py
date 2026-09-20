from datetime import date

from fastapi import APIRouter, Depends, HTTPException
import sqlite3

from src.models import KullaniciProfili, ProfilKaydetRequest, AileUyesiEkleRequest, AileUyesi, HedefOzeti, MakroKayitRequest
from src.database import get_db, profil_getir_db, profil_kaydet_db
from src.db.goals import hedef_kaydet_db
from src.db.macros import makro_ekle_db, makro_ozeti_db
from src.db.profiles import profil_getir_by_account_db
from src.auth import get_current_account_id, get_current_user
from src.messages import (
    GECERSIZ_TARIH,
    OGUN_KAYDEDILDI,
    ONCE_PROFIL_OLUSTUR,
    PROFIL_BULUNAMADI,
    TIBBI_FERAGAT_KISA,
    hedef_engel_metni,
)
from src.profile_context import profile_fingerprint_map
from src.quality.metabolic import MetabolikHedef, hesapla_metabolik_hedef

router = APIRouter()

# Formun yönetip yönetmediği belirsiz olabilen alanlar: istemci gönderirse yazılır,
# göndermezse kayıtlı değer korunur. Varsayılanları modelde None olduğu için
# "gönderilmedi" ile "şu değer yazıldı" birbirinden ayırt edilebiliyor.
_KORUNAN_BIYOMETRI_ALANLARI = ("boy", "kilo", "aktivite_duzeyi")


def _biyometriyi_birlestir(hedef_veri: dict, istek, mevcut: AileUyesi | None) -> None:
    """'Gelirse kullan, gelmezse koru' kuralını biyometri alanlarına uygular.

    Değeri hiç bulunmayan alan sözlüğe **hiç konmaz**; böylece `AileUyesi` kendi
    varsayılanını uygular ve None bir alana zorla yazılmaya çalışılmaz.
    """
    for alan in _KORUNAN_BIYOMETRI_ALANLARI:
        gelen = getattr(istek, alan, None)
        if gelen is not None:
            hedef_veri[alan] = gelen
        elif mevcut is not None and getattr(mevcut, alan, None) is not None:
            hedef_veri[alan] = getattr(mevcut, alan)

@router.get("/api/profile/me")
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
    }

@router.post("/api/profile/save")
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
        genetik_hastaliklar=req.genetik_hastaliklar,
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
        main_profile_data["genetik_hastaliklar"] = existing_main.genetik_hastaliklar
        main_profile_data["tibbi_gecmis"] = existing_main.tibbi_gecmis
    _biyometriyi_birlestir(main_profile_data, req, existing_main)
    ana_kullanici = AileUyesi(**main_profile_data)
    profil.ana_kullanici = ana_kullanici
    profil_kaydet_db(telefon, req.kullanici_adi, profil, conn=db)
    
    return {"success": True, "message": "Profil kaydedildi"}

def _hedef_ozeti(uye: AileUyesi) -> tuple[dict, MetabolikHedef]:
    """Bir üyenin metabolik hedefini hesaplar ve istemciye dönecek sözlüğü üretir.

    Klinik sözleşme: `hesaplanabilir` False ise **hiçbir sayı alanı doldurulmaz**.
    İstemci "hesaplanamadı" ile "sıfır kalori" arasında karar vermek zorunda kalmaz;
    yerine `src/messages.py` üzerinden üretilmiş Türkçe yönlendirme metnini görür.
    """
    # `mode="json"`: Enum alanları (`cinsiyet`, `aktivite_duzeyi`) motora düz string
    # olarak gitmeli. Enum nesnesi geçseydi `str(Enum)` "AktiviteDuzeyi.ORTA" üretir
    # ve çarpan tablosunda eşleşmeyip her profil sessizce "onaylanmadı" olurdu.
    hedef = hesapla_metabolik_hedef(uye.model_dump(mode="json"))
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

    veri = ozet.model_dump()
    veri["ad"] = uye.ad
    # Engel varsa kullanıcı bir sayı değil, bir yönlendirme görür.
    veri["mesaj"] = None if hedef.hesaplanabilir else hedef_engel_metni(hedef.engel_nedenleri)
    return veri, hedef


@router.get("/api/profile/goals")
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
        hedef_kaydet_db(account_id, target_key, hedef, conn=db)
        hedefler.append(veri)

    return {
        "success": True,
        "hedefler": hedefler,
        "tibbi_feragat": TIBBI_FERAGAT_KISA,
    }


@router.post("/api/family/add")
async def add_family_member(req: AileUyesiEkleRequest, telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Aile üyesi ekle."""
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
        genetik_hastaliklar=req.genetik_hastaliklar,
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
    
    return {"success": True, "message": f"{req.ad} aileye eklendi", "uye_id": uye.id}

@router.put("/api/family/{uye_id}")
async def update_family_member(uye_id: str, req: AileUyesiEkleRequest, telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Mevcut aile üyesinin düzenlenebilir alanlarını (yakinlik dahil) güncelle.

    Üyenin kimliği (id) korunur; diğer üyeler ve ana profil değişmez.
    """
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    mevcut = next((u for u in profil.aile_uyeleri if u.id == uye_id), None)
    if mevcut is None:
        raise HTTPException(status_code=404, detail="Aile üyesi bulunamadı.")

    guncel_veri = dict(
        id=mevcut.id,
        ad=req.ad,
        yas=req.yas,
        cinsiyet=req.cinsiyet,
        yakinlik=req.yakinlik,
        hastaliklar=req.hastaliklar,
        alerjiler=req.alerjiler,
        genetik_hastaliklar=req.genetik_hastaliklar,
        tibbi_gecmis=req.tibbi_gecmis,
        ilaclar=req.ilaclar,
        hedef=req.hedef,
        notlar=req.notlar,
    )
    _biyometriyi_birlestir(guncel_veri, req, mevcut)
    guncel = AileUyesi(**guncel_veri)
    profil.aile_uyeleri = [guncel if u.id == uye_id else u for u in profil.aile_uyeleri]
    profil_kaydet_db(telefon, "", profil, conn=db)

    return {"success": True, "message": f"{req.ad} güncellendi", "uye_id": mevcut.id}


@router.delete("/api/family/{uye_id}")
async def delete_family_member(uye_id: str, telefon: str = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Aile üyesini sil."""
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    
    profil.aile_uyeleri = [u for u in profil.aile_uyeleri if u.id != uye_id]
    profil_kaydet_db(telefon, "", profil, conn=db)
    
    return {"success": True, "message": "Üye silindi"}


def _hedef_anahtari_dogrula(profil, target_key: str) -> None:
    """`target_key` çağıranın kendi profilinden gelmeli.

    Günlük makro satırı `telefon + target_key` ile anahtarlanır. Anahtar
    doğrulanmazsa istemci uydurduğu bir dizgeyle kendi hesabı altında sahipsiz bir
    günlük açar ve ekrandaki toplamlar hiçbir profile ait olmayan satırlarla karışır.
    """
    gecerli = {"self"} | {uye.id for uye in profil.aile_uyeleri}
    if target_key not in gecerli:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)


def _tarihi_coz(tarih: str | None) -> str:
    """Boşsa bugün; doluysa ISO tarih olmalı."""
    if not tarih:
        return date.today().isoformat()
    try:
        return date.fromisoformat(tarih).isoformat()
    except ValueError:
        raise HTTPException(status_code=422, detail=GECERSIZ_TARIH)


@router.get("/api/macros/summary")
async def get_macro_summary(
    target_key: str = "self",
    tarih: str | None = None,
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    """Bir günün öğün kayıtlarını ve toplamlarını döner.

    Hedefler `/api/profile/goals` içinde kalır: bu uçnokta ne yendiğini söyler,
    ne yenmesi gerektiğini değil. Metabolik motoru burada ikinci kez çağırmak iki
    ayrı doğruluk kaynağı yaratırdı.
    """
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    _hedef_anahtari_dogrula(profil, target_key)

    return {
        "success": True,
        "target_key": target_key,
        "ozet": makro_ozeti_db(telefon, target_key, _tarihi_coz(tarih), conn=db),
    }


@router.post("/api/macros/entry")
async def add_macro_entry(
    req: MakroKayitRequest,
    tarih: str | None = None,
    telefon: str = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    """Tek bir öğünü günlük kayda ekler.

    Kota tüketmez: burada LLM yok, sağlayıcıya giden bir maliyet yok. Kullanıcıyı
    kendi verisini girdiği için metrelemek, takip kartını kullandıkça sohbet hakkı
    eriyen bir ürün üretirdi.
    """
    profil = profil_getir_db(telefon, conn=db)
    if profil is None:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    _hedef_anahtari_dogrula(profil, req.target_key)

    gun = _tarihi_coz(tarih)
    # `aciklama` serbest metindir; maskeleme `makro_ekle_db` içinde yapılır.
    makro_ekle_db(
        telefon,
        req.target_key,
        gun,
        req.ogun,
        req.aciklama,
        req.kalori,
        req.protein_g,
        req.karbonhidrat_g,
        req.yag_g,
        kaynak="takip_karti",
        conn=db,
    )

    return {
        "success": True,
        "message": OGUN_KAYDEDILDI,
        "ozet": makro_ozeti_db(telefon, req.target_key, gun, conn=db),
    }
