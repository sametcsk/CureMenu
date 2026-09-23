"""Tests for recipe calorie provenance tagging in CureBot tools (tarif_oner)."""
import asyncio
import json
import sqlite3
import pytest
from langchain_core.messages import AIMessage, HumanMessage

from src.curebot_tools import CUREBOT_TOOLS, CureBotContext
from src.models import AileUyesi, Cinsiyet, KullaniciProfili

HESAP = "5559990001"


def _hesap_hazirla(telefon=HESAP):
    from src.database import profil_kaydet_db

    owner = AileUyesi(
        id="own",
        ad="Sahip",
        yas=40,
        cinsiyet=Cinsiyet.ERKEK,
        hastaliklar=[],
        alerjiler=[],
    )
    profil_kaydet_db(telefon, "Sahip", KullaniciProfili(ana_kullanici=owner))


def _tarif_ekle(
    db_path,
    recipe_id,
    ad,
    malzemeler,
    kalori=None,
    besin_kaynagi="",
    kategori="kahvaltı",
):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, kalori, besin_kaynagi, onaylayan_uzman, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            recipe_id,
            ad,
            kategori,
            json.dumps(malzemeler, ensure_ascii=False),
            kalori,
            besin_kaynagi or "",
            "dyt-test",
            "2026-09-16T00:00:00Z",
        ),
    )
    conn.commit()
    conn.close()


def _araci_calistir(tool_name, args, ctx):
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.prebuilt import ToolNode

    workflow = StateGraph(MessagesState, context_schema=CureBotContext)
    workflow.add_node("tools", ToolNode(CUREBOT_TOOLS))
    workflow.add_edge(START, "tools")
    workflow.add_edge("tools", END)
    call = AIMessage(
        content="",
        tool_calls=[{"name": tool_name, "args": args, "id": "call-1"}],
    )
    state = asyncio.run(
        workflow.compile().ainvoke(
            {"messages": [HumanMessage(content="test"), call]}, context=ctx
        )
    )
    return state["messages"][-1].content


@pytest.fixture()
def hazir_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


def test_tarif_oner_usda_provenance_returns_exact_kalori(hazir_db):
    """besin_kaynagi == 'usda_sr_legacy_v1' displays exact '(450.0 kcal)' without '(tahmini)'."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db,
        "r-usda",
        "Doğrulanmış Menemen",
        ["yumurta", "domates", "biber"],
        kalori=450.0,
        besin_kaynagi="usda_sr_legacy_v1",
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Doğrulanmış Menemen (450.0 kcal) — malzemeler: yumurta, domates, biber" in cevap
    assert "(tahmini)" not in cevap


def test_tarif_oner_none_provenance_returns_estimated_kalori(hazir_db):
    """besin_kaynagi == '' / None displays '(450.0 kcal (tahmini))'."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db,
        "r-legacy",
        "Eski Tahmin Menemen",
        ["yumurta", "domates", "biber"],
        kalori=450.0,
        besin_kaynagi="",
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Eski Tahmin Menemen (450.0 kcal (tahmini)) — malzemeler: yumurta, domates, biber" in cevap


def test_tarif_oner_partial_provenance_returns_estimated_kalori(hazir_db):
    """besin_kaynagi == 'usda_partial_v1' displays '(450.0 kcal (tahmini))'."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db,
        "r-partial",
        "Kısmi USDA Menemen",
        ["yumurta", "domates", "biber"],
        kalori=450.0,
        besin_kaynagi="usda_partial_v1",
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Kısmi USDA Menemen (450.0 kcal (tahmini)) — malzemeler: yumurta, domates, biber" in cevap


def test_tarif_oner_missing_kalori_returns_question_mark(hazir_db):
    """kalori == None displays '(? kcal)' without '(tahmini)'."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db,
        "r-nocal",
        "Kalorisiz Menemen",
        ["yumurta", "domates", "biber"],
        kalori=None,
        besin_kaynagi="",
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Kalorisiz Menemen (? kcal) — malzemeler: yumurta, domates, biber" in cevap
    assert "(tahmini)" not in cevap
