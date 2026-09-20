
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import ToolMessage
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.runtime import Runtime
from src.agent_state import AgentState
from src.curebot_tools import CUREBOT_TOOLS, CureBotContext
from src.llm import invoke_with_model_fallback
from src.nodes import (
    supervisor_node, beslenme_uzmani, denetleyici_node, 
    mutfak_sefi_node, onceliklendirme_node, adime_raporlayici_node
)
from src.logger import get_logger

logger = get_logger(__name__)

MAX_DENEME = 3  # Guardrail'in sonsuz döngüye girmemesi için koyduğumuz fren

workflow = StateGraph(AgentState)

workflow.add_node("supervisor", supervisor_node)
workflow.add_node("triyaj", onceliklendirme_node)
workflow.add_node("doktor", beslenme_uzmani)
workflow.add_node("denetmen", denetleyici_node)
workflow.add_node("sef", mutfak_sefi_node)
workflow.add_node("raporlayici", adime_raporlayici_node)

workflow.add_edge(START, "supervisor")

def supervisor_kontrol(state: AgentState) -> str:
    """Supervisor Agent'in kararına göre bir sonraki adımı belirler."""
    return state.get("next_node", "FINISH")

workflow.add_conditional_edges(
    "supervisor",
    supervisor_kontrol,
    {
        "DIETITIAN": "triyaj",
        "CHEF": "denetmen",
        "FINISH": "denetmen",
    }
)

# Triyaj ajanından çıkan sonuç her zaman Diyetisyene (Seçenek Sunma) gider.
workflow.add_edge("triyaj", "doktor")
workflow.add_edge("doktor", "denetmen")

def kural_kontrolu(state: AgentState) -> str:
    """
    Guardrail karar noktamız.
    Eğer yemek güvenliyse → Mutfak şefine gönderiyoruz.
    Eğer güvenli değilse VE deneme limiti aşılmadıysa → Yeni yemek için Beslenme uzmanına geri gönderiyoruz.
    Eğer güvenli değilse VE limit aşıldıysa → Maliyet/Zaman döngüsünü kırmak için direkt bitiriyoruz.
    """
    if state["guvenli_mi"]:
        if state.get("hedef_islem") in {"SOHBET", "SECENEK_SUN", "SECENEK_SUN_BITTI"}:
            return "bitir"
        return "onaylandi"
    
    deneme = state.get("deneme_sayisi", 0)
    if deneme >= MAX_DENEME:
        logger.warning("GUARDRAIL FREN: %s deneme aşıldı, döngü kırılıyor.", MAX_DENEME)
        return "limit_asildi"
    
    return "reddedildi"


# Backward-compatible Turkish identifier used by older tests/docs.
kural_kontrolü = kural_kontrolu

workflow.add_conditional_edges(
    "denetmen",
    kural_kontrolu,
    {
        "onaylandi": "sef",
        "bitir": END,
        "reddedildi": "doktor", # Eğer onaylanmazsa doktordan yeni tarif istiyoruz
        "limit_asildi": END,
    }
)

workflow.add_edge("sef", "raporlayici")
workflow.add_edge("raporlayici", END)

app = workflow.compile()


# ---------------------------------------------------------------------------
# CureBot orchestrator — a SEPARATE graph.
#
# The pipeline above produces content; this one performs actions. They are kept
# apart deliberately: merging them would let a tool call re-enter the guardrail
# loop and vice versa. MessagesState is used rather than AgentState because
# AgentState carries no reducers, and the message list needs `add_messages`.
# ---------------------------------------------------------------------------

MAX_TOOL_TURNS = 4  # Same idea as MAX_DENEME: a tool loop must have a brake.


async def curebot_agent_node(state: MessagesState, runtime: Runtime[CureBotContext]) -> dict:
    """Ask Gemini what to do next; it answers with a tool call or with plain text.

    Async on purpose. LangGraph's `ainvoke` runs a *sync* node straight on the
    event loop (`_runnable.py`: `if not self.afunc: return self.invoke(...)`),
    so a blocking model call here would stall every other request for the whole
    provider timeout. The blocking call goes to a worker thread instead.
    """
    messages = state["messages"]
    tool_turns = sum(1 for message in messages if isinstance(message, ToolMessage))
    if tool_turns >= MAX_TOOL_TURNS:
        # Brake engaged: stop offering tools so the model has to answer in text.
        logger.warning("CUREBOT FREN: %s araç turu aşıldı, düz cevaba düşülüyor.", MAX_TOOL_TURNS)
        cevap = await run_in_threadpool(invoke_with_model_fallback, messages, temperature=0.2)
    else:
        cevap = await run_in_threadpool(
            invoke_with_model_fallback, messages, temperature=0.2, tools=CUREBOT_TOOLS
        )
    return {"messages": [cevap]}


curebot_workflow = StateGraph(MessagesState, context_schema=CureBotContext)
curebot_workflow.add_node("agent", curebot_agent_node)
curebot_workflow.add_node("tools", ToolNode(CUREBOT_TOOLS))
curebot_workflow.add_edge(START, "agent")
curebot_workflow.add_conditional_edges("agent", tools_condition)
curebot_workflow.add_edge("tools", "agent")
curebot_app = curebot_workflow.compile()
