"""Alternatif öğün kalıcılığı: sunucu üretir ve saklar, istemci yalnız kimliği gönderir.

Sözleşme: öğün içeriği tarayıcıdan gelmez; kimlik sahte/süresi dolmuş/tek kullanımlıksa
plan değişmez; kimlik geçerli olsa bile güncel profille yeniden denetim geçmezse 422.
"""
import json
from unittest.mock import patch

from src.db.artifacts import artifact_getir, artifact_kaydet
from src.db.meal_status import alternatif_sakla, ogun_durumlari_getir_db, plan_ref
from test_api import login_with_profile
from test_meal_status import PLAN

ALT = (
    '{"degisen_ogunler":[{"eski":"Mercimek Çorbası","yeni":"Ezogelin Çorbası",'
    '"ingredients":["kırmızı mercimek","bulgur","zeytinyağı"]}]}'
)


def _plan_kaydet(telefon):
    artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": PLAN}, ensure_ascii=False), ref_id="fp")


def _kayitli_plan(client):
    return client.get("/api/weekly-plan/saved").json()["saved"]["plan"]


def _alternatif_uret(client, mock_llm):
    mock_llm.return_value = type("R", (), {"content": ALT})()
    r = client.post(
        "/api/plan-action",
        json={"action_type": "alternative", "meal_text": "Mercimek Çorbası", "plan_text": "x", "kimin_icin": "kendim"},
    )
    assert r.status_code == 200, r.text
    return r.json()["result"]["alternatif_id"]


def _swap(client, kimlik, gun=0, ogun="lunch"):
    return client.post(
        "/api/weekly-plan/meal-swap",
        json={"gun": gun, "ogun": ogun, "alternatif_id": kimlik},
    )


@patch("src.routers.tools.invoke_with_model_fallback")
def test_degisim_kalici_slot_girilmedi_digerleri_korunur(mock_llm, client):
    login_with_profile(client, "5557770001", "Swap Kalici")
    _plan_kaydet("5557770001")
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "lunch", "durum": "yedim"})
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "dinner", "durum": "farkli"})

    r = _swap(client, _alternatif_uret(client, mock_llm))

    assert r.status_code == 200, r.text
    assert r.json()["degisen"] == [{"gun": 0, "ogun": "lunch"}]
    # "Yenileme": plan yeniden sunucudan okunur, localStorage'a bakılmaz.
    plan = _kayitli_plan(client)
    assert plan["days"][0]["lunch"] == "Ezogelin Çorbası"
    assert plan["days"][0]["meal_details"]["lunch"]["ingredients"] == ["kırmızı mercimek", "bulgur", "zeytinyağı"]
    durumlar = {(o["gun"], o["ogun"]): o["durum"] for o in client.get("/api/weekly-plan/meal-status").json()["ogunler"]}
    assert durumlar[(0, "lunch")] is None  # girilmedi: eski işaret yeni yemeğe ait değil
    assert durumlar[(0, "dinner")] == "farkli"  # dokunulmayan slot korunur


@patch("src.routers.tools.invoke_with_model_fallback")
def test_kimlik_tek_kullanimlik(mock_llm, client):
    login_with_profile(client, "5557770002", "Swap Tek")
    _plan_kaydet("5557770002")
    kimlik = _alternatif_uret(client, mock_llm)

    assert _swap(client, kimlik).status_code == 200
    assert _swap(client, kimlik).status_code == 410


def test_sahte_kimlik_reddedilir_plan_degismez(client):
    login_with_profile(client, "5557770003", "Swap Sahte")
    _plan_kaydet("5557770003")

    r = client.post(
        "/api/weekly-plan/meal-swap",
        json={"gun": 0, "ogun": "lunch", "alternatif_id": "uydurma-kimlik-123",
              "yeni": "Fıstıklı Tatlı", "ingredients": ["yer fıstığı"]},
    )

    assert r.status_code == 410
    assert _kayitli_plan(client)["days"][0]["lunch"] == "Mercimek Çorbası"


def test_alerjen_iceren_alternatif_zorla_gonderilse_422_plan_degismez(client):
    login_with_profile(client, "5557770004", "Swap Alerjen", alerjiler=["yer fıstığı"])
    _plan_kaydet("5557770004")
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "lunch", "durum": "yedim"})
    # Saldırgan/bayat senaryo: kimlik geçerli ama içerik güncel profille çakışıyor.
    kimlik = alternatif_sakla(
        "5557770004", "kendim",
        [{"eski": "Mercimek Çorbası", "yeni": "Fıstıklı Çorba", "ingredients": ["yer fıstığı", "mercimek"]}],
    )

    r = _swap(client, kimlik)

    assert r.status_code == 422
    assert _kayitli_plan(client)["days"][0]["lunch"] == "Mercimek Çorbası"
    assert ogun_durumlari_getir_db(_account(client), "kendim", plan_ref(PLAN))[0]["durum"] == "yedim"


def test_baska_slota_ait_alternatif_reddedilir(client):
    login_with_profile(client, "5557770005", "Swap Slot")
    _plan_kaydet("5557770005")
    kimlik = alternatif_sakla(
        "5557770005", "kendim",
        [{"eski": "Mercimek Çorbası", "yeni": "Ezogelin", "ingredients": ["bulgur"]}],
    )

    assert _swap(client, kimlik, gun=0, ogun="dinner").status_code == 422
    assert artifact_getir("5557770005", "kendim", "weekly_plan")


def _account(client):
    from src.db.core import get_connection

    with get_connection() as conn:
        return conn.execute("SELECT account_id FROM saved_artifacts WHERE artifact_type = 'weekly_plan'").fetchone()[0]


# ── CureBot yolu: plana yazan tek yol ortak sunucu fonksiyonudur ──


def _curebot_ogun_degistir(telefon, yeni_ad, malzemeler, ogun="öğle"):
    import asyncio

    from langchain_core.messages import AIMessage, HumanMessage
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.prebuilt import ToolNode

    import src.routers.tools as tools_module
    from src.curebot_tools import CUREBOT_TOOLS, CureBotContext

    taslak = json.dumps({"name": yeni_ad, "ingredients": malzemeler, "preparation": "Pişirin.",
                         "portion": "1 kase", "why_it_fits": "Uygun."}, ensure_ascii=False)

    async def _sahte(_payload):
        return AIMessage(content=taslak)

    workflow = StateGraph(MessagesState, context_schema=CureBotContext)
    workflow.add_node("tools", ToolNode(CUREBOT_TOOLS))
    workflow.add_edge(START, "tools")
    workflow.add_edge("tools", END)
    call = AIMessage(content="", tool_calls=[
        {"name": "ogun_degistir", "args": {"gun": "Pazartesi", "ogun": ogun}, "id": "c1"}])
    with patch.object(tools_module, "_run_model_with_timeout", _sahte):
        state = asyncio.run(workflow.compile().ainvoke(
            {"messages": [HumanMessage(content="t"), call]},
            context=CureBotContext(telefon=telefon, target_key="kendim"),
        ))
    return state["messages"][-1].content


def _durumlar(client):
    return {(o["gun"], o["ogun"]): o["durum"] for o in client.get("/api/weekly-plan/meal-status").json()["ogunler"]}


def test_curebot_ogun_degistir_alerjenli_ogunu_reddeder(client):
    login_with_profile(client, "5557770010", "Cb Alerjen", alerjiler=["süt"])
    _plan_kaydet("5557770010")
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "lunch", "durum": "yedim"})
    once_plan, once_durum = _kayitli_plan(client), _durumlar(client)

    cevap = _curebot_ogun_degistir("5557770010", "Sütlaç", ["süt", "pirinç", "şeker"])

    assert "Sütlaç" not in _kayitli_plan(client)["days"][0].values()
    assert _kayitli_plan(client) == once_plan
    assert _durumlar(client) == once_durum
    assert "değiştirmedim" in cevap


def test_curebot_ogun_degistir_ortak_fonksiyonda_da_denetlenir(client):
    """CureBot'un kendi denetimi geçse bile ortak fonksiyon güncel profille yeniden denetler."""
    import src.routers.tools as tools_module

    login_with_profile(client, "5557770011", "Cb Ortak", alerjiler=["süt"])
    _plan_kaydet("5557770011")
    once_plan = _kayitli_plan(client)
    gevsek = lambda snapshot, output: {"blocked": False, "reasons": [], "warning": ""}  # noqa: E731

    with patch.object(tools_module, "_check_tool_output_safety", gevsek):
        cevap = _curebot_ogun_degistir("5557770011", "Sütlaç", ["süt", "pirinç"])

    assert _kayitli_plan(client) == once_plan
    assert "değiştirmedim" in cevap


def test_curebot_ogun_degistir_slotu_girilmedi_yapar(client):
    login_with_profile(client, "5557770012", "Cb Isaret")
    _plan_kaydet("5557770012")
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "lunch", "durum": "yedim"})
    client.put("/api/weekly-plan/meal-status", json={"gun": 0, "ogun": "dinner", "durum": "farkli"})

    cevap = _curebot_ogun_degistir("5557770012", "Ezogelin Çorbası", ["kırmızı mercimek", "bulgur"])

    assert "değiştirildi" in cevap
    assert _kayitli_plan(client)["days"][0]["lunch"] == "Ezogelin Çorbası"
    durumlar = _durumlar(client)
    assert durumlar[(0, "lunch")] is None  # değişen slot girilmedi
    assert durumlar[(0, "dinner")] == "farkli"  # diğeri yeni plan_ref'e taşındı
    assert ogun_durumlari_getir_db(_account(client), "kendim", plan_ref(_kayitli_plan(client)))[0]["durum"] == "farkli"


def test_plana_yazan_tek_yol():
    """`weekly_plan` artifact'ına yazan yer yalnız plan üretimi ve ortak öğün-değişim fonksiyonudur."""
    from pathlib import Path

    izinli = {
        "src/routers/tools.py",    # plan üretimi
        "src/routers/profile.py",  # plan_ogun_degisimini_uygula
    }
    bulunan = {
        yol.relative_to(Path(__file__).resolve().parents[1]).as_posix()
        for yol in (Path(__file__).resolve().parents[1] / "src").rglob("*.py")
        if "artifact_kaydet(" in (metin := yol.read_text(encoding="utf-8")) and '"weekly_plan"' in metin
    }
    assert bulunan <= izinli, f"İzinsiz plan yazıcı: {sorted(bulunan - izinli)}"
