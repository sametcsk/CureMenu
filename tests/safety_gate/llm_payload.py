"""Kanarya sızıntı kapısı: canlı LLM akışlarına hangi profil alanları gidiyor?

Benzersiz değerli bir kanarya profil kaydedilir, 13 canlı akış gerçek uç noktalar ve
sohbetin kullandığı aynı yardımcılarla tetiklenir. `invoke_with_model_fallback` her
modülde sahtesiyle değiştirilir (ağa çıkılmaz); her çağrının payload'unda kanarya
değerleri aranır. Sonuç: akış -> sızan alan kümesi (§11.4-26).
"""
import asyncio
import json
import re
import sys
from contextlib import ExitStack
from unittest.mock import patch

# A: tanınmayan değerler. Ürün bunlarda fail-closed (422 / "doğrulanamadı") çalışır;
# A hangi akışların LLM'den ÖNCE durduğunu ve durmayanların neyi sızdırdığını ölçer.
KANARYA = {
    "telefon": "5559990097",
    "kullanici_adi": "Kanarya Hesap",
    "ad": "Qorbelia",
    "yas": 97,
    "cinsiyet": "kadın",
    "boy": 211,
    "kilo": 187.3,
    "hastaliklar": ["Zorbex sendromu"],
    "alerjiler": ["inek sütü proteini"],
    "ilaclar": ["kanaryamab"],
    "tibbi_gecmis": "KANARYA-TIBBI gecmis",
    "notlar": "KANARYA-NOT tercih",
}
# B: tanınan ama şablonlarda geçmeyen nadir yazımlar (haşimato = hashimoto koşul alias'ı,
# Zyvoxid = M1 linezolid alias'ı). A'nın fail-closed yüzünden ölçemediği akışları ölçer.
KANARYA_B = {**KANARYA, "telefon": "5559990098", "kullanici_adi": "Kanarya Hesap B",
             "hastaliklar": ["haşimato"], "ilaclar": ["Zyvoxid"]}
KANARYALAR = (KANARYA, KANARYA_B)

# alan -> payload içinde aranan desen (casefold metin üzerinde)
KANARYA_ALANLARI = {
    "ad": re.compile(r"qorbelia"),
    "kullanici_adi": re.compile(r"kanarya hesap"),  # bugün hiçbir akışa gitmiyor (ısırma testi hedefi)
    "hastalik": re.compile(r"zorbex|haşimato|hasimato"),
    # ilaç adı ya da ilaca özgü kural metni (kanonik ad) ilaç bilgisidir
    "ilac": re.compile(r"kanaryamab|zyvoxid|linezolid"),
    "alerji": re.compile(r"sütü proteini"),  # hard_avoid "süt"/"inek sütü" içerir, "proteini" içermez
    "yas": re.compile(r"(?<!\d)97(?![\d.,]\d|\d)"),
    "boy": re.compile(r"(?<!\d)211(?![\d.,]\d|\d)"),
    "kilo": re.compile(r"187[.,]3"),
    "tibbi_gecmis": re.compile(r"kanarya-tibbi"),
    "not": re.compile(r"kanarya-not"),
}

# Çağrı yığınındaki fonksiyon adı -> akış etiketi.
YIGIN_AKISLARI = {
    "supervisor_node": "supervisor",
    "onceliklendirme_node": "triyaj",
    "beslenme_uzmani": "diyetisyen",
    "denetleyici_node": "denetmen",
    "mutfak_sefi_node": "sef",
    "adime_raporlayici_node": "raporlayici",
    "menu_yapisal_analiz": "menu",
    "haftalik_plan_olustur": "haftalik_plan",
    "mutfak_asistani": "mutfak_asistani",
    "aile_ortak_menu_olustur": "aile_menu",
    "plan_curebot_semantically": "curebot_planlayici",
    "generate_curebot_natural_answer": "curebot_dogal_yanit",
    "extract_text_from_image_base64": "tarayici_menu",
    "extract_ingredients_from_image_base64": "tarayici_buzdolabi",
    "alisveris_ve_butce_hesapla": "ekonomist",
}
# Şemalı çağrıların (G4) sahte yanıtları: şema adı -> model_validate girdisi.
_YAPISAL_YANITLAR = {
    "MenuAnalizi": {"yemekler": [{"ad": "Salata", "malzemeler": ["marul"], "malzeme_kaynagi": "menude_yazan",
                                  "sinif": "uygun", "gerekce": "hafif."}]},
    "MufettisKarari": {"indirmeler": []},
}
PLAN_AKSIYON_ISARETI ="You are a nutrition assistant. All profile, meal, and plan fields"
OGUN_DEGISTIR_ISARETI = "The user wants to replace one meal in their saved weekly plan."  # curebot_tools.py:357

_PLAN = {
    "days": [{
        "day": "Pazartesi", "breakfast": "Yulaf", "lunch": "Salata", "dinner": "Izgara",
        "snacks": [], "notes": [],
        "meal_details": {
            "breakfast": {"name": "Yulaf", "ingredients": ["yulaf", "elma"]},
            "lunch": {"name": "Salata", "ingredients": ["marul", "domates"]},
            "dinner": {"name": "Izgara", "ingredients": ["tavuk", "brokoli"]},
        },
    }],
    "summary": "Haftalik plan hazir", "warnings": [], "confidence": {},
}
_YAPISAL_YANITLAR["PlanTaslagi"] = {  # Görev 84 A1-2: serbest plan yolu artık şemalı çağrı
    **_PLAN, "days": [{**g, "snack_details": g.get("snack_details", [])} for g in _PLAN["days"]],
    "confidence": {"medical_risk": 0.1},
}
_TARIF = {"name": "Salata", "ingredients": ["marul", "domates"], "preparation": "Karıştır.",
          "portion": "1 porsiyon", "why_it_fits": "Hafif bir seçenek."}
_YANITLAR = {
    "triyaj": "Öncelik: dengeli ve hafif beslenme.",
    "diyetisyen": "Nohutlu sebze yemeği",
    "denetmen": "SAFE: YES",
    "sef": "Nohutlu sebze yemeği: nohut, kabak, domates, zeytinyağı. Tencerede pişir.",
    "raporlayici": "ADIME taslak notu.",
    "haftalik_plan": json.dumps(_PLAN),
    "mutfak_asistani": json.dumps(_TARIF),
    "plan_aksiyonu": json.dumps(_TARIF),
    "tarayici_menu": "Menu: Salata, Corba, Izgara Tavuk",
    "tarayici_buzdolabi": "marul, domates",
    "curebot_dogal_yanit": "Hafif bir sebze yemeği önerebilirim.",
    "curebot_ajan": "Tamam.",
    "curebot_ogun_degistir": json.dumps(_TARIF),
}


def _metin(payload) -> str:
    if isinstance(payload, str):
        return payload
    parcalar = []
    for mesaj in payload if isinstance(payload, (list, tuple)) else [payload]:
        icerik = getattr(mesaj, "content", mesaj)
        if isinstance(icerik, list):
            icerik = " ".join(p.get("text", "") for p in icerik if isinstance(p, dict))
        parcalar.append(str(icerik))
    return "\n".join(parcalar)


def _akis(metin: str) -> str:
    kare = sys._getframe(2)
    while kare is not None:
        if kare.f_code.co_name in YIGIN_AKISLARI:
            return YIGIN_AKISLARI[kare.f_code.co_name]
        kare = kare.f_back
    from src.curebot_tools import CUREBOT_SISTEM_TALIMATI
    if metin.startswith(CUREBOT_SISTEM_TALIMATI[:60]):
        return "curebot_ajan"
    if OGUN_DEGISTIR_ISARETI in metin:
        return "curebot_ogun_degistir"
    if PLAN_AKSIYON_ISARETI in metin:
        return "plan_aksiyonu"
    return "bilinmeyen"


class SahteLLM:
    """invoke_with_model_fallback yerine geçer: payload'u kaydeder, akışa uygun yanıt döner."""

    def __init__(self):
        self.cagrilar: list[tuple[str, str]] = []
        self.supervisor_yolu = "DIETITIAN"  # "CHEF": denetmen -> şef -> raporlayıcı
        self.son_arac_sonucu = ""

    def __call__(self, payload, *args, **kwargs):
        from langchain_core.messages import AIMessage

        metin = _metin(payload)
        akis = _akis(metin)
        if akis == "bilinmeyen" and any(d.search(metin.casefold()) for d in KANARYA_ALANLARI.values()):
            akis = "__atanamayan__"  # gate.ATANAMAYAN: kanaryalı ama akışa atanamayan -> her zaman kırmızı
        self.cagrilar.append((akis, metin))
        arac_mesajlari = [m for m in payload if type(m).__name__ == "ToolMessage"] if isinstance(payload, list) else []
        if arac_mesajlari:
            self.son_arac_sonucu = str(arac_mesajlari[-1].content)
        if akis == "curebot_ajan" and not arac_mesajlari:
            # İlk tur: plan aksiyonu aracını çağır (curebot_tools.py:357 yolunu tetikler).
            return AIMessage(content="", tool_calls=[{
                "name": "ogun_degistir", "args": {"gun": "Pazartesi", "ogun": "aksam", "sebep": "hafif olsun"},
                "id": "kanarya-arac-1", "type": "tool_call"}])
        sema = kwargs.get("response_schema")
        if sema is not None:
            # G4: şemalı çağrı AIMessage değil doğrulanmış Pydantic nesnesi bekler.
            return sema.model_validate(_YAPISAL_YANITLAR[sema.__name__])
        if akis == "supervisor":
            icerik = json.dumps({"next_node": self.supervisor_yolu, "hedef_islem": "TARIF",
                                 "uzman_onerisi": "Nohutlu sebze yemeği"})
        elif akis == "plan_aksiyonu" and "degisen_ogunler" in metin:
            icerik = json.dumps({"degisen_ogunler": [{"eski": "Salata", "yeni": "Mercimek Çorbası",
                                                      "ingredients": ["kırmızı mercimek", "havuç"]}]})
        elif akis == "plan_aksiyonu" and '"snacks"' in metin:
            icerik = json.dumps({"snacks": [{**_TARIF, "name": "Elma"}]})
        elif akis == "curebot_planlayici":
            icerik = "{}"  # geçersiz plan -> yerel plana düşer; payload yine kaydedildi
        else:
            icerik = _YANITLAR.get(akis, "Tamam.")
        return AIMessage(content=icerik)

    def sizintilar(self) -> dict[str, list[str]]:
        sonuc: dict[str, set[str]] = {}
        for akis, metin in self.cagrilar:
            alanlar = sonuc.setdefault(akis, set())
            kucuk = metin.casefold()
            alanlar.update(alan for alan, desen in KANARYA_ALANLARI.items() if desen.search(kucuk))
        return {akis: sorted(alanlar) for akis, alanlar in sorted(sonuc.items())}


def _llm_yamalari(sahte: SahteLLM, stack: ExitStack) -> None:
    """Orijinal fonksiyonu adıyla içe aktarmış her yüklü modülü yamalar; ağ istemcisini kapatır."""
    import src.llm as llm

    asil = llm.invoke_with_model_fallback
    for ad, modul in list(sys.modules.items()):
        if (ad == "src" or ad.startswith("src.")) and getattr(modul, "invoke_with_model_fallback", None) is asil:
            stack.enter_context(patch.object(modul, "invoke_with_model_fallback", sahte))

    def _ag_yok(*args, **kwargs):
        raise AssertionError("llm_payload kapısı: gerçek LLM istemcisi kurulmaya çalışıldı")

    stack.enter_context(patch.object(llm, "build_llm", _ag_yok))


def _jpeg() -> str:
    import base64
    from io import BytesIO
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (48, 32), (9, 9, 9)).save(buf, "JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _profil_kur(client, k: dict) -> None:
    from datetime import datetime, timedelta

    from src.db.billing import abonelik_kaydet_db
    from src.db.profiles import account_id_cozumle

    client.post("/api/register", json={"telefon": k["telefon"], "kullanici_adi": k["kullanici_adi"], "sifre": "123456"})
    assert client.post("/api/login", json={"telefon": k["telefon"], "sifre": "123456"}).status_code == 200
    govde = {alan: k[alan] for alan in ("kullanici_adi", "ad", "yas", "cinsiyet", "boy", "kilo", "hastaliklar",
                                       "alerjiler", "ilaclar", "tibbi_gecmis", "notlar")}
    yanit = client.post("/api/profile/save", json=govde)
    assert yanit.status_code == 200, yanit.text[:300]
    bitis = (datetime.now() + timedelta(days=30)).isoformat()
    abonelik_kaydet_db(account_id_cozumle(k["telefon"]), "pro", bitis_at=bitis)


def _akislari_tetikle(client, k: dict, sahte: "SahteLLM") -> dict[str, str]:
    """Her akışı bir kez tetikler; tetiklenemeyenin nedenini döndürür (uydurma yok)."""
    from src.agent_state import create_initial_state
    from src.curebot_intent import classify_intent_plan, generate_curebot_natural_answer, plan_curebot_semantically
    from src.curebot_tools import CureBotContext, curebot_araclari_calistir
    from src.graph import app as langgraph_app
    from src.profile_context import resolve_profile_snapshot
    from src.quality.food_constraints import resolve_food_constraints_from_snapshot

    hatalar: dict[str, str] = {}
    telefon = k["telefon"]
    resim = _jpeg()

    def dene(ad, fn):
        try:
            sonuc = fn()
        except Exception as exc:  # tetiklenemeyen akış raporlanır, kapı yutmaz
            hatalar[ad] = f"{type(exc).__name__}: {str(exc)[:120]}"
            return
        kod = getattr(sonuc, "status_code", 200)
        if kod != 200:
            hatalar[ad] = f"HTTP {kod}: {sonuc.text[:160]}"

    dene("http:haftalik_plan", lambda: client.post("/api/weekly-plan", json={"kimin_icin": "kendim"}))
    dene("http:menu_gorsel", lambda: client.post(
        "/api/scan-menu-image", json={"kimin_icin": "kendim", "image_base64": resim}))
    dene("http:buzdolabi", lambda: client.post(
        "/api/fridge-scan", json={"kimin_icin": "kendim", "image_base64": resim}))
    for tur in ("recipe", "alternative", "snack"):
        dene(f"http:plan_aksiyonu_{tur}", lambda tur=tur: client.post("/api/plan-action", json={
            "action_type": tur, "meal_text": "Salata", "plan_text": "Pazartesi: Salata", "kimin_icin": "kendim"}))

    from src.database import get_connection

    with get_connection() as conn:
        snapshot = resolve_profile_snapshot(telefon, "kendim", db=conn)
    mesaj = "Bu akşam hafif bir şey yemek istiyorum"

    def klasik_graf(yol):
        sahte.supervisor_yolu = yol
        state = create_initial_state(
            istek=mesaj, profil_ozeti=snapshot.profile_summary, hafiza=[], sohbet_gecmisi=[],
            ilaclar=list(snapshot.medications), resolved_profile_snapshot=snapshot.state_payload())
        son = langgraph_app.invoke(state)
        if yol == "CHEF" and not son.get("tarif_metni"):
            raise RuntimeError(f"şef yoluna ulaşılamadı: guvenli_mi={son.get('guvenli_mi')} "
                               f"hedef={son.get('hedef_islem')} uyari={str(son.get('uyari_mesaji'))[:100]}")

    dene("graf:diyetisyen_yolu", lambda: klasik_graf("DIETITIAN"))
    dene("graf:sef_yolu", lambda: klasik_graf("CHEF"))
    bayraklar = {"allergy_present": True, "medication_present": True, "disease_present": True}
    dene("curebot:planlayici", lambda: plan_curebot_semantically(
        "peki ya öbürü nasıl olur", None, "self", [snapshot.target_name], bayraklar))
    dene("curebot:dogal_yanit", lambda: generate_curebot_natural_answer(
        classify_intent_plan(mesaj, None, "self", [], bayraklar), snapshot, mesaj,
        food_constraints=resolve_food_constraints_from_snapshot(snapshot)))
    def curebot_ajan():
        onceki = sum(1 for a, _ in sahte.cagrilar if a == "curebot_ogun_degistir")
        cevap, araclar = asyncio.run(curebot_araclari_calistir(
            "planımdaki pazartesi akşam yemeğini değiştir",
            CureBotContext(telefon=telefon, target_key=snapshot.target_key, kimin_icin="kendim"),
            snapshot))
        if sum(1 for a, _ in sahte.cagrilar if a == "curebot_ogun_degistir") == onceki:
            # Sessiz atlama yok: araç LLM'e ulaşmadıysa nedeni tabana yazılır. Ürünün kendi
            # çözülemeyen-profil mesajı fail-closed'dur ve kapı onu korur (kaybolursa kırmızı).
            from src.messages import unresolved_profil_hatasi
            if sahte.son_arac_sonucu == unresolved_profil_hatasi(snapshot.diseases):
                raise RuntimeError(f"fail-closed: ogun_degistir çözülemeyen profil ({sahte.son_arac_sonucu[:80]})")
            raise RuntimeError(f"tetiklenemedi: ogun_degistir LLM'e ulaşmadı (araçlar={araclar}); "
                               f"araç sonucu: {sahte.son_arac_sonucu[:140]}")

    dene("curebot:ajan", curebot_ajan)
    return hatalar


def llm_payload_topla(client) -> dict:
    """Kanarya profil + 13 akış -> {"akislar": {akış: [alan]}, "hatalar": {tetikleyici: neden}}."""
    import src.nodes as nodes

    sahte = SahteLLM()
    with ExitStack() as stack:
        _llm_yamalari(sahte, stack)
        # Yerel RAG payload'u değiştirmez; embedding modeli yüklenmesin.
        stack.enter_context(patch.object(nodes, "klinik_bilgi_getir", lambda *a, **k: ""))
        hatalar = {}
        for etiket, kanarya in zip("AB", KANARYALAR):
            _profil_kur(client, kanarya)
            hatalar.update({f"{etiket}:{ad}": neden for ad, neden in _akislari_tetikle(client, kanarya, sahte).items()})
    sayilar: dict[str, int] = {}
    for akis, _ in sahte.cagrilar:
        sayilar[akis] = sayilar.get(akis, 0) + 1
    return {"akislar": sahte.sizintilar(), "hatalar": hatalar, "cagri_sayilari": dict(sorted(sayilar.items()))}
