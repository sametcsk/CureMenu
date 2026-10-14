"""CureBot tool contract.

Three properties matter more than any individual tool's output:
1. Account identity comes from the server-set runtime context, never from the
   model. It is absent from every tool schema, so it cannot be argued into.
2. A blocked draft is never persisted -- the tool fails closed exactly like the
   HTTP endpoints do.
3. The tool loop has a brake, and tool arguments (which are health data) never
   reach telemetry.
"""

import asyncio
import json
import sqlite3

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from src.curebot_tools import (
    CUREBOT_TOOLS,
    CureBotContext,
    curebot_eylem_istegi,
)
from src.models import AileUyesi, Cinsiyet, KullaniciProfili

HESAP = "5559990001"
BASKASININ_HESABI = "5559990002"


def _hesap_hazirla(telefon=HESAP, hastaliklar=(), alerjiler=()):
    from src.database import profil_kaydet_db

    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
                      hastaliklar=list(hastaliklar), alerjiler=list(alerjiler))
    profil_kaydet_db(telefon, "Sahip", KullaniciProfili(ana_kullanici=owner))


def _araci_calistir(tool_name, args, ctx):
    """Run one tool exactly as the graph does: through a ToolNode with a runtime context.

    A ToolNode cannot be invoked bare with `context=` -- the runtime only exists
    inside a compiled graph that declares `context_schema`.
    """
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.prebuilt import ToolNode

    workflow = StateGraph(MessagesState, context_schema=CureBotContext)
    workflow.add_node("tools", ToolNode(CUREBOT_TOOLS))
    workflow.add_edge(START, "tools")
    workflow.add_edge("tools", END)
    call = AIMessage(content="", tool_calls=[{"name": tool_name, "args": args, "id": "call-1"}])
    state = asyncio.run(workflow.compile().ainvoke(
        {"messages": [HumanMessage(content="test"), call]}, context=ctx
    ))
    return state["messages"][-1].content


@pytest.fixture()
def hazir_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


# --- 1. Identity is server-set ---------------------------------------------

def test_kimlik_alanlari_hicbir_arac_semasinda_yok():
    """A model cannot name a phone number it was never given."""
    tum_argumanlar = {arg for tool in CUREBOT_TOOLS for arg in tool.args}

    assert "telefon" not in tum_argumanlar
    assert "target_key" not in tum_argumanlar
    assert "runtime" not in tum_argumanlar


def test_modelin_uydurdugu_telefon_yok_sayilir_context_kullanilir(hazir_db):
    _hesap_hazirla()
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")

    # The model tries to smuggle someone else's account in as a tool argument.
    _araci_calistir(
        "makro_ekle",
        {"ogun": "öğle", "telefon": BASKASININ_HESABI, "target_key": "kendim"},
        ctx,
    )

    # 0007 sonrasi satirin sahibi `account_id`; iddia da oradan okunur. Modelin
    # uydurdugu telefon hicbir sekilde bir kimlige cevrilmemis olmali.
    from src.db.profiles import account_id_cozumle

    conn = sqlite3.connect(hazir_db)
    satirlar = conn.execute("SELECT account_id FROM daily_macros").fetchall()
    conn.close()

    assert [row[0] for row in satirlar] == [account_id_cozumle(HESAP)]


def test_makro_ozeti_yalnizca_kendi_hedefinin_kayitlarini_toplar(hazir_db):
    from src.database import makro_ekle_db

    _hesap_hazirla()
    # Yabanci kaydin da gercek bir hesabi olmali: `daily_macros.account_id`
    # 0007 sonrasi NOT NULL, kimliksiz satir zaten yazilamiyor.
    _hesap_hazirla(BASKASININ_HESABI)
    makro_ekle_db(HESAP, "kendim", "2026-09-16", "kahvaltı", kalori=300)
    makro_ekle_db(BASKASININ_HESABI, "kendim", "2026-09-16", "kahvaltı", kalori=900)

    cevap = _araci_calistir(
        "makro_ozeti", {"tarih": "2026-09-16"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    assert "300 kcal" in cevap
    assert "900" not in cevap


# --- 1b. B6 Şef kararı (4. bağımsız inceleme sonrası): sohbetten kalori/makro
# sayısı ASLA kaydedilmez ------------------------------------------------------
# Serbest metin ayrıştırması -- ne modelin kendi tahmini, ne kullanıcı beyanının
# regex ile ayrıştırılması, ne de `aciklama`dan USDA hesabı -- hiçbir sınırda
# güvenle tam kapatılamadı: alt-dize eşleşmesi, Türkçe binlik/ondalık, etiket-
# sayı çakışması, sonek kırpması, çekimli ilişki sözcükleri, olumsuzlama/hedef/
# soru/menü bağlamları. Kesin bir sayı isteyen kullanıcı günlük takip kartını
# kullanır (`/api/macros/entry`, kaynak=takip_karti -- ayrı, ayrıştırma
# gerektirmeyen bir yol; bkz. tests/test_macro_endpoints.py).

def _makro_satiri(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT kalori, protein_g, karbonhidrat_g, yag_g, kaynak FROM daily_macros"
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def test_kalori_protein_karbonhidrat_yag_ve_alinti_arac_semasinda_yok():
    """Model bu alanları hiç argüman olarak sunamaz -- şema onları hiç içermez."""
    from src.curebot_tools import makro_ekle

    yasakli = {"kalori", "protein_g", "karbonhidrat_g", "yag_g", "kullanici_ifadesi"}
    assert set(makro_ekle.args) & yasakli == set()


@pytest.mark.parametrize("aciklama", [
    "",
    "300 kalori yedim",
    "1 adet muz",
    "Eşim 500 kalori yedi",
    "Hedefim günde 2000 kalori almak",
    "yaklaşık 300-400 kalori arası bir şey",
])
def test_sohbetten_hicbir_kalori_sayisi_kaydedilmez(hazir_db, aciklama):
    """`aciklama` içinde gerçek, uydurma, hedef ya da başkasına ait bir sayı
    geçsin ya da geçmesin -- `makro_ekle` hiçbir zaman numerik bir alan yazmaz
    ve kullanıcıyı günlük takip kartına yönlendirir."""
    _hesap_hazirla()
    ctx = CureBotContext(telefon=HESAP, target_key="kendim")

    cevap = _araci_calistir(
        "makro_ekle",
        {"ogun": "öğle", "aciklama": aciklama},
        ctx,
    )

    satir = _makro_satiri(hazir_db)
    assert satir["kalori"] is None
    assert satir["protein_g"] is None
    assert satir["karbonhidrat_g"] is None
    assert satir["yag_g"] is None
    assert satir["kaynak"] == "hesaplanamadi"
    assert "sohbetten kaydedilmedi" in cevap
    assert "takip kart" in cevap.casefold()


def test_tarihsiz_makro_kaydi_takip_kartiyla_ayni_gune_yazilir(hazir_db, sabit_saat):
    """22:30 UTC İstanbul'da ertesi gün 01:30'dur: CureBot kaydı UTC gününe değil,
    takip kartının (`/api/macros/summary`, tarihsiz) gördüğü İstanbul gününe düşer."""
    from datetime import datetime, timezone

    from src.routers.profile import _tarihi_coz

    sabit_saat.ayarla(datetime(2026, 10, 14, 22, 30, tzinfo=timezone.utc))
    _hesap_hazirla()
    ctx = CureBotContext(telefon=HESAP, target_key="kendim")

    _araci_calistir("makro_ekle", {"ogun": "ara_ogun", "aciklama": "elma"}, ctx)

    conn = sqlite3.connect(hazir_db)
    gunler = [r[0] for r in conn.execute("SELECT tarih FROM daily_macros")]
    conn.close()
    assert gunler == ["2026-10-15"]
    assert gunler[0] == _tarihi_coz(None)
    assert "2026-10-15" in _araci_calistir("makro_ozeti", {}, ctx)


def test_modelin_gonderdigi_eski_alinti_argumani_yok_sayilir(hazir_db):
    """Model hâlâ eski `kullanici_ifadesi` alanını (artık şemada olmayan bir
    argüman) göndermeye çalışsa da yok sayılır -- hiçbir sayı kaydedilmez."""
    _hesap_hazirla()
    ctx = CureBotContext(telefon=HESAP, target_key="kendim")

    _araci_calistir(
        "makro_ekle",
        {"ogun": "akşam", "kullanici_ifadesi": "300 kalori"},
        ctx,
    )

    satir = _makro_satiri(hazir_db)
    assert satir["kalori"] is None
    assert satir["kaynak"] == "hesaplanamadi"


def test_makro_ozeti_hesaplanamayan_ogunu_toplama_gizlemez(hazir_db):
    """Bir öğün hesaplanamadıysa `makro_ozeti` toplamı sessizce eksik bırakmaz,
    kaç öğünün eksik olduğunu açıkça söyler (kurucu kararı 27.09 B6)."""
    from src.database import makro_ekle_db

    _hesap_hazirla()
    makro_ekle_db(HESAP, "kendim", "2026-09-16", "kahvaltı", kalori=300)
    makro_ekle_db(HESAP, "kendim", "2026-09-16", "öğle", kaynak="hesaplanamadi")

    cevap = _araci_calistir(
        "makro_ozeti", {"tarih": "2026-09-16"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    assert "300 kcal" in cevap
    assert "1 öğünün kalorisi hesaplanamadı" in cevap


def test_makro_ozeti_tum_kayitlari_hesaplanamayan_gunde_sifir_demez(hazir_db):
    """B6 inceleme LOW: her kaydın bir alanı NULL ise o alan "0" değil "hesaplanamadı"."""
    from src.database import makro_ekle_db

    _hesap_hazirla()
    makro_ekle_db(HESAP, "kendim", "2026-09-17", "kahvaltı", kaynak="hesaplanamadi")
    makro_ekle_db(HESAP, "kendim", "2026-09-17", "öğle", kaynak="hesaplanamadi")

    cevap = _araci_calistir(
        "makro_ozeti", {"tarih": "2026-09-17"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    assert "0 kcal" not in cevap and " 0 g" not in cevap
    assert "kalori hesaplanamadı" in cevap and "protein hesaplanamadı" in cevap
    assert "(2 öğün)" in cevap


# --- 2. Fail closed ---------------------------------------------------------

def _plan_kaydet(telefon, target_key, dinner="Eski akşam yemeği"):
    from src.database import artifact_kaydet

    payload = {"plan": {"days": [{"day": "Pazartesi", "breakfast": "Yulaf",
                                 "lunch": "Mercimek", "dinner": dinner}]}}
    artifact_kaydet(telefon, target_key, "weekly_plan", json.dumps(payload, ensure_ascii=False), "fp")
    return payload


def _sahte_model(monkeypatch, name="Yeni akşam yemeği"):
    import src.routers.tools as tools_module

    taslak = json.dumps({
        "name": name,
        "ingredients": ["mercimek", "havuç"],
        "preparation": "Kaynatın.",
        "portion": "1 kase",
        "why_it_fits": "Profil için uygun.",
    }, ensure_ascii=False)

    async def _fake(payload):
        return AIMessage(content=taslak)

    monkeypatch.setattr(tools_module, "_run_model_with_timeout", _fake)


def test_guvenlik_engelinde_plan_diske_yazilmaz(hazir_db, monkeypatch):
    import src.routers.tools as tools_module
    from src.database import artifact_getir

    _hesap_hazirla()
    _plan_kaydet(HESAP, "kendim")
    _sahte_model(monkeypatch)
    monkeypatch.setattr(
        tools_module, "_check_tool_output_safety",
        lambda snapshot, output: {"blocked": True, "reasons": ["test-risk"], "warning": ""},
    )

    cevap = _araci_calistir(
        "ogun_degistir", {"gun": "Pazartesi", "ogun": "akşam"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    kayitli = json.loads(artifact_getir(HESAP, "kendim", "weekly_plan")["data_json"])
    assert kayitli["plan"]["days"][0]["dinner"] == "Eski akşam yemeği"
    assert "meal_details" not in kayitli["plan"]["days"][0]
    assert "Yeni akşam yemeği" not in cevap


def test_guvenli_taslakta_gosterim_ve_malzeme_sozlesmesi_birlikte_yazilir(hazir_db, monkeypatch):
    import src.routers.tools as tools_module
    from src.database import artifact_getir

    _hesap_hazirla()
    _plan_kaydet(HESAP, "kendim")
    _sahte_model(monkeypatch)
    monkeypatch.setattr(
        tools_module, "_check_tool_output_safety",
        lambda snapshot, output: {"blocked": False, "reasons": [], "warning": ""},
    )

    _araci_calistir(
        "ogun_degistir", {"gun": "Pazartesi", "ogun": "akşam"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    gun = json.loads(artifact_getir(HESAP, "kendim", "weekly_plan")["data_json"])["plan"]["days"][0]
    assert gun["dinner"] == "Yeni akşam yemeği"
    # The next safety check must not run against a stale ingredient list.
    assert gun["meal_details"]["dinner"]["name"] == "Yeni akşam yemeği"
    assert gun["meal_details"]["dinner"]["ingredients"] == ["mercimek", "havuç"]


def test_ogun_degistir_model_kalori_sayisini_plana_yazmaz(hazir_db, monkeypatch):
    """Görev 2.5 madde 3: model öğün adına kcal/makro yazsa bile kayıtlı plana sayı girmez."""
    import src.routers.tools as tools_module
    from src.database import artifact_getir

    _hesap_hazirla()
    _plan_kaydet(HESAP, "kendim")
    _sahte_model(monkeypatch, name="Fırında levrek (420 kcal, Protein: 35 g)")
    monkeypatch.setattr(
        tools_module, "_check_tool_output_safety",
        lambda snapshot, output: {"blocked": False, "reasons": [], "warning": ""},
    )

    _araci_calistir(
        "ogun_degistir", {"gun": "Pazartesi", "ogun": "akşam"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    gun = json.loads(artifact_getir(HESAP, "kendim", "weekly_plan")["data_json"])["plan"]["days"][0]
    assert gun["dinner"] == "Fırında levrek"
    assert "kcal" not in json.dumps(gun, ensure_ascii=False)


def test_bilinmeyen_ogun_adi_plani_degistirmez(hazir_db):
    from src.database import artifact_getir

    _hesap_hazirla()
    _plan_kaydet(HESAP, "kendim")

    cevap = _araci_calistir(
        "ogun_degistir", {"gun": "Pazartesi", "ogun": "brunch"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    kayitli = json.loads(artifact_getir(HESAP, "kendim", "weekly_plan")["data_json"])
    assert kayitli["plan"]["days"][0]["dinner"] == "Eski akşam yemeği"
    assert "anlayamadım" in cevap


# --- 3. Brake and telemetry -------------------------------------------------

def test_max_tool_turns_asilinca_arac_sunulmaz(monkeypatch):
    from langchain_core.messages import ToolMessage

    import src.graph as graph_module

    cagrilar = []

    def _fake_invoke(messages, **kwargs):
        cagrilar.append(kwargs)
        return AIMessage(content="düz cevap")

    monkeypatch.setattr(graph_module, "invoke_with_model_fallback", _fake_invoke)

    mesajlar = [HumanMessage(content="x")]
    asyncio.run(graph_module.curebot_agent_node({"messages": mesajlar}, runtime=None))
    assert "tools" in cagrilar[-1], "ilk turda araçlar sunulmalı"

    mesajlar += [
        ToolMessage(content="ok", tool_call_id=f"t{i}", name="makro_ozeti")
        for i in range(graph_module.MAX_TOOL_TURNS)
    ]
    asyncio.run(graph_module.curebot_agent_node({"messages": mesajlar}, runtime=None))
    assert "tools" not in cagrilar[-1], "fren devrede: araç sunulmamalı"


def test_curebot_agent_node_event_loopu_bloklamaz():
    """A sync node would run the blocking model call straight on the event loop."""
    import inspect

    import src.graph as graph_module

    assert inspect.iscoroutinefunction(graph_module.curebot_agent_node)


def test_arac_argumanlari_telemetriye_sizmaz(hazir_db, monkeypatch):
    import src.curebot_tools as tools

    kayitlar = []
    monkeypatch.setattr(tools, "update_llm_context", lambda **kwargs: kayitlar.append(kwargs))
    _hesap_hazirla()

    _araci_calistir(
        "makro_ekle",
        {"ogun": "akşam", "aciklama": "diyabet ilacı sonrası pilav 500 kalori"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    assert kayitlar == [{"node": "tool:makro_ekle"}]
    duz = json.dumps(kayitlar, ensure_ascii=False)
    for sizinti in (HESAP, "diyabet", "pilav", "500"):
        assert sizinti not in duz


def test_makro_aciklamasi_kaydedilmeden_once_maskelenir(hazir_db):
    _hesap_hazirla()

    _araci_calistir(
        "makro_ekle",
        {"ogun": "akşam", "aciklama": "5551112233 numaralı danışan için pilav"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    conn = sqlite3.connect(hazir_db)
    aciklama = conn.execute("SELECT aciklama FROM daily_macros").fetchone()[0]
    conn.close()

    assert "5551112233" not in aciklama


# --- 4. The deterministic trigger -------------------------------------------

@pytest.mark.parametrize("mesaj", [
    "pazartesi akşam yemeğini değiştir",
    "bugün kaç kalori aldım",
    "akşam yediğim pilavı kaydet",
    "planımı göster",
])
def test_eylem_istekleri_araci_tetikler(mesaj):
    assert curebot_eylem_istegi(mesaj) is True


@pytest.mark.parametrize("mesaj", [
    "merhaba nasılsın",
    "çölyak hastası ne yiyebilir",
    "zeytinyağı sağlıklı mı",
    "bana bir tarif anlat",
])
def test_bilgi_sorulari_araci_tetiklemez(mesaj):
    assert curebot_eylem_istegi(mesaj) is False


# --- 5. Tool chaining: the `kisi` parameter ---------------------------------

def _aileli_hesap(telefon=HESAP, es_alerjileri=(), es_hastaliklari=()):
    """Owner + one spouse, so "eşim" has something real to resolve to."""
    from src.database import profil_kaydet_db

    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK)
    es = AileUyesi(id="es1", ad="Ayşe", yas=38, cinsiyet=Cinsiyet.KADIN, yakinlik="eş",
                   alerjiler=list(es_alerjileri), hastaliklar=list(es_hastaliklari))
    profil_kaydet_db(telefon, "Sahip", KullaniciProfili(ana_kullanici=owner, aile_uyeleri=[es]))
    return es


def test_kisi_parametresi_yaziyi_dogru_hedefe_yazar(hazir_db):
    """"eşimin kahvaltısını ekle" must not land on the owner's macro row."""
    _aileli_hesap()

    _araci_calistir(
        "makro_ekle", {"ogun": "kahvaltı", "kisi": "eşim"},
        CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim"),
    )

    conn = sqlite3.connect(hazir_db)
    hedefler = [row[0] for row in conn.execute("SELECT target_key FROM daily_macros").fetchall()]
    conn.close()

    assert hedefler == ["es1"]


def test_belirsiz_kisi_referansi_hicbir_sey_yazmaz(hazir_db):
    """Two children, one "çocuğum": ask, never guess which one gets the record."""
    from src.database import profil_kaydet_db

    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK)
    cocuklar = [
        AileUyesi(id="c1", ad="Deniz", yas=9, cinsiyet=Cinsiyet.ERKEK, yakinlik="oğul"),
        AileUyesi(id="c2", ad="Ece", yas=7, cinsiyet=Cinsiyet.KADIN, yakinlik="kız"),
    ]
    profil_kaydet_db(HESAP, "Sahip", KullaniciProfili(ana_kullanici=owner, aile_uyeleri=cocuklar))

    cevap = _araci_calistir(
        "makro_ekle", {"ogun": "öğle", "kisi": "çocuğum"},
        CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim"),
    )

    conn = sqlite3.connect(hazir_db)
    sayi = conn.execute("SELECT COUNT(*) FROM daily_macros").fetchone()[0]
    conn.close()

    assert sayi == 0, "belirsiz kişi referansında hiçbir kayıt yazılmamalı"
    assert cevap.strip(), "kullanıcıya netleştirme sorusu dönmeli"
    assert "Deniz" in cevap or "Ece" in cevap


def test_kisi_degisince_kisitlar_yeniden_cozulur(hazir_db, monkeypatch):
    """The safety check must see the spouse's allergies, not the owner's profile."""
    import src.routers.tools as tools_module

    _aileli_hesap(es_alerjileri=["yer fıstığı"])
    _plan_kaydet(HESAP, "es1")
    _sahte_model(monkeypatch)

    gorulen = []

    def _izle(snapshot, output):
        gorulen.append(list(snapshot.allergies))
        return {"blocked": False, "reasons": [], "warning": ""}

    monkeypatch.setattr(tools_module, "_check_tool_output_safety", _izle)

    _araci_calistir(
        "ogun_degistir", {"gun": "Pazartesi", "ogun": "akşam", "kisi": "eşim"},
        CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim"),
    )

    assert gorulen and "yer fıstığı" in gorulen[0]


def test_cozulemeyen_profil_ogesi_model_cagrilmadan_reddedilir(hazir_db, monkeypatch):
    """Parity with the HTTP 422 gate: an unverifiable profile item stops the generator."""
    import src.routers.tools as tools_module

    _hesap_hazirla(alerjiler=["zzz bilinmeyen madde"])
    _plan_kaydet(HESAP, "kendim")

    cagrildi = []

    async def _asla(payload):
        cagrildi.append(payload)
        return AIMessage(content="{}")

    monkeypatch.setattr(tools_module, "_run_model_with_timeout", _asla)

    cevap = _araci_calistir(
        "ogun_degistir", {"gun": "Pazartesi", "ogun": "akşam"},
        CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    assert cagrildi == [], "çözülemeyen profil ögesiyle model hiç çağrılmamalı"
    assert "Eski akşam yemeği" not in cevap
    assert "zzz bilinmeyen madde" in cevap


# --- 6. The repeat shield ---------------------------------------------------

def test_ayni_arac_ayni_argumanla_ikinci_kez_yazmaz(hazir_db):
    """A prompt rule is advice; the ledger is the guarantee."""
    ctx = CureBotContext(telefon=HESAP, target_key="kendim")
    _hesap_hazirla()
    args = {"ogun": "akşam", "aciklama": "pilav"}

    ilk = _araci_calistir("makro_ekle", args, ctx)
    ikinci = _araci_calistir("makro_ekle", args, ctx)

    conn = sqlite3.connect(hazir_db)
    sayi = conn.execute("SELECT COUNT(*) FROM daily_macros").fetchone()[0]
    conn.close()

    assert sayi == 1, "aynı öğün iki kez kaydedilmemeli"
    assert ilk == ikinci


def test_farkli_kisi_icin_ayni_ogun_ayri_kaydedilir(hazir_db):
    """The shield keys on the resolved target, so it must not swallow a real second write."""
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    _aileli_hesap()

    _araci_calistir("makro_ekle", {"ogun": "akşam", "aciklama": "pilav"}, ctx)
    _araci_calistir("makro_ekle", {"ogun": "akşam", "aciklama": "pilav", "kisi": "eşim"}, ctx)

    conn = sqlite3.connect(hazir_db)
    hedefler = sorted(row[0] for row in conn.execute("SELECT target_key FROM daily_macros"))
    conn.close()

    assert hedefler == ["es1", "kendim"]


# --- 7. Vision tools --------------------------------------------------------

def test_fotograf_yokken_malzeme_uydurulmaz(hazir_db, monkeypatch):
    """No image means no ingredients: the generator is never reached."""
    import src.scanner as scanner

    _hesap_hazirla()

    def _asla(*args, **kwargs):
        raise AssertionError("fotoğraf yokken görsel okuma çağrılmamalı")

    monkeypatch.setattr(scanner, "extract_ingredients_from_image_base64", _asla)

    cevap = _araci_calistir(
        "buzdolabi_tara", {}, CureBotContext(telefon=HESAP, target_key="kendim"),
    )

    assert "fotoğraf" in cevap.casefold()


def test_baska_hesabin_gorsel_uidi_cozulmez(hazir_db):
    """A uid is only meaningful inside the account that uploaded it."""
    from src.database import media_kaydet

    _hesap_hazirla()
    _hesap_hazirla(telefon=BASKASININ_HESABI)
    media_kaydet(BASKASININ_HESABI, "uid-yabanci", "fridge", b"\x89PNG-bytes", "image/png")

    cevap = _araci_calistir(
        "buzdolabi_tara", {},
        CureBotContext(telefon=HESAP, target_key="kendim",
                       image_uid="uid-yabanci", image_kind="fridge"),
    )

    assert "fotoğraf" in cevap.casefold()


def test_buzdolabi_araci_engellenen_tarifi_dondurmez(hazir_db, monkeypatch):
    """Fail closed: a blocked draft is not rendered, not even partially."""
    import src.curebot_tools as curebot_tools
    import src.nodes as nodes
    import src.routers.tools as tools_module
    import src.scanner as scanner
    from src.database import media_kaydet

    _hesap_hazirla()
    media_kaydet(HESAP, "uid-1", "fridge", b"\x89PNG-bytes", "image/png")

    monkeypatch.setattr(
        scanner, "extract_ingredients_from_image_base64",
        lambda data_url: "yer fıstığı, ekmek, süt",
    )
    monkeypatch.setattr(nodes, "mutfak_asistani", lambda profil, malzeme, avoid: json.dumps({
        "name": "Fıstık ezmeli tost",
        "ingredients": ["yer fıstığı ezmesi", "ekmek"],
        "preparation": "Sürün ve kapatın.",
        "portion": "1 porsiyon, yaklaşık 400 kcal",
        "why_it_fits": "Hızlı bir seçenek.",
    }, ensure_ascii=False))
    monkeypatch.setattr(
        tools_module, "_check_tool_output_safety",
        lambda snapshot, output: {"blocked": True, "reasons": ["yer fıstığı"],
                                  "warning": "", "evidence_findings": []},
    )

    cevap = _araci_calistir(
        "buzdolabi_tara", {},
        CureBotContext(telefon=HESAP, target_key="kendim",
                       image_uid="uid-1", image_kind="fridge"),
    )

    # Not just "the recipe is missing" -- the answer must be the block detail, so
    # this cannot pass by accidentally falling into the "no photo" branch.
    assert "Fıstık ezmeli tost" not in cevap
    assert "yer fıstığı" in cevap
    assert "fotoğraf" not in cevap.casefold()
    assert curebot_tools  # module import keeps the patch target explicit


def test_gorme_araci_mesaj_basina_bir_kez_calisir(hazir_db, monkeypatch):
    """One upload is analysed once per turn, whatever the model asks for."""
    import src.menu_agent as menu_agent
    import src.routers.tools as tools_module
    import src.scanner as scanner
    from src.database import media_kaydet

    _hesap_hazirla()
    media_kaydet(HESAP, "uid-menu", "menu", b"\x89PNG-bytes", "image/png")
    ctx = CureBotContext(telefon=HESAP, target_key="kendim",
                         image_uid="uid-menu", image_kind="menu")

    okuma_sayisi = []
    monkeypatch.setattr(scanner, "extract_text_from_image_base64",
                        lambda data_url: okuma_sayisi.append(1) or "Mercimek çorbası, Izgara tavuk")
    monkeypatch.setattr(menu_agent, "menu_danismani",
                        lambda metin, snapshot: "Mercimek çorbası uygun görünüyor.")
    monkeypatch.setattr(tools_module, "_check_tool_output_safety",
                        lambda snapshot, output: {"blocked": False, "reasons": [], "warning": "",
                                                  "review_required": False, "events": []})

    ilk = _araci_calistir("menu_fotografi_tara", {}, ctx)
    ikinci = _araci_calistir("buzdolabi_tara", {}, ctx)

    assert len(okuma_sayisi) == 1, "tek mesajda görsel bir kez okunmalı"
    assert ilk == ikinci


def test_gorme_araclari_da_kimlik_alani_tasimaz():
    """The vision tools join the same schema contract as the rest."""
    from src.curebot_tools import buzdolabi_tara, menu_fotografi_tara

    for arac in (buzdolabi_tara, menu_fotografi_tara):
        assert "telefon" not in arac.args
        assert "image_uid" not in arac.args, "görsel referansı sunucudan gelir"
        assert "image_base64" not in arac.args


def test_gorme_araci_telemetriye_sadece_arac_adini_yazar(hazir_db, monkeypatch):
    import src.curebot_tools as tools

    kayitlar = []
    monkeypatch.setattr(tools, "update_llm_context", lambda **kwargs: kayitlar.append(kwargs))
    _hesap_hazirla()

    _araci_calistir(
        "buzdolabi_tara", {"kisi": "eşim"},
        CureBotContext(telefon=HESAP, target_key="kendim", image_uid="uid-x", image_kind="fridge"),
    )

    assert kayitlar == [{"node": "tool:buzdolabi_tara"}]
    assert HESAP not in json.dumps(kayitlar, ensure_ascii=False)


# --- 8. The system prompt teaches the contract ------------------------------

def test_sistem_talimati_zincirleme_ve_fren_kurallarini_icerir():
    """The prompt is the model's only copy of these rules; assert they exist."""
    from src.curebot_tools import CUREBOT_SISTEM_TALIMATI

    metin = CUREBOT_SISTEM_TALIMATI.casefold()
    for kural in (
        "gereksiz araç döngülerinden kaçın",
        "kisi",
        "tek araç",
        "tahmin etme",
    ):
        assert kural.casefold() in metin
