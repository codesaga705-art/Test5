# src/app/langgraph_mcp_llm.py
from typing import Annotated, Optional, Dict, List, Literal
from langgraph_dashboard.agents.anomaly_detection_agent import anomaly_node
from langgraph_dashboard.agents.feedback_agent import feedback_node
from langgraph_dashboard.agents.forecasting_agent import forecast_node
from langgraph_dashboard.agents.ingestion_agent import ingestion_node
from langgraph_dashboard.agents.recommendation_agent import recommendation_node
from langgraph_dashboard.agents.root_cause_agent import root_cause_agent_node
from pydantic import BaseModel
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage, AIMessage
from langgraph.checkpoint.memory import MemorySaver

# --------------------
# Global State
# --------------------
class P2PState(BaseModel):
    invoice_id: str
    po_data: Optional[Dict] = None
    gr_data: Optional[Dict] = None
    invoice_data: Optional[Dict] = None
    historical_data: Optional[Dict] = None
    anomalies: Optional[List[Dict]] = None
    anomalies_summary: str = ""
    root_cause: Optional[str] = None
    forecast: Optional[str] = None
    forecast_summary: str = ""  # NEW: Summary of forecast for downstream use
    recommendations: Optional[str] = None
    user_feedback: Optional[str] = None
    satisfied: bool = False
    feedback_count: int = 0
    messages: Annotated[list[AnyMessage], add_messages] = []
    
    # Session-level flag
    ml_analysis_done: bool = False


# --------------------
# Merge Node - Marks ML as Complete
# --------------------
async def mark_ml_complete(state):
    """
    Simple node to mark ML analysis as complete after both anomaly and forecast finish.
    """
    return {
        "ml_analysis_done": True,
        "messages": [AIMessage(content="ML analysis completed")]
    }


# --------------------
# Conditional Router Functions
# --------------------
def route_after_ingestion(state: P2PState) -> List[Literal["anomaly", "forecast", "rca"]]:
    """
    After ingestion, decide where to go based on session state.
    
    ML analysis is reused ONLY within the same session for feedback loops.
    Each NEW invoice analysis always runs fresh ML.
    """
    # Check if this is a feedback iteration (user gave feedback)
    is_feedback_iteration = bool(state.user_feedback)
    
    has_anomaly_summary = bool(state.anomalies_summary and state.anomalies_summary.strip())
    has_forecast_summary = bool(state.forecast_summary and state.forecast_summary.strip())
    
    # If this is a feedback iteration AND we have ML results, skip ML
    if is_feedback_iteration and state.ml_analysis_done and has_anomaly_summary and has_forecast_summary:
        print("♻️ Reusing ML analysis from previous iteration (feedback loop)")
        return ["rca"]
    
    # Otherwise, always run fresh ML analysis
    print("🔄 Running fresh ML analysis for this invoice")
    return ["anomaly", "forecast"]


# --------------------
# Build LangGraph Workflow
# --------------------
workflow = StateGraph(P2PState)

# Add all nodes
workflow.add_node("ingest", ingestion_node)
workflow.add_node("anomaly", anomaly_node)
workflow.add_node("forecast", forecast_node)
workflow.add_node("mark_ml_done", mark_ml_complete)
workflow.add_node("rca", root_cause_agent_node)
workflow.add_node("recommend", recommendation_node)
workflow.add_node("feedback", feedback_node)

# Set entry point
workflow.set_entry_point("ingest")

# CONDITIONAL: After ingestion, decide to run ML or skip to RCA
workflow.add_conditional_edges(
    "ingest",
    route_after_ingestion,
    ["anomaly", "forecast", "rca"]
)

# Both anomaly and forecast converge to mark_ml_done
workflow.add_edge("anomaly", "mark_ml_done")
workflow.add_edge("forecast", "mark_ml_done")

# After marking ML as done, go to RCA
workflow.add_edge("mark_ml_done", "rca")

# RCA -> Recommend -> Feedback
workflow.add_edge("rca", "recommend")
workflow.add_edge("recommend", "feedback")

# Feedback loop or end
workflow.add_conditional_edges(
    "feedback",
    lambda state: "end" if state.satisfied else "ingest",
    {"end": END, "ingest": "ingest"}
)

memory = MemorySaver()

compiled_workflow = workflow.compile(checkpointer=memory)


# --------------------
# Helper function
# --------------------
async def run_invoice_analysis(
    invoice_id: str, 
    session_id: str
):
    """
    Run the workflow for an invoice within a session context.
    """
    config = {"configurable": {"thread_id": session_id}}
    
    initial_state = P2PState(
        invoice_id=invoice_id,
        messages=[]
    )
    
    result = await compiled_workflow.ainvoke(initial_state, config)
    return result