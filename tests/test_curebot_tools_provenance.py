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
    besin_detay_json="{}",
):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, kalori, besin_kaynagi, onaylayan_uzman, created_at, besin_detay_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            recipe_id,
            ad,
            kategori,
            json.dumps(malzemeler, ensure_ascii=False),
            kalori,
            besin_kaynagi or "",
            "dyt-test",
            "2026-09-16T00:00:00Z",
            besin_detay_json,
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


def test_tarif_oner_none_provenance_kalori_gostermez(hazir_db):
    """besin_kaynagi == '' (eski LLM tahmini): sayı gösterilmez, 'kalori hesaplanamadı' yazar."""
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

    assert "Eski Tahmin Menemen (kalori hesaplanamadı) — malzemeler: yumurta, domates, biber" in cevap
    assert "450" not in cevap


def test_tarif_oner_partial_provenance_kalori_gostermez(hazir_db):
    """usda_partial_v1 + kalori NULL (kısmi, yaklaşık değil): sayı gösterilmez, 'kalori hesaplanamadı' yazar."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db,
        "r-partial",
        "Kısmi USDA Menemen",
        ["yumurta", "domates", "biber"],
        kalori=None,
        besin_kaynagi="usda_partial_v1",
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Kısmi USDA Menemen (kalori hesaplanamadı) — malzemeler: yumurta, domates, biber" in cevap


def test_tarif_oner_yaklasik_kaloriyi_tilde_ile_gosterir(hazir_db):
    """usda_partial_v1 + kalori dolu (yaklaşık, kütlenin >=%85'i hesaplı): '~420 kcal'; LLM tahmini yine gösterilmez."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db, "r-yaklasik", "Yaklaşık Menemen", ["yumurta", "domates", "biber"],
        kalori=419.6, besin_kaynagi="usda_partial_v1", besin_detay_json='{"yaklasik": true}',
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Yaklaşık Menemen (~420 kcal) — malzemeler: yumurta, domates, biber" in cevap


def test_tarif_oner_missing_kalori_hesaplanamadi_yazar(hazir_db):
    """kalori == None: 'kalori hesaplanamadı' yazar."""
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

    assert "Kalorisiz Menemen (kalori hesaplanamadı) — malzemeler: yumurta, domates, biber" in cevap
    assert "(tahmini)" not in cevap


def test_tarif_oner_partial_kalori_dolu_ama_yaklasik_bayragi_yoksa_sayi_gostermez(hazir_db):
    """usda_partial_v1 + kalori dolu ama besin_detay_json.yaklasik yok: '~' da sayı da gösterilmez (fail-closed)."""
    _hesap_hazirla()
    _tarif_ekle(
        hazir_db, "r-bayraksiz", "Bayraksız Menemen", ["yumurta", "domates", "biber"],
        kalori=420.0, besin_kaynagi="usda_partial_v1", besin_detay_json="{}",
    )
    ctx = CureBotContext(telefon=HESAP, target_key="kendim", kimin_icin="kendim")
    cevap = _araci_calistir("tarif_oner", {"kategori": "kahvaltı"}, ctx)

    assert "Bayraksız Menemen (kalori hesaplanamadı) — malzemeler: yumurta, domates, biber" in cevap
    assert "420" not in cevap and "~" not in cevap
