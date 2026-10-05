"""LLM bağlam oluşturucu: Gemini'ye giden profil bağlamı ve serbest metin TEK yerden geçer (KVKK, Görev 21b).

İki katman, ikisi de burada:
1. Yapı: profil özeti kimlik taşımaz. Ad yerine rol ("kullanıcı", "anne", "üye 2"), yaş yerine aralık,
   boy/kilo yok (kalori ve makro deterministik motorda hesaplanır, LLM'e girdi değildir).
2. Metin: sohbet mesajı, geçmiş ve tahlil metni gönderilmeden önce `llm_icin_maskele` ile maskelenir.
   `invoke_with_model_fallback` her payload'u `llm_payload_maskele` ile geçirir; bu yüzden yeni bir
   çağrı yolu eklense de maskeleme atlanamaz.

Maskeleme yalnızca LLM'e giden kopyaya uygulanır; klinik karar (kısıtlar, kurallar) maskelenmemiş
veri üzerinde deterministik motorda verilir ve bu modülden etkilenmez.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from src.privacy.redaction import redact_text

# LLM'e ASLA gitmeyecek profil/hesap alanları. Test (tests/test_llm_context_privacy.py) bu listeyi
# sentinel değerlerle sınar; `AileUyesi`ye yeni alan eklenirse `LLM_ALAN_SINIFI`'nda bilinçli karar ister.
LLM_YASAKLI_ALANLAR = frozenset({
    "ad", "soyad", "email", "telefon", "kullanici_adi", "account_id", "kullanici_id", "id",
    "genetik_hastaliklar", "dosya_adi",
})

# `AileUyesi` alanı -> LLM'e girer mi? True: bilgi bağlamı olarak girer, False: girmez.
LLM_ALAN_SINIFI: dict[str, bool] = {
    "id": False, "ad": False, "genetik_hastaliklar": False,
    "boy": False, "kilo": False,
    "yas": True, "cinsiyet": True, "yakinlik": True, "tibbi_gecmis": True, "hastaliklar": True,
    "alerjiler": True, "ilaclar": True, "hedef": True, "aktivite_duzeyi": True, "notlar": True,
    "takviyeler": True, "intoleranslar": True, "ogun_duzeni": True, "yemek_hazirlama": True,
    # Hesaplamada kullanılır, LLM bağlamına girmez:
    "su_tuketimi": False, "aktivite_surumu": False, "kalori_hedefi": False, "kalori_hizi": False,
}

_BUYUK = r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+"
# Etiketli ad alanları (tahlil/rapor başlıkları): "Hasta Adı Soyadı: Ayşe Yılmaz", "Sayın Ali Veli".
_ETIKETLI_AD_RE = re.compile(
    r"(?i:\b(?:hasta\s*ad[ıi]\s*soyad[ıi]|hasta\s*ad[ıi]|ad[ıi]\s*soyad[ıi]|ad\s*soyad|ad[ıi]|soyad[ıi]|"
    r"isim|sayın|hasta)\s*[:\-]?\s*)" + rf"({_BUYUK}(?:\s+{_BUYUK}){{0,2}})"
)
# Sohbette kendini tanıtma: "adım Ayşe", "ismim Ali Veli", "benim adım Ayşe Yılmaz".
_TANITMA_AD_RE = re.compile(
    r"(?i:\b(?:ad[ıi]m|ismim)\s*[:\-]?\s*)" + rf"({_BUYUK}(?:\s+{_BUYUK}){{0,2}})"
)
_AD_YER_TUTUCU = "[AD]"


def llm_icin_maskele(metin: str | None, bilinen_adlar: Iterable[str] = ()) -> str:
    """Serbest metni LLM'e gitmeden önce maskele: IBAN, telefon, TC, e-posta, token + ad kalıpları.

    `bilinen_adlar` verilirse (hesap/aile üyesi adları) metindeki geçişleri "[AD]" olur.
    Kesme yapılmaz (klinik bağlam kısalmasın); uzunluk sınırı çağıranın işidir.
    """
    sonuc = redact_text(metin or "", max_length=0)
    for desen in (_ETIKETLI_AD_RE, _TANITMA_AD_RE):
        sonuc = desen.sub(lambda m: m.group(0).replace(m.group(1), _AD_YER_TUTUCU), sonuc)
    for ad in sorted({a.strip() for a in bilinen_adlar if a and len(a.strip()) >= 2}, key=len, reverse=True):
        sonuc = re.sub(rf"(?<!\w){re.escape(ad)}(?!\w)", _AD_YER_TUTUCU, sonuc, flags=re.IGNORECASE)
    return sonuc


def llm_payload_maskele(payload: Any) -> Any:
    """`invoke_with_model_fallback` payload'unun (str, mesaj listesi, parça listesi) maskelenmiş kopyası.

    Görsel parçalara dokunulmaz (içerik maskelenemez; görsel kimlik yerine yemek fotoğrafıdır).
    Orijinal nesne değişmez: çağıranın deterministik motor için tuttuğu veri aynen kalır.
    """
    if isinstance(payload, str):
        return llm_icin_maskele(payload)
    if isinstance(payload, (list, tuple)):
        return type(payload)(llm_payload_maskele(oge) for oge in payload)
    if isinstance(payload, dict):
        if payload.get("type") == "text" and isinstance(payload.get("text"), str):
            return {**payload, "text": llm_icin_maskele(payload["text"])}
        return payload  # görsel / bilinmeyen parça
    icerik = getattr(payload, "content", None)
    if icerik is not None and hasattr(payload, "model_copy"):
        return payload.model_copy(update={"content": llm_payload_maskele(icerik)})
    return payload


def yas_araligi(yas: int | None) -> str:
    """Yaşı gruba çevir: 18 altı 5'er yıl (ör. 10-14), yetişkin 10'ar yıl (ör. 60-69)."""
    if yas is None:
        return "bilinmiyor"
    adim = 5 if yas < 18 else 10
    sinir = (int(yas) // adim) * adim
    bas = max(sinir, 18) if yas >= 18 else sinir
    return f"{bas}-{sinir + adim - 1}"


def uye_etiketi(uye: Any, sira: int | None = None, ana_kullanici: bool = False) -> str:
    """Ad yerine rol: ana kullanıcı için "kullanıcı", aile üyesi için yakınlık ya da "üye N"."""
    if ana_kullanici:
        return "kullanıcı"
    yakinlik = str(getattr(uye, "yakinlik", "") or "").strip()
    if yakinlik and yakinlik != "diger":
        return yakinlik
    return f"üye {sira}" if sira else "üye"


def uye_etiketleri(uyeler: list[Any], ana_id: str | None = None) -> dict[str, str]:
    """Her üyeye benzersiz rol etiketi (aynı yakınlık tekrarlanırsa numaralanır)."""
    etiketler: dict[str, str] = {}
    sayac: dict[str, int] = {}
    sira = 0
    for uye in uyeler:
        ana = ana_id is not None and uye.id == ana_id
        if not ana:
            sira += 1
        ham = uye_etiketi(uye, sira, ana_kullanici=ana)
        sayac[ham] = sayac.get(ham, 0) + 1
        etiketler[uye.id] = ham
    tekrar = {e for e, n in sayac.items() if n > 1}
    gorulen: dict[str, int] = {}
    for kimlik, etiket in list(etiketler.items()):
        if etiket in tekrar:
            gorulen[etiket] = gorulen.get(etiket, 0) + 1
            etiketler[kimlik] = f"{etiket} {gorulen[etiket]}"
    return etiketler
